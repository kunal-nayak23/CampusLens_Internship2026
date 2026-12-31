"""Structured outputs for the Campus Dot-Connector stages."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ROLES = ("before", "after", "view", "schematic", "reference", "other")
TYPES = ("maintenance", "hardware", "before_after", "diagram", "general")

VERDICTS = {
    "maintenance": ("resolved", "partially_resolved", "not_resolved", "cannot_determine"),
    "hardware": ("consistent", "minor_differences", "inconsistent", "cannot_determine"),
    "before_after": ("changed", "partially_changed", "unchanged", "cannot_determine"),
    "diagram": ("consistent", "minor_differences", "inconsistent", "cannot_determine"),
    "general": ("not_applicable",),
}


# ---------------- Stage 2: one image ----------------
class _Object(BaseModel):
    name: str
    location: str = Field(description="Where in the image, e.g. 'top-left', 'centre of the wall'.")
    condition: str = Field(description="Visible condition, e.g. 'cracked', 'intact', 'loose wire'. Empty if not relevant.")


class _Component(BaseModel):
    name: str = Field(description="Component type, e.g. 'resistor', 'LED', 'ESP32 module'.")
    designator: str = Field(description="Label such as R1, U2 if visible; empty otherwise.")
    value: str = Field(description="Value or marking such as 10k, 100uF if readable; empty otherwise.")
    count: int = Field(description="How many of this component are visible (0 if unknown).")


class ImageObservation(BaseModel):
    image_kind: Literal["photo", "schematic", "diagram", "screenshot", "other"]
    description: str = Field(description="2-4 sentences describing only what is visible.")
    objects: list[_Object]
    components: list[_Component] = Field(description="Electronic components (hardware photos and schematics). Empty otherwise.")
    visible_text: list[str]
    condition_issues: list[str] = Field(description="Visible damage, defects, dirt, stains, cracks, missing parts.")
    quality_issues: list[str] = Field(description="Blur, glare, darkness, cropping, angle problems that limit analysis.")
    notable_details: list[str]


# ---------------- Stages 3-4: cross-image comparison + unified conclusion ----------------
class _Point(BaseModel):
    description: str
    images: list[str] = Field(description="Image references, e.g. ['Image 1', 'Image 2'].")
    evidence: Literal["direct", "inferred"] = Field(description="direct = clearly visible; inferred = reasoning beyond what is visible.")


class _Difference(_Point):
    aspect: str = Field(description="What differs, e.g. 'wall surface', 'wiring', 'lighting'.")


class _Anomaly(BaseModel):
    description: str
    images: list[str]
    severity: Literal["low", "medium", "high"]
    needs_human_verification: bool


class _ComponentCheck(BaseModel):
    component: str
    in_schematic: Literal["present", "absent", "unclear", "not_applicable"]
    in_prototype: Literal["visible", "not_visible", "unclear"]
    status: Literal["match", "possible_mismatch", "not_verifiable"]
    notes: str


class _Connection(BaseModel):
    description: str = Field(description="How information in one image relates to another.")
    images: list[str] = Field(description="At least two image references.")
    link_type: Literal["same_object", "same_text", "continuation", "cause_effect", "reference", "contradiction", "other"]
    evidence: Literal["direct", "inferred"]


class _ElementChange(BaseModel):
    element: str = Field(description="Diagram element: block, label, wire, arrow, value, component, region.")
    status: Literal["same", "changed", "added", "removed", "unclear"]
    images: list[str]
    notes: str


class _Conclusion(BaseModel):
    statement: str
    images: list[str] = Field(description="Images whose visible content supports this conclusion.")
    evidence: Literal["direct", "inferred"]
    confidence: Literal["high", "medium", "low"]
    basis: str = Field(description="The specific visible details the conclusion rests on.")


class ComparisonModelOutput(BaseModel):
    summary: str = Field(description="3-6 sentence comparison report summary.")
    verdict: Literal["resolved", "partially_resolved", "not_resolved", "cannot_determine",
                     "consistent", "minor_differences", "inconsistent", "not_applicable",
                     "changed", "partially_changed", "unchanged"]
    verdict_explanation: str
    confidence: Literal["high", "medium", "low"]
    similarities: list[_Point]
    differences: list[_Difference]
    anomalies: list[_Anomaly]
    remaining_issues: list[str] = Field(description="Problems still visible (maintenance) or open questions.")
    component_checks: list[_ComponentCheck] = Field(description="Hardware comparisons only; empty otherwise.")
    answer_to_instructions: str = Field(description="Direct answer to the user's question/instructions. Empty if none given.")
    uncertainties: list[str] = Field(description="What limits the comparison (lighting, angle, resolution, occlusion).")
    human_verification: list[str] = Field(description="Observations a person should check physically.")
    recommendations: list[str]
    connections: list[_Connection] = Field(description="Information connected ACROSS images (same object, same text, "
                                                        "one image continuing another, cause and effect).")
    element_changes: list[_ElementChange] = Field(description="Technical-diagram comparisons only; empty otherwise.")
    conclusions: list[_Conclusion] = Field(description="2-6 evidence-based conclusions, each with its confidence.")
