"""The signed-in user's own profile, figures and records. Nothing here takes a user id."""
from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.rate_limit import auth_rate_limiter
from app.core.security import browser_id, current_user, require_student, verify_password
from app.db.session import get_db
from app.models import ProcessingHistory, QAMessage, QASession, Upload, User
from app.schemas.account import MessageOut, PasswordChangeIn, ProfilePatch, UserOut
from app.services import accounts, ownership

router = APIRouter(prefix="/me", tags=["my account"])


@router.patch("", response_model=UserOut)
def update_profile(body: ProfilePatch, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Email, role and account status are not editable here: such fields are refused with 422."""
    fields = body.model_dump(exclude_unset=True)
    if "full_name" in fields:
        user.full_name = accounts.clean_name(fields["full_name"])
    for name, limit in (("student_number", 64), ("department", 128), ("year_of_study", 32)):
        if name in fields:
            setattr(user, name, accounts.clean_text(fields[name], limit))
    db.commit()
    return user


@router.post("/password", response_model=MessageOut)
def change_password(body: PasswordChangeIn, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(current_user)):
    auth_rate_limiter.check(f"change-password:{user.id}", 10, 600,
                            message="Too many attempts. Try again in about {wait}.", code="too_many_attempts")
    if not verify_password(body.current_password, user.password_hash):
        raise AppError(403, "wrong_password", "Your current password is incorrect.")
    accounts.set_password(db, user, body.new_password, keep_session=request.state.session_id)
    db.commit()
    return MessageOut(message="Password changed. Other devices have been signed out.")


@router.get("/stats")
def my_stats(db: Session = Depends(get_db), user: User = Depends(require_student)):
    """Counts of this student's own records only."""
    def count(stmt) -> int:
        return db.scalar(stmt) or 0

    by_status: dict[str, dict[str, int]] = {"digest": {}, "dot_connector": {}, "text_extract": {}, "notes": {},
                                            "answer_sheet": {}}
    for module, state, n in db.execute(
            select(ProcessingHistory.module, ProcessingHistory.status, func.count())
            .where(ProcessingHistory.user_id == user.id)
            .group_by(ProcessingHistory.module, ProcessingHistory.status)).all():
        by_status.setdefault(module, {})[state] = n
    conversations = count(select(func.count()).select_from(QASession).where(QASession.user_id == user.id))
    return {
        "by_module": {"visual_qa": conversations, **{m: sum(v.values()) for m, v in by_status.items()}},
        "by_status": by_status,
        "qa_questions": count(select(func.count()).select_from(QAMessage).join(QASession)
                              .where(QASession.user_id == user.id, QAMessage.role == "user")),
        "images": count(select(func.count()).select_from(Upload).where(Upload.user_id == user.id)),
    }


@router.get("/earlier-records")
def earlier_records(request: Request, db: Session = Depends(get_db), _: User = Depends(require_student)):
    """How many records this browser saved before accounts existed."""
    return {"count": ownership.count_unclaimed(db, browser_id(request))}


@router.post("/earlier-records/claim")
def claim_earlier_records(request: Request, db: Session = Depends(get_db), user: User = Depends(require_student)):
    return {"claimed": ownership.claim_records(db, user, browser_id(request))}


@router.get("/limits")
def my_limits(settings: Settings = Depends(get_settings), _: User = Depends(current_user)):
    return {"ai_requests_per_minute": settings.rate_limit_ai_per_minute}
