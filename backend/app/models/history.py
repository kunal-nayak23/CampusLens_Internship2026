from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models._common import utcnow


class ProcessingHistory(Base):
    """One user submission to one module (with one or more uploaded images)."""

    __tablename__ = "processing_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    # visual_qa | digest | dot_connector | text_extract | notes | answer_sheet
    module: Mapped[str] = mapped_column(String(32), index=True)
    # awaiting_ai: stored, not yet analysed | processing | completed | failed
    status: Mapped[str] = mapped_column(String(32), default="awaiting_ai", index=True)
    note: Mapped[str] = mapped_column(Text, default="")  # question / instructions
    options: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # filled by AI phases
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Owner. NULL only for records saved before accounts existed (see services/ownership.py).
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    client_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)  # pre-account browser id
    # Set when the owner chooses to show this record to administrators (e.g. a notice worth publishing).
    shared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    # --- added for Digest / Dot-Connector results ---
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    category: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)  # digest type / comparison type
    search_text: Mapped[str | None] = mapped_column(Text, nullable=True)  # extracted text + summary, for search
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    uploads: Mapped[list["Upload"]] = relationship(  # noqa: F821
        back_populates="history",
        cascade="all, delete-orphan",
        order_by="Upload.position",
    )
    # Answer Sheet Analysis: the evaluation built on this submission's pages (none for other modules).
    evaluation: Mapped["AnswerEvaluation | None"] = relationship(  # noqa: F821
        back_populates="history", uselist=False, passive_deletes=True,
    )
