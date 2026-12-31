"""Account rules shared by the sign-in, profile and administration endpoints."""
import hashlib
import re
import secrets
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import as_utc, hash_password, revoke_sessions, utcnow
from app.models import PasswordResetToken, User

_EMAIL = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$")


def normalize_email(raw: str) -> str:
    email = (raw or "").strip().lower()
    if len(email) > 255 or not _EMAIL.match(email):
        raise AppError(422, "invalid_email", "Enter a valid email address, for example name@college.edu.")
    return email


def clean_text(raw: str | None, limit: int) -> str | None:
    text = " ".join((raw or "").split())[:limit]
    return text or None


def clean_name(raw: str) -> str:
    name = clean_text(raw, 120)
    if not name or len(name) < 2:
        raise AppError(422, "invalid_name", "Enter your full name.")
    return name


def find_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email))


def add_user(db: Session, user: User) -> User:
    """Insert, turning a duplicate email (also a concurrent one) into a clear 409. The caller commits."""
    taken = AppError(409, "email_taken", "An account with this email already exists. Sign in or reset the password.")
    if find_by_email(db, user.email):
        raise taken
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise taken from None
    return user


def register_student(db: Session, settings: Settings, *, email: str, password: str, full_name: str,
                     student_number: str | None, department: str | None, year_of_study: str | None) -> User:
    if not settings.registration_enabled:
        raise AppError(403, "registration_closed", "Registration is closed. Ask an administrator for an account.")
    email = normalize_email(email)
    domains = settings.registration_domain_list
    if domains and email.split("@")[1] not in domains:
        raise AppError(422, "email_domain", f"Register with your campus email address ({', '.join(domains)}).")
    return add_user(db, User(
        email=email, full_name=clean_name(full_name), role="student", is_active=True,  # the role is fixed here
        password_hash=hash_password(password, email), password_changed_at=utcnow(),
        student_number=clean_text(student_number, 64), department=clean_text(department, 128),
        year_of_study=clean_text(year_of_study, 32)))


def set_password(db: Session, user: User, password: str, *, keep_session: str | None = None) -> None:
    """Change a password, end other sessions and cancel outstanding reset links. The caller commits."""
    user.password_hash = hash_password(password, user.email)
    user.password_changed_at = utcnow()
    db.execute(update(PasswordResetToken).where(PasswordResetToken.user_id == user.id,
                                                PasswordResetToken.used_at.is_(None)).values(used_at=utcnow()))
    revoke_sessions(db, user.id, keep=keep_session)


# ------------------------------------------------------------------ reset / setup links
def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_reset_link(db: Session, settings: Settings, user: User) -> str:
    """Create a single-use link and cancel earlier ones. The caller commits. The token sits after '#', which
    browsers do not send to servers, so it stays out of access logs."""
    now = utcnow()
    db.execute(update(PasswordResetToken).where(PasswordResetToken.user_id == user.id,
                                                PasswordResetToken.used_at.is_(None)).values(used_at=now))
    token = secrets.token_urlsafe(32)
    db.add(PasswordResetToken(user_id=user.id, token_hash=_digest(token),
                              expires_at=now + timedelta(minutes=settings.password_reset_ttl_minutes)))
    return f"{settings.public_app_url.rstrip('/')}/reset-password#token={token}"


def redeem_reset_token(db: Session, token: str, password: str) -> User:
    bad = AppError(422, "invalid_reset_link", "This link is invalid, already used or expired. Ask for a new one.")
    row = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == _digest(token or "")))
    if not row or row.used_at is not None or as_utc(row.expires_at) < utcnow():
        raise bad
    user = db.get(User, row.user_id)
    if not user or not user.is_active:
        raise bad
    # Check the password first: a rejected password must not use up the link.
    hash_ = hash_password(password, user.email)
    used = db.execute(update(PasswordResetToken).where(PasswordResetToken.id == row.id,
                                                       PasswordResetToken.used_at.is_(None)).values(used_at=utcnow()))
    if used.rowcount != 1:  # two requests raced for the same link
        db.rollback()
        raise bad
    user.password_hash, user.password_changed_at = hash_, utcnow()
    revoke_sessions(db, user.id)
    db.commit()
    return user
