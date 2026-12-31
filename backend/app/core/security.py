"""Authentication and authorization.

Passwords   Argon2id. Hashes written by older versions (PBKDF2-SHA256) still verify and are replaced with
            Argon2id at the next successful sign-in.
Sessions    A signed token (HMAC-SHA256) holding the user id, a session id and an expiry. The session id must
            also exist, unexpired and unrevoked, in `auth_sessions`, so sign-out, deactivation and password
            changes take effect at once. Browsers hold the token in an HttpOnly, SameSite=Strict cookie that
            page scripts cannot read; non-browser clients may send the same token as `Authorization: Bearer`.
Roles       Always read from the database, never from the token or the request.

Every protected endpoint depends on `current_user`, `require_student` or `require_admin`. Hiding pages in the
UI is a convenience only. Record-level ownership is in services/ownership.py.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, Request, Response
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import BACKEND_DIR, Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_db

logger = logging.getLogger("campuslens.auth")

MIN_PASSWORD_CHARS = 10
MAX_PASSWORD_CHARS = 128
SESSION_COOKIE = "campuslens_session"

_hasher = PasswordHasher()  # Argon2id with the library's current recommended parameters
_COMMON = {"password", "password1", "password12", "password123", "1234567890", "12345678910", "qwertyuiop",
           "qwerty1234", "qwerty12345", "iloveyou12", "welcome123", "admin12345", "campuslens", "campuslens1",
           "campuslens123", "administrator", "letmein123"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime) -> datetime:
    """SQLite returns naive datetimes; every stored time is UTC."""
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------
def check_password_rules(password: str, email: str = "") -> None:
    pw = password or ""
    problem = None
    if len(pw) < MIN_PASSWORD_CHARS:
        problem = f"Passwords must be at least {MIN_PASSWORD_CHARS} characters."
    elif len(pw) > MAX_PASSWORD_CHARS:
        problem = f"Passwords can be at most {MAX_PASSWORD_CHARS} characters."
    elif not re.search(r"[^\W\d_]", pw) or not re.search(r"[\W\d_]", pw):
        problem = "Use at least one letter and at least one number or symbol."
    elif pw.lower() in _COMMON or len(set(pw)) < 5:
        problem = "That password is too easy to guess. Choose a different one."
    else:
        local = email.split("@")[0].lower()
        if len(local) >= 4 and local in pw.lower():
            problem = "Your password must not contain your email name."
    if problem:
        raise AppError(422, "weak_password", problem)


def hash_password(password: str, email: str = "") -> str:
    check_password_rules(password, email)
    return _hasher.hash(password)


def _verify_pbkdf2(password: str, stored: str) -> bool:
    try:
        _, iterations, salt_hex, hash_hex = stored.split("$")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations))
        return hmac.compare_digest(digest.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


def verify_password(password: str, stored: str | None) -> bool:
    stored, password = stored or "", password or ""
    if len(password) > MAX_PASSWORD_CHARS * 2:
        return False
    if stored.startswith("pbkdf2_sha256$"):
        return _verify_pbkdf2(password, stored)
    try:
        return _hasher.verify(stored, password)
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(stored: str | None) -> bool:
    if not stored or stored.startswith("pbkdf2_sha256$"):
        return True
    try:
        return _hasher.check_needs_rehash(stored)
    except InvalidHashError:
        return True


def rehash(password: str) -> str:
    """Re-hash an already accepted password (no rule check: an older, shorter password keeps working)."""
    return _hasher.hash(password)


@lru_cache
def _decoy_hash() -> str:
    return _hasher.hash(secrets.token_hex(16))


def burn_password_check(password: str) -> None:
    """Spend the same time for unknown emails, so response time does not reveal which accounts exist."""
    verify_password(password, _decoy_hash())


# ---------------------------------------------------------------------------
# Signed tokens
# ---------------------------------------------------------------------------
@lru_cache
def _secret() -> bytes:
    settings = get_settings()
    if settings.secret_key.strip():
        return settings.secret_key.strip().encode()
    # Generate once and keep it next to the database (git-ignored), so logins survive restarts.
    path = BACKEND_DIR / "data" / ".secret_key"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file():
        path.write_text(secrets.token_hex(32), encoding="utf-8")
        logger.info("Generated a new token-signing secret in data/.secret_key")
    return path.read_text(encoding="utf-8").strip().encode()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def create_token(user_id: int, session_id: str, expires_at: int) -> str:
    body = _b64(json.dumps({"sub": user_id, "sid": session_id, "exp": expires_at}, separators=(",", ":")).encode())
    sig = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def decode_token(token: str) -> dict:
    invalid = AppError(401, "invalid_token", "Your sign-in is not valid. Please sign in again.")
    try:
        body, sig = token.split(".")
        expected = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig.encode(), expected.encode()):
            raise invalid
        payload = json.loads(_unb64(body))
        exp, sub, sid = int(payload["exp"]), int(payload["sub"]), str(payload["sid"])
    except (ValueError, KeyError, TypeError, AttributeError):  # JSONDecodeError and binascii.Error are ValueErrors
        raise invalid from None
    if exp < time.time():
        raise AppError(401, "token_expired", "Your session has expired. Please sign in again.")
    return {"sub": sub, "sid": sid, "exp": exp}


# ---------------------------------------------------------------------------
# Server-side sessions
# ---------------------------------------------------------------------------
def start_session(db: Session, response: Response, user, settings: Settings) -> int:
    """Create a session row and set the cookie. Returns the expiry (unix seconds). The caller commits."""
    from app.models import AuthSession

    now = utcnow()
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.expires_at < now)
               .execution_options(synchronize_session=False))
    expires = now + timedelta(hours=settings.token_ttl_hours)
    sid = secrets.token_urlsafe(32)
    db.add(AuthSession(id=sid, user_id=user.id, expires_at=expires))
    exp = int(expires.timestamp())
    response.set_cookie(SESSION_COOKIE, create_token(user.id, sid, exp), max_age=settings.token_ttl_hours * 3600,
                        path="/api", httponly=True, secure=settings.use_secure_cookie, samesite="strict")
    return exp


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/api", httponly=True, secure=settings.use_secure_cookie,
                           samesite="strict")


def revoke_sessions(db: Session, user_id: int, *, keep: str | None = None) -> None:
    """Sign a user out everywhere (optionally except the current session). The caller commits."""
    from app.models import AuthSession

    stmt = update(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
    if keep:
        stmt = stmt.where(AuthSession.id != keep)
    db.execute(stmt.values(revoked_at=utcnow()))


def request_token(request: Request) -> str:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and token.strip():
        return token.strip()
    return request.cookies.get(SESSION_COOKIE, "")


# ---------------------------------------------------------------------------
# FastAPI dependencies
# ---------------------------------------------------------------------------
def current_user(request: Request, db: Session = Depends(get_db)):
    """Any signed-in, active account."""
    from app.models import AuthSession, User

    token = request_token(request)
    if not token:
        raise AppError(401, "not_authenticated", "Please sign in to continue.")
    payload = decode_token(token)
    session = db.get(AuthSession, payload["sid"])
    if (not session or session.user_id != payload["sub"] or session.revoked_at is not None
            or as_utc(session.expires_at) < utcnow()):
        raise AppError(401, "session_ended", "Your session has ended. Please sign in again.")
    user = db.get(User, session.user_id)
    if not user or not user.is_active:
        raise AppError(401, "invalid_token", "This account no longer exists or is disabled.")
    request.state.session_id = session.id
    return user


def require_student(user=Depends(current_user)):
    if user.role != "student":
        raise AppError(403, "student_only", "This action needs a student account.")
    return user


def require_member(user=Depends(current_user)):
    """Students and teachers: the study tools (text extraction, notes reader, answer sheet analysis)."""
    if user.role not in ("student", "teacher"):
        raise AppError(403, "members_only", "This tool is for student and teacher accounts.")
    return user


def require_reviewer(user=Depends(current_user)):
    """Teachers and administrators: reviewing and approving answer-sheet evaluations."""
    if user.role not in ("teacher", "admin"):
        raise AppError(403, "reviewers_only", "Only a teacher or an administrator can review evaluations.")
    return user


def require_admin(user=Depends(current_user)):
    if user.role != "admin":
        raise AppError(403, "forbidden", "This action needs an administrator account.")
    return user


_CLIENT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def browser_id(request: Request) -> str | None:
    """The random id this browser was given before accounts existed. It identifies records that may be added
    to the signed-in student's account once; it NEVER grants access to anything by itself."""
    cid = request.headers.get("x-client-id", "").strip()
    return cid if _CLIENT_ID_RE.match(cid) else None


def bootstrap_admin(db: Session, settings: Settings) -> None:
    """Create the first admin from ADMIN_EMAIL / ADMIN_PASSWORD if no admin exists yet."""
    from app.models import User

    email = settings.admin_email.strip().lower()
    if not email or not settings.admin_password:
        return
    if db.scalar(select(User).where(User.role == "admin").limit(1)):
        return
    if db.scalar(select(User).where(User.email == email)):
        # Never silently turn an existing (self-registered) account into an administrator.
        logger.error("ADMIN_EMAIL already belongs to another account. Use scripts/create_admin.py instead.")
        return
    try:
        pw = hash_password(settings.admin_password, email)
    except AppError as e:
        logger.error("ADMIN_PASSWORD rejected: %s", e.message)
        return
    db.add(User(email=email, full_name="Administrator", role="admin", password_hash=pw,
                password_changed_at=utcnow()))
    db.commit()
    logger.info("Created administrator account from ADMIN_EMAIL")
