import pytest

from indicators import compliance, false_alarm_reasons, field_precision, parse_points, queue, reaction_minutes


def alert(i, severity="warning", status="new", t="2026-12-21T09:00:00+00:00", camera="c1", decision=None):
    return {"id": i, "severity": severity, "status": status, "confirmed_at": t, "camera_id": camera,
            "decision": decision}


def test_queue_order():
    a = [alert("closed", status="closed"), alert("w-old", t="2026-12-21T08:00:00+00:00"),
         alert("w-new", t="2026-12-21T10:00:00+00:00"), alert("d", severity="danger"),
         alert("esc", status="escalated"), alert("seen", status="seen")]
    assert [x["id"] for x in queue(a)] == ["d", "esc", "w-new", "w-old", "seen", "closed"]


def test_compliance_groups():
    stats = [{"camera_id": "c1", "rule_id": "r1", "day": "2026-12-20", "analyses": 10, "person_checks": 20, "violations": 2},
             {"camera_id": "c1", "rule_id": "r1", "day": "2026-12-21", "analyses": 10, "person_checks": 20, "violations": 6},
             {"camera_id": "c2", "rule_id": "r2", "day": "2026-12-21", "analyses": 5, "person_checks": 0, "violations": 0}]
    by_cam = compliance(stats, "camera_id", {"c1": "Grue"})
    assert by_cam[0] == {"group": "Grue", "analyses": 20, "persons_checked": 40, "violations": 8, "compliance_rate": 0.8}
    assert by_cam[1]["compliance_rate"] is None                      # nobody checked: no rate, not 100 %
    assert [r["group"] for r in compliance(stats, "day")] == ["2026-12-20", "2026-12-21"]


def test_field_precision_and_reasons():
    fa = {"verdict": "false_alarm", "reason": "ppe_worn", "at": "2026-12-21T09:10:00+00:00"}
    tv = {"verdict": "true_violation", "action": "training", "at": "2026-12-21T09:02:00+00:00"}
    a = [alert("1", status="confirmed", decision=tv), alert("2", status="closed", decision=tv),
         alert("3", status="rejected", decision=fa, camera="c2"), alert("4", status="new")]
    rows = field_precision(a, {"c1": "Grue"})
    assert rows[0] == {"camera": "Grue", "judged": 2, "true_violations": 2, "false_alarms": 0, "field_precision": 1.0}
    assert rows[-1]["camera"] == "Toutes" and rows[-1]["field_precision"] == round(2 / 3, 4)
    assert false_alarm_reasons(a) == {"EPI bien porté": 1}
    assert reaction_minutes(a) == {"decided": 3, "mean_min": 4.7, "median_min": 2.0, "max_min": 10.0}
    assert reaction_minutes([alert("x")]) is None


def test_parse_points():
    assert parse_points("1,2; 3,4\n5,6") == [[1, 2], [3, 4], [5, 6]]
    with pytest.raises(ValueError, match="au moins 3"):
        parse_points("1,2; 3,4")
    with pytest.raises(ValueError, match="x,y"):
        parse_points("1,2; 3; 5,6")
