from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import require_admin
from app.db.session import get_db
from app.models import Document, ProcessingHistory, QAMessage, Upload, User
from app.schemas.common import Module
from app.schemas.meta import StatsOut
from app.services.visual_qa.store import count_sessions

router = APIRouter(tags=["stats"])


@router.get("/stats", response_model=StatsOut, dependencies=[Depends(require_admin)])
def stats(db: Session = Depends(get_db)):
    def count(model) -> int:
        return db.scalar(select(func.count()).select_from(model)) or 0

    rows = db.execute(
        select(ProcessingHistory.module, func.count()).group_by(ProcessingHistory.module)
    ).all()
    by_module = {m.value: 0 for m in Module}
    by_module.update({module: n for module, n in rows})
    by_module[Module.visual_qa.value] = count_sessions(db)  # conversations, not submissions
    status_rows = db.execute(
        select(ProcessingHistory.module, ProcessingHistory.status, func.count())
        .group_by(ProcessingHistory.module, ProcessingHistory.status)
    ).all()
    by_status: dict[str, dict[str, int]] = {}
    for module, st, n in status_rows:
        by_status.setdefault(module, {})[st] = n
    official = db.scalar(select(func.count()).select_from(Document).where(
        Document.verification_status == "verified", Document.is_current.is_(True))) or 0
    pending = db.scalar(select(func.count()).select_from(Document).where(
        Document.verification_status == "pending")) or 0
    questions = db.scalar(select(func.count()).select_from(QAMessage).where(QAMessage.role == "user")) or 0
    notices = db.scalar(select(func.count()).select_from(ProcessingHistory).where(
        ProcessingHistory.module == "digest", ProcessingHistory.category == "notice",
        ProcessingHistory.status == "completed")) or 0
    return StatsOut(
        by_status=by_status, verified_documents=official, pending_documents=pending,
        qa_questions=questions, notices_extracted=notices,
        submissions=count(ProcessingHistory),
        images=count(Upload),
        documents=count(Document),
        users=count(User),
        by_module=by_module,
    )
