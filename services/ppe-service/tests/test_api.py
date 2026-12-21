"""HTTP contract: degraded mode always (no weights needed); the real model only if the weights are present."""

import io
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from shared.schemas import PPEDetectResponse

WEIGHTS = Path(__file__).resolve().parents[1] / "weights" / "ppe_fasterrcnn_best.pth"
PERSONS = [{"id": 1, "box": [10, 10, 120, 230], "score": 0.9, "track_id": 1},
           {"id": 2, "box": [150, 10, 260, 230], "score": 0.8, "track_id": None}]


def jpeg(w=320, h=240) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (120, 130, 140)).save(buf, format="JPEG")
    return buf.getvalue()


def client_with(weights: str, monkeypatch) -> TestClient:
    monkeypatch.setenv("PPE_WEIGHTS", weights)
    import main
    return TestClient(main.app)


def post(client, persons=PERSONS, image=None, **form):
    return client.post("/v1/ppe/detect", files={"image": ("site.jpg", image or jpeg(), "image/jpeg")},
                       data={"persons": json.dumps(persons), **form})


def test_degraded_mode_starts_and_answers_to_verify(monkeypatch, tmp_path):
    with client_with(str(tmp_path / "missing.pth"), monkeypatch) as c:
        assert c.get("/health").json()["service"] == "ppe-service"
        r = post(c, image_id="img-1")
        assert r.status_code == 200
        body = PPEDetectResponse.model_validate(r.json())
        assert body.image_id == "img-1"
        assert [p.person_id for p in body.ppe] == [1, 2]
        assert all(p.status == "to_verify" and p.detections == [] for p in body.ppe)


def test_no_person_returns_empty_list(monkeypatch, tmp_path):
    with client_with(str(tmp_path / "missing.pth"), monkeypatch) as c:
        r = post(c, persons=[])
        assert r.status_code == 200 and r.json()["ppe"] == []


def test_invalid_persons_is_422(monkeypatch, tmp_path):
    with client_with(str(tmp_path / "missing.pth"), monkeypatch) as c:
        r = c.post("/v1/ppe/detect", files={"image": ("a.jpg", jpeg(), "image/jpeg")}, data={"persons": "[{]"})
        assert r.status_code == 422


def test_invalid_image_is_422(monkeypatch, tmp_path):
    with client_with(str(tmp_path / "missing.pth"), monkeypatch) as c:
        assert post(c, image=b"not an image").status_code == 422


def test_broken_weights_file_falls_back_to_degraded_mode(monkeypatch, tmp_path):
    bad = tmp_path / "broken.pth"
    bad.write_bytes(b"not a checkpoint")
    with client_with(str(bad), monkeypatch) as c:
        r = post(c)
        assert r.status_code == 200 and all(p["status"] == "to_verify" for p in r.json()["ppe"])


@pytest.mark.skipif(not WEIGHTS.is_file() or os.getenv("PPE_SKIP_MODEL_TESTS"),
                    reason="weights not downloaded (services/ppe-service/weights/)")
def test_real_model_returns_the_contract(monkeypatch):
    with client_with(str(WEIGHTS), monkeypatch) as c:
        import main
        assert main._state["detector"].loaded
        assert main._state["assoc"].ppe_threshold == pytest.approx(main._state["detector"].score_threshold)
        r = post(c)
        assert r.status_code == 200
        body = PPEDetectResponse.model_validate(r.json())
        assert [p.person_id for p in body.ppe] == [1, 2]
