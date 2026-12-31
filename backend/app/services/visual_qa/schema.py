"""The JSON structure Gemini must follow, plus tolerant parsing of its reply."""
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.qa import AnswerPayload


class VisualAnswerSchema(BaseModel):
    """Used only to generate the JSON schema sent to Gemini (all fields required)."""

    answer: str = Field(description="The reply to the user's question, in plain language.")
    image_quality: Literal["clear", "partly_unclear", "unclear"]
    confidence: Literal["high", "medium", "low"]
    visible_text: list[str] = Field(description="Text actually readable in the photo, one item per line.")
    observations: list[str] = Field(description="3 to 8 short items about what is visible.")
    uncertainties: list[str] = Field(description="Things that cannot be determined from this photo.")
    needs_campus_knowledge: bool = Field(description="True if official campus information is needed but not available.")
    campus_knowledge_topics: list[str] = Field(description="Short names of the missing official information.")
    follow_up_suggestions: list[str] = Field(description="Up to 3 short follow-up questions.")
    sources_used: list[str] = Field(description="IDs like S1, S2 of the official passages the answer relies on. Empty if none.")
    conflicts: list[str] = Field(description="Contradictions between official passages (name both sources). Empty if none.")


class QueryPlanSchema(BaseModel):
    """First, cheap pass: what should the campus knowledge base be searched for?"""

    visible_text_summary: str = Field(description="Key text readable in the photo(s), max 60 words. Empty if none.")
    search_query: str = Field(description="A short search query (max 25 words) for official campus documents that "
                                          "would help answer the user's question about these photo(s).")


class QueryRewriteSchema(BaseModel):
    """Rewrite a conversational follow-up into a standalone search query."""

    standalone_query: str = Field(description="Standalone search query (max 25 words) incorporating the topic from "
                                              "conversation history, resolving pronouns like 'it' or 'its'.")
    english_keywords: str = Field(description="English campus search terms if the question is in Hindi or Marathi. "
                                              "Empty string if the question is already in English.")


def response_schema(model=None) -> dict:
    """JSON Schema for Gemini structured output (descriptive 'title' keys removed)."""
    from app.services.analysis_common import strip_schema_noise

    model = model or VisualAnswerSchema
    return strip_schema_noise(model.model_json_schema())


def _str_list(value: Any, limit: int, max_len: int = 300) -> list[str]:
    if not isinstance(value, list):
        return []
    out = []
    for item in value:
        if isinstance(item, (str, int, float)) and str(item).strip():
            out.append(str(item).strip()[:max_len])
        if len(out) >= limit:
            break
    return out


def normalize_answer(data: Any) -> tuple[AnswerPayload, list[str]]:
    """Turn Gemini's JSON into an AnswerPayload. Lenient about extras and bad enums,
    strict about the one thing we cannot do without: a non-empty answer.
    Returns the payload and the source IDs (S1, S2 ...) the model said it used."""
    if not isinstance(data, dict):
        raise ValueError("model reply is not a JSON object")
    answer = data.get("answer")
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("model reply has no answer")
    confidence = data.get("confidence")
    quality = data.get("image_quality")
    return AnswerPayload(
        answer=answer.strip()[:6000],
        structured=True,
        confidence=confidence if confidence in ("high", "medium", "low") else None,
        image_quality=quality if quality in ("clear", "partly_unclear", "unclear") else None,
        visible_text=_str_list(data.get("visible_text"), 15),
        observations=_str_list(data.get("observations"), 8),
        uncertainties=_str_list(data.get("uncertainties"), 8),
        needs_campus_knowledge=bool(data.get("needs_campus_knowledge")),
        campus_knowledge_topics=_str_list(data.get("campus_knowledge_topics"), 6, 80),
        follow_up_suggestions=_str_list(data.get("follow_up_suggestions"), 3, 120),
        conflicts=_str_list(data.get("conflicts"), 5, 400),
        citations=[],
    ), _str_list(data.get("sources_used"), 10, 8)
