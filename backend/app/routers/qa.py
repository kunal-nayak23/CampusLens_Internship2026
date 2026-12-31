"""Module 1 - Visual Q&A endpoints."""
import json

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.rate_limit import enforce_ai_rate_limit
from app.core.security import current_user, require_student
from app.db.session import get_db
from app.models import User
from app.schemas.qa import AskResponse, QASessionDetail, QASessionOut
from app.services.image_service import prepare_for_model
from app.services.ownership import session_or_404
from app.services.upload_service import _read_limited
from app.services.visual_qa import store
from app.services.visual_qa.service import VisualQAService, get_visual_qa_service

router = APIRouter(prefix="/qa", tags=["visual-qa"])

MAX_QUESTION_CHARS = 1500
MAX_IMAGES_PER_QUESTION = 4


async def _prepare_qa_inputs(
    question: str,
    session_id: str,
    image: UploadFile | None,
    images: list[UploadFile],
    keep_previous_images: bool,
    db: Session,
    settings: Settings,
    user: User,
):
    question = (question or "").strip()
    if not question:
        raise AppError(422, "question_required", "Please type a question about the photo.")
    if len(question) > MAX_QUESTION_CHARS:
        raise AppError(422, "question_too_long", f"The question must be at most {MAX_QUESTION_CHARS} characters.")

    session = session_or_404(db, session_id, user) if session_id.strip() else None
    if session:
        store.ensure_room(session)

    uploads = [f for f in ([image] if image is not None else []) + list(images or []) if f is not None and f.filename]
    if len(uploads) > MAX_IMAGES_PER_QUESTION:
        raise AppError(422, "too_many_files", f"Attach at most {MAX_IMAGES_PER_QUESTION} photos per question.")
    new_images = []
    for f in uploads:
        data = await _read_limited(f, settings.max_upload_bytes)
        new_images.append(prepare_for_model(data, f.filename))  # validates, strips EXIF, resizes

    prev_images = store.active_images(db, settings, session) if session else []
    if new_images:
        active = (new_images + prev_images)[:MAX_IMAGES_PER_QUESTION] if keep_previous_images else new_images
    else:
        active = prev_images
    history = store.history_for_prompt(session) if session else []
    return question, session, new_images, active, history


@router.post("/ask", response_model=AskResponse, dependencies=[Depends(enforce_ai_rate_limit)])
async def ask(
    question: str = Form(...),
    session_id: str = Form(""),
    image: UploadFile | None = File(None),
    images: list[UploadFile] = File(default=[]),
    keep_previous_images: bool = Form(False),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    qa: VisualQAService = Depends(get_visual_qa_service),
    user: User = Depends(require_student),
):
    """Ask a question about one or more photos, or a text-only campus question.

    Start a conversation by omitting `session_id`. Attach photos as `images` (up to 4;
    `image` is accepted for a single photo). Follow-ups reuse the latest photos unless new
    ones are attached (set `keep_previous_images=true` to retain earlier photos alongside new ones).
    Without any photo the question is answered from verified campus documents only."""
    q, session, new_images, active, history = await _prepare_qa_inputs(
        question, session_id, image, images, keep_previous_images, db, settings, user
    )
    retrieval = await run_in_threadpool(qa.retrieve_context, q, active, history, bool(new_images))
    result = await run_in_threadpool(qa.answer, q, active, history, retrieval, bool(new_images))

    return store.save_turn(db, settings, session, q, new_images, result, user=user)


@router.post("/ask/stream", dependencies=[Depends(enforce_ai_rate_limit)])
async def ask_stream(
    question: str = Form(...),
    session_id: str = Form(""),
    image: UploadFile | None = File(None),
    images: list[UploadFile] = File(default=[]),
    keep_previous_images: bool = Form(False),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    qa: VisualQAService = Depends(get_visual_qa_service),
    user: User = Depends(require_student),
):
    """Streaming SSE variant of /qa/ask emitting stage progress + final JSON result."""
    q, session, new_images, active, history = await _prepare_qa_inputs(
        question, session_id, image, images, keep_previous_images, db, settings, user
    )

    def sse(event: str, data: dict) -> str:
        return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    async def generate():
        try:
            yield sse("status", {
                "stage": "retrieving",
                "message": "Reading photo and searching verified campus documents…" if active else "Rewriting query and searching verified campus documents…",
            })
            retrieval = await run_in_threadpool(qa.retrieve_context, q, active, history, bool(new_images))
            yield sse("retrieval", {
                "status": retrieval.status,
                "count": len(retrieval.snippets),
                "search_query": retrieval.search_query,
            })
            yield sse("status", {
                "stage": "generating",
                "message": (
                    f"Generating grounded answer using {len(retrieval.snippets)} verified passage(s)…"
                    if retrieval.snippets else "Generating answer…"
                ),
            })
            result = await run_in_threadpool(qa.answer, q, active, history, retrieval, bool(new_images))
            saved = store.save_turn(db, settings, session, q, new_images, result, user=user)
            yield sse("done", saved.model_dump(mode="json"))
        except AppError as e:
            yield sse("error", {"code": e.code, "message": e.message})
        except Exception:
            yield sse("error", {"code": "internal_error", "message": "Something went wrong on the server."})

    return StreamingResponse(generate(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.get("/sessions", response_model=list[QASessionOut])
def list_sessions(
    limit: int = Query(10, ge=1, le=50),
    q: str = Query("", max_length=200),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    return store.list_sessions(db, limit, q, user=user)


@router.get("/sessions/{session_id}", response_model=QASessionDetail)
def get_session(
    session_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    return store.session_detail(db, session_or_404(db, session_id, user))


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    session_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(current_user),
):
    store.delete_session(db, settings, session_or_404(db, session_id, user))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
