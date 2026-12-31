"""Deterministic marks arithmetic. The AI only suggests a number per question; clamping, rounding, totals and
percentages are computed here, the same way every time."""
from __future__ import annotations

import re

STEP = 0.5          # AI suggestions are rounded to half marks
TEACHER_STEP = 0.25  # teachers may give quarter marks
MAX_PLAUSIBLE = 1000.0

_NUM = re.compile(r"(\d+(?:\.\d+)?)")


def parse_marks(value) -> float | None:
    """'5', '[5]', '5 marks', '(2.5)', 'Max. Marks: 50' -> number; '' / no number -> None."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        v = float(value)
    else:
        s = str(value).replace("½", ".5")
        m = _NUM.search(s)
        if not m:
            return None
        v = float(m.group(1))
    return v if 0 < v <= MAX_PLAUSIBLE else None


def round_to(value: float, step: float) -> float:
    return round(round(value / step) * step, 2)


def clamp_suggestion(value: float | None, max_marks: float | None) -> tuple[float | None, bool]:
    """Returns (marks, changed): limited to 0..max and rounded to half marks."""
    if value is None or max_marks is None:
        return None, False
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None, True
    if v != v:  # NaN
        return None, True
    out = round_to(min(max(v, 0.0), max_marks), STEP)
    if out > max_marks:  # max that is not a multiple of the step
        out = round(max_marks, 2)
    return out, abs(out - v) > 1e-9


def check_teacher_marks(value: float, max_marks: float | None, label: str) -> float:
    from app.core.errors import AppError

    if max_marks is None:
        raise AppError(422, "max_marks_missing", f"Set the maximum marks of question {label} first.")
    if value < 0 or value > max_marks:
        raise AppError(422, "marks_out_of_range", f"Marks for question {label} must be between 0 and {max_marks:g}.")
    if abs(round_to(value, TEACHER_STEP) - value) > 1e-9:
        raise AppError(422, "marks_step", f"Marks for question {label} must be in steps of {TEACHER_STEP:g}.")
    return round(value, 2)


def totals(values: list[float | None], maxima: list[float | None], paper_total: float | None) -> dict:
    """Sum the given marks. The percentage uses the paper's stated total when there is one (papers with
    'attempt any N' questions), otherwise the sum of the questions' maximum marks."""
    given = [v for v in values if v is not None]
    total = round(sum(given), 2) if given else None
    max_sum = round(sum(m for m in maxima if m is not None), 2) or None
    denominator = paper_total or max_sum
    pct = round(total / denominator * 100, 1) if (total is not None and denominator) else None
    return {"total": total, "max_total": denominator, "percentage": pct,
            "over_total": bool(total is not None and denominator and total > denominator + 1e-9),
            "complete": len(given) == len(values) and all(m is not None for m in maxima)}


def norm_number(value: str) -> str:
    """'Q.2 (a)' / 'Question 2a' / '2(a)' -> '2a' so answers can be matched to questions."""
    s = (value or "").lower()
    s = re.sub(r"\b(question|ques|que|q|no|number)\b\.?", " ", s)
    s = re.sub(r"[^0-9a-z]+", "", s)
    return s.lstrip("q") or (value or "").strip().lower()
