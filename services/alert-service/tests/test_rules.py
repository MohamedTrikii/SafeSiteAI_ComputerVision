from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

from rules import inside, is_active, violations
from shared.schemas import ActiveHours, AnalyzeResponse, Person, PPEResult, Proximity, ZoneRule

TZ = ZoneInfo("Africa/Tunis")                      # UTC+1
MON_10H = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)   # Monday 10:00 local
ZONE = [[0, 0], [100, 0], [100, 100], [0, 100]]


def person(pid, x, y, track=None):                 # foot point at (x, y)
    return Person(id=pid, box=[x - 10, y - 50, x + 10, y], score=0.9, track_id=track)


def analysis(persons, ppe=(), proximity=()):
    return AnalyzeResponse(image_id="i", persons=persons, ppe=list(ppe), vehicles=[], proximity=list(proximity),
                           zones=[], processing_ms=1)


def rule(**kw):
    return ZoneRule(id="r1", camera_id="c1", name="Levage", polygon=ZONE, **kw)


def test_inside():
    assert inside((50, 50), ZONE) and inside((100, 50), ZONE)       # edge counts
    assert not inside((150, 50), ZONE)


def test_missing_ppe_only_required_items_inside_the_zone():
    a = analysis([person(1, 50, 50, track=7), person(2, 200, 50)],
                 ppe=[PPEResult(person_id=1, status="non_compliant", missing=["helmet", "gloves"]),
                      PPEResult(person_id=2, status="non_compliant", missing=["helmet"])])
    [v] = violations([rule(required_ppe=["helmet", "vest"])], a, MON_10H, TZ)
    assert (v.kind, v.missing, v.subject, v.severity) == ("missing_ppe", ("helmet",), "track:7", "warning")
    assert v.detail == "EPI manquant : casque · zone Levage"            # read by the managers: French


def test_forbidden_capacity_and_vehicle():
    a = analysis([person(1, 10, 10), person(2, 20, 20), person(3, 30, 30)],
                 proximity=[Proximity(person_id=1, vehicle_id=1, distance_m=1.5, level="danger")])
    found = violations([rule(forbidden=True, max_persons=2, min_vehicle_distance_m=3.0)], a, MON_10H, TZ)
    kinds = sorted(v.kind for v in found)
    assert kinds == ["capacity", "forbidden_zone", "forbidden_zone", "forbidden_zone", "vehicle_proximity"]
    assert {v.severity for v in found if v.kind != "capacity"} == {"danger"}
    details = {v.kind: v.detail for v in found}
    assert details["forbidden_zone"] == "personne en zone interdite · zone Levage"
    assert details["vehicle_proximity"] == "engin à 1,5 m (minimum 3 m) · zone Levage"
    assert details["capacity"] == "3 personnes dans la zone Levage (maximum 2)"


def test_active_hours_local_time_and_midnight():
    day = ActiveHours(start=time(7), end=time(18), days=[0, 1, 2, 3, 4])
    assert is_active(day, MON_10H, TZ)
    assert not is_active(day, datetime(2026, 12, 21, 17, 30, tzinfo=timezone.utc), TZ)   # 18:30 local
    assert not is_active(day, datetime(2026, 12, 26, 9, tzinfo=timezone.utc), TZ)        # Saturday
    night = ActiveHours(start=time(22), end=time(6), days=[4])                           # Friday night
    assert is_active(night, datetime(2026, 12, 26, 2, tzinfo=timezone.utc), TZ)          # Sat 03:00 local
    assert not is_active(night, datetime(2026, 12, 27, 2, tzinfo=timezone.utc), TZ)      # Sun 03:00 local


def test_inactive_or_disabled_rule_gives_nothing():
    a = analysis([person(1, 50, 50)])
    off_hours = ActiveHours(start=time(20), end=time(22))
    assert violations([rule(forbidden=True, active_hours=off_hours)], a, MON_10H, TZ) == []
    assert violations([rule(forbidden=True, enabled=False)], a, MON_10H, TZ) == []
