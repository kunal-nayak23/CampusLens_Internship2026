"""Structured outputs Gemini must return for Answer Sheet Analysis. Everything is validated before use."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


# ---------- step 1: questions, marks and answer key, as written ----------
class SchemeQuestion(BaseModel):
    number: str = Field(description="Question number exactly as printed, e.g. '1', 'Q2(a)', '3 b'.")
    question_text: str = Field(description="Question text as printed on the question paper; empty if not given.")
    max_marks: str = Field(description="Marks for this question as printed, e.g. '5' or '[2]'; empty if not stated.")
    marks_source: Literal["question_paper", "answer_key", "not_stated"]
    model_answer: str = Field(description="The answer as written in the answer key; empty if the key has none.")
    marking_points: list[str] = Field(description="Marking-scheme points as written, e.g. 'Definition - 1 mark'.")


class SchemeOut(BaseModel):
    paper_title: str
    total_marks: str = Field(description="Total / maximum marks of the paper as printed; empty if not stated.")
    instructions: list[str] = Field(description="Paper instructions as printed, e.g. 'Attempt any five'.")
    questions: list[SchemeQuestion]
    notes: list[str] = Field(description="Problems reading the paper or key (cut-off, unreadable, missing pages).")


# ---------- step 2: the student's answers ----------
class StudentAnswer(BaseModel):
    question_number: str = Field(description="Number of the question this answer belongs to, as in the question list.")
    mapping: Literal["explicit", "inferred"] = Field(
        description="explicit = the student wrote the question number; inferred = matched by content or position.")
    answer_text: str = Field(description="The answer copied exactly as written. Mark unreadable words [illegible].")
    pages: list[int] = Field(description="Answer-sheet page numbers (1-based) where this answer appears.")
    legibility: Literal["clear", "partial", "unreadable"]
    unreadable_parts: list[str]


class AnswersOut(BaseModel):
    answers: list[StudentAnswer]
    unmapped_text: list[str] = Field(description="Written content that could not be matched to any question.")
    notes: list[str]


# ---------- step 3: AI-suggested marks ----------
class ItemEvaluation(BaseModel):
    question_number: str
    suggested_marks: float = Field(description="Between 0 and the maximum marks, in steps of 0.5.")
    confidence: Literal["high", "medium", "low"]
    explanation: str = Field(description="Why these marks, referring to the answer key / marking points.")
    correct_points: list[str]
    missing_concepts: list[str]
    errors: list[str] = Field(description="Factual, conceptual or calculation errors in the answer.")
    formula_notes: str = Field(description="Check of formulas and calculations; empty if none are involved.")
    partial_credit: str = Field(description="Which marking points earned partial credit; empty if not applicable.")
    needs_human_review: bool
    review_reason: str


class EvaluationOut(BaseModel):
    items: list[ItemEvaluation]
    strengths: list[str]
    weaknesses: list[str]
    suggestions: list[str] = Field(description="Concrete improvement suggestions for the student.")
    overall_comment: str
