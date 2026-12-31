"""Module 3 - Campus Dot-Connector endpoints."""
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.rate_limit import enforce_ai_rate_limit
from app.core.security import require_student
from app.db.session import get_db
from app.models import User
from app.schemas.common import Module
from app.schemas.history import HistoryOut
from app.services import ownership, upload_service
from app.services.compare.service import TYPES, run_comparison, validate_roles
from app.services.gemini_service import GeminiService, get_gemini_service
from app.services.scene3d import reconstruct as recon
from app.services.scene3d.illustrate import illustration_path, run_illustration
from app.services.scene3d.service import run_scene_analysis, store_run

router = APIRouter(prefix="/compare", tags=["dot-connector"])


def _json_list(raw: str, field: str) -> list:
    if not raw:
        return []
    try:
        v = json.loads(raw)
    except json.JSONDecodeError:
        raise AppError(422, "invalid_field", f"'{field}' must be a JSON list.")
    if not isinstance(v, list):
        raise AppError(422, "invalid_field", f"'{field}' must be a JSON list.")
    return v


@router.post("", response_model=HistoryOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(enforce_ai_rate_limit)])
async def create_comparison(
    files: list[UploadFile] = File(..., description="2-8 related images"),
    comparison_type: str = Form("general", description="maintenance | hardware | before_after | diagram | general"),
    roles: str = Form("", description='JSON list, one per image: before|after|view|schematic|reference|other'),
    captions: str = Form("", description="JSON list of optional free-text labels, one per image"),
    instructions: str = Form("", max_length=2000),
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
    gemini: GeminiService = Depends(get_gemini_service),
    user: User = Depends(require_student),
):
    """Run the multi-stage comparison pipeline and save the report (status `failed` + retry on AI errors)."""
    if comparison_type not in TYPES:
        raise AppError(422, "invalid_comparison_type", f"comparison_type must be one of {', '.join(TYPES)}.")
    files = [f for f in files if f.filename]
    role_list = [str(r) for r in _json_list(roles, "roles")]
    if len(role_list) != len(files):
        raise AppError(422, "roles_mismatch", "Give exactly one role per image.")
    caption_list = [str(c)[:120] for c in _json_list(captions, "captions")][:len(files)]
    if not getattr(gemini, "configured", lambda: settings.gemini_configured)():
        raise AppError(503, "gemini_not_configured",
                       "The Gemini API key is not set. Add GEMINI_API_KEY to backend/.env and restart the backend.")
    history = await upload_service.create_submission(
        db, settings, Module.dot_connector, files, instructions, "", "", status="processing",
        labels=role_list, options={"comparison_type": comparison_type, "captions": caption_list},
        validate_labels=lambda labels: validate_roles(comparison_type, labels),
        user_id=user.id)
    return await run_in_threadpool(run_comparison, db, settings, gemini, history)


@router.post("/{history_id}/retry", response_model=HistoryOut, dependencies=[Depends(enforce_ai_rate_limit)])
async def retry_comparison(
    history_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
    gemini: GeminiService = Depends(get_gemini_service),
    user: User = Depends(require_student),
):
    h = ownership.history_or_404(db, history_id, user, write=True, module=Module.dot_connector.value,
                                 message="That comparison does not exist.")
    if h.status == "processing":
        raise AppError(409, "in_progress", "This comparison is still being processed.")
    return await run_in_threadpool(run_comparison, db, settings, gemini, h)


# ---------------- 3D scene analysis (Dot-Connector upgrade) ----------------
class SceneIn(BaseModel):
    baseline_index: int | None = None
    compare_index: int | None = None


class ReconstructIn(BaseModel):
    upload_ids: list[str] | None = None


class IllustrateIn(BaseModel):
    scene_id: str | None = None


def _ready_record(db, history_id, user, gemini, settings, need_ai=True):
    h = ownership.history_or_404(db, history_id, user, write=True, module=Module.dot_connector.value,
                                 message="That comparison does not exist.")
    if h.status != "completed":
        raise AppError(409, "not_ready", "Run the comparison successfully first.")
    if need_ai and not getattr(gemini, "configured", lambda: settings.gemini_configured)():
        raise AppError(503, "gemini_not_configured",
                       "The Gemini API key is not set. Add GEMINI_API_KEY to backend/.env and restart the backend.")
    return h


@router.post("/{history_id}/scene", response_model=HistoryOut, dependencies=[Depends(enforce_ai_rate_limit)])
async def create_scene_analysis(
    history_id: int, body: SceneIn, db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
    gemini: GeminiService = Depends(get_gemini_service), user: User = Depends(require_student),
):
    """Gemini Vision object detection, relationships and added/removed/moved/modified analysis for two images."""
    h = _ready_record(db, history_id, user, gemini, settings)
    return await run_in_threadpool(run_scene_analysis, db, settings, gemini, h, body.baseline_index, body.compare_index)


@router.post("/{history_id}/reconstruct", response_model=HistoryOut, dependencies=[Depends(enforce_ai_rate_limit)])
async def create_reconstruction(
    history_id: int, body: ReconstructIn, db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
    gemini: GeminiService = Depends(get_gemini_service), user: User = Depends(require_student),
):
    """Real multi-view reconstruction (OpenCV). Local CPU work; no AI call. Fails honestly when geometry cannot be recovered."""
    h = _ready_record(db, history_id, user, gemini, settings, need_ai=False)
    chosen = [u for u in h.uploads if not body.upload_ids or u.id in body.upload_ids]
    if len(chosen) < 2:
        raise AppError(422, "too_few_images", "Select at least two images to reconstruct.")
    blobs = []
    for u in chosen[:6]:  # bounded for a 16 GB laptop
        path = settings.upload_path / u.stored_filename
        if not path.is_file():
            raise AppError(410, "image_missing", f"A stored image ('{u.original_filename}') is missing.")
        blobs.append((u.position, path.read_bytes()))

    def work():
        out = recon.reconstruct(blobs)
        out.update({"id": uuid.uuid4().hex[:10], "created_at": datetime.now(timezone.utc).isoformat(),
                    "upload_ids": [u.id for u in chosen[:6]]})
        store_run(db, h, "reconstructions", out, keep=3)
        return h
    return await run_in_threadpool(work)


@router.post("/{history_id}/illustration", response_model=HistoryOut, dependencies=[Depends(enforce_ai_rate_limit)])
async def create_illustration(
    history_id: int, body: IllustrateIn, db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
    gemini: GeminiService = Depends(get_gemini_service), user: User = Depends(require_student),
):
    """Optional AI-generated 3D-style illustration, stored separately from the evidence-based results."""
    h = _ready_record(db, history_id, user, gemini, settings)
    return await run_in_threadpool(run_illustration, db, settings, gemini, h, body.scene_id)


@router.get("/{history_id}/illustration/{filename}")
def get_illustration(history_id: int, filename: str, db: Session = Depends(get_db),
                     settings: Settings = Depends(get_settings), user: User = Depends(require_student)):
    h = ownership.history_or_404(db, history_id, user, module=Module.dot_connector.value, message="That comparison does not exist.")
    known = {i["filename"]: i for i in (h.result or {}).get("illustrations") or []}
    path = illustration_path(settings, filename) if filename in known else None
    if not path or not path.is_file():
        raise AppError(404, "not_found", "That illustration does not exist.")
    return FileResponse(path, media_type=known[filename]["mime_type"],
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
