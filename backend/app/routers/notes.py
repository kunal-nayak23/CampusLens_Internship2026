"""Handwritten Notes Reader: transcribe handwritten pages, correct them, then get study notes and answers
that come only from the notes."""
from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.rate_limit import enforce_ai_rate_limit
from app.core.security import require_member
from app.db.session import get_db
from app.models import ProcessingHistory, User
from app.schemas.common import Module
from app.schemas.history import HistoryOut
from app.schemas.textwork import QuestionIn
from app.services import ownership, upload_service
from app.services.gemini_service import GeminiService, get_gemini_service
from app.services.textwork import notes
from app.services.textwork.pages import collect_pages
from app.services.textwork.transcribe import LANGUAGES

router = APIRouter(prefix="/notes", tags=["notes reader"])
MAX_PAGES = 20


def _ready(db: Session, history_id: int, user: User) -> ProcessingHistory:
    h = ownership.history_or_404(db, history_id, user, write=True, module=Module.notes.value,
                                 message="Those notes do not exist.")
    if h.status != "completed":
        raise AppError(409, "not_ready", "The notes have not been read yet. Retry the transcription first.")
    return h


def _require_gemini(settings: Settings) -> None:
    if not settings.gemini_configured:
        raise AppError(503, "gemini_not_configured", "The Notes Reader needs GEMINI_API_KEY in backend/.env.")


@router.post("", response_model=HistoryOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(enforce_ai_rate_limit)])
async def create_notes(
    files: list[UploadFile] = File(..., description="Photos or scans of handwritten pages (JPEG/PNG/WebP) or PDFs, up to 20 pages"),
    language: str = Form("auto", description="auto | en | hi | mr"),
    title: str = Form("", max_length=120),
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
    gemini: GeminiService = Depends(get_gemini_service), user: User = Depends(require_member),
):
    if language not in LANGUAGES:
        raise AppError(422, "invalid_language", "language must be auto, en, hi or mr.")
    files = [f for f in files if f.filename]
    if not files:
        raise AppError(422, "no_files", "Attach at least one page.")
    _require_gemini(settings)
    pages = await collect_pages(files, settings, label="page", max_pages=MAX_PAGES)
    history = upload_service.persist_submission(db, settings, Module.notes, pages, status="processing",
                                                options={"language": language, "title": title.strip()},
                                                user_id=user.id, title=title.strip() or None)
    return await run_in_threadpool(notes.run_transcription, db, settings, gemini, history)


@router.post("/{history_id}/retry", response_model=HistoryOut, dependencies=[Depends(enforce_ai_rate_limit)])
async def retry_notes(history_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
                      gemini: GeminiService = Depends(get_gemini_service), user: User = Depends(require_member)):
    h = ownership.history_or_404(db, history_id, user, write=True, module=Module.notes.value,
                                 message="Those notes do not exist.")
    if h.status in ("processing", "completed"):
        raise AppError(409, "not_retryable", "These notes are already read (or still being read).")
    _require_gemini(settings)
    return await run_in_threadpool(notes.run_transcription, db, settings, gemini, h)


@router.post("/{history_id}/study", response_model=HistoryOut, dependencies=[Depends(enforce_ai_rate_limit)])
async def study_notes(history_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
                      gemini: GeminiService = Depends(get_gemini_service), user: User = Depends(require_member)):
    """Summary, key points, important concepts, definitions and formulas from the current (corrected) text."""
    h = _ready(db, history_id, user)
    _require_gemini(settings)
    return await run_in_threadpool(notes.generate_study, db, gemini, h)


@router.post("/{history_id}/ask", dependencies=[Depends(enforce_ai_rate_limit)])
async def ask_notes(history_id: int, body: QuestionIn, db: Session = Depends(get_db),
                    settings: Settings = Depends(get_settings), gemini: GeminiService = Depends(get_gemini_service),
                    user: User = Depends(require_member)):
    """Answer a question from these notes only."""
    h = _ready(db, history_id, user)
    _require_gemini(settings)
    return await run_in_threadpool(notes.ask, db, gemini, h, body.question)


@router.delete("/{history_id}/questions", response_model=HistoryOut)
def clear_questions(history_id: int, db: Session = Depends(get_db), user: User = Depends(require_member)):
    h = _ready(db, history_id, user)
    result = dict(h.result)
    result["qa"] = []
    h.result = result
    db.commit()
    db.refresh(h)
    return h
