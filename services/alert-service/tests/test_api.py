import io
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from main import Service, create_app

T0 = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)
ZONE = [[0, 0], [400, 0], [400, 300], [0, 300]]


@pytest.fixture
def ctx(tmp_path):
    svc = Service(db=str(tmp_path / "a.db"), evidence_dir=str(tmp_path / "ev"), k=3, n=5, cooldown_s=600,
                  escalation_s={"danger": 120, "warning": 300}, tz="Africa/Tunis")
    with TestClient(create_app(svc)) as client:
        yield client, svc


def jpeg():
    buf = io.BytesIO()
    Image.new("RGB", (640, 480), (90, 90, 90)).save(buf, "JPEG")
    return buf.getvalue()


def frame(client, cam_id, i, missing=("helmet",)):
    analysis = {"image_id": f"f{i}", "persons": [{"id": 1, "box": [100, 50, 160, 250], "score": 0.9, "track_id": 7}],
                "ppe": [{"person_id": 1, "status": "non_compliant" if missing else "compliant",
                         "missing": list(missing)}],
                "vehicles": [], "proximity": [], "zones": [], "processing_ms": 5}
    obs = {"camera_id": cam_id, "captured_at": (T0 + timedelta(seconds=i)).isoformat(), "analysis": analysis}
    r = client.post("/v1/observations", files={"image": ("f.jpg", jpeg(), "image/jpeg")},
                    data={"observation": json.dumps(obs)})
    assert r.status_code == 200, r.text
    return r.json()["alerts"]


def setup(client):
    cam = client.post("/v1/cameras", json={"name": "Grue nord", "url": "rtsp://user:secret@10.0.0.5/s1",
                                           "site": "Chantier A"}).json()
    rule = client.post(f"/v1/cameras/{cam['id']}/rules",
                       json={"name": "Levage", "polygon": ZONE, "required_ppe": ["helmet", "vest"]})
    assert rule.status_code == 201, rule.text
    return cam["id"]


def test_health(ctx):
    client, _ = ctx
    assert client.get("/health").json() == {"status": "ok", "service": "alert-service", "version": "0.5.0"}


def test_camera_credentials_never_returned(ctx):
    client, svc = ctx
    cam_id = setup(client)
    assert client.get(f"/v1/cameras/{cam_id}").json()["url"] == "rtsp://***@10.0.0.5/s1"
    client.patch(f"/v1/cameras/{cam_id}", json={"url": "rtsp://***@10.0.0.5/s1", "name": "Grue sud"})
    assert svc.store.camera(cam_id).url == "rtsp://user:secret@10.0.0.5/s1"      # masked URL sent back: kept
    assert client.patch(f"/v1/cameras/{cam_id}", json={"id": "x"}).status_code == 422


def test_rule_needs_a_rule(ctx):
    client, _ = ctx
    cam_id = setup(client)
    assert client.post(f"/v1/cameras/{cam_id}/rules", json={"name": "x", "polygon": ZONE}).status_code == 422
    assert client.post("/v1/cameras/nope/rules", json={"name": "x", "polygon": ZONE, "forbidden": True}).status_code == 404


def test_alert_after_three_frames_with_evidence(ctx):
    client, _ = ctx
    cam_id = setup(client)
    assert frame(client, cam_id, 0) == [] and frame(client, cam_id, 1) == []
    [alert] = frame(client, cam_id, 2)
    assert (alert["kind"], alert["severity"], alert["missing"], alert["status"]) == ("missing_ppe", "warning",
                                                                                     ["helmet"], "new")
    assert alert["person_track_id"] == 7 and alert["detail"] == "EPI manquant : casque · zone Levage"
    for name in ("snapshot", "crop"):
        r = client.get(f"/v1/alerts/{alert['id']}/{name}.jpg")
        assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    [again] = frame(client, cam_id, 3)                     # cooldown: same alert, last_seen moves on
    assert again["id"] == alert["id"] and again["last_seen"] > alert["last_seen"]
    assert len(client.get("/v1/alerts").json()) == 1
    assert client.get(f"/v1/cameras/{cam_id}").json()["status"] == "online"


def test_lifecycle_and_audit_trail(ctx):
    client, _ = ctx
    cam_id = setup(client)
    alert = [frame(client, cam_id, i) for i in range(3)][-1][0]
    aid = alert["id"]
    assert client.post(f"/v1/alerts/{aid}/close").status_code == 409            # new -> closed: not allowed
    decision = {"verdict": "true_violation", "action": "verbal_reminder", "by": "chef", "at": T0.isoformat()}
    done = client.post(f"/v1/alerts/{aid}/decision", json=decision).json()       # from a notification: seen first
    assert done["status"] == "confirmed" and done["decision"]["action"] == "verbal_reminder"
    assert client.post(f"/v1/alerts/{aid}/close", params={"by": "chef"}).json()["status"] == "closed"
    steps = [(h["from_status"], h["to_status"], h["by"]) for h in client.get(f"/v1/alerts/{aid}/history").json()]
    assert steps == [(None, "new", "alert-service"), ("new", "seen", "chef"), ("seen", "confirmed", "chef"),
                     ("confirmed", "closed", "chef")]


def test_false_alarm(ctx):
    client, _ = ctx
    cam_id = setup(client)
    aid = [frame(client, cam_id, i) for i in range(3)][-1][0]["id"]
    client.post(f"/v1/alerts/{aid}/seen")
    bad = {"verdict": "false_alarm", "by": "chef", "at": T0.isoformat()}
    assert client.post(f"/v1/alerts/{aid}/decision", json=bad).status_code == 422             # reason missing
    r = client.post(f"/v1/alerts/{aid}/decision", json={**bad, "reason": "ppe_worn"}).json()
    assert r["status"] == "rejected"
    assert client.get("/v1/alerts", params={"status": "rejected"}).json()[0]["id"] == aid
    assert client.get("/v1/alerts", params={"since": "2026-12-21T09:00:00"}).status_code == 422  # no time zone


def test_escalation(ctx):
    client, svc = ctx
    cam_id = setup(client)
    aid = [frame(client, cam_id, i) for i in range(3)][-1][0]["id"]
    assert svc.escalate_due(T0 + timedelta(seconds=200)) == []                 # warning: 300 s
    [a] = svc.escalate_due(T0 + timedelta(seconds=310))
    assert a.id == aid and a.status == "escalated"
    assert client.post(f"/v1/alerts/{aid}/seen").json()["status"] == "seen"


def test_unknown_camera_and_bad_image(ctx):
    client, _ = ctx
    obs = {"camera_id": "nope", "captured_at": T0.isoformat(),
           "analysis": {"image_id": "i", "persons": [], "ppe": [], "vehicles": [], "proximity": [], "zones": [],
                        "processing_ms": 1}}
    r = client.post("/v1/observations", files={"image": ("f.jpg", jpeg(), "image/jpeg")},
                    data={"observation": json.dumps(obs)})
    assert r.status_code == 404
    cam_id = setup(client)
    r = client.post("/v1/observations", files={"image": ("f.jpg", b"not an image", "image/jpeg")},
                    data={"observation": json.dumps({**obs, "camera_id": cam_id})})
    assert r.status_code == 422


def test_internal_routes_need_the_worker_token(tmp_path):
    svc = Service(db=str(tmp_path / "b.db"), evidence_dir=str(tmp_path / "ev"), k=3, n=5, cooldown_s=600,
                  escalation_s={"danger": 120, "warning": 300}, tz="Africa/Tunis", worker_token="s3cret")
    with TestClient(create_app(svc)) as client:
        cam_id = setup(client)
        assert client.get("/internal/cameras").status_code == 401
        assert client.get("/internal/cameras", headers={"X-Worker-Token": "wrong"}).status_code == 401
        [cam] = client.get("/internal/cameras", headers={"X-Worker-Token": "s3cret"}).json()
        assert cam["url"] == "rtsp://user:secret@10.0.0.5/s1"                # full URL for the worker only
        r = client.post(f"/internal/cameras/{cam_id}/status", json={"status": "offline"},
                        headers={"X-Worker-Token": "s3cret"})
        assert r.json()["status"] == "offline" and r.json()["url"].startswith("rtsp://***@")


def test_internal_routes_closed_without_token(ctx):
    client, _ = ctx
    assert client.get("/internal/cameras", headers={"X-Worker-Token": ""}).status_code == 403


def test_daily_compliance_counters(ctx):
    client, _ = ctx
    cam_id = setup(client)
    for i in range(3):
        frame(client, cam_id, i)                       # 1 person, helmet missing
    frame(client, cam_id, 3, missing=())               # 1 person, compliant
    [s] = client.get("/v1/stats", params={"since": "2026-12-21"}).json()
    assert (s["day"], s["analyses"], s["person_checks"], s["violations"]) == ("2026-12-21", 4, 4, 3)
    assert s["compliance_rate"] == 0.25
    assert client.get("/v1/stats", params={"since": "2026-12-22"}).json() == []
