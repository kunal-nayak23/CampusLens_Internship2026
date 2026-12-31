"""Corrected copies of extracted text. The first extraction is never overwritten: it lives in the record's
result, and each save adds a TextRevision. The newest revision is the "current" text."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import ProcessingHistory, TextRevision, User

MAX_TEXT_CHARS = 300_000
# Modules whose extracted text can be corrected, and where their original text is kept.
TEXT_MODULES = {"text_extract": "original_text", "notes": "original_text", "digest": "extracted_text"}


def original_text(h: ProcessingHistory) -> str:
    field = TEXT_MODULES.get(h.module)
    if not field or h.status != "completed" or not h.result:
        raise AppError(409, "no_text", "This record has no extracted text yet.")
    return h.result.get(field) or ""


def latest(db: Session, history_id: int) -> TextRevision | None:
    return db.scalar(select(TextRevision).where(TextRevision.history_id == history_id)
                     .order_by(TextRevision.id.desc()).limit(1))


def current_text(db: Session, h: ProcessingHistory) -> tuple[str, TextRevision | None]:
    rev = latest(db, h.id)
    return (rev.text, rev) if rev else (original_text(h), None)


def state(db: Session, h: ProcessingHistory) -> dict:
    original = original_text(h)
    revs = list(db.scalars(select(TextRevision).where(TextRevision.history_id == h.id)
                           .order_by(TextRevision.id.desc()).limit(50)).all())
    cur = revs[0] if revs else None
    return {
        "history_id": h.id, "module": h.module, "original": original,
        "current": cur.text if cur else original, "current_revision_id": cur.id if cur else None,
        "edited": bool(cur) and cur.text != original,
        "revisions": [{"id": r.id, "created_at": r.created_at, "chars": len(r.text), "note": r.note} for r in revs],
    }


def save(db: Session, h: ProcessingHistory, user: User, text: str, *, base_revision_id: int | None,
         note: str | None = None) -> TextRevision:
    text = (text or "").replace("\r\n", "\n")
    if len(text) > MAX_TEXT_CHARS:
        raise AppError(422, "text_too_long", f"The text is longer than {MAX_TEXT_CHARS:,} characters.")
    original_text(h)  # refuses records without extracted text
    cur = latest(db, h.id)
    if (cur.id if cur else None) != base_revision_id:
        raise AppError(409, "edit_conflict", "This text was changed elsewhere (another tab?). Reload it, then save again.")
    rev = TextRevision(history_id=h.id, user_id=user.id, key="text", text=text, note=note)
    db.add(rev)
    # Keep search working on the corrected wording as well as on the original.
    h.search_text = "\n".join(filter(None, [h.title, text, original_text(h)]))[:30000]
    db.commit()
    db.refresh(rev)
    return rev
