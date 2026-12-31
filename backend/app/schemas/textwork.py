"""Request and response shapes for the study tools. Requests forbid unknown fields, so nobody can slip in
fields such as owner_id, status or teacher_marks where they are not accepted."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.upload import UploadOut

STRICT = ConfigDict(extra="forbid")


class TextSaveIn(BaseModel):
    model_config = STRICT
    text: str = Field(max_length=300_000)
    base_revision_id: int | None = None


class QuestionIn(BaseModel):
    model_config = STRICT
    question: str = Field(min_length=3, max_length=1000)


class EvaluationPatch(BaseModel):
    model_config = STRICT
    title: str | None = Field(None, max_length=255)
    subject: str | None = Field(None, max_length=128)
    student_label: str | None = Field(None, max_length=255)
    paper_total: float | None = None


class ItemPatch(BaseModel):
    """What the owner may correct: the reading of the answer and a misread maximum. Never marks."""
    model_config = STRICT
    answer_corrected: str | None = Field(None, max_length=20000)
    max_marks: float | None = None


class ReviewItemIn(BaseModel):
    model_config = STRICT
    id: int
    teacher_marks: float | None = None
    teacher_comment: str | None = Field(None, max_length=2000)
    max_marks: float | None = None


class ReviewIn(BaseModel):
    model_config = STRICT
    items: list[ReviewItemIn] = Field(default_factory=list, max_length=300)
    teacher_comment: str | None = Field(None, max_length=4000)
    paper_total: float | None = None


class CommentIn(BaseModel):
    model_config = STRICT
    comment: str | None = Field(None, max_length=4000)


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    position: int
    question_number: str
    question_text: str
    max_marks: float | None
    max_marks_source: str
    scheme_text: str
    marking_points: list[str] | None
    answer_text: str
    answer_corrected: str | None
    answer_pages: list[int] | None
    legibility: str
    mapping: str
    unreadable_parts: list[str] | None
    ai_marks: float | None
    ai_confidence: str | None
    ai_explanation: str | None
    ai_details: dict | None
    needs_review: bool
    review_reasons: list[str] | None
    teacher_marks: float | None
    teacher_comment: str | None


class PersonOut(BaseModel):
    id: int
    name: str
    role: str


class Permissions(BaseModel):
    edit: bool = False
    evaluate: bool = False
    submit: bool = False
    withdraw: bool = False
    review: bool = False
    reopen: bool = False
    delete: bool = False


class EvaluationOut(BaseModel):
    id: int
    history_id: int
    title: str
    subject: str | None
    student_label: str | None
    status: str
    processing_status: str
    processing_error: str | None
    paper_total: float | None
    paper_total_source: str | None
    has_answer_key: bool
    extraction_notes: list[str] | None
    unmapped_text: list[str] | None
    ai_total: float | None
    ai_max_total: float | None
    ai_percentage: float | None
    ai_summary: dict | None
    ai_model: str | None
    evaluated_at: datetime | None
    submitted_at: datetime | None
    reviewed_at: datetime | None
    approved_at: datetime | None
    approved_total: float | None
    approved_max_total: float | None
    approved_percentage: float | None
    teacher_comment: str | None
    created_at: datetime
    owner: PersonOut
    reviewer: PersonOut | None
    items: list[ItemOut]
    uploads: list[UploadOut]
    flagged: int
    permissions: Permissions
    disclaimer: str


class EvaluationSummary(BaseModel):
    id: int
    history_id: int
    title: str
    subject: str | None
    student_label: str | None
    status: str
    processing_status: str
    ai_total: float | None
    ai_max_total: float | None
    ai_percentage: float | None
    approved_total: float | None
    approved_percentage: float | None
    submitted_at: datetime | None
    created_at: datetime
    owner: PersonOut
    questions: int
    flagged: int


class EvaluationPage(BaseModel):
    items: list[EvaluationSummary]
    total: int
