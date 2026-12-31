from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class Citation(BaseModel):
    """One retrieved official passage. `used` = the model said it relied on it."""

    ref: str                 # "S1", "S2", ... as shown to the model
    document_id: int | None = None
    title: str
    version: int | None = None
    department: str | None = None
    section: str | None = None
    page: int | None = None
    updated: str | None = None
    source_url: str | None = None
    verification_status: str = "verified"
    excerpt: str = ""
    score: float | None = None
    retrieval_mode: str | None = None
    used: bool = False


class AnswerPayload(BaseModel):
    """What the UI shows for one assistant answer."""

    answer: str
    structured: bool = True  # False = plain-text fallback (no confidence / lists)
    confidence: Literal["high", "medium", "low"] | None = None
    image_quality: Literal["clear", "partly_unclear", "unclear"] | None = None
    visible_text: list[str] = Field(default_factory=list)
    observations: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    needs_campus_knowledge: bool = False
    campus_knowledge_topics: list[str] = Field(default_factory=list)
    follow_up_suggestions: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)  # titles of official documents used
    citations: list[Citation] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)  # contradictions between official sources
    # used | not_relevant (KB searched, nothing relevant) | none_available (no verified documents) | None (old answers)
    knowledge_status: str | None = None
    retrieval_mode: str | None = None
    search_query: str | None = None  # what the knowledge base was searched with
    image_count: int | None = None


class ImageRef(BaseModel):
    id: str
    width: int
    height: int


class QAMessageOut(BaseModel):
    id: int
    role: str
    text: str
    image: ImageRef | None = None
    images: list[ImageRef] = Field(default_factory=list)
    answer: AnswerPayload | None = None
    model: str | None = None
    latency_ms: int | None = None
    created_at: datetime


class QASessionOut(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int
    thumbnail_image_id: str | None = None


class QASessionDetail(QASessionOut):
    messages: list[QAMessageOut]


class AskResponse(BaseModel):
    session: QASessionOut
    user_message: QAMessageOut
    assistant_message: QAMessageOut
