"""Admin: live overview, structured campus facts and the activity log.

Every route requires an administrator (require_admin). Nothing here verifies information automatically:
facts start PENDING and are used in answers only after an administrator verifies them.
"""
from datetime import timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import require_admin, utcnow
from app.db.session import get_db
from app.models import (AdminActivity, AuthSession, Document, DocumentVerification, ProcessingHistory, QAMessage,
                        QASession, Upload, User)
from app.services.facts.registry import FACT_TYPES, fact_type
from app.services.facts.service import extract_with_gemini, get_facts_service, parse_document_fees, row_dict
from app.services.knowledge.service import KnowledgeService, get_knowledge_service
from app.services.upload_service import _read_limited

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


class NoteIn(BaseModel):
    note: str = Field("", max_length=2000)


class BatchVerifyIn(BaseModel):
    document_id: int
    row_ids: list[int] = Field(..., min_length=1, max_length=500)
    note: str = Field("", max_length=2000)


class ExtractIn(BaseModel):
    type: str


# ------------------------------------------------------------------ overview
@router.get("/overview")
def overview(db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
             kb: KnowledgeService = Depends(get_knowledge_service)):
    """Live counts from the database. Nothing is estimated."""
    from app.services.visual_qa.context import KnowledgeBaseContext

    def count(model, *where) -> int:
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    now = utcnow()
    week = now - timedelta(days=7)
    modules: dict[str, dict[str, int]] = {"digest": {}, "dot_connector": {}}
    for module, state, n in db.execute(select(ProcessingHistory.module, ProcessingHistory.status, func.count())
                                       .group_by(ProcessingHistory.module, ProcessingHistory.status)).all():
        modules.setdefault(module, {})[state] = n
    try:
        official = KnowledgeBaseContext().available()
    except Exception:  # a broken index must not hide the rest of the page
        official = False
    students = User.role != "admin"
    return {
        "students": {"total": count(User, students), "active": count(User, students, User.is_active.is_(True)),
                     "new_this_week": count(User, students, User.created_at >= week),
                     "signed_in_this_week": count(User, students, User.last_login_at >= week)},
        "administrators": count(User, User.role == "admin", User.is_active.is_(True)),
        "open_sessions": count(AuthSession, AuthSession.revoked_at.is_(None), AuthSession.expires_at > now),
        "usage": {"conversations": count(QASession), "questions": count(QAMessage, QAMessage.role == "user"),
                  "questions_this_week": count(QAMessage, QAMessage.role == "user", QAMessage.created_at >= week),
                  "images": count(Upload), "by_status": modules},
        "knowledge": kb.stats(db),
        "facts": get_facts_service().counts(db),
        "shared_records": count(ProcessingHistory, ProcessingHistory.shared_at.is_not(None)),
        "official_answers": official,
        "gemini_configured": settings.gemini_configured,
        "email_configured": settings.email_configured,
        "campus": settings.campus_short_name or settings.campus_name or "",
    }


# ------------------------------------------------------------------ documents: compare versions
def _doc_text(d: Document, kb: KnowledgeService) -> str:
    try:
        if d.original_filename.lower().endswith((".md", ".markdown", ".txt", ".csv")):
            return kb._file_path(d).read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        pass
    return "\n".join(c.text for c in d.chunks)


@router.get("/documents/{doc_id}/compare")
def compare_versions(doc_id: int, other: int | None = None, db: Session = Depends(get_db),
                     kb: KnowledgeService = Depends(get_knowledge_service)):
    """Line differences between a document and another version (default: the previous version in its group)."""
    from app.services.knowledge.diff import change_flags, diff_blocks, summary

    d = db.get(Document, doc_id)
    if not d:
        raise AppError(404, "not_found", "Document not found.")
    group = select(Document).where(Document.group_id == d.group_id, Document.id != d.id)
    o = db.scalar(group.where(Document.id == other)) if other else (
        db.scalar(group.where(Document.version < d.version).order_by(Document.version.desc()))
        or db.scalar(group.order_by(Document.version)))
    if not o:
        raise AppError(404, "no_other_version", "This document has no other version to compare with.")
    old, new = (o, d) if (o.version or 0) <= (d.version or 0) else (d, o)
    old_text = _doc_text(old, kb) or "(The text of this older version is no longer stored in the index.)"
    blocks = diff_blocks(old_text, _doc_text(new, kb))
    return {"old": {"id": old.id, "version": old.version, "status": old.verification_status},
            "new": {"id": new.id, "version": new.version, "status": new.verification_status},
            "summary": summary(blocks), "flags": change_flags(blocks), "blocks": blocks}


# ------------------------------------------------------------------ structured facts
@router.get("/facts/types")
def fact_types():
    return [{"key": t.key, "label": t.label, "fields": t.fields, "required": t.required,
             "int_fields": t.int_fields, "date_fields": t.date_fields} for t in FACT_TYPES.values()]


@router.get("/facts/{key}")
def list_facts(key: str, status: str = "", q: str = Query("", max_length=200), document_id: int | None = None,
               db: Session = Depends(get_db)):
    ft = fact_type(key)
    return [row_dict(ft, r, db) for r in get_facts_service().list(db, key, status, q, document_id)]


@router.post("/facts/{key}")
def create_fact(key: str, body: dict, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    ft = fact_type(key)
    doc_id = body.pop("source_document_id", None)
    return row_dict(ft, get_facts_service().create(db, key, body, user, origin="manual",
                                                   source_document_id=int(doc_id) if doc_id else None), db)


@router.patch("/facts/{key}/{row_id}")
def update_fact(key: str, row_id: int, body: dict, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    return row_dict(fact_type(key), get_facts_service().update(db, key, row_id, body, user), db)


@router.post("/facts/{key}/import-csv")
async def import_facts_csv(key: str, file: UploadFile = File(...), source_url: str = Form(""),
                           document_id: str = Form(""), db: Session = Depends(get_db),
                           user: User = Depends(require_admin)):
    data = await _read_limited(file, 2 * 1024 * 1024)
    return get_facts_service().import_csv(db, key, data, user, source_url.strip() or None,
                                          int(document_id) if document_id.strip().isdigit() else None)


@router.post("/facts/{key}/verify-from-document")
def batch_verify(key: str, body: BatchVerifyIn, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    n = get_facts_service().verify_from_document(db, key, body.document_id, body.row_ids, user, body.note)
    return {"verified": n}


@router.post("/facts/{key}/{row_id}/{action}")
def fact_action(key: str, row_id: int, action: str, body: NoteIn | None = None, db: Session = Depends(get_db),
                user: User = Depends(require_admin)):
    row = get_facts_service().set_status(db, key, row_id, action, user, body.note if body else "")
    return row_dict(fact_type(key), row, db)


@router.delete("/facts/{key}/{row_id}", status_code=204)
def delete_fact(key: str, row_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    get_facts_service().delete(db, key, row_id, user)
    return Response(status_code=204)


@router.post("/documents/{doc_id}/parse-fees")
def parse_fees(doc_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise AppError(404, "not_found", "Document not found.")
    return parse_document_fees(db, doc, user)


@router.post("/documents/{doc_id}/extract-facts")
async def extract_facts(doc_id: int, body: ExtractIn, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    from app.services.gemini_service import get_gemini_service

    fact_type(body.type)
    doc = db.get(Document, doc_id)
    if not doc:
        raise AppError(404, "not_found", "Document not found.")
    return await run_in_threadpool(extract_with_gemini, db, doc, body.type, user, get_gemini_service())


# ------------------------------------------------------------------ activity log
@router.get("/activity")
def activity(limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0, le=5000), kind: str = Query(
        "", pattern="^(|accounts|facts|documents)$"), db: Session = Depends(get_db)):
    """Administrative actions, newest first. Students' questions and uploads are never listed here."""
    take, items = offset + limit, []
    if kind != "documents":
        stmt = select(AdminActivity).order_by(AdminActivity.id.desc()).limit(take)
        if kind == "accounts":
            stmt = stmt.where(AdminActivity.action.startswith("user.") | AdminActivity.action.startswith("admin."))
        elif kind == "facts":
            stmt = stmt.where(AdminActivity.action.startswith("fact."))
        items += [{"at": a.created_at, "actor": a.actor_email, "action": a.action, "target": a.target, "note": a.note}
                  for a in db.scalars(stmt).all()]
    if kind in ("", "documents"):
        if kind == "documents":
            items += [{"at": a.created_at, "actor": a.actor_email, "action": a.action, "target": a.target,
                       "note": a.note} for a in db.scalars(select(AdminActivity).where(
                           AdminActivity.action.startswith("document.") | AdminActivity.action.startswith("index."))
                           .order_by(AdminActivity.id.desc()).limit(take)).all()]
        items += [{"at": v.created_at, "actor": v.actor_email or "system", "action": f"document.{v.action}",
                   "target": f"documents:{v.document_id}", "note": v.note}
                  for v in db.scalars(select(DocumentVerification).order_by(DocumentVerification.id.desc())
                                      .limit(take)).all()]

    def when(i):
        return i["at"] if i["at"].tzinfo else i["at"].replace(tzinfo=timezone.utc)

    for i in items:
        i["at"] = when(i)
    items.sort(key=lambda i: i["at"], reverse=True)
    return items[offset:take]
