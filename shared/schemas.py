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

from datetime import date, time
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, Field, computed_field, model_validator

SCHEMA_VERSION = "0.5.0"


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


# ---------------------------------------------------------------------------
# HSE console (0.4.0): cameras, zone rules, alerts, decisions (alert-service)
# See docs/product-vision.md, sections 5 and 7. Additions only: the models above are unchanged.
# ---------------------------------------------------------------------------
CameraStatus = Literal["online", "offline", "unknown"]
Severity = Literal["danger", "warning"]
AlertKind = Literal["missing_ppe", "forbidden_zone", "capacity", "vehicle_proximity"]
AlertStatus = Literal["new", "seen", "escalated", "confirmed", "rejected", "closed"]
Verdict = Literal["true_violation", "false_alarm"]
FalseAlarmReason = Literal["ppe_worn", "not_a_person", "outside_zone", "blurry_image", "other"]
CorrectiveAction = Literal["verbal_reminder", "task_stopped", "ppe_provided", "training", "other"]

# Alert lifecycle (product vision 5.5): allowed status changes. "confirmed" and "rejected" are set by a Decision.
ALERT_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "new": ("seen", "escalated"),
    "escalated": ("seen",),
    "seen": ("confirmed", "rejected"),
    "confirmed": ("closed",),
    "rejected": (),
    "closed": (),
}


class CameraCreate(BaseModel):
    name: str = Field(min_length=1)
    url: str = Field(min_length=1, description="RTSP / HTTP stream URL or webcam index; credentials are masked "
                                               "(***) in every response")
    site: str = Field(min_length=1)
    location: str | None = None
    enabled: bool = True
    analysis_interval_s: float = Field(default=3.0, ge=0.2, le=3600.0,
                                       description="seconds between two analyses of this camera (camera-worker)")


class Camera(CameraCreate):
    id: str
    status: CameraStatus = "unknown"
    last_frame_at: AwareDatetime | None = None


class ActiveHours(BaseModel):
    """Time window in the site's local time; end < start spans midnight (e.g. 22:00 -> 06:00)."""
    start: time
    end: time
    days: list[int] = Field(default_factory=lambda: list(range(7)), min_length=1,
                            description="0 = Monday ... 6 = Sunday")

    @model_validator(mode="after")
    def _check(self) -> "ActiveHours":
        if self.start == self.end:
            raise ValueError("active hours: start and end must differ")
        if any(d < 0 or d > 6 for d in self.days):
            raise ValueError("active hours: days must be 0 (Monday) to 6 (Sunday)")
        return self


class ZoneRuleCreate(BaseModel):
    """One zone drawn on a camera image, with the rules that apply inside it (at least one)."""
    name: str = Field(min_length=1)
    polygon: list[Point] = Field(min_length=3, description="pixels of the camera image")
    required_ppe: list[PPEItem] = Field(default_factory=list, description="e.g. ['helmet', 'vest']")
    forbidden: bool = False
    max_persons: int | None = Field(default=None, ge=1)
    min_vehicle_distance_m: float | None = Field(default=None, gt=0.0)
    active_hours: ActiveHours | None = Field(default=None, description="null = always active")
    enabled: bool = True

    @model_validator(mode="after")
    def _at_least_one_rule(self) -> "ZoneRuleCreate":
        if not (self.required_ppe or self.forbidden or self.max_persons or self.min_vehicle_distance_m):
            raise ValueError(f"zone '{self.name}': set at least one of required_ppe, forbidden, max_persons, "
                             "min_vehicle_distance_m")
        return self


class ZoneRule(ZoneRuleCreate):
    id: str
    camera_id: str


class Decision(BaseModel):
    """A manager's verdict on an alert. A true violation records the corrective action, a false alarm its reason."""
    verdict: Verdict
    reason: FalseAlarmReason | None = None
    action: CorrectiveAction | None = None
    comment: str | None = None
    by: str = Field(min_length=1, description="user who decided")
    at: AwareDatetime

    @model_validator(mode="after")
    def _check(self) -> "Decision":
        if self.verdict == "true_violation" and self.action is None:
            raise ValueError("a true violation needs the corrective action")
        if self.verdict == "false_alarm" and self.reason is None:
            raise ValueError("a false alarm needs a reason")
        return self


class Alert(BaseModel):
    """A violation seen on k of the last n analyses of a camera (k-of-n confirmation, default 3 of 5)."""
    id: str
    camera_id: str
    rule_id: str
    kind: AlertKind
    severity: Severity
    status: AlertStatus = "new"
    person_track_id: int | None = None
    missing: list[PPEItem] = Field(default_factory=list, description="kind missing_ppe: the missing items")
    detail: str = Field(default="", description="summary for the managers, in French, e.g. 'EPI manquant : casque · zone Levage'")
    first_seen: AwareDatetime = Field(description="first analysis showing the violation")
    confirmed_at: AwareDatetime = Field(description="when k of the last n analyses showed it: the alert is raised")
    last_seen: AwareDatetime
    snapshot: str = Field(description="URL of the annotated image")
    crop: str | None = Field(default=None, description="URL of the close-up on the person")
    decision: Decision | None = None

    @model_validator(mode="after")
    def _check(self) -> "Alert":
        if not (self.first_seen <= self.confirmed_at <= self.last_seen):
            raise ValueError("alert times must satisfy first_seen <= confirmed_at <= last_seen")
        if self.kind == "missing_ppe" and not self.missing:
            raise ValueError("a missing_ppe alert lists the missing items")
        if self.status in ("confirmed", "closed") and (self.decision is None or self.decision.verdict != "true_violation"):
            raise ValueError(f"status {self.status} needs a true_violation decision")
        if self.status == "rejected" and (self.decision is None or self.decision.verdict != "false_alarm"):
            raise ValueError("status rejected needs a false_alarm decision")
        return self


class Observation(BaseModel):
    """What camera-worker sends to alert-service for each analysed frame (with the image, multipart)."""
    camera_id: str
    captured_at: AwareDatetime
    analysis: AnalyzeResponse


class ZoneDayStats(BaseModel):
    """Counters of one zone rule for one day (site time zone): the denominator of the compliance rate.

    ``person_checks`` counts each person inside the zone on each analysis; ``violations`` those of them breaking a
    person rule (missing PPE, forbidden zone, vehicle too close), before k-of-n confirmation.
    """
    camera_id: str
    rule_id: str
    day: date
    analyses: int = Field(ge=0)
    person_checks: int = Field(ge=0)
    violations: int = Field(ge=0)

    @computed_field
    @property
    def compliance_rate(self) -> float | None:
        return None if not self.person_checks else round(1 - self.violations / self.person_checks, 4)


# ---------------------------------------------------------------------------
# Notifications (0.5.0): who is told about which alert, on which channel (notifier, #27)
# Additions only: the models above are unchanged.
# ---------------------------------------------------------------------------
Channel = Literal["telegram", "email"]
NotificationEvent = Literal["new", "escalated", "test", "digest"]   # digest = daily e-mail summary


class RecipientCreate(BaseModel):
    name: str = Field(min_length=1, description="shown in the audit trail when deciding from a notification")
    level: int = Field(default=1, ge=1, le=3, description="1 = site manager, 2 = HSE manager (escalation), 3 = director")
    telegram_chat_id: int | None = Field(default=None, description="given by the bot after /start")
    email: str | None = Field(default=None, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    camera_ids: list[str] = Field(default_factory=list, description="empty = every camera")
    rule_ids: list[str] = Field(default_factory=list, description="zones; empty = every zone of the cameras")
    severities: list[Severity] = Field(default_factory=lambda: ["danger", "warning"], min_length=1)
    enabled: bool = True

    @model_validator(mode="after")
    def _one_channel(self) -> "RecipientCreate":
        if self.telegram_chat_id is None and not self.email:
            raise ValueError("give at least one channel: telegram_chat_id or email")
        return self


class Recipient(RecipientCreate):
    id: str


class Notification(BaseModel):
    """One message sent (or attempted) by the notifier."""

    alert_id: str | None = Field(description="null for a test message")
    recipient_id: str
    channel: Channel
    event: NotificationEvent
    at: AwareDatetime
    ok: bool
    detail: str = Field(default="", description="error message when ok is false")
