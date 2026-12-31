"""Turn uploaded files into page images (and keep documents as they are).

Images go through the existing image_service checks (content-based type check, pixel limits, EXIF/GPS removal,
resizing). PDF pages are rendered with PyMuPDF (already used for campus documents) and then treated like photos.
"""
from __future__ import annotations

from fastapi import UploadFile

from app.core.config import Settings
from app.core.errors import AppError
from app.services.image_service import MODEL_MAX_TOTAL_BYTES, prepare_for_model
from app.services.knowledge.extract import KINDS, detect_kind
from app.services.upload_service import StoredFile, clean_name, read_limited

RENDER_DPI = 150


def is_pdf(data: bytes) -> bool:
    return data[:5] == b"%PDF-"


def render_pdf(data: bytes, filename: str, max_pages: int) -> list[bytes]:
    """PNG bytes of each page. Encrypted, broken and over-long PDFs are refused with a clear message."""
    import pymupdf as fitz

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception:
        raise AppError(422, "corrupted_document", f"'{filename}' could not be opened as a PDF (it may be damaged).")
    try:
        if doc.needs_pass or doc.is_encrypted:
            raise AppError(422, "encrypted_document", f"'{filename}' is password-protected. Upload an unprotected copy.")
        if doc.page_count == 0:
            raise AppError(422, "empty_document", f"'{filename}' has no pages.")
        if doc.page_count > max_pages:
            raise AppError(422, "too_many_pages",
                           f"'{filename}' has {doc.page_count} pages; at most {max_pages} pages can be read here.")
        return [doc.load_page(i).get_pixmap(dpi=RENDER_DPI).tobytes("png") for i in range(doc.page_count)]
    finally:
        doc.close()


async def collect_pages(files: list[UploadFile], settings: Settings, *, label: str = "", max_pages: int,
                        start_page: int = 0) -> list[StoredFile]:
    """Images and PDFs -> prepared page images, in upload order. Raises if there are more than `max_pages`."""
    pages: list[StoredFile] = []
    for f in files:
        data = await read_limited(f, max(settings.max_upload_bytes, settings.max_document_bytes))
        name = clean_name(f.filename)
        if is_pdf(data):
            if len(data) > settings.max_document_bytes:
                raise AppError(413, "file_too_large", f"'{name}' is larger than the {settings.max_document_mb} MB limit.")
            rendered = render_pdf(data, name, max_pages - len(pages))
            for i, png in enumerate(rendered, start=1):
                img = prepare_for_model(png, f"{name} page {i}")
                pages.append(StoredFile.from_image(f"{name} (page {i})", img, label))
        else:
            if len(data) > settings.max_upload_bytes:
                raise AppError(413, "file_too_large", f"'{name}' is larger than the {settings.max_upload_mb} MB limit.")
            pages.append(StoredFile.from_image(name, prepare_for_model(data, name), label))
        if len(pages) > max_pages:
            raise AppError(422, "too_many_pages", f"At most {max_pages} pages can be read here.")
    return pages


def check_request_size(pages: list[StoredFile], what: str) -> None:
    """Gemini accepts about 20 MB of inline images per request; refuse early with a clear message."""
    if sum(len(p.data) for p in pages) > MODEL_MAX_TOTAL_BYTES:
        raise AppError(413, "request_too_large",
                       f"The {what} pages together are too large to read in one go. Use fewer or smaller pages.")


async def collect_document(file: UploadFile, settings: Settings) -> StoredFile:
    """A text document (PDF, DOCX, XLSX, TXT, Markdown, CSV) kept byte for byte. The type comes from the content."""
    data = await read_limited(file, settings.max_document_bytes)
    name = clean_name(file.filename)
    kind = detect_kind(data, name)
    mime, ext = KINDS[kind]
    return StoredFile(name, data, mime, ext, label=f"document:{kind}")
