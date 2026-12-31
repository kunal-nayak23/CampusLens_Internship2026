"""Tables for the study tools added in CampusLens 3.0 (migration 0003).

* TextRevision      - a user's corrected copy of extracted text. The text first extracted is never changed:
                      it stays in ProcessingHistory.result; every save adds a new revision.
* AnswerEvaluation  - one AI Answer Sheet Analysis: AI-suggested marks and, separately, teacher-approved marks.
* AnswerItem        - one question of that evaluation.
"""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models._common import utcnow


class TextRevision(Base):
    __tablename__ = "text_revisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    history_id: Mapped[int] = mapped_column(ForeignKey("processing_history.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    key: Mapped[str] = mapped_column(String(64), default="text")
    text: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)  # e.g. "restored original"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


# Evaluation states. Only the owner moves extracted -> evaluated -> submitted; only a reviewer (teacher or
# administrator) moves submitted -> approved / returned, and approved -> submitted (reopen).
EVAL_STATES = ("extracted", "evaluated", "submitted", "returned", "approved")


class AnswerEvaluation(Base):
    __tablename__ = "answer_evaluations"

    id: Mapped[int] = mapped_column(primary_key=True)
    history_id: Mapped[int] = mapped_column(ForeignKey("processing_history.id", ondelete="CASCADE"),
                                            unique=True, index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(255), default="")
    subject: Mapped[str | None] = mapped_column(String(128), nullable=True)
    student_label: Mapped[str | None] = mapped_column(String(255), nullable=True)  # whose sheet, as typed
    status: Mapped[str] = mapped_column(String(32), default="extracted", index=True)
    paper_total: Mapped[float | None] = mapped_column(Float, nullable=True)  # "Max marks" of the paper, if stated
    paper_total_source: Mapped[str | None] = mapped_column(String(16), nullable=True)  # paper | edited
    has_answer_key: Mapped[bool] = mapped_column(Boolean, default=False)
    extraction_notes: Mapped[list | None] = mapped_column(JSON, nullable=True)
    unmapped_text: Mapped[list | None] = mapped_column(JSON, nullable=True)

    # AI suggestion (never official)
    ai_total: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_max_total: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_percentage: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # strengths, weaknesses, suggestions
    ai_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Teacher review (kept apart from the AI suggestion)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_total: Mapped[float | None] = mapped_column(Float, nullable=True)
    approved_max_total: Mapped[float | None] = mapped_column(Float, nullable=True)
    approved_percentage: Mapped[float | None] = mapped_column(Float, nullable=True)
    teacher_comment: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    history: Mapped["ProcessingHistory"] = relationship(back_populates="evaluation")  # noqa: F821
    items: Mapped[list["AnswerItem"]] = relationship(back_populates="evaluation", cascade="all, delete-orphan",
                                                     order_by="AnswerItem.position")


class AnswerItem(Base):
    __tablename__ = "answer_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    evaluation_id: Mapped[int] = mapped_column(ForeignKey("answer_evaluations.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    question_number: Mapped[str] = mapped_column(String(32), default="")
    question_text: Mapped[str] = mapped_column(Text, default="")
    max_marks: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_marks_source: Mapped[str] = mapped_column(String(16), default="unknown")  # paper | key | edited | unknown
    scheme_text: Mapped[str] = mapped_column(Text, default="")  # model answer as written in the key
    marking_points: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # The student's answer as first read from the sheet, and the human correction of that reading.
    answer_text: Mapped[str] = mapped_column(Text, default="")
    answer_corrected: Mapped[str | None] = mapped_column(Text, nullable=True)
    answer_pages: Mapped[list | None] = mapped_column(JSON, nullable=True)
    legibility: Mapped[str] = mapped_column(String(16), default="clear")  # clear | partial | unreadable | missing
    mapping: Mapped[str] = mapped_column(String(16), default="explicit")  # explicit | inferred | not_found | extra
    unreadable_parts: Mapped[list | None] = mapped_column(JSON, nullable=True)

    ai_marks: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_confidence: Mapped[str | None] = mapped_column(String(8), nullable=True)
    ai_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    review_reasons: Mapped[list | None] = mapped_column(JSON, nullable=True)

    teacher_marks: Mapped[float | None] = mapped_column(Float, nullable=True)
    teacher_comment: Mapped[str | None] = mapped_column(Text, nullable=True)

    evaluation: Mapped[AnswerEvaluation] = relationship(back_populates="items")
