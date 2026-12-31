"""Campus knowledge-base documents, their chunks and their verification trail.

Trust model
-----------
* A newly uploaded document is `pending`: it is indexed (so admins can test search)
  but it is NEVER used as official evidence for student answers.
* Only `verified` + current (not superseded) + not expired documents are retrieved
  for Visual Q&A. Verification is an explicit admin action recorded in
  `document_verifications`.
* Replacing a document creates a new row in the same `group_id` with version + 1.
  The old version is kept (status `superseded`) for audit, and its vectors are
  removed from the retrieval index.
"""
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models._common import utcnow


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(64), default="general")
    original_filename: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str] = mapped_column(String(512))  # file name inside DOCUMENT_DIR (never a user path)
    mime_type: Mapped[str] = mapped_column(String(128), default="application/pdf")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # processing status: uploaded | processing | ingested | failed
    status: Mapped[str] = mapped_column(String(32), default="uploaded")
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ingested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # --- knowledge-base metadata (added in the RAG phase) ---
    department: Mapped[str | None] = mapped_column(String(128), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # pending | verified | rejected | superseded
    verification_status: Mapped[str | None] = mapped_column(String(32), nullable=True, default="pending", index=True)
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    group_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)  # all versions share it
    version: Mapped[int | None] = mapped_column(Integer, nullable=True, default=1)
    is_current: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=True)
    chunk_count: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    extraction_method: Mapped[str | None] = mapped_column(String(32), nullable=True)  # text | ocr | mixed
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=utcnow, onupdate=utcnow)

    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="DocumentChunk.chunk_index"
    )
    verifications: Mapped[list["DocumentVerification"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="DocumentVerification.id"
    )


class DocumentChunk(Base):
    """A retrievable passage. The vector lives in ChromaDB under `vector_id`; the text is
    also kept here so sources can be shown and the index can be rebuilt."""

    __tablename__ = "document_chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    chunk_index: Mapped[int] = mapped_column(Integer)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section: Mapped[str | None] = mapped_column(String(255), nullable=True)
    text: Mapped[str] = mapped_column(Text)
    vector_id: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    document: Mapped[Document] = relationship(back_populates="chunks")


class DocumentVerification(Base):
    """Audit trail: who uploaded / verified / rejected / replaced a document, and why."""

    __tablename__ = "document_verifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    action: Mapped[str] = mapped_column(String(32))  # uploaded | verified | rejected | unverified | replaced | reindexed
    note: Mapped[str] = mapped_column(Text, default="")
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    actor_email: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    document: Mapped[Document] = relationship(back_populates="verifications")
