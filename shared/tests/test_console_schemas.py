"""Contracts 0.4.0 and 0.5.0: HSE console models (Camera, ZoneRule, Alert, Decision, Observation, Recipient).

    py -m pytest shared/tests -q        (from the repository root)
"""

from datetime import datetime, time, timedelta, timezone

import pytest
from pydantic import ValidationError

from shared.schemas import (
    ALERT_TRANSITIONS,
    SCHEMA_VERSION,
    ActiveHours,
    Alert,
    AnalyzeResponse,
    Camera,
    CameraCreate,
    Decision,
    Notification,
    Observation,
    RecipientCreate,
    ZoneRule,
    ZoneRuleCreate,
)

T0 = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)
SQUARE = [[0, 0], [100, 0], [100, 100]]


def decision(verdict="true_violation", **kw):
    base = {"verdict": verdict, "by": "chef.chantier", "at": T0 + timedelta(minutes=2)}
    base.update({"action": "verbal_reminder"} if verdict == "true_violation" else {"reason": "ppe_worn"})
    return Decision(**{**base, **kw})


def alert(**kw):
    base = dict(id="a1", camera_id="cam-1", rule_id="r1", kind="missing_ppe", severity="warning", missing=["helmet"],
                first_seen=T0, confirmed_at=T0 + timedelta(seconds=3), last_seen=T0 + timedelta(seconds=5),
                snapshot="/v1/alerts/a1/snapshot.jpg")
    return Alert(**{**base, **kw})


def test_version():
    assert SCHEMA_VERSION == "0.5.0"


def test_camera_defaults():
    cam = Camera(id="cam-1", name="Grue nord", url="rtsp://***@10.0.0.5/stream1", site="Chantier A")
    assert cam.enabled and cam.status == "unknown" and cam.last_frame_at is None
    with pytest.raises(ValidationError):
        CameraCreate(name="", url="rtsp://x", site="A")


def test_zone_rule_needs_a_rule():
    with pytest.raises(ValidationError, match="at least one"):
        ZoneRuleCreate(name="Vide", polygon=SQUARE)
    assert ZoneRuleCreate(name="Levage", polygon=SQUARE, required_ppe=["helmet"]).forbidden is False
    assert ZoneRule(id="r1", camera_id="cam-1", name="Nacelle", polygon=SQUARE, max_persons=2).max_persons == 2


def test_zone_rule_values():
    with pytest.raises(ValidationError):
        ZoneRuleCreate(name="x", polygon=SQUARE[:2], forbidden=True)          # polygon < 3 points
    with pytest.raises(ValidationError):
        ZoneRuleCreate(name="x", polygon=SQUARE, required_ppe=["hat"])        # unknown item
    with pytest.raises(ValidationError):
        ZoneRuleCreate(name="x", polygon=SQUARE, min_vehicle_distance_m=0)    # must be > 0


def test_active_hours():
    night = ActiveHours(start=time(22), end=time(6))                          # spans midnight: allowed
    assert night.days == list(range(7))
    with pytest.raises(ValidationError):
        ActiveHours(start=time(7), end=time(7))
    with pytest.raises(ValidationError):
        ActiveHours(start=time(7), end=time(18), days=[7])


def test_decision_needs_action_or_reason():
    assert decision().action == "verbal_reminder"
    assert decision("false_alarm").reason == "ppe_worn"
    with pytest.raises(ValidationError, match="corrective action"):
        Decision(verdict="true_violation", by="x", at=T0)
    with pytest.raises(ValidationError, match="reason"):
        Decision(verdict="false_alarm", by="x", at=T0)
    with pytest.raises(ValidationError):
        Decision(verdict="true_violation", action="training", by="x", at=datetime(2026, 12, 21, 9))  # naive time


def test_alert_times_and_missing():
    assert alert().status == "new"
    with pytest.raises(ValidationError, match="first_seen <= confirmed_at <= last_seen"):
        alert(confirmed_at=T0 - timedelta(seconds=1))
    with pytest.raises(ValidationError, match="missing items"):
        alert(missing=[])
    assert alert(kind="forbidden_zone", severity="danger", missing=[]).missing == []


def test_alert_status_matches_decision():
    assert alert(status="confirmed", decision=decision()).decision.verdict == "true_violation"
    assert alert(status="rejected", decision=decision("false_alarm")).status == "rejected"
    with pytest.raises(ValidationError):
        alert(status="confirmed")
    with pytest.raises(ValidationError):
        alert(status="rejected", decision=decision())


def test_transitions_cover_every_status():
    statuses = {"new", "seen", "escalated", "confirmed", "rejected", "closed"}
    assert set(ALERT_TRANSITIONS) == statuses
    assert all(set(v) <= statuses for v in ALERT_TRANSITIONS.values())
    assert ALERT_TRANSITIONS["rejected"] == () and ALERT_TRANSITIONS["closed"] == ()


def test_observation_wraps_analyze_response():
    analysis = AnalyzeResponse(image_id="img", persons=[], ppe=[], vehicles=[], proximity=[], zones=[], processing_ms=1)
    obs = Observation(camera_id="cam-1", captured_at=T0, analysis=analysis)
    assert Observation.model_validate_json(obs.model_dump_json()) == obs


def test_doc_examples_match_the_models():
    """Every JSON example of the alert-service and notifier sections of docs/api-contracts.md is valid."""
    import json
    import re
    from pathlib import Path

    from shared import schemas

    doc = (Path(__file__).resolve().parents[2] / "docs" / "api-contracts.md").read_text(encoding="utf-8")
    section = doc[doc.index("## alert-service"):doc.index("## Model reference")]
    blocks = re.findall(r"```json\n(.*?)```", section, re.S)
    models = ["CameraCreate", "Camera", "ZoneRuleCreate", "Alert", "Decision", "Decision", "RecipientCreate"]
    assert len(blocks) == len(models)
    for block, name in zip(blocks, models):
        getattr(schemas, name).model_validate(json.loads(block))


def test_camera_analysis_interval():
    assert CameraCreate(name="c", url="rtsp://x", site="A").analysis_interval_s == 3.0
    with pytest.raises(ValidationError):
        CameraCreate(name="c", url="rtsp://x", site="A", analysis_interval_s=0.1)


def test_zone_day_stats_compliance():
    from datetime import date

    from shared.schemas import ZoneDayStats
    s = ZoneDayStats(camera_id="c", rule_id="r", day=date(2026, 12, 21), analyses=10, person_checks=40, violations=6)
    assert s.compliance_rate == 0.85 and s.model_dump()["compliance_rate"] == 0.85
    assert ZoneDayStats(camera_id="c", rule_id="r", day=date(2026, 12, 21), analyses=3, person_checks=0,
                        violations=0).compliance_rate is None


def test_recipient_needs_a_channel():
    with pytest.raises(ValidationError, match="at least one channel"):
        RecipientCreate(name="Sami")
    with pytest.raises(ValidationError):
        RecipientCreate(name="Sami", email="pas-un-mail")
    with pytest.raises(ValidationError):
        RecipientCreate(name="Sami", telegram_chat_id=1, level=4)
    r = RecipientCreate(name="Sami", telegram_chat_id=-1001234)           # a Telegram group id is negative
    assert (r.level, r.severities, r.camera_ids) == (1, ["danger", "warning"], [])


def test_notification():
    n = Notification(alert_id=None, recipient_id="rc-1", channel="email", event="test",
                     at=datetime(2026, 12, 22, tzinfo=timezone.utc), ok=False, detail="SMTPAuthenticationError")
    assert n.detail.startswith("SMTP")
    with pytest.raises(ValidationError):
        Notification(alert_id="al-1", recipient_id="rc-1", channel="sms", event="new",
                     at=datetime(2026, 12, 22, tzinfo=timezone.utc), ok=True)
