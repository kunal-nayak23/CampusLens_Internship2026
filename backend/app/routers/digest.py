"""Module 2 - Instant Campus Digest endpoints."""
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.rate_limit import enforce_ai_rate_limit
from app.core.security import current_user, require_student
from app.db.session import get_db
from app.models import ProcessingHistory, User
from app.schemas.common import Module
from app.schemas.history import HistoryOut
from app.services import ownership, upload_service
from app.services.digest.service import TYPES, run_digest, to_markdown
from app.services.gemini_service import GeminiService, get_gemini_service

router = APIRouter(prefix="/digest", tags=["digest"])


def _get(db: Session, history_id: int, user: User, *, write: bool = False) -> ProcessingHistory:
    return ownership.history_or_404(db, history_id, user, write=write, module=Module.digest.value,
                                    message="That digest does not exist.")


@router.post("", response_model=HistoryOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(enforce_ai_rate_limit)])
async def create_digest(
    files: list[UploadFile] = File(..., description="1-6 images: pages/parts of the same whiteboard or notice"),
    digest_type: str = Form("auto", description="auto | whiteboard | notice | poster | document"),
    instructions: str = Form("", max_length=2000),
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
    gemini: GeminiService = Depends(get_gemini_service),
    user: User = Depends(require_student),
):
    """Store the image(s), extract text and structure with Gemini, validate, and save the digest.
    If the AI step fails the record is kept with status `failed` and can be retried."""
    if digest_type not in TYPES:
        raise AppError(422, "invalid_digest_type", f"digest_type must be one of {', '.join(TYPES)}.")
    files = [f for f in files if f.filename]
    if not getattr(gemini, "configured", lambda: settings.gemini_configured)():
        raise AppError(503, "gemini_not_configured",
                       "The Gemini API key is not set. Add GEMINI_API_KEY to backend/.env and restart the backend.")
    history = await upload_service.create_submission(
        db, settings, Module.digest, files, instructions, "", "", status="processing",
        labels=[f"page {i + 1}" for i in range(len(files))], options={"digest_type": digest_type},
        user_id=user.id)
    return await run_in_threadpool(run_digest, db, settings, gemini, history)


@router.post("/{history_id}/retry", response_model=HistoryOut, dependencies=[Depends(enforce_ai_rate_limit)])
async def retry_digest(
    history_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
    gemini: GeminiService = Depends(get_gemini_service),
    user: User = Depends(require_student),
):
    h = _get(db, history_id, user, write=True)
    if h.status == "processing":
        raise AppError(409, "in_progress", "This digest is still being processed.")
    return await run_in_threadpool(run_digest, db, settings, gemini, h)


@router.get("/{history_id}/export")
def export_digest(
    history_id: int, format: str = Query("md", pattern="^(md|json|txt)$"),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    h = _get(db, history_id, user)
    if h.status != "completed" or not h.result:
        raise AppError(409, "not_ready", "Only completed digests can be exported.")
    name = f"campuslens-digest-{h.id}"
    if format == "json":
        return JSONResponse(h.result, headers={"Content-Disposition": f'attachment; filename="{name}.json"'})
    if format == "txt":
        return PlainTextResponse(h.result.get("extracted_text", ""), headers={
            "Content-Disposition": f'attachment; filename="{name}.txt"'})
    return PlainTextResponse(to_markdown(h), media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{name}.md"'})
