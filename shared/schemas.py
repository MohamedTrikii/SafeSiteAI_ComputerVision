"""Pydantic v2 models shared by every SafeSiteAI service.

Conventions
-----------
* ``Box``   = ``[xmin, ymin, xmax, ymax]`` in **pixels** of the original image.
* ``score`` = detector confidence in ``[0, 1]``.
* ``Point`` = ``[x, y]`` in pixels.

Any change to this file is a contract change: update ``docs/api-contracts.md``
in the same pull request.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, model_validator

SCHEMA_VERSION = "0.3.0"


# ---------------------------------------------------------------------------
# Primitive types
# ---------------------------------------------------------------------------
def _check_box(v: list[float]) -> list[float]:
    xmin, ymin, xmax, ymax = v
    if xmin > xmax or ymin > ymax:
        raise ValueError("box must be [xmin, ymin, xmax, ymax] with xmin<=xmax and ymin<=ymax")
    return v


Box = Annotated[
    list[float],
    Field(min_length=4, max_length=4, description="[xmin, ymin, xmax, ymax] in pixels"),
    AfterValidator(_check_box),
]
Point = Annotated[list[float], Field(min_length=2, max_length=2, description="[x, y] in pixels")]
Score = Annotated[float, Field(ge=0.0, le=1.0, description="Confidence in [0, 1]")]


def foot_point(box: list[float]) -> tuple[float, float]:
    """Bottom-center of a box: where a person touches the ground."""
    xmin, _, xmax, ymax = box
    return ((xmin + xmax) / 2.0, ymax)


# ---------------------------------------------------------------------------
# Domain models
# ---------------------------------------------------------------------------
class Person(BaseModel):
    id: int
    box: Box
    score: Score
    track_id: int | None = None


PPEItem = Literal["helmet", "vest", "gloves", "goggles", "boots", "mask"]


class PPEDetection(BaseModel):
    label: Literal["PPE", "No-PPE"] = Field(description="PPE = item worn, No-PPE = item missing")
    box: Box
    score: Score
    item: PPEItem | None = Field(default=None, description="Which item the box is about; null with a 2-class model")


class PPEResult(BaseModel):
    person_id: int
    status: Literal["compliant", "non_compliant", "to_verify"]
    detections: list[PPEDetection] = Field(default_factory=list)
    missing: list[PPEItem] = Field(
        default_factory=list, description="Required items detected as missing: why the person is non_compliant")
    not_seen: list[PPEItem] = Field(
        default_factory=list, description="Required items neither seen worn nor missing: why the person is to_verify")


class Vehicle(BaseModel):
    id: int
    label: str
    box: Box
    score: Score


class Proximity(BaseModel):
    person_id: int
    vehicle_id: int
    distance_m: float = Field(ge=0.0)
    level: Literal["safe", "warning", "danger"]


class Identity(BaseModel):
    """face-id-service (innovation): who a person is, from enrolled team photos."""

    person_id: int
    name: str | None = Field(default=None, description="Enrolled name; null = unknown")
    similarity: float = Field(ge=-1.0, le=1.0, description="Cosine similarity of the best match")
    matched: bool = Field(description="similarity >= calibrated threshold")
    view: Literal["front", "left", "right", "up", "unknown"] = "unknown"
    face_box: Box | None = None


class Behavior(BaseModel):
    """behavior-service (innovation): unsafe behaviour attached to a person."""

    person_id: int | None = Field(default=None, description="null = not associated with a person")
    label: Literal["phone", "cigarette"]
    box: Box
    score: Score


class Hazard(BaseModel):
    """fire-service (innovation): fire or smoke region in the image."""

    label: Literal["fire", "smoke"]
    box: Box
    score: Score
    level: Literal["warning", "danger"]


class ZoneStatus(BaseModel):
    zone: str
    type: Literal["forbidden", "capacity"]
    count: int = Field(ge=0)
    max: int | None = None
    alert: bool


class AnalyzeResponse(BaseModel):
    image_id: str
    persons: list[Person]
    ppe: list[PPEResult]
    vehicles: list[Vehicle]
    proximity: list[Proximity]
    zones: list[ZoneStatus]
    # Innovation services: empty when the service is disabled or unreachable.
    identities: list[Identity] = Field(default_factory=list)
    behaviors: list[Behavior] = Field(default_factory=list)
    hazards: list[Hazard] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list, description="Non-fatal issues, e.g. an optional service down")
    processing_ms: float = Field(ge=0.0)


# ---------------------------------------------------------------------------
# Zone configuration (orchestrator)
# ---------------------------------------------------------------------------
class ZoneConfig(BaseModel):
    name: str
    type: Literal["forbidden", "capacity"]
    polygon: list[Point] = Field(min_length=3)
    max: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _capacity_needs_max(self) -> "ZoneConfig":
        if self.type == "capacity" and self.max is None:
            raise ValueError(f"capacity zone '{self.name}' requires 'max'")
        return self


# ---------------------------------------------------------------------------
# Per-service responses
# ---------------------------------------------------------------------------
class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str
    version: str = SCHEMA_VERSION


class PersonDetectResponse(BaseModel):
    image_id: str
    persons: list[Person]
    processing_ms: float = Field(ge=0.0)


class PPEDetectResponse(BaseModel):
    image_id: str
    ppe: list[PPEResult]
    processing_ms: float = Field(ge=0.0)


class VehicleDetectResponse(BaseModel):
    image_id: str
    vehicles: list[Vehicle]
    proximity: list[Proximity]
    processing_ms: float = Field(ge=0.0)


class FaceIdResponse(BaseModel):
    image_id: str
    identities: list[Identity]
    processing_ms: float = Field(ge=0.0)


class BehaviorDetectResponse(BaseModel):
    image_id: str
    behaviors: list[Behavior]
    processing_ms: float = Field(ge=0.0)


class FireDetectResponse(BaseModel):
    image_id: str
    hazards: list[Hazard]
    processing_ms: float = Field(ge=0.0)
