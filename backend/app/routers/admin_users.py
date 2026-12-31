"""Administrators manage student, teacher and administrator accounts. Every action is logged."""
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.rate_limit import auth_rate_limiter
from app.core.security import require_admin, revoke_sessions, verify_password
from app.db.session import get_db
from app.models import ProcessingHistory, QASession, User
from app.schemas.account import ActiveIn, AdminCreateIn, AdminUserOut, AdminUserPage, LinkOut, ProfilePatch, UserOut
from app.services import accounts
from app.services.admin_log import log_activity

router = APIRouter(prefix="/admin/users", tags=["admin: accounts"], dependencies=[Depends(require_admin)])


def _out(users: list[User], db: Session) -> list[AdminUserOut]:
    """Accounts with counts of their records. Counts only: administrators do not see private content here."""
    ids = [u.id for u in users] or [-1]
    talks = dict(db.execute(select(QASession.user_id, func.count()).where(QASession.user_id.in_(ids))
                            .group_by(QASession.user_id)).all())
    work = {(uid, module): n for uid, module, n in db.execute(
        select(ProcessingHistory.user_id, ProcessingHistory.module, func.count())
        .where(ProcessingHistory.user_id.in_(ids))
        .group_by(ProcessingHistory.user_id, ProcessingHistory.module)).all()}
    return [AdminUserOut(**UserOut.model_validate(u).model_dump(), is_active=u.is_active,
                         has_password=bool(u.password_hash), conversations=talks.get(u.id, 0),
                         digests=work.get((u.id, "digest"), 0), comparisons=work.get((u.id, "dot_connector"), 0))
            for u in users]


def _get(db: Session, user_id: int) -> User:
    u = db.get(User, user_id)
    if not u:
        raise AppError(404, "not_found", "That account does not exist.")
    return u


def _confirm(admin: User, password: str | None) -> None:
    """Changes to administrator accounts need the acting administrator's own password again."""
    auth_rate_limiter.check(f"admin-confirm:{admin.id}", 10, 600,
                            message="Too many attempts. Try again in about {wait}.", code="too_many_attempts")
    if not verify_password(password or "", admin.password_hash):
        raise AppError(403, "wrong_password", "Your own password is incorrect.")


@router.get("", response_model=AdminUserPage)
def list_users(role: str = Query("student", pattern="^(student|teacher|admin)$"), q: str = Query("", max_length=200),
               state: str = Query("", pattern="^(|active|inactive)$"), limit: int = Query(25, ge=1, le=100),
               offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    # Anything that is not an administrator or a teacher is treated as a student.
    filters = [User.role == role if role in ("admin", "teacher") else User.role.not_in(("admin", "teacher"))]
    if state:
        filters.append(User.is_active.is_(state == "active"))
    if q.strip():
        like = f"%{q.strip()}%"
        filters.append(or_(User.email.ilike(like), User.full_name.ilike(like), User.student_number.ilike(like),
                           User.department.ilike(like)))
    users = list(db.scalars(select(User).where(*filters).order_by(User.created_at.desc(), User.id.desc())
                            .limit(limit).offset(offset)).all())
    total = db.scalar(select(func.count()).select_from(User).where(*filters)) or 0
    return AdminUserPage(items=_out(users, db), total=total)


@router.patch("/{user_id}", response_model=AdminUserOut)
def edit_student(user_id: int, body: ProfilePatch, db: Session = Depends(get_db),
                 admin: User = Depends(require_admin)):
    """Correct a student's or teacher's profile details. Roles cannot be changed through the API."""
    u = _get(db, user_id)
    if u.role == "admin" and u.id != admin.id:
        raise AppError(403, "forbidden", "Administrators edit their own profile.")
    fields = body.model_dump(exclude_unset=True)
    if "full_name" in fields:
        u.full_name = accounts.clean_name(fields["full_name"])
    for name, limit in (("student_number", 64), ("department", 128), ("year_of_study", 32)):
        if name in fields:
            setattr(u, name, accounts.clean_text(fields[name], limit))
    log_activity(db, admin, "user.edit", f"users:{u.id}", ", ".join(sorted(fields)))
    db.commit()
    return _out([u], db)[0]


@router.post("/{user_id}/active", response_model=AdminUserOut)
def set_active(user_id: int, body: ActiveIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Activate or deactivate. Deactivating signs the person out at once; their records are kept."""
    u = _get(db, user_id)
    if u.role == "admin":
        if u.id == admin.id:
            raise AppError(422, "own_account", "You cannot deactivate your own account.")
        _confirm(admin, body.admin_password)
    u.is_active = body.active
    if not body.active:
        revoke_sessions(db, u.id)
    log_activity(db, admin, "user.activate" if body.active else "user.deactivate", f"users:{u.id}", body.note)
    db.commit()
    return _out([u], db)[0]


@router.post("/{user_id}/sign-out", response_model=AdminUserOut)
def sign_out_everywhere(user_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    u = _get(db, user_id)
    revoke_sessions(db, u.id)
    log_activity(db, admin, "user.sign_out_everywhere", f"users:{u.id}")
    db.commit()
    return _out([u], db)[0]


@router.post("/{user_id}/reset-link", response_model=LinkOut)
def create_reset_link(user_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
                      admin: User = Depends(require_admin)):
    """A single-use link to hand over in person or by a trusted channel, for servers without email.
    For administrators it works only until they have set their first password; afterwards they use
    "Forgot password" or scripts/create_admin.py, so one administrator cannot take over another."""
    u = _get(db, user_id)
    if u.role == "admin" and u.password_hash:
        raise AppError(403, "forbidden", "Administrators reset their own password (see the installation guide).")
    if not u.is_active:
        raise AppError(422, "inactive_account", "Activate the account first.")
    link = accounts.issue_reset_link(db, settings, u)
    log_activity(db, admin, "user.reset_link", f"users:{u.id}", "single-use link issued")
    db.commit()
    return LinkOut(user=_out([u], db)[0], link=link, expires_minutes=settings.password_reset_ttl_minutes)


@router.post("/administrators", response_model=LinkOut, status_code=status.HTTP_201_CREATED)
def create_administrator(body: AdminCreateIn, db: Session = Depends(get_db),
                         settings: Settings = Depends(get_settings), admin: User = Depends(require_admin)):
    """Create another administrator. They choose their own password through the single-use link."""
    _confirm(admin, body.admin_password)
    u = accounts.add_user(db, User(email=accounts.normalize_email(body.email),
                                   full_name=accounts.clean_name(body.full_name), role="admin", is_active=True))
    link = accounts.issue_reset_link(db, settings, u)
    log_activity(db, admin, "admin.create", f"users:{u.id}", u.email)
    db.commit()
    return LinkOut(user=_out([u], db)[0], link=link, expires_minutes=settings.password_reset_ttl_minutes)


@router.post("/teachers", response_model=LinkOut, status_code=status.HTTP_201_CREATED)
def create_teacher(body: AdminCreateIn, db: Session = Depends(get_db),
                   settings: Settings = Depends(get_settings), admin: User = Depends(require_admin)):
    """Create a teacher account (teachers review and approve answer-sheet evaluations). Like administrators,
    teachers cannot register themselves: an administrator adds them, with their own password as confirmation,
    and the teacher chooses a password through the single-use link."""
    _confirm(admin, body.admin_password)
    u = accounts.add_user(db, User(email=accounts.normalize_email(body.email),
                                   full_name=accounts.clean_name(body.full_name), role="teacher", is_active=True))
    link = accounts.issue_reset_link(db, settings, u)
    log_activity(db, admin, "teacher.create", f"users:{u.id}", u.email)
    db.commit()
    return LinkOut(user=_out([u], db)[0], link=link, expires_minutes=settings.password_reset_ttl_minutes)
