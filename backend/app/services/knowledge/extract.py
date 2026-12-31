"""Safe text extraction from campus documents.

Supported (detected from content, not the file name):
  * PDF  - PyMuPDF text layer, page by page. Pages without a text layer (scans) can be
           transcribed with Gemini when OCR_SCANNED_PDFS=true and a key is configured.
  * DOCX - Office Open XML Word documents (headings, paragraphs, tables in reading order)
  * XLSX - Office Open XML Excel workbooks (each sheet's rows paired with column headers)
  * TXT / Markdown - UTF-8 (or UTF-8 with BOM / UTF-16) plain text
  * CSV  - each row becomes one "Header: value; ..." line, so a row is never split

Safety: size limit (checked by the caller), page/row limits, encrypted files rejected, no
JavaScript / embedded files are ever executed or extracted, binary files rejected.
"""
from __future__ import annotations

import csv
import io
import logging
import zipfile
from dataclasses import dataclass, field

from app.core.errors import AppError

logger = logging.getLogger("campuslens.kb")

MAX_PDF_PAGES = 300
MAX_OCR_PAGES = 15
MAX_XLSX_ROWS = 25_000
MIN_TEXT_CHARS_PER_PAGE = 25

KINDS = {
    "pdf": ("application/pdf", ".pdf"),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".docx"),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
    "text": ("text/plain", ".txt"),
    "markdown": ("text/markdown", ".md"),
    "csv": ("text/csv", ".csv"),
}

_DOCX_TYPE = "PDF, DOCX, XLSX, TXT, Markdown or CSV"


@dataclass
class PageText:
    page: int | None  # 1-based page for PDFs (or sheet index for XLSX), None for plain text
    text: str
    unit: str = "paragraphs"  # paragraphs | rows
    section: str | None = None


@dataclass
class Extraction:
    kind: str
    mime_type: str
    extension: str
    pages: list[PageText]
    page_count: int | None
    method: str = "text"  # text | ocr | mixed
    warnings: list[str] = field(default_factory=list)

    @property
    def char_count(self) -> int:
        return sum(len(p.text) for p in self.pages)


def detect_kind(data: bytes, filename: str) -> str:
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:4] in (b"PK\x03\x04", b"PK\x05\x06"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                names = set(zf.namelist())
        except zipfile.BadZipFile:
            raise AppError(422, "corrupted_document", f"'{filename}' could not be opened (corrupted archive).")
        if "word/document.xml" in names:
            return "docx"
        if "xl/workbook.xml" in names:
            return "xlsx"
        if "EncryptedPackage" in names:
            raise AppError(422, "encrypted_document", f"'{filename}' is password-protected. Upload an unprotected copy.")
        raise AppError(415, "unsupported_document_type",
                       f"'{filename}' is not a supported document. Use {_DOCX_TYPE}.")

    name = (filename or "").lower()
    head = data[:4096]
    if b"\x00" in head and not head.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise AppError(415, "unsupported_document_type",
                       f"'{filename}' is not a supported document. Use {_DOCX_TYPE}.")
    if name.endswith(".csv"):
        return "csv"
    if name.endswith((".md", ".markdown")):
        return "markdown"
    if name.endswith(".txt") or "." not in name:
        return "text"
    raise AppError(415, "unsupported_document_type",
                   f"'{filename}' is not a supported document. Use {_DOCX_TYPE}.")


def _decode(data: bytes, filename: str) -> str:
    for enc in ("utf-8-sig", "utf-16"):
        try:
            text = data.decode(enc)
            if enc == "utf-16" and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
                continue
            return text
        except UnicodeDecodeError:
            continue
    raise AppError(422, "unreadable_text", f"'{filename}' is not valid UTF-8 text.")


def _csv_rows(text: str) -> list[str]:
    reader = csv.reader(io.StringIO(text))
    rows = [r for r in reader if any(c.strip() for c in r)]
    if not rows:
        return []
    header, body = rows[0], rows[1:]
    lines = []
    for r in body:
        pairs = [f"{(header[i] if i < len(header) else f'column {i + 1}').strip()}: {c.strip()}"
                 for i, c in enumerate(r) if c.strip()]
        if pairs:
            lines.append("; ".join(pairs))
    return lines


def _extract_docx(data: bytes, filename: str) -> Extraction:
    import docx
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        doc = docx.Document(io.BytesIO(data))
    except Exception:
        raise AppError(422, "corrupted_document", f"'{filename}' could not be opened as a DOCX file.")

    blocks: list[str] = []
    for child in doc.element.body.iterchildren():
        if isinstance(child, CT_P):
            p = Paragraph(child, doc)
            txt = " ".join(p.text.split())
            if not txt:
                continue
            style_name = (p.style.name or "") if p.style else ""
            if style_name.lower().startswith("heading"):
                lvl_digits = "".join(ch for ch in style_name if ch.isdigit())
                lvl = min(4, max(1, int(lvl_digits))) if lvl_digits else 2
                blocks.append(f"{'#' * lvl} {txt}")
            else:
                blocks.append(txt)
        elif isinstance(child, CT_Tbl):
            tbl = Table(child, doc)
            rows_txt: list[str] = []
            for r_idx, row in enumerate(tbl.rows):
                cells = [" ".join(c.text.split()).replace("|", "/") for c in row.cells]
                if not any(cells):
                    continue
                rows_txt.append("| " + " | ".join(cells) + " |")
                if r_idx == 0:
                    rows_txt.append("| " + " | ".join("---" for _ in cells) + " |")
            if rows_txt:
                blocks.append("\n".join(rows_txt))

    full_text = "\n\n".join(blocks).strip()
    if not full_text:
        raise AppError(422, "empty_document", f"'{filename}' contains no readable text.")
    return Extraction("docx", *KINDS["docx"], pages=[PageText(None, full_text)], page_count=None)


def _extract_xlsx(data: bytes, filename: str) -> Extraction:
    import openpyxl

    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:
        raise AppError(422, "corrupted_document", f"'{filename}' could not be opened as an XLSX workbook.")

    pages: list[PageText] = []
    warnings: list[str] = []
    total_rows = 0
    try:
        for idx, sheet_name in enumerate(wb.sheetnames, 1):
            ws = wb[sheet_name]
            rows_iter = ws.iter_rows(values_only=True)
            header: list[str] | None = None
            lines: list[str] = []
            for row in rows_iter:
                total_rows += 1
                if total_rows > MAX_XLSX_ROWS:
                    warnings.append(f"Workbook truncated at {MAX_XLSX_ROWS} rows.")
                    break
                vals = ["" if v is None else " ".join(str(v).split()) for v in row]
                if not any(vals):
                    continue
                if header is None:
                    header = [v or f"column {i + 1}" for i, v in enumerate(vals)]
                    continue
                pairs = [
                    f"{header[i] if i < len(header) else f'column {i + 1}'}: {v}"
                    for i, v in enumerate(vals) if v
                ]
                if pairs:
                    lines.append("; ".join(pairs))
            if lines:
                pages.append(PageText(idx, "\n".join(lines), unit="rows", section=f"Sheet: {sheet_name}"))
            elif header:
                pages.append(PageText(idx, "; ".join(header), unit="rows", section=f"Sheet: {sheet_name}"))
            if total_rows > MAX_XLSX_ROWS:
                break
    finally:
        wb.close()

    if not pages:
        raise AppError(422, "empty_document", f"'{filename}' contains no readable spreadsheet rows.")
    return Extraction("xlsx", *KINDS["xlsx"], pages=pages, page_count=len(pages), warnings=warnings)


def extract(data: bytes, filename: str, ocr=None, max_ocr_pages: int = MAX_OCR_PAGES) -> Extraction:
    """`ocr` is an optional callable(png_bytes, page_number) -> str used for scanned PDF pages."""
    kind = detect_kind(data, filename)
    mime, ext = KINDS[kind]
    if kind == "pdf":
        return _extract_pdf(data, filename, ocr, max_ocr_pages=max_ocr_pages)
    if kind == "docx":
        return _extract_docx(data, filename)
    if kind == "xlsx":
        return _extract_xlsx(data, filename)
    text = _decode(data, filename)
    if kind == "csv":
        rows = _csv_rows(text)
        pages = [PageText(None, "\n".join(rows), unit="rows")] if rows else []
    else:
        pages = [PageText(None, text)] if text.strip() else []
    if not pages:
        raise AppError(422, "empty_document", f"'{filename}' contains no readable text.")
    return Extraction(kind, mime, ext, pages, None)


def _extract_pdf(data: bytes, filename: str, ocr, max_ocr_pages: int = MAX_OCR_PAGES) -> Extraction:
    import pymupdf as fitz  # PyMuPDF

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception:
        raise AppError(422, "corrupted_document", f"'{filename}' could not be opened as a PDF (it may be damaged).")
    try:
        if doc.needs_pass or doc.is_encrypted:
            raise AppError(422, "encrypted_document", f"'{filename}' is password-protected. Upload an unprotected copy.")
        count = doc.page_count
        if count == 0:
            raise AppError(422, "empty_document", f"'{filename}' has no pages.")
        if count > MAX_PDF_PAGES:
            raise AppError(422, "too_many_pages", f"'{filename}' has {count} pages; the limit is {MAX_PDF_PAGES}.")
        pages, scanned, warnings = [], [], []
        for i in range(count):
            try:
                page = doc.load_page(i)
                text = page.get_text("text") or ""
            except Exception:
                warnings.append(f"Page {i + 1} could not be read.")
                continue
            if len(text.strip()) >= MIN_TEXT_CHARS_PER_PAGE:
                pages.append(PageText(i + 1, text))
            else:
                scanned.append(i)
        ocr_used = 0
        if scanned and ocr is not None:
            for i in scanned[:max_ocr_pages]:
                try:
                    pix = doc.load_page(i).get_pixmap(dpi=150)
                    text = ocr(pix.tobytes("png"), i + 1) or ""
                except AppError as e:
                    warnings.append(f"Page {i + 1}: OCR failed ({e.code}).")
                    continue
                if text.strip():
                    pages.append(PageText(i + 1, text))
                    ocr_used += 1
            if len(scanned) > max_ocr_pages:
                warnings.append(f"Only the first {max_ocr_pages} scanned pages were transcribed.")
        elif scanned:
            warnings.append(f"{len(scanned)} page(s) have no text layer (scanned) and were skipped. "
                            "Set GEMINI_API_KEY and OCR_SCANNED_PDFS=true to transcribe them.")
        pages.sort(key=lambda p: p.page or 0)
        if not pages:
            raise AppError(422, "no_extractable_text",
                           f"No text could be extracted from '{filename}'. It looks like a scanned PDF; "
                           "configure Gemini OCR or upload a PDF with a text layer.")
        method = "ocr" if ocr_used and ocr_used == len(pages) else "mixed" if ocr_used else "text"
        return Extraction("pdf", *KINDS["pdf"], pages=pages, page_count=count, method=method, warnings=warnings)
    finally:
        doc.close()
