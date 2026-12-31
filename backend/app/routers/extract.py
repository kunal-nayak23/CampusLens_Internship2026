"""Editable Extracted Text: upload photos/scans or one document and get its text to correct, copy and download."""
from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.rate_limit import enforce_ai_rate_limit
from app.core.security import require_member
from app.db.session import get_db
from app.models import User
from app.schemas.common import Module
from app.schemas.history import HistoryOut
from app.services import ownership, upload_service
from app.services.gemini_service import GeminiService, get_gemini_service
from app.services.textwork.extraction import run_extraction
from app.services.textwork.pages import collect_document, collect_pages, is_pdf
from app.services.textwork.transcribe import LANGUAGES

router = APIRouter(prefix="/extract", tags=["text extraction"])
MAX_IMAGE_PAGES = 10


def _looks_like_image(head: bytes) -> bool:
    return head[:3] == b"\xff\xd8\xff" or head[:8] == b"\x89PNG\r\n\x1a\n" or (head[:4] == b"RIFF" and head[8:12] == b"WEBP")


@router.post("", response_model=HistoryOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(enforce_ai_rate_limit)])
async def create_extraction(
    files: list[UploadFile] = File(..., description="1-10 photos/scans, or exactly one PDF, DOCX, XLSX, TXT, MD or CSV"),
    mode: str = Form("auto", pattern="^(auto|handwriting)$"),
    language: str = Form("auto"),
    pdf_as: str = Form("text", pattern="^(text|pages)$",
                       description="text = use the PDF's text layer (scanned pages OCR'd); pages = read every page as an image"),
    title: str = Form("", max_length=120),
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
    gemini: GeminiService = Depends(get_gemini_service), user: User = Depends(require_member),
):
    """Store the file(s), extract the text and save it. The extracted text is kept unchanged; corrections are
    saved separately through /api/texts/{id}."""
    files = [f for f in files if f.filename]
    if not files:
        raise AppError(422, "no_files", "Attach at least one file.")
    if language not in LANGUAGES:
        raise AppError(422, "invalid_language", "language must be auto, en, hi or mr.")
    heads = []
    for f in files:
        heads.append(await f.read(16))
        await f.seek(0)
    images = [_looks_like_image(h) for h in heads]
    opts = {"mode": mode, "language": language, "title": title.strip()}
    if all(images) or (pdf_as == "pages" and all(images[i] or is_pdf(heads[i]) for i in range(len(files)))):
        if not settings.gemini_configured:
            raise AppError(503, "gemini_not_configured", "Reading photos needs GEMINI_API_KEY in backend/.env.")
        pages = await collect_pages(files, settings, max_pages=MAX_IMAGE_PAGES)
        stored = pages
    else:
        if len(files) != 1:
            raise AppError(422, "one_document", "Upload one document at a time, or only photos/scans.")
        stored = [await collect_document(files[0], settings)]
    history = upload_service.persist_submission(db, settings, Module.text_extract, stored, options=opts,
                                                status="processing", user_id=user.id, title=title.strip() or None)
    return await run_in_threadpool(run_extraction, db, settings, gemini, history)


@router.post("/{history_id}/retry", response_model=HistoryOut, dependencies=[Depends(enforce_ai_rate_limit)])
async def retry_extraction(history_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
                           gemini: GeminiService = Depends(get_gemini_service), user: User = Depends(require_member)):
    h = ownership.history_or_404(db, history_id, user, write=True, module=Module.text_extract.value,
                                 message="That extraction does not exist.")
    if h.status == "processing":
        raise AppError(409, "in_progress", "This extraction is still running.")
    if h.status == "completed":
        raise AppError(409, "already_done", "This text was already extracted. Edit it instead.")
    return await run_in_threadpool(run_extraction, db, settings, gemini, h)
