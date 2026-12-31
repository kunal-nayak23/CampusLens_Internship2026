"""Campus knowledge base.

Signed-in users:  GET /api/knowledge/documents | /search | /stats   - verified documents only
Administrators:   /api/admin/...                                    - accounts with role=admin
"""
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import current_user, require_admin
from app.db.session import get_db
from app.models import Document, DocumentChunk, User
from app.schemas.knowledge import (ChunkOut, DocumentAdmin, DocumentDetail, DocumentPatch, DocumentPublic,
                                   KnowledgeStats, SearchHitOut, SearchOut, VerificationOut, VerifyIn)
from app.services.admin_log import log_activity
from app.services.knowledge.service import (CATEGORIES, KnowledgeService, _today, find_conflict_candidates,
                                            get_knowledge_service, is_official, lifecycle_state)
from app.services.upload_service import _read_limited

public = APIRouter(prefix="/knowledge", tags=["knowledge"], dependencies=[Depends(current_user)])
admin = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def _public(d: Document) -> DocumentPublic:
    return DocumentPublic(id=d.id, title=d.title, category=d.category, department=d.department,
                          description=d.description, source_url=d.source_url, version=d.version or 1,
                          effective_date=d.effective_date, expiry_date=d.expiry_date, verified_at=d.verified_at,
                          page_count=d.page_count, chunk_count=d.chunk_count or 0,
                          original_filename=d.original_filename)


def _admin(db: Session, d: Document) -> DocumentAdmin:
    def email(uid):
        u = db.get(User, uid) if uid else None
        return u.email if u else None
    return DocumentAdmin(**_public(d).model_dump(), status=d.status,
                         verification_status=d.verification_status or "pending", is_current=bool(d.is_current),
                         group_id=d.group_id, mime_type=d.mime_type, size_bytes=d.size_bytes, error=d.error,
                         extraction_method=d.extraction_method, created_at=d.created_at, updated_at=d.updated_at,
                         ingested_at=d.ingested_at, is_official=is_official(d),
                         is_expired=bool(d.expiry_date and d.expiry_date < _today()),
                         lifecycle_state=lifecycle_state(d),
                         uploaded_by_email=email(d.uploaded_by), verified_by_email=email(d.verified_by))


def _hits(hits) -> list[SearchHitOut]:
    return [SearchHitOut(document_id=h.document.id, title=h.document.title, version=h.document.version or 1,
                         department=h.document.department, category=h.document.category, page=h.page,
                         section=h.section, source_url=h.document.source_url,
                         excerpt=h.text[:1200], score=h.score, retrieval_mode=h.retrieval_mode,
                         verification_status=h.document.verification_status or "pending",
                         is_official=is_official(h.document)) for h in hits]


def _get(db: Session, doc_id: int) -> Document:
    d = db.get(Document, doc_id)
    if not d:
        raise AppError(404, "not_found", "That document does not exist.")
    return d


def _date(raw: str, field: str) -> date | None:
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise AppError(422, "invalid_date", f"{field} must be a date like 2026-12-31.")


# ------------------------------------------------------------------- public
@public.get("/documents", response_model=list[DocumentPublic])
def list_official(q: str = Query("", max_length=200), category: str = "", db: Session = Depends(get_db)):
    stmt = select(Document).where(Document.verification_status == "verified", Document.is_current.is_(True))
    if category:
        stmt = stmt.where(Document.category == category)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Document.title.ilike(like), Document.department.ilike(like),
                              Document.description.ilike(like)))
    docs = db.scalars(stmt.order_by(Document.title)).all()
    return [_public(d) for d in docs if is_official(d)]


@public.get("/search", response_model=SearchOut)
async def search_official(q: str = Query(..., min_length=2, max_length=500), k: int = Query(5, ge=1, le=10),
                          mode: str = Query("hybrid", pattern="^(hybrid|dense|keyword)$"),
                          db: Session = Depends(get_db), kb: KnowledgeService = Depends(get_knowledge_service)):
    hits = await run_in_threadpool(kb.search, db, q, k, True, None, mode)
    return SearchOut(query=q, official_only=True, hits=_hits(hits))


@public.get("/stats", response_model=KnowledgeStats)
def kb_stats(db: Session = Depends(get_db), kb: KnowledgeService = Depends(get_knowledge_service)):
    return KnowledgeStats(**kb.stats(db))


@public.get("/categories")
def categories():
    return CATEGORIES


# -------------------------------------------------------------------- admin
@admin.get("/documents", response_model=list[DocumentAdmin])
def admin_list(q: str = Query("", max_length=200), verification: str = "", include_old: bool = False,
               db: Session = Depends(get_db)):
    stmt = select(Document)
    if not include_old:
        stmt = stmt.where(Document.verification_status != "superseded")
    if verification:
        stmt = stmt.where(Document.verification_status == verification)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Document.title.ilike(like), Document.department.ilike(like),
                              Document.original_filename.ilike(like)))
    return [_admin(db, d) for d in db.scalars(stmt.order_by(Document.created_at.desc())).all()]


@admin.post("/documents", response_model=DocumentAdmin, status_code=status.HTTP_201_CREATED)
async def admin_upload(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...), title: str = Form(..., min_length=2, max_length=255),
    category: str = Form("general"), department: str = Form(""), description: str = Form(""),
    source_url: str = Form(""), effective_date: str = Form(""), expiry_date: str = Form(""),
    background: bool = Form(False),
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
    kb: KnowledgeService = Depends(get_knowledge_service), user: User = Depends(require_admin),
):
    data = await _read_limited(file, settings.max_document_bytes)
    doc = await run_in_threadpool(
        kb.create, db, data=data, filename=file.filename or "document", title=title, category=category,
        department=department, description=description, source_url=source_url,
        effective_date=_date(effective_date, "Effective date"), expiry_date=_date(expiry_date, "Expiry date"),
        actor=user, defer_index=background)
    if background:
        background_tasks.add_task(kb.index_background, doc.id)
    return _admin(db, doc)


@admin.get("/documents/{doc_id}", response_model=DocumentDetail)
def admin_detail(doc_id: int, chunks: int = Query(30, ge=0, le=500), db: Session = Depends(get_db)):
    d = _get(db, doc_id)
    versions = (db.scalars(select(Document).where(Document.group_id == d.group_id)
                           .order_by(Document.version.desc())).all() if d.group_id else [d])
    return DocumentDetail(**_admin(db, d).model_dump(), versions=[_admin(db, v) for v in versions],
                          history=[VerificationOut(id=h.id, action=h.action, note=h.note, actor_email=h.actor_email,
                                                   created_at=h.created_at) for h in reversed(d.verifications)],
                          chunks=[ChunkOut(id=c.id, chunk_index=c.chunk_index, page=c.page, section=c.section, text=c.text)
                                  for c in d.chunks[:chunks]], total_chunks=len(d.chunks))


@admin.patch("/documents/{doc_id}", response_model=DocumentAdmin)
def admin_patch(doc_id: int, body: DocumentPatch, db: Session = Depends(get_db),
                kb: KnowledgeService = Depends(get_knowledge_service), user: User = Depends(require_admin)):
    fields = body.model_dump(exclude_unset=True)
    if not fields:
        raise AppError(422, "nothing_to_change", "No fields were provided.")
    return _admin(db, kb.update_metadata(db, _get(db, doc_id), fields, user))


@admin.post("/documents/{doc_id}/replace", response_model=DocumentAdmin, status_code=status.HTTP_201_CREATED)
async def admin_replace(
    doc_id: int, file: UploadFile = File(...), title: str = Form(""), note: str = Form(""),
    effective_date: str = Form(""), expiry_date: str = Form(""),
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
    kb: KnowledgeService = Depends(get_knowledge_service), user: User = Depends(require_admin),
):
    old = _get(db, doc_id)
    if old.verification_status == "superseded":
        raise AppError(422, "superseded", "Replace the current version of this document, not an older one.")
    data = await _read_limited(file, settings.max_document_bytes)
    doc = await run_in_threadpool(
        kb.create, db, data=data, filename=file.filename or "document", title=title.strip() or old.title,
        category=old.category, department=old.department, description=old.description, source_url=old.source_url,
        effective_date=_date(effective_date, "Effective date") or None,
        expiry_date=_date(expiry_date, "Expiry date") or old.expiry_date, actor=user, replaces=old)
    if note.strip():
        from app.services.knowledge.service import log_action
        log_action(db, doc, "note", user, note)
        db.commit()
    return _admin(db, doc)


@admin.post("/documents/{doc_id}/{action}", response_model=DocumentAdmin)
def admin_verify(doc_id: int, action: str, body: VerifyIn | None = None, db: Session = Depends(get_db),
                 kb: KnowledgeService = Depends(get_knowledge_service), user: User = Depends(require_admin)):
    if action == "reindex":
        return _admin(db, kb.reindex(db, _get(db, doc_id), user))
    if action not in ("verify", "reject", "unverify"):
        raise AppError(404, "not_found", "Unknown action.")
    return _admin(db, kb.set_verification(db, _get(db, doc_id), action, user, (body.note if body else "")))


@admin.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def admin_delete(doc_id: int, all_versions: bool = False, db: Session = Depends(get_db),
                 kb: KnowledgeService = Depends(get_knowledge_service), user: User = Depends(require_admin)):
    kb.delete(db, _get(db, doc_id), all_versions, actor=user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@admin.get("/documents/{doc_id}/file")
def admin_file(doc_id: int, db: Session = Depends(get_db), kb: KnowledgeService = Depends(get_knowledge_service)):
    d = _get(db, doc_id)
    path = kb._file_path(d)
    if not path.is_file():
        raise AppError(404, "not_found", "The stored file is missing.")
    return FileResponse(path, media_type=d.mime_type, filename=d.original_filename,
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


@admin.post("/reindex-all")
async def admin_reindex_all(db: Session = Depends(get_db), kb: KnowledgeService = Depends(get_knowledge_service),
                            user: User = Depends(require_admin)):
    result = await run_in_threadpool(kb.reindex_all, db, user)
    log_activity(db, user, "index.rebuild", "knowledge", "all documents re-indexed")
    db.commit()
    return result


@admin.get("/search", response_model=SearchOut)
async def admin_search(q: str = Query(..., min_length=2, max_length=500), include_unverified: bool = True,
                       k: int = Query(8, ge=1, le=20),
                       mode: str = Query("hybrid", pattern="^(hybrid|dense|keyword)$"),
                       db: Session = Depends(get_db),
                       kb: KnowledgeService = Depends(get_knowledge_service)):
    hits = await run_in_threadpool(kb.search, db, q, k, not include_unverified, 2.0 if include_unverified else None, mode)
    return SearchOut(query=q, official_only=not include_unverified, hits=_hits(hits))


@admin.get("/conflicts")
def admin_conflicts(db: Session = Depends(get_db)):
    return find_conflict_candidates(db)


@admin.get("/chunks/{chunk_id}", response_model=ChunkOut)
def admin_chunk(chunk_id: int, db: Session = Depends(get_db)):
    c = db.get(DocumentChunk, chunk_id)
    if not c:
        raise AppError(404, "not_found", "That chunk does not exist.")
    return ChunkOut(id=c.id, chunk_index=c.chunk_index, page=c.page, section=c.section, text=c.text)
