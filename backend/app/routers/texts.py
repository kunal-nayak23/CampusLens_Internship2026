"""Editable extracted text, shared by Text Extraction, the Notes Reader and Instant Campus Digest.

The text first extracted is never changed. Saving stores a new revision; "restore original" stores the original
again as the newest revision, so every earlier correction stays in the record's history."""
from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import current_user
from app.db.session import get_db
from app.models import ProcessingHistory, User
from app.schemas.textwork import TextSaveIn
from app.services.ownership import history_or_404
from app.services.textwork import revisions

router = APIRouter(prefix="/texts", tags=["editable text"])


def _get(db: Session, history_id: int, user: User, *, write: bool = False) -> ProcessingHistory:
    h = history_or_404(db, history_id, user, write=write, message="That text does not exist.")
    if h.module not in revisions.TEXT_MODULES:
        raise AppError(404, "not_found", "That text does not exist.")
    return h


@router.get("/{history_id}")
def get_text(history_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return revisions.state(db, _get(db, history_id, user))


@router.put("/{history_id}")
def save_text(history_id: int, body: TextSaveIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    h = _get(db, history_id, user, write=True)
    revisions.save(db, h, user, body.text, base_revision_id=body.base_revision_id)
    return revisions.state(db, h)


@router.post("/{history_id}/restore-original")
def restore_original(history_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    h = _get(db, history_id, user, write=True)
    cur = revisions.latest(db, h.id)
    revisions.save(db, h, user, revisions.original_text(h), base_revision_id=cur.id if cur else None,
                   note="restored original")
    return revisions.state(db, h)


@router.get("/{history_id}/export")
def export_text(history_id: int, version: str = Query("current", pattern="^(current|original)$"),
                format: str = Query("txt", pattern="^(txt|md)$"), db: Session = Depends(get_db),
                user: User = Depends(current_user)):
    h = _get(db, history_id, user)
    s = revisions.state(db, h)
    text = s["current"] if version == "current" else s["original"]
    name = f"campuslens-text-{h.id}-{version}.{format}"
    if format == "md":
        label = "corrected text" if version == "current" and s["edited"] else "text as first extracted"
        text = f"# {h.title or 'Extracted text'}\n\n_CampusLens record #{h.id} · {label}_\n\n{text}\n"
    return PlainTextResponse(text, media_type="text/markdown; charset=utf-8" if format == "md" else "text/plain; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})
