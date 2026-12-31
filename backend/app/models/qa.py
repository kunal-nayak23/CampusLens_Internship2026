from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models._common import utcnow


class QASession(Base):
    """One Visual Q&A conversation (a photo plus follow-up questions)."""

    __tablename__ = "qa_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # uuid4
    title: Mapped[str] = mapped_column(String(120), default="")
    # Owner. NULL only for conversations saved before accounts existed (see services/ownership.py).
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    client_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)  # pre-account browser id
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, index=True)

    messages: Mapped[list["QAMessage"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="QAMessage.id"
    )


class QAMessage(Base):
    __tablename__ = "qa_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("qa_sessions.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16))  # user | assistant
    text: Mapped[str] = mapped_column(Text)
    image_id: Mapped[str | None] = mapped_column(ForeignKey("uploads.id", ondelete="SET NULL"), nullable=True)
    image_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)  # all photos of this question (image_id = first)
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # structured answer (assistant only)
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    session: Mapped[QASession] = relationship(back_populates="messages")
