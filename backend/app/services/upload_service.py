"""Validate + persist uploaded files (images, and for the study tools also PDFs and documents) and create a
history record."""
import hashlib
import json
import logging
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models import ProcessingHistory, Upload
from app.schemas.common import HistoryStatus, Module
from app.services.image_service import MODEL_MAX_TOTAL_BYTES, prepare_for_model

logger = logging.getLogger("campuslens")

MAX_NOTE_CHARS = 2000
MAX_LABEL_CHARS = 64


async def _read_limited(file: UploadFile, max_bytes: int) -> bytes:
    chunks, total = [], 0
    while chunk := await file.read(1024 * 1024):
        total += len(chunk)
        if total > max_bytes:
            raise AppError(
                413,
                "file_too_large",
                f"'{file.filename}' is larger than the {max_bytes // (1024 * 1024)} MB limit.",
            )
        chunks.append(chunk)
    if total == 0:
        raise AppError(422, "empty_file", f"'{file.filename}' is empty.")
    return b"".join(chunks)


def _clean_name(name: str | None) -> str:
    name = Path(name or "image").name  # drop any path components
    name = re.sub(r"[^\w.\- ]", "_", name).strip() or "image"
    return name[:200]


def _parse_json_field(raw: str, field: str, expected: type):
    if not raw:
        return None
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        raise AppError(422, "invalid_field", f"'{field}' must be valid JSON.")
    if not isinstance(value, expected):
        raise AppError(422, "invalid_field", f"'{field}' has the wrong shape.")
    return value


MAX_DIGEST_IMAGES = 6


def _check_module_rules(module: Module, count: int, note: str) -> None:
    if module == Module.visual_qa:
        raise AppError(422, "use_qa_endpoint", "Visual Q&A conversations use /api/qa/ask.")
    elif module == Module.digest:
        if not 1 <= count <= MAX_DIGEST_IMAGES:
            raise AppError(422, "wrong_image_count",
                           f"Instant Campus Digest needs 1 to {MAX_DIGEST_IMAGES} images (pages of the same item).")
    elif module == Module.dot_connector:
        if count < 2:
            raise AppError(422, "wrong_image_count", "Dot-Connector needs at least two images.")
    elif module in (Module.text_extract, Module.notes, Module.answer_sheet):
        raise AppError(422, "use_tool_endpoint", "This tool has its own upload endpoint.")


async def create_submission(
    db: Session,
    settings: Settings,
    module: Module,
    files: list[UploadFile],
    note: str,
    labels_raw: str,
    options_raw: str,
    status: str = HistoryStatus.awaiting_ai.value,
    labels: list | None = None,
    options: dict | None = None,
    validate_labels=None,
    *,
    user_id: int,
) -> ProcessingHistory:
    note = (note or "").strip()
    if len(note) > MAX_NOTE_CHARS:
        raise AppError(422, "note_too_long", f"Text must be at most {MAX_NOTE_CHARS} characters.")
    if not files:
        raise AppError(422, "no_files", "Please attach at least one image.")
    if len(files) > settings.max_files_per_request:
        raise AppError(
            422, "too_many_files", f"At most {settings.max_files_per_request} images per request."
        )

    _check_module_rules(module, len(files), note)

    labels = labels if labels is not None else (_parse_json_field(labels_raw, "labels", list) or [])
    options = options if options is not None else _parse_json_field(options_raw, "options", dict)
    if validate_labels:
        validate_labels([str(labels[i]) if i < len(labels) else "" for i in range(len(files))])

    # 1) Validate + EXIF-strip everything first so a bad file never leaves partial data behind.
    prepared = []
    total_bytes = 0
    for idx, f in enumerate(files):
        data = await _read_limited(f, settings.max_upload_bytes)
        img = prepare_for_model(data, f.filename or "file")
        total_bytes += len(img.data)
        label = str(labels[idx])[:MAX_LABEL_CHARS] if idx < len(labels) else ""
        prepared.append((f, img, label))
    if total_bytes > MODEL_MAX_TOTAL_BYTES:
        raise AppError(
            413,
            "request_too_large",
            "The images together are too large to process. Use fewer or smaller images.",
        )

    # 2) Write EXIF-stripped files, then 3) commit rows (persist_submission rolls files back if the DB fails).
    return persist_submission(
        db, settings, module, [StoredFile.from_image(_clean_name(f.filename), img, label) for f, img, label in prepared],
        note=note, options=options, status=status, user_id=user_id)


@dataclass
class StoredFile:
    """One validated file ready to be written: an EXIF-stripped image, or an original document."""
    name: str
    data: bytes
    mime_type: str
    extension: str
    width: int = 0
    height: int = 0
    label: str = ""

    @classmethod
    def from_image(cls, name: str, img, label: str = "") -> "StoredFile":
        ext = ".png" if img.mime_type == "image/png" else ".jpg"
        return cls(name, img.data, img.mime_type, ext, img.width, img.height, label[:MAX_LABEL_CHARS])


def persist_submission(db: Session, settings: Settings, module: Module, files: list[StoredFile], *, note: str = "",
                       options: dict | None = None, status: str = HistoryStatus.awaiting_ai.value, user_id: int,
                       title: str | None = None) -> ProcessingHistory:
    """Write the files under server-generated names, then commit the history row and its uploads.
    If the database step fails, the files just written are removed again."""
    settings.upload_path.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    try:
        history = ProcessingHistory(module=module.value, status=status, note=note, options=options,
                                    user_id=user_id, title=title)
        for idx, f in enumerate(files):
            upload_id = str(uuid.uuid4())
            stored = f"{upload_id}{f.extension}"
            path = settings.upload_path / stored
            path.write_bytes(f.data)
            written.append(path)
            history.uploads.append(Upload(
                id=upload_id, user_id=user_id, position=idx, label=f.label, original_filename=f.name[:255],
                stored_filename=stored, mime_type=f.mime_type, size_bytes=len(f.data), width=f.width,
                height=f.height, sha256=hashlib.sha256(f.data).hexdigest()))
        db.add(history)
        db.commit()
        db.refresh(history)
        return history
    except Exception:
        db.rollback()
        for p in written:
            p.unlink(missing_ok=True)
        raise


async def read_limited(file: UploadFile, max_bytes: int) -> bytes:
    """Public alias used by the study-tool routers."""
    return await _read_limited(file, max_bytes)


clean_name = _clean_name


def delete_history(db: Session, settings: Settings, history: ProcessingHistory) -> None:
    paths = [settings.upload_path / u.stored_filename for u in history.uploads]
    db.delete(history)
    db.commit()
    for p in paths:
        try:
            p.unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not delete file %s", p)
