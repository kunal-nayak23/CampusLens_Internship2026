from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.schemas.upload import UploadOut


class HistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    module: str
    status: str
    note: str
    options: dict[str, Any] | None
    result: dict[str, Any] | None
    error: str | None
    created_at: datetime
    updated_at: datetime | None = None
    title: str | None = None
    category: str | None = None
    shared_at: datetime | None = None
    model: str | None = None
    latency_ms: int | None = None
    uploads: list[UploadOut]


class HistorySummary(BaseModel):
    """List view: no large result payload."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    module: str
    status: str
    note: str
    title: str | None = None
    category: str | None = None
    shared_at: datetime | None = None
    error: str | None
    created_at: datetime
    uploads: list[UploadOut]


class ShareIn(BaseModel):
    shared: bool


class HistoryPage(BaseModel):
    items: list[HistorySummary]
    total: int
