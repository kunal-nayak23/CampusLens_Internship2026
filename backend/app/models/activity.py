from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._common import utcnow


class AdminActivity(Base):
    """Audit log for administrative actions that are not about one document (accounts, facts, index).
    Document actions have their own trail in `document_verifications`."""

    __tablename__ = "admin_activity"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_email: Mapped[str] = mapped_column(String(255), default="system")
    action: Mapped[str] = mapped_column(String(64))   # e.g. fact.verify, user.deactivate, admin.create
    target: Mapped[str] = mapped_column(String(128))  # e.g. fact_fees:12, users:7
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
