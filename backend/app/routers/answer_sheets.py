"""AI Answer Sheet Analysis.

Who may do what (checked here on every request, whatever the screen shows):
  * owner (the student or teacher who uploaded): view, correct readings, run the AI evaluation, submit for
    review, withdraw while waiting, delete. Never sets or changes approved marks.
  * reviewer (teacher or administrator): sees evaluations that were submitted for review; saves approved marks
    and comments, approves, returns or reopens. A teacher may also review the evaluations they uploaded.
  * anyone else: 404, so ids cannot be probed.
"""
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.rate_limit import enforce_ai_rate_limit
from app.core.security import current_user, require_member, require_reviewer, utcnow
from app.db.session import get_db
from app.models import AnswerEvaluation, User
from app.schemas.common import Module
from app.schemas.textwork import (CommentIn, EvaluationOut, EvaluationPage, EvaluationPatch, EvaluationSummary, ItemOut,
                                  ItemPatch, Permissions, PersonOut, ReviewIn)
from app.schemas.upload import UploadOut
from app.services import upload_service
from app.services.gemini_service import GeminiService, get_gemini_service
from app.services.textwork.answers import marks, service
from app.services.textwork.pages import check_request_size, collect_pages

router = APIRouter(prefix="/answer-sheets", tags=["answer sheet analysis"])

MAX_PAGES = {"question_paper": 10, "answer_sheet": 20, "answer_key": 10}
OWNER_EDITABLE = ("extracted", "evaluated", "returned")


# --------------------------------------------------------------------------- helpers
def _person(u: User | None) -> PersonOut | None:
    return PersonOut(id=u.id, name=u.full_name or u.email, role=u.role) if u else None


def _is_reviewer(user: User) -> bool:
    return user.role in ("teacher", "admin")


def _can_review(ev: AnswerEvaluation, user: User) -> bool:
    if not _is_reviewer(user):
        return False
    return ev.status == "submitted" or (ev.owner_id == user.id and ev.status in ("evaluated", "returned"))


def _permissions(ev: AnswerEvaluation, user: User) -> Permissions:
    owner = ev.owner_id == user.id
    ready = ev.history.status == "completed"
    return Permissions(
        edit=owner and ready and ev.status in OWNER_EDITABLE,
        evaluate=owner and ready and ev.status in OWNER_EDITABLE and ev.has_answer_key,
        submit=owner and ev.status in ("evaluated", "returned"),
        withdraw=owner and ev.status == "submitted",
        review=ready and _can_review(ev, user),
        reopen=_is_reviewer(user) and ev.status == "approved",
        delete=owner and ev.status != "submitted",
    )


def _out(db: Session, ev: AnswerEvaluation, user: User) -> EvaluationOut:
    h = ev.history
    return EvaluationOut(
        id=ev.id, history_id=h.id, title=ev.title, subject=ev.subject, student_label=ev.student_label,
        status=ev.status, processing_status=h.status, processing_error=h.error, paper_total=ev.paper_total,
        paper_total_source=ev.paper_total_source, has_answer_key=ev.has_answer_key,
        extraction_notes=ev.extraction_notes, unmapped_text=ev.unmapped_text, ai_total=ev.ai_total,
        ai_max_total=ev.ai_max_total, ai_percentage=ev.ai_percentage, ai_summary=ev.ai_summary, ai_model=ev.ai_model,
        evaluated_at=ev.evaluated_at, submitted_at=ev.submitted_at, reviewed_at=ev.reviewed_at,
        approved_at=ev.approved_at, approved_total=ev.approved_total, approved_max_total=ev.approved_max_total,
        approved_percentage=ev.approved_percentage, teacher_comment=ev.teacher_comment, created_at=ev.created_at,
        owner=_person(db.get(User, ev.owner_id)), reviewer=_person(db.get(User, ev.reviewer_id) if ev.reviewer_id else None),
        items=[ItemOut.model_validate(i) for i in ev.items], uploads=[UploadOut.model_validate(u) for u in h.uploads],
        flagged=sum(1 for i in ev.items if i.needs_review), permissions=_permissions(ev, user),
        disclaimer=service.NOT_OFFICIAL)


def _summary(db: Session, ev: AnswerEvaluation, owners: dict[int, User]) -> EvaluationSummary:
    return EvaluationSummary(
        id=ev.id, history_id=ev.history_id, title=ev.title, subject=ev.subject, student_label=ev.student_label,
        status=ev.status, processing_status=ev.history.status, ai_total=ev.ai_total, ai_max_total=ev.ai_max_total,
        ai_percentage=ev.ai_percentage, approved_total=ev.approved_total, approved_percentage=ev.approved_percentage,
        submitted_at=ev.submitted_at, created_at=ev.created_at, owner=_person(owners.get(ev.owner_id)),
        questions=len(ev.items), flagged=sum(1 for i in ev.items if i.needs_review))


def _get(db: Session, ev_id: int, user: User) -> AnswerEvaluation:
    ev = db.get(AnswerEvaluation, ev_id)
    visible = bool(ev) and (ev.owner_id == user.id or (_is_reviewer(user) and ev.submitted_at is not None))
    if not visible:
        raise AppError(404, "not_found", "That answer sheet analysis does not exist.")
    return ev


def _owned(db: Session, ev_id: int, user: User, states: tuple[str, ...] | None = None) -> AnswerEvaluation:
    ev = _get(db, ev_id, user)
    if ev.owner_id != user.id:
        raise AppError(403, "owner_only", "Only the person who uploaded this answer sheet can do that.")
    if states and ev.status not in states:
        raise AppError(409, "wrong_state", f"Not possible while the evaluation is '{ev.status}'.")
    return ev


def _reviewable(db: Session, ev_id: int, user: User) -> AnswerEvaluation:
    ev = _get(db, ev_id, user)
    if not _can_review(ev, user) or ev.history.status != "completed":
        raise AppError(409, "not_reviewable", "This evaluation is not waiting for review.")
    return ev


def _gemini_ready(settings: Settings) -> None:
    if not settings.gemini_configured:
        raise AppError(503, "gemini_not_configured", "Answer sheet analysis needs GEMINI_API_KEY in backend/.env.")


def _page(db: Session, stmt, count_stmt, limit: int, offset: int) -> EvaluationPage:
    evs = list(db.scalars(stmt.options(selectinload(AnswerEvaluation.items), selectinload(AnswerEvaluation.history))
                          .order_by(AnswerEvaluation.created_at.desc(), AnswerEvaluation.id.desc())
                          .limit(limit).offset(offset)).all())
    owners = {u.id: u for u in db.scalars(select(User).where(User.id.in_({e.owner_id for e in evs} or {-1}))).all()}
    return EvaluationPage(items=[_summary(db, e, owners) for e in evs], total=db.scalar(count_stmt) or 0)


def _search(q: str):
    like = f"%{q.strip()}%"
    return or_(AnswerEvaluation.title.ilike(like), AnswerEvaluation.subject.ilike(like),
               AnswerEvaluation.student_label.ilike(like))


# --------------------------------------------------------------------------- owner
@router.post("", response_model=EvaluationOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(enforce_ai_rate_limit)])
async def create_analysis(
    answer_sheet: list[UploadFile] = File(..., description="The student's answer sheet: photos/scans or PDF (up to 20 pages)"),
    question_paper: list[UploadFile] = File(default=[], description="Optional: the question paper (up to 10 pages)"),
    answer_key: list[UploadFile] = File(default=[], description="Teacher's answer key or marking scheme (up to 10 pages). Needed for marks."),
    title: str = Form("", max_length=255), subject: str = Form("", max_length=128),
    student_label: str = Form("", max_length=255),
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
    gemini: GeminiService = Depends(get_gemini_service), user: User = Depends(require_member),
):
    """Store the pages and read questions, maximum marks, the key and the answers. No marks are suggested yet."""
    _gemini_ready(settings)
    groups = {"question_paper": [f for f in question_paper if f.filename],
              "answer_sheet": [f for f in answer_sheet if f.filename],
              "answer_key": [f for f in answer_key if f.filename]}
    if not groups["answer_sheet"]:
        raise AppError(422, "no_answer_sheet", "Upload the answer sheet.")
    if not (groups["question_paper"] or groups["answer_key"]):
        raise AppError(422, "no_questions", "Upload the question paper, the answer key, or both.")
    pages = {}
    for role, files in groups.items():
        pages[role] = await collect_pages(files, settings, label=role, max_pages=MAX_PAGES[role]) if files else []
    check_request_size(pages["answer_sheet"], "answer sheet")
    check_request_size(pages["question_paper"] + pages["answer_key"], "question paper and answer key")
    stored = pages["question_paper"] + pages["answer_key"] + pages["answer_sheet"]
    history = upload_service.persist_submission(db, settings, Module.answer_sheet, stored, status="processing",
                                                user_id=user.id, title=title.strip() or None,
                                                options={"subject": subject.strip()})
    ev = AnswerEvaluation(history_id=history.id, owner_id=user.id, title=title.strip()[:255],
                          subject=subject.strip()[:128] or None, student_label=student_label.strip()[:255] or None,
                          status="uploaded", has_answer_key=bool(pages["answer_key"]))
    db.add(ev)
    db.commit()
    db.refresh(ev)
    ev = await run_in_threadpool(service.run_extraction, db, settings, gemini, ev)
    return _out(db, ev, user)


@router.get("", response_model=EvaluationPage)
def list_mine(q: str = Query("", max_length=200), state: str = Query("", max_length=32),
              limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
              db: Session = Depends(get_db), user: User = Depends(require_member)):
    filters = [AnswerEvaluation.owner_id == user.id]
    if q.strip():
        filters.append(_search(q))
    if state:
        filters.append(AnswerEvaluation.status == state)
    return _page(db, select(AnswerEvaluation).where(*filters),
                 select(func.count()).select_from(AnswerEvaluation).where(*filters), limit, offset)


@router.get("/review/queue", response_model=EvaluationPage)
def review_queue(state: str = Query("submitted", pattern="^(submitted|approved|returned|all)$"),
                 q: str = Query("", max_length=200), limit: int = Query(20, ge=1, le=100),
                 offset: int = Query(0, ge=0), db: Session = Depends(get_db), user: User = Depends(require_reviewer)):
    """Evaluations students (or teachers) submitted for review. Nothing private appears here before submission."""
    filters = [AnswerEvaluation.submitted_at.is_not(None)]
    if state != "all":
        filters.append(AnswerEvaluation.status == state)
    if q.strip():
        filters.append(_search(q))
    return _page(db, select(AnswerEvaluation).where(*filters),
                 select(func.count()).select_from(AnswerEvaluation).where(*filters), limit, offset)


@router.get("/review/stats")
def review_stats(db: Session = Depends(get_db), user: User = Depends(require_reviewer)):
    rows = dict(db.execute(select(AnswerEvaluation.status, func.count())
                           .where(AnswerEvaluation.submitted_at.is_not(None))
                           .group_by(AnswerEvaluation.status)).all())
    mine = db.scalar(select(func.count()).select_from(AnswerEvaluation)
                     .where(AnswerEvaluation.reviewer_id == user.id, AnswerEvaluation.status == "approved")) or 0
    return {"waiting": rows.get("submitted", 0), "approved": rows.get("approved", 0),
            "returned": rows.get("returned", 0), "approved_by_me": mine}


@router.get("/by-record/{history_id}", response_model=EvaluationOut)
def get_by_record(history_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Open an analysis from a history entry (history lists show record ids)."""
    ev = db.scalar(select(AnswerEvaluation).where(AnswerEvaluation.history_id == history_id))
    if not ev:
        raise AppError(404, "not_found", "That answer sheet analysis does not exist.")
    return _out(db, _get(db, ev.id, user), user)


@router.get("/{ev_id}", response_model=EvaluationOut)
def get_analysis(ev_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return _out(db, _get(db, ev_id, user), user)


@router.patch("/{ev_id}", response_model=EvaluationOut)
def edit_analysis(ev_id: int, body: EvaluationPatch, db: Session = Depends(get_db), user: User = Depends(require_member)):
    ev = _owned(db, ev_id, user, OWNER_EDITABLE)
    fields = body.model_dump(exclude_unset=True)
    for name, limit in (("title", 255), ("subject", 128), ("student_label", 255)):
        if name in fields:
            setattr(ev, name, (fields[name] or "").strip()[:limit] or (None if name != "title" else ""))
    if "paper_total" in fields:
        pt = fields["paper_total"]
        if pt is not None and not (0 < pt <= marks.MAX_PLAUSIBLE):
            raise AppError(422, "invalid_total", "The paper total must be a positive number.")
        ev.paper_total, ev.paper_total_source = pt, "edited" if pt else None
        service.recompute_ai_totals(ev)
    if "title" in fields:
        ev.history.title = ev.title[:255] or ev.history.title
    db.commit()
    db.refresh(ev)
    return _out(db, ev, user)


@router.patch("/{ev_id}/items/{item_id}", response_model=EvaluationOut)
def correct_item(ev_id: int, item_id: int, body: ItemPatch, db: Session = Depends(get_db),
                 user: User = Depends(require_member)):
    """Correct how an answer (or a maximum) was read. The first reading is kept; marks cannot be set here."""
    ev = _owned(db, ev_id, user, OWNER_EDITABLE)
    item = next((i for i in ev.items if i.id == item_id), None)
    if not item:
        raise AppError(404, "item_not_found", "That question is not part of this evaluation.")
    return _out(db, service.edit_item(db, ev, item, body.model_dump(exclude_unset=True)), user)


@router.post("/{ev_id}/retry-extraction", response_model=EvaluationOut, dependencies=[Depends(enforce_ai_rate_limit)])
async def retry_extraction(ev_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
                           gemini: GeminiService = Depends(get_gemini_service), user: User = Depends(require_member)):
    ev = _owned(db, ev_id, user)
    if ev.history.status != "failed":
        raise AppError(409, "not_failed", "Reading the pages only needs a retry when it failed.")
    _gemini_ready(settings)
    ev = await run_in_threadpool(service.run_extraction, db, settings, gemini, ev)
    return _out(db, ev, user)


@router.post("/{ev_id}/evaluate", response_model=EvaluationOut, dependencies=[Depends(enforce_ai_rate_limit)])
async def evaluate(ev_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
                   gemini: GeminiService = Depends(get_gemini_service), user: User = Depends(require_member)):
    """Ask the AI to suggest marks against the uploaded answer key. Totals are calculated by the server."""
    ev = _owned(db, ev_id, user, OWNER_EDITABLE)
    if ev.history.status != "completed":
        raise AppError(409, "not_ready", "The pages have not been read yet.")
    _gemini_ready(settings)
    try:
        ev = await run_in_threadpool(service.run_evaluation, db, settings, gemini, ev)
    except Exception:
        db.rollback()  # keep the previous suggestion if this run fails
        raise
    return _out(db, ev, user)


@router.post("/{ev_id}/submit", response_model=EvaluationOut)
def submit_for_review(ev_id: int, db: Session = Depends(get_db), user: User = Depends(require_member)):
    ev = _owned(db, ev_id, user, ("evaluated", "returned"))
    if ev.ai_total is None and not any(i.ai_marks is not None for i in ev.items):
        raise AppError(409, "not_evaluated", "Run the AI evaluation before submitting for review.")
    ev.status, ev.submitted_at = "submitted", utcnow()
    db.commit()
    db.refresh(ev)
    return _out(db, ev, user)


@router.post("/{ev_id}/withdraw", response_model=EvaluationOut)
def withdraw(ev_id: int, db: Session = Depends(get_db), user: User = Depends(require_member)):
    ev = _owned(db, ev_id, user, ("submitted",))
    ev.status = "evaluated"
    db.commit()
    db.refresh(ev)
    return _out(db, ev, user)


@router.get("/{ev_id}/report")
def report(ev_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ev = _get(db, ev_id, user)
    return PlainTextResponse(service.to_markdown(ev), media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="campuslens-answer-sheet-{ev.id}.md"'})


# --------------------------------------------------------------------------- reviewer
@router.put("/{ev_id}/review", response_model=EvaluationOut)
def save_review(ev_id: int, body: ReviewIn, db: Session = Depends(get_db), user: User = Depends(require_reviewer)):
    ev = _reviewable(db, ev_id, user)
    return _out(db, service.save_review(db, ev, user, body.model_dump(exclude_unset=True)), user)


@router.post("/{ev_id}/approve", response_model=EvaluationOut)
def approve(ev_id: int, body: CommentIn, db: Session = Depends(get_db), user: User = Depends(require_reviewer)):
    ev = _reviewable(db, ev_id, user)
    return _out(db, service.approve(db, ev, user, body.comment), user)


@router.post("/{ev_id}/return", response_model=EvaluationOut)
def return_evaluation(ev_id: int, body: CommentIn, db: Session = Depends(get_db),
                      user: User = Depends(require_reviewer)):
    ev = _reviewable(db, ev_id, user)
    return _out(db, service.return_to_owner(db, ev, user, body.comment or ""), user)


@router.post("/{ev_id}/reopen", response_model=EvaluationOut)
def reopen(ev_id: int, db: Session = Depends(get_db), user: User = Depends(require_reviewer)):
    ev = _get(db, ev_id, user)
    if ev.status != "approved":
        raise AppError(409, "not_approved", "Only an approved evaluation can be reopened.")
    return _out(db, service.reopen(db, ev, user), user)
