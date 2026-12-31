"""Official campus knowledge for Visual Q&A (the RAG step).

Visual understanding (what is in the photo) and official campus knowledge (office
hours, scholarship rules, policies) are different things. The Visual Q&A pipeline
takes campus knowledge only through a `CampusContextProvider`:

  * `KnowledgeBaseContext` - hybrid search (ChromaDB dense + SQLite FTS5 BM25) over
    VERIFIED, current, unexpired campus documents, plus individually verified structured facts
    (see services/knowledge and services/facts).
  * `NullCampusContext`    - no knowledge base (used by some tests).
"""
from dataclasses import dataclass
from typing import Protocol

FACT_SNIPPETS = 4        # at most this many structured facts are offered per question
FACT_MIN_OVERLAP = 0.5   # share of the question's content words a fact must contain


@dataclass(frozen=True)
class CampusSnippet:
    source: str            # document title, e.g. "Scholarship Guide 2026"
    text: str              # the retrieved passage
    page: int | None = None
    updated: str | None = None  # effective / verified date, so stale info can be flagged
    document_id: int | None = None
    version: int | None = None
    department: str | None = None
    category: str | None = None
    section: str | None = None
    source_url: str | None = None
    verification_status: str = "verified"
    retrieval_mode: str | None = None
    score: float | None = None  # relevance score 0..1


class CampusContextProvider(Protocol):
    def retrieve(self, question: str, visible_text: list[str] | None = None) -> list[CampusSnippet]:
        """Return official snippets relevant to the question (may be empty)."""
        ...

    def available(self) -> bool:
        """True when at least one official document exists (decides whether retrieval is worth it)."""
        ...


class NullCampusContext:
    """No campus knowledge base is connected."""

    def retrieve(self, question: str, visible_text: list[str] | None = None) -> list[CampusSnippet]:
        return []

    def available(self) -> bool:
        return False


class KnowledgeBaseContext:
    """Retrieves verified, current, unexpired campus passages from the hybrid knowledge base."""

    def available(self) -> bool:
        from sqlalchemy import select

        from app.db.session import SessionLocal
        from app.models import Document
        from app.services.facts.service import get_facts_service
        from app.services.knowledge.service import _today, is_official

        today = _today()
        with SessionLocal() as db:
            docs = db.scalars(
                select(Document).where(
                    Document.verification_status == "verified",
                    Document.is_current.is_(True),
                    Document.status == "ingested",
                )
            ).all()
            return any(is_official(d, today) for d in docs) or get_facts_service().any_usable(db)

    def retrieve(self, question: str, visible_text: list[str] | None = None) -> list[CampusSnippet]:
        from app.db.session import SessionLocal
        from app.services.facts.registry import FACT_TYPES
        from app.services.facts.service import get_facts_service
        from app.services.knowledge.service import get_knowledge_service

        query = question
        if visible_text:
            extra = " ".join(str(x) for x in visible_text if x).strip()
            if extra:
                query = f"{question}\n{extra}"[:2000]
        with SessionLocal() as db:
            out = []
            # Exact, individually verified facts first (the question only: photo text is too noisy to match on).
            for f in get_facts_service().lookup(db, question, limit=FACT_SNIPPETS, min_overlap=FACT_MIN_OVERLAP):
                r = f.row
                when = r.effective_date or (r.verified_at.date() if r.verified_at else None)
                out.append(CampusSnippet(
                    source=f.source_title or "Verified campus facts", text=f.text, document_id=f.document_id,
                    updated=when.isoformat() if when else None, category=FACT_TYPES[f.type_key].label,
                    source_url=f.source_url, retrieval_mode="fact", score=min(f.score, 1.0)))
            hits = get_knowledge_service().search(db, query, official_only=True, mode="hybrid")
            for h in hits:
                d = h.document
                when = d.effective_date or (d.verified_at.date() if d.verified_at else None)
                out.append(CampusSnippet(
                    source=d.title,
                    text=h.text,
                    page=h.page,
                    updated=when.isoformat() if when else None,
                    document_id=d.id,
                    version=d.version,
                    department=d.department,
                    category=d.category,
                    section=h.section,
                    source_url=d.source_url,
                    verification_status=d.verification_status or "verified",
                    retrieval_mode=h.retrieval_mode,
                    score=h.score,
                ))
            return out
