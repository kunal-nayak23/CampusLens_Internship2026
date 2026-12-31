"""Who may see or change a private record (Q&A conversation, digest, comparison, image).

* A student reaches only records they own. Anything else answers 404, so ids cannot be probed.
* An administrator reaches records saved before accounts existed (no owner) and, read-only, records whose
  owner shared them. Administrators do NOT get access to students' private records.
* Teachers and administrators see the pages of an answer sheet once its owner submitted it for review
  (routers/answer_sheets.py decides everything else about evaluations).
"""
from sqlalchemy import and_, or_, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import ProcessingHistory, QASession, Upload, User


def visible_history(user: User):
    """SQL condition for lists of digests and comparisons."""
    if user.role == "admin":
        return or_(ProcessingHistory.user_id == user.id, ProcessingHistory.user_id.is_(None),
                   ProcessingHistory.shared_at.is_not(None))
    return ProcessingHistory.user_id == user.id


def visible_sessions(user: User):
    """SQL condition for lists of conversations (conversations cannot be shared)."""
    if user.role == "admin":
        return or_(QASession.user_id == user.id, QASession.user_id.is_(None))
    return QASession.user_id == user.id


def _owns(user: User, owner_id: int | None) -> bool:
    return owner_id == user.id or (owner_id is None and user.role == "admin")


def history_or_404(db: Session, history_id: int, user: User, *, write: bool = False, module: str | None = None,
                   message: str = "That record does not exist.") -> ProcessingHistory:
    h = db.get(ProcessingHistory, history_id)
    allowed = bool(h) and (_owns(user, h.user_id)
                           or (not write and user.role == "admin" and h.shared_at is not None))
    if not allowed or (module and h.module != module):
        raise AppError(404, "not_found", message)
    return h


def session_or_404(db: Session, session_id: str, user: User) -> QASession:
    s = db.get(QASession, session_id) if session_id else None
    if not s or not _owns(user, s.user_id):
        raise AppError(404, "session_not_found", "That conversation does not exist (it may have been deleted).")
    return s


def can_view_upload(user: User, upload: Upload) -> bool:
    if _owns(user, upload.user_id):
        return True
    h = upload.history
    if h is None:
        return False
    # Reviewers see the pages of answer sheets that were submitted for review (and only those).
    if user.role in ("teacher", "admin") and h.module == "answer_sheet" and h.evaluation is not None \
            and h.evaluation.submitted_at is not None:
        return True
    return user.role == "admin" and h.shared_at is not None


# ------------------------------------------------------ records from before accounts existed
def _unclaimed(model, client_id: str):
    return and_(model.user_id.is_(None), model.client_id == client_id)


def count_unclaimed(db: Session, client_id: str | None) -> int:
    if not client_id:
        return 0
    return (db.query(QASession).filter(_unclaimed(QASession, client_id)).count()
            + db.query(ProcessingHistory).filter(_unclaimed(ProcessingHistory, client_id)).count())


def claim_records(db: Session, user: User, client_id: str | None) -> int:
    """Attach this browser's ownerless records to the student's account. Owned records are never moved."""
    n = count_unclaimed(db, client_id)
    if n:
        for model in (QASession, ProcessingHistory, Upload):
            db.execute(update(model).where(_unclaimed(model, client_id)).values(user_id=user.id)
                       .execution_options(synchronize_session=False))
        db.commit()
    return n
