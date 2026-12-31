from datetime import date, datetime

from pydantic import BaseModel, Field


class DocumentPublic(BaseModel):
    """What students may see about an official document (no file path, no internal errors)."""

    id: int
    title: str
    category: str
    department: str | None
    description: str | None
    source_url: str | None
    version: int
    effective_date: date | None
    expiry_date: date | None
    verified_at: datetime | None
    page_count: int | None
    chunk_count: int
    original_filename: str


class DocumentAdmin(DocumentPublic):
    status: str
    verification_status: str
    is_current: bool
    group_id: str | None
    mime_type: str
    size_bytes: int
    error: str | None
    extraction_method: str | None
    created_at: datetime
    updated_at: datetime | None
    ingested_at: datetime | None
    is_official: bool
    is_expired: bool
    lifecycle_state: str = "pending_verification"
    uploaded_by_email: str | None = None
    verified_by_email: str | None = None


class VerificationOut(BaseModel):
    id: int
    action: str
    note: str
    actor_email: str
    created_at: datetime


class ChunkOut(BaseModel):
    id: int
    chunk_index: int
    page: int | None
    section: str | None = None
    text: str


class DocumentDetail(DocumentAdmin):
    versions: list[DocumentAdmin]
    history: list[VerificationOut]
    chunks: list[ChunkOut]
    total_chunks: int


class SearchHitOut(BaseModel):
    document_id: int
    title: str
    version: int
    department: str | None
    category: str
    page: int | None
    section: str | None = None
    source_url: str | None = None
    excerpt: str
    score: float
    retrieval_mode: str = "hybrid"
    verification_status: str
    is_official: bool


class SearchOut(BaseModel):
    query: str
    official_only: bool
    hits: list[SearchHitOut]


class KnowledgeStats(BaseModel):
    documents: int
    verified: int
    pending: int
    rejected: int
    superseded: int
    expired: int = 0
    failed: int = 0
    chunks: int
    vectors: int | None
    embedding_provider: str


class VerifyIn(BaseModel):
    note: str = Field("", max_length=2000)


class DocumentPatch(BaseModel):
    title: str | None = Field(None, min_length=2, max_length=255)
    category: str | None = Field(None, max_length=64)
    department: str | None = Field(None, max_length=128)
    description: str | None = Field(None, max_length=2000)
    source_url: str | None = Field(None, max_length=512)
    effective_date: date | None = None
    expiry_date: date | None = None
