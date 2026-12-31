"""Editable Extracted Text: read text from photos, scans, PDFs and office documents.

* Photos / page images -> Gemini vision transcription (services/textwork/transcribe.py).
* PDF, DOCX, XLSX, TXT, Markdown, CSV -> the existing campus-document extractor (text layer first; scanned PDF
  pages are transcribed with Gemini when OCR is enabled).
The text first extracted is kept unchanged in the record; corrections are saved as revisions."""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models import ProcessingHistory
from app.services.analysis_common import load_images
from app.services.gemini_service import GeminiService
from app.services.knowledge.extract import extract
from app.services.textwork.transcribe import join_pages, make_page_ocr, transcribe

logger = logging.getLogger("campuslens.textwork")


def _title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        line = line.strip(" -#*|\t")
        if len(line) >= 3 and not line.startswith("[") and not line.startswith("--- Page"):
            return line[:120]
    return fallback[:120]


def run_extraction(db: Session, settings: Settings, gemini: GeminiService, history: ProcessingHistory) -> ProcessingHistory:
    opts = history.options or {}
    history.status, history.error = "processing", None
    db.commit()
    started = time.monotonic()
    try:
        doc = next((u for u in history.uploads if u.label.startswith("document:")), None)
        if doc:
            path = settings.upload_path / doc.stored_filename
            if not path.is_file():
                raise AppError(410, "file_missing", "The stored document of this record is missing.")
            ocr = make_page_ocr(gemini) if settings.ocr_scanned_pdfs and settings.gemini_configured else None
            ex = extract(path.read_bytes(), doc.original_filename, ocr=ocr, max_ocr_pages=settings.ocr_max_pages)
            pages = [{"page": p.page or (i + 1), "text": p.text.strip(), "legibility": None, "uncertain": [],
                      "section": p.section} for i, p in enumerate(ex.pages)]
            result = {"kind": "extraction", "source": "document", "document_kind": ex.kind, "method": ex.method,
                      "page_count": ex.page_count, "pages": pages, "languages": [], "writing": None,
                      "warnings": ex.warnings}
            model = gemini.model if ex.method != "text" else None
        else:
            if not settings.gemini_configured:
                raise AppError(503, "gemini_not_configured", "Reading photos needs GEMINI_API_KEY in backend/.env.")
            images = load_images(settings, history)
            t = transcribe(gemini, images, mode=opts.get("mode", "auto"), language=opts.get("language", "auto"))
            pages = t["pages"]
            result = {"kind": "extraction", "source": "images", "document_kind": None, "method": "gemini_vision",
                      "page_count": len(pages), "pages": pages, "languages": t["languages"], "writing": t["writing"],
                      "warnings": t["notes"]}
            model = t["model"]
        text = join_pages(pages) if result["source"] == "images" else "\n\n".join(
            (f"--- Page {p['page']} ---\n" if result["document_kind"] == "pdf" and len(pages) > 1 else "") + p["text"]
            for p in pages)
        if not text.strip():
            raise AppError(422, "no_text_found", "No readable text was found.")
        result["original_text"] = text
        result["char_count"] = len(text)
        history.result = result
        history.title = (opts.get("title") or "").strip()[:120] or _title(text, "Extracted text")
        history.category = result["document_kind"] or "image"
        history.search_text = "\n".join(filter(None, [history.title, text]))[:30000]
        history.model = model
        history.latency_ms = int((time.monotonic() - started) * 1000)
        history.status, history.error = "completed", None
    except AppError as e:
        logger.warning("extraction %s failed: %s", history.id, e.code)
        history.status, history.error = "failed", f"{e.message} ({e.code})"
        history.latency_ms = int((time.monotonic() - started) * 1000)
    except Exception as e:  # never leave a record stuck in "processing"
        logger.exception("unexpected failure in %s", history.id)
        db.rollback()
        history = db.get(ProcessingHistory, history.id)
        history.status, history.error = "failed", f"Unexpected server error ({type(e).__name__}). Please retry."
    history.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(history)
    return history
