"""Campus knowledge base: upload -> extract -> chunk -> embed -> index, plus
verification, versioning, deletion, hybrid retrieval (ChromaDB + SQLite FTS5),
and safe staging reindexing.

SQLite is the source of truth (documents, chunks, FTS5 index, verification log).
ChromaDB holds the vectors with a copy of the metadata used for filtering. Every
retrieval result is re-checked against SQLite before it is used, so a stale vector
can never turn an unverified, superseded or expired document into "official" evidence.
"""
from __future__ import annotations

import hashlib
import logging
import re
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models import Document, DocumentChunk, DocumentVerification, User
from app.services.admin_log import log_activity
from app.services.facts.service import get_facts_service
from app.services.knowledge.chunking import chunk_pages
from app.services.knowledge.embeddings import get_embedder
from app.services.knowledge.extract import extract
from app.services.knowledge.fts import _STOPWORDS, delete_document_fts, reset_fts, search_fts, sync_document_fts
from app.services.knowledge.vector_store import get_vector_store

logger = logging.getLogger("campuslens.kb")

CATEGORIES = ["general", "academic", "examination", "scholarship", "admission", "administration",
              "facilities", "hostel", "library", "events", "timetable", "policy", "other"]

_QUERY_WORDS = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-/]*[A-Za-z0-9]|[A-Za-z0-9]+")


@dataclass
class SearchHit:
    document: Document
    chunk_id: int
    chunk_index: int
    page: int | None
    text: str
    distance: float
    section: str | None = None
    retrieval_mode: str = "dense"
    score_val: float | None = None

    @property
    def score(self) -> float:
        if self.score_val is not None:
            return round(max(0.0, min(1.0, self.score_val)), 4)
        return round(max(0.0, 1.0 - self.distance), 4)


def _today() -> date:
    return datetime.now(timezone.utc).date()


def is_official(doc: Document, today: date | None = None) -> bool:
    """The single rule for 'may be used as official campus evidence'."""
    today = today or _today()
    return (doc.verification_status == "verified" and bool(doc.is_current) and doc.status == "ingested"
            and (doc.expiry_date is None or doc.expiry_date >= today)
            and (doc.effective_date is None or doc.effective_date <= today))


def lifecycle_state(doc: Document, today: date | None = None) -> str:
    """Clear user-facing document state across processing, verification, expiry, and versioning."""
    today = today or _today()
    if doc.status == "failed":
        return "failed"
    if doc.status in ("uploaded", "processing"):
        return doc.status
    if doc.verification_status == "superseded":
        return "superseded"
    if doc.verification_status == "rejected":
        return "rejected"
    if doc.expiry_date and doc.expiry_date < today:
        return "expired"
    if doc.verification_status == "verified":
        return "verified"
    return "pending_verification"


def _chunk_meta(doc: Document) -> dict:
    return {
        "document_id": doc.id,
        "group_id": doc.group_id or "",
        "title": doc.title[:200],
        "version": doc.version or 1,
        "department": doc.department or "",
        "category": doc.category or "general",
        "verification_status": doc.verification_status or "pending",
        "is_current": bool(doc.is_current),
    }


def _contextual_text(doc: Document, chunk_text: str, section: str | None) -> str:
    """Prepend document and section context before embedding so chunks never lose scope."""
    parts = [f"Document: {doc.title}"]
    if doc.department:
        parts.append(f"Department: {doc.department}")
    if doc.category:
        parts.append(f"Category: {doc.category}")
    if section:
        parts.append(f"Section: {section}")
    return "[" + " | ".join(parts) + "]\n" + chunk_text


def log_action(db: Session, doc: Document, action: str, actor: User | None, note: str = "") -> None:
    db.add(DocumentVerification(document=doc, action=action, note=(note or "")[:2000],
                                actor_id=actor.id if actor else None, actor_email=actor.email if actor else "system"))


class KnowledgeService:
    def __init__(self, settings: Settings):
        self.settings = settings

    # ------------------------------------------------------------------ files
    def _file_path(self, doc: Document) -> Path:
        # stored_path is always a server-generated "<uuid>.<ext>" name; never trust anything else
        name = Path(doc.stored_path).name
        return self.settings.document_path / name

    def _ocr(self):
        if not self.settings.ocr_scanned_pdfs or not self.settings.gemini_configured:
            return None
        from app.services.gemini_service import get_gemini_service
        from app.services.textwork.transcribe import make_page_ocr

        return make_page_ocr(get_gemini_service())

    # --------------------------------------------------------------- ingest
    def create(self, db: Session, *, data: bytes, filename: str, title: str, category: str,
               department: str | None, description: str | None, source_url: str | None,
               effective_date: date | None, expiry_date: date | None, actor: User | None,
               replaces: Document | None = None, defer_index: bool = False) -> Document:
        if not data:
            raise AppError(422, "empty_file", "The document is empty.")
        if len(data) > self.settings.max_document_bytes:
            raise AppError(413, "file_too_large", f"Documents must be at most {self.settings.max_document_mb} MB.")
        if effective_date and expiry_date and expiry_date < effective_date:
            raise AppError(422, "invalid_dates", "The expiry date must be on or after the effective date.")
        category = category if category in CATEGORIES else "other"
        sha = hashlib.sha256(data).hexdigest()
        dup = db.scalar(select(Document).where(Document.sha256 == sha, Document.verification_status != "superseded"))
        if dup and (replaces is None or dup.group_id != replaces.group_id):
            raise AppError(409, "duplicate_document",
                           f"This exact file is already in the knowledge base as '{dup.title}' (version {dup.version}).")

        # Validate & extract synchronously when not deferred so unreadable files fail fast.
        extraction = None if defer_index else extract(
            data, filename, ocr=self._ocr(), max_ocr_pages=self.settings.ocr_max_pages
        )
        if defer_index:
            from app.services.knowledge.extract import KINDS, detect_kind
            kind = detect_kind(data, filename)
            mime, ext = KINDS[kind]
            page_count, method = None, "text"
        else:
            mime, ext = extraction.mime_type, extraction.extension
            page_count, method = extraction.page_count, extraction.method

        if replaces is not None:
            group_id = replaces.group_id or str(uuid.uuid4())
            replaces.group_id = group_id
            version = (db.scalar(select(func.max(Document.version)).where(Document.group_id == group_id)) or 1) + 1
        else:
            group_id, version = str(uuid.uuid4()), 1

        self.settings.document_path.mkdir(parents=True, exist_ok=True)
        stored = f"{uuid.uuid4()}{ext}"
        path = self.settings.document_path / stored
        path.write_bytes(data)
        from app.services.upload_service import _clean_name

        doc = Document(
            title=title.strip()[:255], category=category, original_filename=_clean_name(filename),
            stored_path=stored, mime_type=mime, size_bytes=len(data),
            page_count=page_count, status="processing", uploaded_by=actor.id if actor else None,
            department=(department or "").strip()[:128] or None, description=(description or "").strip()[:2000] or None,
            source_url=(source_url or "").strip()[:512] or None, effective_date=effective_date,
            expiry_date=expiry_date, verification_status="pending", group_id=group_id, version=version,
            # A new version is not current until it is verified; the old verified version keeps serving.
            is_current=replaces is None, sha256=sha, extraction_method=method,
        )
        try:
            db.add(doc)
            db.flush()
            log_action(db, doc, "uploaded" if replaces is None else "replaced",
                       actor, f"New version {version} of '{replaces.title}'" if replaces else "")
            db.commit()
        except Exception:
            db.rollback()
            path.unlink(missing_ok=True)
            raise
        if not defer_index:
            self._index(db, doc, extraction)
            if extraction.warnings:
                doc.error = " ".join(extraction.warnings)[:2000]
                db.commit()
        return doc

    def index_background(self, doc_id: int) -> None:
        """Background-task entrypoint for deferred document extraction & indexing."""
        from app.db.session import SessionLocal

        with SessionLocal() as db:
            doc = db.get(Document, doc_id)
            if not doc or doc.verification_status == "superseded":
                return
            self._index(db, doc)

    def _index(self, db: Session, doc: Document, extraction=None) -> None:
        """(Re)build chunks, vectors, and FTS5 rows for one document. Status -> ingested | failed."""
        store = get_vector_store()
        try:
            if extraction is None:
                path = self._file_path(doc)
                if not path.is_file():
                    raise AppError(410, "file_missing", "The stored file for this document is missing.")
                extraction = extract(
                    path.read_bytes(), doc.original_filename, ocr=self._ocr(), max_ocr_pages=self.settings.ocr_max_pages
                )
            chunks = chunk_pages(extraction.pages, self.settings.chunk_chars, self.settings.chunk_overlap)
            if not chunks:
                raise AppError(422, "empty_document", "No text chunks could be created from this document.")
            embedder = get_embedder()
            embed_inputs = [_contextual_text(doc, c.text, c.section) for c in chunks]
            vectors = embedder.embed_documents(embed_inputs)

            store.delete_document(doc.id)
            delete_document_fts(db, doc.id)
            for old in list(doc.chunks):
                db.delete(old)
            db.flush()
            meta = _chunk_meta(doc)
            rows = []
            for c in chunks:
                rows.append(DocumentChunk(
                    document_id=doc.id, chunk_index=c.index, page=c.page,
                    section=(c.section or None), text=c.text,
                    vector_id=f"d{doc.id}-c{c.index}-{uuid.uuid4().hex[:8]}",
                ))
            db.add_all(rows)
            db.flush()
            store.add(
                ids=[r.vector_id for r in rows],
                embeddings=vectors,
                documents=[r.text for r in rows],
                metadatas=[{**meta, "chunk_id": r.id, "chunk_index": r.chunk_index,
                            "page": r.page or 0, "section": r.section or ""}
                           for r in rows],
            )
            sync_document_fts(db, doc, rows)
            doc.status, doc.chunk_count = "ingested", len(rows)
            doc.error = " ".join(extraction.warnings)[:2000] if extraction.warnings else None
            doc.ingested_at = datetime.now(timezone.utc)
            doc.page_count = extraction.page_count
            doc.extraction_method = extraction.method
            db.commit()
            logger.info("indexed document id=%s chunks=%d embedder=%s", doc.id, len(rows), embedder.name)
        except AppError as e:
            db.rollback()
            self._mark_failed(db, doc, e.message)
        except Exception as e:
            db.rollback()
            logger.exception("indexing failed for document %s", doc.id)
            self._mark_failed(db, doc, f"Indexing failed ({type(e).__name__}).")

    def _mark_failed(self, db: Session, doc: Document, message: str) -> None:
        try:
            get_vector_store().delete_document(doc.id)
        except Exception:
            logger.warning("could not clear vectors for failed document %s", doc.id)
        doc = db.get(Document, doc.id)
        if doc:
            delete_document_fts(db, doc.id)
            doc.status, doc.error, doc.chunk_count = "failed", message[:2000], 0
            db.commit()

    def reindex(self, db: Session, doc: Document, actor: User | None) -> Document:
        if doc.verification_status == "superseded":
            raise AppError(422, "superseded", "Older versions are kept for the record and are not indexed.")
        self._index(db, doc)
        log_action(db, doc, "reindexed", actor)
        db.commit()
        return doc

    def reindex_all(self, db: Session, actor: User | None) -> dict:
        """Rebuild the entire vector + FTS5 index via a staging collection so a mid-run
        failure never leaves the live index empty."""
        store = get_vector_store()
        embedder = get_embedder()
        docs = db.scalars(select(Document).where(Document.verification_status != "superseded")).all()
        staging = store.create_staging()
        staged_docs: list[tuple[Document, object, list[DocumentChunk]]] = []
        failed_docs: list[tuple[Document, str]] = []

        try:
            for d in docs:
                try:
                    path = self._file_path(d)
                    if not path.is_file():
                        raise AppError(410, "file_missing", "The stored file for this document is missing.")
                    extraction = extract(
                        path.read_bytes(), d.original_filename, ocr=self._ocr(), max_ocr_pages=self.settings.ocr_max_pages
                    )
                    chunks = chunk_pages(extraction.pages, self.settings.chunk_chars, self.settings.chunk_overlap)
                    if not chunks:
                        raise AppError(422, "empty_document", "No text chunks could be created from this document.")
                    embed_inputs = [_contextual_text(d, c.text, c.section) for c in chunks]
                    vectors = embedder.embed_documents(embed_inputs)
                    staged_docs.append((d, extraction, chunks, vectors))
                except AppError as e:
                    failed_docs.append((d, e.message))
                except Exception as e:
                    logger.exception("staging reindex failed for document %s", d.id)
                    failed_docs.append((d, f"Indexing failed ({type(e).__name__})."))

            # If EVERY document failed while docs exist, abort before touching live SQLite or Chroma.
            if docs and not staged_docs:
                raise AppError(503, "reindex_failed",
                               "Re-indexing failed for all documents; the existing index was left untouched.")

            # Apply DB chunk + FTS updates atomically, and populate staging collection with real chunk IDs.
            reset_fts(db)
            for d, extraction, chunks, vectors in staged_docs:
                for old in list(d.chunks):
                    db.delete(old)
                db.flush()
                meta = _chunk_meta(d)
                rows = [
                    DocumentChunk(
                        document_id=d.id, chunk_index=c.index, page=c.page,
                        section=(c.section or None), text=c.text,
                        vector_id=f"d{d.id}-c{c.index}-{uuid.uuid4().hex[:8]}",
                    )
                    for c in chunks
                ]
                db.add_all(rows)
                db.flush()
                store.add_to(
                    staging,
                    ids=[r.vector_id for r in rows],
                    embeddings=vectors,
                    documents=[r.text for r in rows],
                    metadatas=[{**meta, "chunk_id": r.id, "chunk_index": r.chunk_index,
                                "page": r.page or 0, "section": r.section or ""}
                               for r in rows],
                )
                sync_document_fts(db, d, rows)
                d.status, d.chunk_count = "ingested", len(rows)
                d.error = " ".join(extraction.warnings)[:2000] if extraction.warnings else None
                d.ingested_at = datetime.now(timezone.utc)
                d.page_count = extraction.page_count
                d.extraction_method = extraction.method
                log_action(db, d, "reindexed", actor)

            for d, err_msg in failed_docs:
                for old in list(d.chunks):
                    db.delete(old)
                d.status, d.error, d.chunk_count = "failed", err_msg[:2000], 0

            db.commit()
            store.promote_staging(staging)
        except Exception:
            db.rollback()
            store.drop_collection(staging)
            raise

        return {"documents": len(docs), "indexed": len(staged_docs), "failed": len(failed_docs)}

    # --------------------------------------------------------- verification
    def _sync_vectors(self, doc: Document) -> None:
        ids = [c.vector_id for c in doc.chunks]
        if ids:
            meta = _chunk_meta(doc)
            get_vector_store().update_metadata(ids, [{**meta, "chunk_id": c.id, "chunk_index": c.chunk_index,
                                                      "page": c.page or 0, "section": c.section or ""} for c in doc.chunks])

    def set_verification(self, db: Session, doc: Document, action: str, actor: User, note: str = "") -> Document:
        if doc.verification_status == "superseded":
            raise AppError(422, "superseded", "This is an older version. Verify the current version instead.")
        if action == "verify":
            if doc.status != "ingested":
                raise AppError(422, "not_indexed", "Only successfully indexed documents can be verified.")
            doc.verification_status, doc.verified_by = "verified", actor.id
            doc.verified_at, doc.is_current = datetime.now(timezone.utc), True
            # Older versions in the same group stop being official and leave the index.
            older = db.scalars(select(Document).where(Document.group_id == doc.group_id, Document.id != doc.id,
                                                      Document.version < doc.version)).all()
            for o in older:
                if o.verification_status != "superseded":
                    self._retire(db, o, actor, f"Superseded by version {doc.version}")
            log_action(db, doc, "verified", actor, note)
        elif action == "reject":
            doc.verification_status, doc.verified_by, doc.verified_at = "rejected", actor.id, datetime.now(timezone.utc)
            log_action(db, doc, "rejected", actor, note)
        elif action == "unverify":
            doc.verification_status, doc.verified_by, doc.verified_at = "pending", None, None
            log_action(db, doc, "unverified", actor, note)
        else:
            raise AppError(422, "invalid_action", "Action must be verify, reject or unverify.")
        db.flush()
        self._sync_vectors(doc)
        db.commit()
        return doc

    def _retire(self, db: Session, doc: Document, actor: User | None, note: str) -> None:
        get_vector_store().delete_document(doc.id)
        delete_document_fts(db, doc.id)
        for c in list(doc.chunks):
            db.delete(c)
        doc.verification_status, doc.is_current, doc.chunk_count = "superseded", False, 0
        log_action(db, doc, "superseded", actor, note)

    def update_metadata(self, db: Session, doc: Document, fields: dict, actor: User) -> Document:
        if "effective_date" in fields or "expiry_date" in fields:
            eff = fields.get("effective_date", doc.effective_date)
            exp = fields.get("expiry_date", doc.expiry_date)
            if eff and exp and exp < eff:
                raise AppError(422, "invalid_dates", "The expiry date must be on or after the effective date.")
        for k, v in fields.items():
            if k == "category" and v not in CATEGORIES:
                v = "other"
            setattr(doc, k, v)
        log_action(db, doc, "edited", actor, ", ".join(sorted(fields)))
        db.flush()
        self._sync_vectors(doc)
        sync_document_fts(db, doc, list(doc.chunks))
        db.commit()
        return doc

    # --------------------------------------------------------------- delete
    def delete(self, db: Session, doc: Document, all_versions: bool = False, actor: User | None = None) -> int:
        docs = (db.scalars(select(Document).where(Document.group_id == doc.group_id)).all()
                if all_versions and doc.group_id else [doc])
        store = get_vector_store()
        paths = []
        for d in docs:
            store.delete_document(d.id)          # vectors first: never leave orphaned evidence
            delete_document_fts(db, d.id)
            paths.append(self._file_path(d))
            # Facts taken from this document lose their evidence: an administrator must review them again.
            get_facts_service().source_removed(db, d, actor)
            log_activity(db, actor, "document.delete", f"documents:{d.id}", f"{d.title} (version {d.version or 1})")
            db.delete(d)
        db.commit()
        for p in paths:
            try:
                p.unlink(missing_ok=True)
            except OSError:
                logger.warning("could not delete document file %s", p.name)
        # If the deleted version was the current one, the newest remaining version takes over (still needs verification).
        if not all_versions and doc.group_id:
            rest = db.scalars(select(Document).where(Document.group_id == doc.group_id)
                              .order_by(Document.version.desc())).all()
            if rest and not any(r.is_current for r in rest):
                rest[0].is_current = True
                if rest[0].verification_status == "superseded":
                    rest[0].verification_status = "pending"
                    db.commit()
                    self._index(db, rest[0])
                db.commit()
        return len(docs)

    # --------------------------------------------------------------- search
    def search(self, db: Session, query: str, k: int | None = None, official_only: bool = True,
               max_distance: float | None = None, mode: str = "hybrid") -> list[SearchHit]:
        """Hybrid RAG retrieval combining ChromaDB dense search + SQLite FTS5 BM25
        via Reciprocal Rank Fusion (RRF) and lightweight lexical reranking."""
        query = " ".join((query or "").split())[:2000]
        if not query:
            return []
        k = k or self.settings.rag_top_k
        limit = self.settings.rag_max_distance if max_distance is None else max_distance
        today = _today()
        docs_cache: dict[int, Document | None] = {}

        def get_allowed_doc(did: int) -> Document | None:
            if did not in docs_cache:
                docs_cache[did] = db.get(Document, did)
            d = docs_cache[did]
            if d is None or (official_only and not is_official(d, today)):
                return None
            return d

        # 1) Dense vector search (ChromaDB)
        dense_candidates: list[dict] = []
        if mode in ("hybrid", "dense"):
            store = get_vector_store()
            if store.count() > 0:
                where = {"$and": [{"verification_status": "verified"}, {"is_current": True}]} if official_only else None
                vector = get_embedder().embed_query(query)
                raw = store.query(vector, n=max(k * 4, 20), where=where)
                for h in raw:
                    if h["distance"] > limit:
                        continue
                    m = h["metadata"]
                    did = int(m.get("document_id", 0))
                    doc = get_allowed_doc(did)
                    if not doc:
                        continue
                    cid = int(m.get("chunk_id", 0))
                    dense_candidates.append({
                        "key": cid if cid > 0 else f"d{did}-i{int(m.get('chunk_index', 0))}",
                        "chunk_id": cid,
                        "doc": doc,
                        "chunk_index": int(m.get("chunk_index", 0)),
                        "page": (int(m["page"]) or None) if m.get("page") else None,
                        "section": (m.get("section") or None),
                        "text": h["text"],
                        "distance": float(h["distance"]),
                    })

        # 2) Keyword search (SQLite FTS5 BM25)
        kw_candidates: list[dict] = []
        if mode in ("hybrid", "keyword"):
            fts_hits = search_fts(db, query, limit=max(k * 4, 20), official_only=official_only)
            if fts_hits:
                chunk_ids = [h.chunk_id for h in fts_hits]
                chunk_rows = {
                    c.id: c for c in db.scalars(select(DocumentChunk).where(DocumentChunk.id.in_(chunk_ids))).all()
                }
                for h in fts_hits:
                    doc = get_allowed_doc(h.document_id)
                    c = chunk_rows.get(h.chunk_id)
                    if not doc or not c:
                        continue
                    kw_candidates.append({
                        "key": c.id,
                        "chunk_id": c.id,
                        "doc": doc,
                        "chunk_index": c.chunk_index,
                        "page": c.page,
                        "section": c.section,
                        "text": c.text,
                        "distance": 1.0,
                        "bm25": h.rank_score,
                    })

        # 3) Reciprocal Rank Fusion (RRF) + lightweight lexical reranking
        if not dense_candidates and not kw_candidates:
            return []

        rrf_k = 60.0
        w_dense = self.settings.rag_dense_weight
        w_kw = self.settings.rag_keyword_weight
        merged: dict[object, dict] = {}

        for rank, item in enumerate(dense_candidates, 1):
            entry = merged.setdefault(item["key"], {**item, "rrf": 0.0, "sources": set()})
            entry["rrf"] += w_dense / (rrf_k + rank)
            entry["distance"] = min(entry["distance"], item["distance"])
            entry["sources"].add("dense")

        for rank, item in enumerate(kw_candidates, 1):
            entry = merged.setdefault(item["key"], {**item, "rrf": 0.0, "sources": set()})
            entry["rrf"] += w_kw / (rrf_k + rank)
            entry["sources"].add("keyword")

        # Lightweight reranker: reward non-stopword lexical overlap, exact codes/acronyms, and dense closeness
        raw_tokens = _QUERY_WORDS.findall(query)
        q_tokens = [t.lower() for t in raw_tokens if len(t) >= 2 and t.lower() not in _STOPWORDS]
        if not q_tokens:
            q_tokens = [t.lower() for t in raw_tokens if len(t) >= 2]
        code_tokens = [
            t.lower() for t in raw_tokens
            if t.lower() not in _STOPWORDS and (any(ch.isdigit() for ch in t) or (2 <= len(t) <= 8 and t.isupper()))
        ]
        max_possible_rrf = (w_dense + w_kw) / (rrf_k + 1.0)

        scored: list[tuple[float, float, dict]] = []
        for entry in merged.values():
            doc = entry["doc"]
            hay = " ".join(filter(None, [doc.title, doc.department, entry["section"], entry["text"]])).lower()
            uniq_q = set(q_tokens)
            overlap = (sum(1 for t in uniq_q if t in hay) / len(uniq_q)) if uniq_q else 0.0
            code_hits = sum(1 for t in set(code_tokens) if t in hay)
            if mode == "hybrid" and "dense" not in entry["sources"] and code_hits == 0 and len(uniq_q) >= 3 and overlap < 0.55:
                continue
            dense_bonus = 0.004 * max(0.0, 1.0 - entry["distance"]) if "dense" in entry["sources"] else 0.0
            rerank_boost = 0.002 * overlap + min(0.003, 0.001 * code_hits) + dense_bonus
            total_rank_score = entry["rrf"] + rerank_boost

            # Intuitive 0..1 display score combining cosine similarity (when present) and normalized RRF
            rrf_norm = min(1.0, entry["rrf"] / max_possible_rrf) if max_possible_rrf > 0 else 0.0
            if "dense" in entry["sources"]:
                dense_sim = max(0.0, 1.0 - entry["distance"])
                display_score = 0.65 * dense_sim + 0.35 * rrf_norm + 0.1 * overlap
            else:
                display_score = 0.55 * rrf_norm + 0.35 * overlap + min(0.1, 0.04 * code_hits)
            scored.append((total_rank_score, min(0.9999, display_score), entry))

        scored.sort(key=lambda x: x[0], reverse=True)
        hits: list[SearchHit] = []
        for _, disp, entry in scored[:k]:
            srcs = entry["sources"]
            rmode = "hybrid" if len(srcs) == 2 else next(iter(srcs))
            hits.append(SearchHit(
                document=entry["doc"],
                chunk_id=entry["chunk_id"],
                chunk_index=entry["chunk_index"],
                page=entry["page"],
                text=entry["text"],
                distance=entry["distance"],
                section=entry["section"],
                retrieval_mode=rmode,
                score_val=disp,
            ))
        return hits

    def stats(self, db: Session) -> dict:
        today = _today()
        all_docs = db.scalars(select(Document)).all()
        counts = {"verified": 0, "pending": 0, "rejected": 0, "superseded": 0, "expired": 0, "failed": 0}
        for d in all_docs:
            st = lifecycle_state(d, today)
            if st == "verified":
                counts["verified"] += 1
            elif st in ("pending_verification", "uploaded", "processing"):
                counts["pending"] += 1
            elif st == "rejected":
                counts["rejected"] += 1
            elif st == "superseded":
                counts["superseded"] += 1
            elif st == "expired":
                counts["expired"] += 1
            elif st == "failed":
                counts["failed"] += 1
        try:
            vectors = get_vector_store().count()
        except AppError:
            vectors = None
        return {
            "documents": len(all_docs),
            "verified": counts["verified"],
            "pending": counts["pending"],
            "rejected": counts["rejected"],
            "superseded": counts["superseded"],
            "expired": counts["expired"],
            "failed": counts["failed"],
            "chunks": db.scalar(select(func.count()).select_from(DocumentChunk)) or 0,
            "vectors": vectors,
            "embedding_provider": self.settings.embedding_provider,
        }


def find_conflict_candidates(db: Session) -> list[dict]:
    """Identify verified documents with overlapping titles/topics as well as documents
    containing explicit CHECK/contradiction audit markers."""
    docs = [d for d in db.scalars(select(Document).where(Document.verification_status != "superseded")).all()]
    verified = [d for d in docs if d.verification_status == "verified" and d.is_current]

    groups: dict[str, list[Document]] = {}
    for d in verified:
        key = " ".join(d.title.lower().split())
        groups.setdefault(f"title:{key}", []).append(d)

    out = []
    for _, items in groups.items():
        if len({d.group_id for d in items}) > 1:
            out.append({"reason": "Same title in separate verified documents",
                        "documents": [{"id": d.id, "title": d.title, "version": d.version,
                                       "department": d.department} for d in items]})

    # Surface documents whose chunks contain explicit CHECK markers (e.g. from compiled packs)
    check_doc_ids = set(db.scalars(
        select(DocumentChunk.document_id).where(DocumentChunk.text.contains("CHECK"))
    ).all())
    for d in docs:
        if d.id in check_doc_ids:
            out.append({"reason": "Contains 'CHECK' verification warning inside text",
                        "documents": [{"id": d.id, "title": d.title, "version": d.version,
                                       "department": d.department}]})
    return out


_service: KnowledgeService | None = None


def get_knowledge_service() -> KnowledgeService:
    global _service
    from app.core.config import get_settings

    if _service is None:
        _service = KnowledgeService(get_settings())
    return _service
