"""Structured outputs for the 3D scene analysis (Gemini Vision). Boxes use Gemini's 0-1000 normalised convention."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

REL_TYPES = ("on", "under", "above", "next_to", "inside", "attached_to", "connected_to", "in_front_of", "behind", "part_of")
STATUSES = ("added", "removed", "moved", "modified", "unchanged")


class DetectedObject(BaseModel):
    label: str = Field(description="Short noun phrase, e.g. 'wooden chair', 'ESP32 board'.")
    ymin: int = Field(description="Top edge, 0-1000 of image height.")
    xmin: int = Field(description="Left edge, 0-1000 of image width.")
    ymax: int = Field(description="Bottom edge, 0-1000 of image height.")
    xmax: int = Field(description="Right edge, 0-1000 of image width.")
    confidence: float = Field(description="0.0-1.0: how sure you are the object is there and the box is right.")
    attributes: list[str] = Field(description="Visible colour, material, state, readable text. Empty if none.")


class DetectedRelation(BaseModel):
    source: int = Field(description="Index (0-based) of the source object in this image's object list.")
    target: int = Field(description="Index (0-based) of the target object in this image's object list.")
    type: Literal["on", "under", "above", "next_to", "inside", "attached_to", "connected_to", "in_front_of", "behind", "part_of"]
    confidence: float


class ImageDetection(BaseModel):
    objects: list[DetectedObject]
    relations: list[DetectedRelation]


class MatchedEntity(BaseModel):
    label: str
    status: Literal["added", "removed", "moved", "modified", "unchanged"]
    baseline_object: str = Field(description="Object id from the BASELINE image (e.g. 'b3'); empty string if added.")
    compare_object: str = Field(description="Object id from the COMPARE image (e.g. 'c5'); empty string if removed.")
    changed_attributes: list[str] = Field(description="For 'modified': what visibly changed. Otherwise empty.")
    explanation: str = Field(description="One or two sentences naming the visible evidence.")
    confidence: float
    evidence: Literal["direct", "inferred"]


class SceneDiff(BaseModel):
    entities: list[MatchedEntity]
    caveats: list[str] = Field(description="Viewpoint, lighting, occlusion or framing issues that limit the comparison.")
