"""Seed the CampusLens campus knowledge base from verified/real project resources.

Usage (from backend/):
    .venv/bin/python scripts/seed_knowledge.py
    .venv/bin/python scripts/seed_knowledge.py --include-places-csv

Safety & Trust Model:
  * Loads real compiled RBU documents (`rbu_knowledge/RBU_*.md`, and optionally
    `sample_data/knowledge/REAL_rbu_campus_places_compiled_2026-12-07.csv`).
  * NEVER loads `SYNTHETIC_*` test files as campus knowledge.
  * NEVER marks newly ingested documents as `verified` automatically; all documents
    start as `pending` (`pending_verification`) so an administrator must inspect and
    approve them in Admin before students receive them as official facts.
  * Audits each document for `CHECK` / `NOT FOUND` markers and logs an audit note.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.core.errors import AppError  # noqa: E402
from app.db.session import SessionLocal, init_db  # noqa: E402
from app.services.knowledge.service import get_knowledge_service, log_action  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RBU_PACK = ROOT / "rbu_knowledge"
REAL_PLACES_CSV = ROOT / "sample_data" / "knowledge" / "REAL_rbu_campus_places_compiled_2026-12-07.csv"

CATEGORY = {
    "about": "administration",
    "scholarship": "scholarship",
    "examination": "examination",
    "library": "library",
    "hostel": "hostel",
    "admission": "admission",
    "grievance": "policy",
}


def category_for(name: str) -> str:
    low = name.lower()
    return next((c for key, c in CATEGORY.items() if key in low), "general")


def audit_markers(text: str) -> list[str]:
    findings: list[str] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if "CHECK" in line or "NOT FOUND" in line:
            findings.append(f"L{lineno}: {' '.join(line.split())[:140]}")
    return findings


def ingest_file(
    db,
    kb,
    path: Path,
    *,
    title: str,
    category: str,
    department: str,
    description: str,
    source_url: str | None,
) -> str:
    raw = path.read_bytes()
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    markers = audit_markers(text)
    try:
        doc = kb.create(
            db,
            data=raw,
            filename=path.name,
            title=title[:200],
            category=category,
            department=department,
            description=description,
            source_url=source_url,
            effective_date=None,
            expiry_date=None,
            actor=None,
        )
        if markers:
            log_action(
                db,
                doc,
                "audit",
                None,
                f"Needs admin review ({len(markers)} CHECK/NOT FOUND marker(s)): " + " | ".join(markers[:3]),
            )
            db.commit()
        flag = f" [AUDIT: {len(markers)} CHECK/NOT FOUND item(s)]" if markers else ""
        print(f"added   #{doc.id:<4} {title} ({doc.chunk_count} chunks, status={doc.status}, pending){flag}")
        return "added"
    except AppError as e:
        if e.code == "duplicate_document":
            print(f"skipped {title} (already in knowledge base)")
            return "skipped"
        print(f"FAILED  {title}: {e.message}")
        return "failed"


def seed(include_places_csv: bool = True) -> int:
    files = sorted(p for p in RBU_PACK.glob("RBU_*.md"))
    if not files:
        print(f"No RBU_*.md files found in {RBU_PACK}")
        return 1

    get_settings().document_path.mkdir(parents=True, exist_ok=True)
    init_db()
    kb = get_knowledge_service()

    counts = {"added": 0, "skipped": 0, "failed": 0}
    with SessionLocal() as db:
        for path in files:
            text = path.read_text(encoding="utf-8")
            title = (re.search(r"^#\s+(.+)$", text, re.M) or [None, path.stem])[1].strip()
            src = re.search(r"Sources?:\s*(https?://\S+)", text)
            res = ingest_file(
                db,
                kb,
                path,
                title=title,
                category=category_for(path.name),
                department="RBU (compiled from website)",
                description="Compiled from RBU's public website on 2026-12-09. UNVERIFIED: check against the source page before verifying.",
                source_url=src.group(1).rstrip(").,") if src else None,
            )
            counts[res] += 1

        if include_places_csv and REAL_PLACES_CSV.is_file():
            res = ingest_file(
                db,
                kb,
                REAL_PLACES_CSV,
                title="RBU Campus Places & Offices Directory (Compiled)",
                category="facilities",
                department="RBU Campus Directory",
                description="Compiled from public RBU/RCOEM websites on 2026-12-07. Entries marked NOT FOUND were unavailable. UNVERIFIED until admin review.",
                source_url="https://rbunagpur.in/contact/",
            )
            counts[res] += 1

        st = kb.stats(db)

    print(
        f"\nSeed complete: {counts['added']} added, {counts['skipped']} skipped, {counts['failed']} failed.\n"
        f"KB totals: total={st['documents']}, verified={st['verified']}, pending={st['pending']}, "
        f"rejected={st['rejected']}, expired={st['expired']}, failed={st['failed']}, chunks={st['chunks']}, vectors={st['vectors']}.\n"
        "Next: sign in as an administrator, open Documents, review any CHECK/NOT FOUND audit warnings, and click 'Verify as official' for approved documents."
    )
    return 0 if counts["failed"] == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed real RBU knowledge documents as pending verification.")
    parser.add_argument("--no-places-csv", action="store_true", help="Skip REAL_rbu_campus_places_compiled_2026-12-07.csv")
    args = parser.parse_args()
    return seed(include_places_csv=not args.no_places_csv)


if __name__ == "__main__":
    raise SystemExit(main())
