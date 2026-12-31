from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import current_user, require_student, utcnow
from app.db.session import get_db
from app.models import ProcessingHistory, User
from app.schemas.common import Module
from app.schemas.history import HistoryOut, HistoryPage, ShareIn
from app.services import upload_service
from app.services.ownership import history_or_404, visible_history

router = APIRouter(prefix="/history", tags=["history"])


@router.get("", response_model=HistoryPage)
def list_history(
    module: Module | None = None,
    q: str = Query("", max_length=200, description="Search title, instructions and extracted text"),
    category: str = Query("", max_length=32),
    status: str = Query("", max_length=32),
    scope: str = Query("", pattern="^(|shared|earlier)$",
                       description="shared = shared with administrators; earlier = saved before accounts existed"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    filters = [visible_history(user)]
    if scope == "shared":
        filters.append(ProcessingHistory.shared_at.is_not(None))
    elif scope == "earlier":
        filters.append(ProcessingHistory.user_id.is_(None))
    if module:
        filters.append(ProcessingHistory.module == module.value)
    if category:
        filters.append(ProcessingHistory.category == category)
    if status:
        filters.append(ProcessingHistory.status == status)
    if q.strip():
        like = f"%{q.strip()}%"
        filters.append(or_(ProcessingHistory.title.ilike(like), ProcessingHistory.note.ilike(like),
                           ProcessingHistory.search_text.ilike(like)))
    base = select(ProcessingHistory).where(*filters)
    count_q = select(func.count()).select_from(ProcessingHistory).where(*filters)
    items = db.scalars(
        base.options(selectinload(ProcessingHistory.uploads))
        .order_by(ProcessingHistory.created_at.desc(), ProcessingHistory.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return HistoryPage(items=items, total=db.scalar(count_q) or 0)


@router.get("/{history_id}", response_model=HistoryOut)
def get_history(
    history_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    return history_or_404(db, history_id, user)


@router.delete("/{history_id}", status_code=204)
def delete_history(
    history_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(current_user),
):
    h = history_or_404(db, history_id, user, write=True)
    if h.evaluation is not None and h.evaluation.status == "submitted":
        raise AppError(409, "under_review", "This answer sheet is waiting for a teacher's review. Withdraw it first.")
    upload_service.delete_history(db, settings, h)
    return Response(status_code=204)


@router.post("/{history_id}/share", response_model=HistoryOut)
def share_history(history_id: int, body: ShareIn, db: Session = Depends(get_db),
                  user: User = Depends(require_student)):
    """The owner lets administrators see one record (for example a notice worth adding to the knowledge base),
    or stops sharing it. Sharing never makes anything official."""
    h = history_or_404(db, history_id, user, write=True)
    h.shared_at = (h.shared_at or utcnow()) if body.shared else None
    db.commit()
    return h
