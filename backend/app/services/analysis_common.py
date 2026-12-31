"""Helpers shared by the Digest and Dot-Connector pipelines."""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from pydantic import BaseModel

from app.core.config import Settings
from app.core.errors import AppError
from app.models import ProcessingHistory
from app.services.image_service import PreparedImage, prepare_for_model

NOT_FOUND = {"", "null", "none", "n/a", "na", "not visible", "not found", "not available", "unknown",
             "not mentioned", "not specified", "not stated", "-", "—"}


def json_schema(model: type[BaseModel]) -> dict:
    """JSON Schema for Gemini structured output, without 'title'/'default' noise."""
    return strip_schema_noise(model.model_json_schema())


_NAME_MAPS = ("properties", "$defs", "definitions", "patternProperties")


def strip_schema_noise(node: Any, names: bool = False) -> Any:
    """Drop the schema KEYWORDS 'title' and 'default', but never a field that happens to be
    called "title" or "default": inside `properties` (and `$defs`) the keys are field names.
    (Removing them made Gemini reject the digest schema: "required field 'title' not defined".)"""
    if isinstance(node, dict):
        if names:
            return {k: strip_schema_noise(v) for k, v in node.items()}
        return {k: strip_schema_noise(v, names=k in _NAME_MAPS)
                for k, v in node.items() if k not in ("title", "default")}
    if isinstance(node, list):
        return [strip_schema_noise(v) for v in node]
    return node


def load_images(settings: Settings, history: ProcessingHistory) -> list[PreparedImage]:
    """Reload a submission's stored images and prepare them for the model (EXIF stripped, resized)."""
    out = []
    for u in history.uploads:
        path = settings.upload_path / u.stored_filename
        if not path.is_file():
            raise AppError(410, "image_missing", f"A stored image of this record ('{u.original_filename}') is missing.")
        out.append(prepare_for_model(path.read_bytes(), u.original_filename))
    return out


def clean(value: Any, max_len: int = 2000) -> str | None:
    """'' / 'not visible' / None -> None; otherwise a trimmed string."""
    if value is None:
        return None
    s = " ".join(str(value).split()) if not isinstance(value, str) or "\n" not in value else str(value).strip()
    if s.strip().lower().strip(".") in NOT_FOUND:
        return None
    return s[:max_len]


def str_list(value: Any, limit: int = 30, max_len: int = 600) -> list[str]:
    if not isinstance(value, list):
        return []
    out = []
    for v in value:
        c = clean(v, max_len)
        if c:
            out.append(c)
        if len(out) >= limit:
            break
    return out


def iso_date(value: Any) -> str | None:
    c = clean(value, 20)
    if not c:
        return None
    try:
        return date.fromisoformat(c[:10]).isoformat()
    except ValueError:
        return None


_TOKEN = re.compile(r"[0-9]+|[^\W\d_]{3,}", re.UNICODE)
_ISO_DATE_RE = re.compile(r"^\s*(\d{4})-(\d{2})-(\d{2})\s*$")
_MONTHS = {
    1: ("jan", "january"), 2: ("feb", "february"), 3: ("mar", "march"), 4: ("apr", "april"),
    5: ("may",), 6: ("jun", "june"), 7: ("jul", "july"), 8: ("aug", "august"),
    9: ("sep", "sept", "september"), 10: ("oct", "october"), 11: ("nov", "november"), 12: ("dec", "december"),
}


def _tokens(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN.findall(text or "")]


def _date_grounded(val: str, source: str) -> bool:
    """Match an ISO date (YYYY-MM-DD) against numeric or spelled-out dates in `source`."""
    m = _ISO_DATE_RE.match(val)
    if not m:
        return False
    yr, mo, day = m.group(1), int(m.group(2)), int(m.group(3))
    if not (1 <= mo <= 12 and 1 <= day <= 31):
        return False
    src_tokens = set(_tokens(source))
    num_tokens = {t.lstrip("0") or "0" for t in src_tokens if t.isdigit()}
    has_day = str(day) in num_tokens
    has_year = yr in src_tokens or yr[-2:] in num_tokens
    has_month = str(mo) in num_tokens or any(mn in src_tokens for mn in _MONTHS[mo])
    return has_day and has_month and (has_year or yr not in val)


def grounded_in(value: str | None, source: str) -> bool:
    """True when a value extracted by the model is supported by the extracted text: every
    number in it appears in the text, and most of its words do. Used to flag notice fields
    and dates the model may have inferred or invented instead of reading."""
    if not value:
        return True
    if _date_grounded(value, source):
        return True
    toks = _tokens(value)
    if not toks:
        return True
    src = set(_tokens(source))
    nums = [t for t in toks if t.isdigit()]
    words = [t for t in toks if not t.isdigit()]
    if any(n not in src and n.lstrip("0") not in {s.lstrip("0") for s in src if s.isdigit()} for n in nums):
        return False
    if words:
        hit = sum(1 for w in words if w in src)
        return hit / len(words) >= 0.6
    return True
