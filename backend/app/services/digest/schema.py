"""Structured output for Instant Campus Digest.

The model fills `DigestModelOutput` (all fields required, empty string / list when not
visible - this keeps the schema simple for structured output). `normalize()` turns it into
the validated `DigestResult` stored in the database: "" becomes null, dates are checked,
and every notice field / date is checked against the extracted text."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.services.analysis_common import clean, grounded_in, iso_date, str_list

CATEGORIES = ("whiteboard", "notice", "poster", "document", "other")


class _Section(BaseModel):
    heading: str
    points: list[str]


class _Concept(BaseModel):
    term: str
    explanation: str = Field(description="Simple explanation for a first-year student.")


class _Formula(BaseModel):
    as_written: str = Field(description="Exactly as written on the board, character for character.")
    latex: str = Field(description="The same expression in LaTeX, without changing its meaning.")
    meaning: str = Field(description="What the expression means. Empty if not explained in the image.")


class _Date(BaseModel):
    label: str = Field(description="What the date is for, e.g. 'Registration deadline'.")
    value_as_written: str = Field(description="The date exactly as written in the image.")
    iso_date: str = Field(description="YYYY-MM-DD if the full date (with year) is written; otherwise empty.")


class _Notice(BaseModel):
    notice_title: str
    department: str
    event_name: str
    event_date: str
    registration_deadline: str
    eligibility: str
    location: str
    contact: str
    fees: str
    reference_number: str


class DigestModelOutput(BaseModel):
    detected_category: Literal["whiteboard", "notice", "poster", "document", "other"]
    languages: list[str] = Field(description="Languages of the text, e.g. English, Hindi, Marathi.")
    legibility: Literal["clear", "partly_unclear", "unclear"]
    title: str = Field(description="A short title for this digest.")
    extracted_text: str = Field(description="ALL readable text, verbatim, in reading order, preserving line breaks "
                                            "and the original script. Mark unreadable parts as [illegible].")
    summary: str = Field(description="3-6 sentence summary.")
    sections: list[_Section] = Field(description="Content organised under headings (study notes for whiteboards).")
    key_concepts: list[_Concept]
    formulas: list[_Formula]
    simple_explanation: str = Field(description="Plain-language explanation of the difficult parts. Empty for notices.")
    notice: _Notice = Field(description="Notice fields. Empty string for every field that is not visibly stated.")
    important_instructions: list[str]
    dates: list[_Date]
    action_items: list[str] = Field(description="What the reader needs to do, only if stated in the image.")
    uncertain_readings: list[str] = Field(description="Words, numbers or symbols you could not read with certainty.")


class Section(BaseModel):
    heading: str
    points: list[str]


class Concept(BaseModel):
    term: str
    explanation: str


class Formula(BaseModel):
    as_written: str
    latex: str | None = None
    meaning: str | None = None


class DigestDate(BaseModel):
    label: str
    value_as_written: str
    iso_date: str | None = None
    verified_in_text: bool = True


class NoticeFields(BaseModel):
    notice_title: str | None = None
    department: str | None = None
    event_name: str | None = None
    event_date: str | None = None
    registration_deadline: str | None = None
    eligibility: str | None = None
    location: str | None = None
    contact: str | None = None
    fees: str | None = None
    reference_number: str | None = None


class DigestResult(BaseModel):
    """Validated result stored in processing_history.result."""

    kind: Literal["digest"] = "digest"
    requested_category: str
    detected_category: str
    languages: list[str] = []
    legibility: str | None = None
    title: str
    extracted_text: str
    summary: str
    sections: list[Section] = []
    key_concepts: list[Concept] = []
    formulas: list[Formula] = []
    simple_explanation: str | None = None
    notice: NoticeFields | None = None
    important_instructions: list[str] = []
    dates: list[DigestDate] = []
    action_items: list[str] = []
    uncertain_readings: list[str] = []
    # fields whose value could not be found in the extracted text (possible inference - check the image)
    unverified_fields: list[str] = []
    page_count: int = 1
    disclaimer: str = ("AI-extracted from the image. Check important details (dates, deadlines, eligibility) "
                       "against the original notice; this is not verified official information.")


def normalize(data: Any, requested: str, page_count: int) -> DigestResult:
    if not isinstance(data, dict):
        raise ValueError("model reply is not a JSON object")
    text = (data.get("extracted_text") or "").strip()
    summary = clean(data.get("summary"), 4000)
    if not text and not summary:
        raise ValueError("model reply has neither text nor summary")
    detected = data.get("detected_category") if data.get("detected_category") in CATEGORIES else "other"

    raw_notice = data.get("notice") if isinstance(data.get("notice"), dict) else {}
    notice = NoticeFields(**{k: clean(raw_notice.get(k), 1500) for k in NoticeFields.model_fields})
    unverified = [k for k, v in notice.model_dump().items() if v and not grounded_in(v, text)]

    dates = []
    for d in data.get("dates") or []:
        if not isinstance(d, dict):
            continue
        written = clean(d.get("value_as_written"), 120)
        if not written:
            continue
        ok = grounded_in(written, text)
        dates.append(DigestDate(label=clean(d.get("label"), 120) or "Date", value_as_written=written,
                                iso_date=iso_date(d.get("iso_date")), verified_in_text=ok))
        if not ok:
            unverified.append(f"date: {written}")

    sections = []
    for s in data.get("sections") or []:
        if isinstance(s, dict) and (clean(s.get("heading")) or str_list(s.get("points"))):
            sections.append(Section(heading=clean(s.get("heading"), 200) or "Notes", points=str_list(s.get("points"), 40)))
    concepts = [Concept(term=clean(c.get("term"), 200), explanation=clean(c.get("explanation"), 1000) or "")
                for c in data.get("key_concepts") or [] if isinstance(c, dict) and clean(c.get("term"))]
    formulas = [Formula(as_written=clean(f.get("as_written"), 500), latex=clean(f.get("latex"), 500),
                        meaning=clean(f.get("meaning"), 800))
                for f in data.get("formulas") or [] if isinstance(f, dict) and clean(f.get("as_written"))]

    has_notice = any(notice.model_dump().values())
    return DigestResult(
        requested_category=requested, detected_category=detected,
        languages=str_list(data.get("languages"), 5, 40),
        legibility=data.get("legibility") if data.get("legibility") in ("clear", "partly_unclear", "unclear") else None,
        title=clean(data.get("title"), 200) or notice.notice_title or "Untitled digest",
        extracted_text=text[:20000], summary=summary or "",
        sections=sections[:20], key_concepts=concepts[:20], formulas=formulas[:30],
        simple_explanation=clean(data.get("simple_explanation"), 3000),
        notice=notice if has_notice else None,
        important_instructions=str_list(data.get("important_instructions"), 20),
        dates=dates[:20], action_items=str_list(data.get("action_items"), 15),
        uncertain_readings=str_list(data.get("uncertain_readings"), 20, 200),
        unverified_fields=unverified, page_count=page_count,
    )
