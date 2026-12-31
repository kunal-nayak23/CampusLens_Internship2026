"""SQLite FTS5 keyword index for campus document chunks.

Complements dense vector search (ChromaDB) with exact BM25 matching for room
numbers, course codes, abbreviations, scholarship names, and exact phrases.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger("campuslens.kb")

_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for",
    "from", "get", "how", "i", "in", "is", "it", "its", "me", "my", "of", "on",
    "or", "our", "should", "that", "the", "their", "them", "there", "these",
    "this", "to", "us", "was", "we", "what", "when", "where", "which", "who",
    "why", "will", "with", "would", "you", "your",
})

_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-/]*[A-Za-z0-9]|[A-Za-z0-9]+")


@dataclass(frozen=True)
class FTSHit:
    chunk_id: int
    document_id: int
    rank_score: float  # higher is better (negated bm25)


def ensure_fts_table(conn) -> None:
    """Create the FTS5 virtual table if it does not exist yet."""
    if conn.dialect.name != "sqlite":
        return
    conn.execute(text(
        "CREATE VIRTUAL TABLE IF NOT EXISTS document_chunks_fts USING fts5("
        "chunk_id UNINDEXED, "
        "document_id UNINDEXED, "
        "title, "
        "department, "
        "category, "
        "section, "
        "content, "
        "tokenize='porter unicode61'"
        ")"
    ))


def backfill_fts(conn) -> int:
    """Populate document_chunks_fts from existing SQLite chunks if FTS is empty."""
    if conn.dialect.name != "sqlite":
        return 0
    ensure_fts_table(conn)
    fts_count = conn.execute(text("SELECT COUNT(*) FROM document_chunks_fts")).scalar() or 0
    chunk_count = conn.execute(text("SELECT COUNT(*) FROM document_chunks")).scalar() or 0
    if fts_count > 0 or chunk_count == 0:
        return 0
    res = conn.execute(text(
        "INSERT INTO document_chunks_fts (chunk_id, document_id, title, department, category, section, content) "
        "SELECT c.id, c.document_id, d.title, COALESCE(d.department, ''), COALESCE(d.category, ''), "
        "COALESCE(c.section, ''), c.text "
        "FROM document_chunks c JOIN documents d ON d.id = c.document_id "
        "WHERE COALESCE(d.verification_status, 'pending') != 'superseded'"
    ))
    count = res.rowcount or 0
    if count:
        logger.info("Backfilled %d chunk(s) into SQLite FTS5 index", count)
    return count


def delete_document_fts(db: Session, document_id: int) -> None:
    if db.bind and db.bind.dialect.name != "sqlite":
        return
    db.execute(text("DELETE FROM document_chunks_fts WHERE document_id = :did"), {"did": document_id})


def sync_document_fts(db: Session, doc, chunks: list) -> None:
    """Replace all FTS5 entries for a document."""
    if db.bind and db.bind.dialect.name != "sqlite":
        return
    delete_document_fts(db, doc.id)
    if not chunks:
        return
    rows = [
        {
            "chunk_id": c.id,
            "document_id": doc.id,
            "title": doc.title or "",
            "department": doc.department or "",
            "category": doc.category or "general",
            "section": getattr(c, "section", None) or "",
            "content": c.text or "",
        }
        for c in chunks
    ]
    db.execute(
        text(
            "INSERT INTO document_chunks_fts (chunk_id, document_id, title, department, category, section, content) "
            "VALUES (:chunk_id, :document_id, :title, :department, :category, :section, :content)"
        ),
        rows,
    )


def reset_fts(db: Session) -> None:
    if db.bind and db.bind.dialect.name != "sqlite":
        return
    db.execute(text("DELETE FROM document_chunks_fts"))


def build_fts_query(raw_query: str) -> str:
    """Turn a user question into a safe FTS5 MATCH expression.

    Tokens with hyphens/slashes like 'DT-903' or '2026-27' are quoted as phrases
    or split into adjacent terms so FTS5 never interprets '-' as a NOT operator.
    """
    raw_tokens = _TOKEN_RE.findall(raw_query or "")
    terms: list[str] = []
    seen: set[str] = set()
    for tok in raw_tokens:
        low = tok.lower()
        if low in _STOPWORDS:
            continue
        if len(low) == 1 and not low.isdigit():
            continue
        if low in seen:
            continue
        seen.add(low)
        # Quote tokens containing '-' or '/' so FTS5 treats them as literals, not operators.
        if "-" in tok or "/" in tok:
            safe = tok.replace('"', "")
            terms.append(f'"{safe}"')
            # Also add parts (e.g., DT and 903) so partial room/code matches still hit.
            for sub in re.split(r"[-/]+", low):
                if sub and sub not in _STOPWORDS and (len(sub) >= 2 or sub.isdigit()) and sub not in seen:
                    seen.add(sub)
                    terms.append(f'"{sub}"*' if len(sub) >= 4 and sub.isalpha() else f'"{sub}"')
        elif len(low) >= 4 and low.isalpha():
            terms.append(f'"{low}"*')
        else:
            terms.append(f'"{low}"')
        if len(terms) >= 16:
            break
    return " OR ".join(terms)


def search_fts(db: Session, query: str, limit: int = 20, official_only: bool = True) -> list[FTSHit]:
    """Run BM25 keyword search over document_chunks_fts."""
    if db.bind and db.bind.dialect.name != "sqlite":
        return []
    match_expr = build_fts_query(query)
    if not match_expr:
        return []
    where_official = (
        "AND d.verification_status = 'verified' AND d.is_current = 1 AND d.status = 'ingested' "
        if official_only
        else ""
    )
    sql = text(
        "SELECT f.chunk_id, f.document_id, "
        "-bm25(document_chunks_fts, 2.5, 1.5, 1.0, 2.0, 1.0) AS score "
        "FROM document_chunks_fts f "
        "JOIN documents d ON d.id = f.document_id "
        f"WHERE document_chunks_fts MATCH :q {where_official}"
        "ORDER BY score DESC "
        "LIMIT :lim"
    )
    try:
        rows = db.execute(sql, {"q": match_expr, "lim": limit}).all()
    except Exception as exc:
        logger.warning("FTS5 query failed (%s): %s", type(exc).__name__, match_expr)
        return []
    return [FTSHit(chunk_id=int(r[0]), document_id=int(r[1]), rank_score=float(r[2])) for r in rows]
