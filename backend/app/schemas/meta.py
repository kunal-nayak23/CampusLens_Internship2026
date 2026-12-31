from datetime import datetime

from pydantic import BaseModel


class Limits(BaseModel):
    max_upload_mb: int
    max_files_per_request: int
    allowed_mime_types: list[str]


class HealthOut(BaseModel):
    status: str  # ok | degraded
    app: str
    version: str
    environment: str
    database: str  # ok | error
    gemini_configured: bool
    ai_wait_seconds: float  # how long the browser should wait for an AI answer
    gemini_model: str = ""
    campus_name: str = ""
    campus_short_name: str = ""
    campus_website: str = ""
    embedding_provider: str = ""
    max_document_mb: int = 0
    limits: Limits
    server_time: datetime


class StatsOut(BaseModel):
    submissions: int
    images: int
    documents: int
    users: int
    by_module: dict[str, int]
    by_status: dict[str, dict[str, int]] = {}
    verified_documents: int = 0
    pending_documents: int = 0
    qa_questions: int = 0
    notices_extracted: int = 0
