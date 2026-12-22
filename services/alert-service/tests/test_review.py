"""P15 (#29): training image, labels from the decision, COCO export, retention."""

import io
import json
import random
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageChops, ImageStat

from main import Service, create_app
from review import face_zones, labels, pixelate
from shared.schemas import Alert, AnalyzeResponse, Decision

T0 = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)
ZONE = [[0, 0], [640, 0], [640, 480], [0, 480]]
PERSON = [200, 100, 260, 340]
HEAD = [215, 100, 245, 130]            # the model's No-PPE helmet box (a bare head)
NOTEBOOK = Path(__file__).resolve().parents[3] / "kaggle" / "ppe" / "prepare_ppe_data.ipynb"


def noise(w=640, h=480) -> Image.Image:
    rnd = random.Random(0)
    return Image.frombytes("RGB", (w, h), bytes(rnd.randrange(256) for _ in range(w * h * 3)))


def roughness(img: Image.Image, box) -> float:
    """Mean difference between horizontal neighbours: high on noise, low once pixelated."""
    x0, y0, x1, y1 = box
    a, b = img.crop((x0, y0, x1 - 1, y1)), img.crop((x0 + 1, y0, x1, y1))
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3


def colors(img: Image.Image, box) -> int:
    return len(img.crop(tuple(round(v) for v in box)).getcolors(maxcolors=1 << 20))


@pytest.fixture
def ctx(tmp_path):
    svc = Service(db=str(tmp_path / "a.db"), evidence_dir=str(tmp_path / "ev"), k=3, n=5, cooldown_s=600,
                  escalation_s={"danger": 120, "warning": 300}, tz="Africa/Tunis", retention_days=30)
    with TestClient(create_app(svc)) as client:
        yield client, svc


def send(client, cam_id, i, person_id=1, track=7, box=PERSON, head=HEAD):
    analysis = {"image_id": f"f{i}", "persons": [{"id": person_id, "box": box, "score": 0.9, "track_id": track}],
                "ppe": [{"person_id": person_id, "status": "non_compliant", "missing": ["helmet"],
                         "detections": [{"label": "No-PPE", "item": "helmet", "box": head, "score": 0.8},
                                        {"label": "PPE", "item": "vest", "box": [205, 150, 255, 230],
                                         "score": 0.9}]}],
                "vehicles": [], "proximity": [], "zones": [], "processing_ms": 5}
    obs = {"camera_id": cam_id, "captured_at": (T0 + timedelta(seconds=i)).isoformat(), "analysis": analysis}
    buf = io.BytesIO()
    noise().save(buf, "PNG")
    r = client.post("/v1/observations", files={"image": ("f.png", buf.getvalue(), "image/png")},
                    data={"observation": json.dumps(obs)})
    assert r.status_code == 200, r.text
    return r.json()["alerts"]


def raise_alert(client, track=7) -> str:
    cam = client.post("/v1/cameras", json={"name": f"Cam {track}", "url": "rtsp://10.0.0.5/s1",
                                           "site": "Chantier A"}).json()
    client.post(f"/v1/cameras/{cam['id']}/rules", json={"name": "Levage", "polygon": ZONE, "required_ppe": ["helmet"]})
    return [send(client, cam["id"], i, track=track) for i in range(3)][-1][0]["id"]


def decide(client, aid, **d):
    r = client.post(f"/v1/alerts/{aid}/decision", json={"by": "chef", "at": T0.isoformat(), **d})
    assert r.status_code == 200, r.text
    return r.json()


def test_pixelate_only_inside_the_box():
    img = noise(100, 100)
    before = img.copy()
    pixelate(img, (10, 10, 40, 40))
    assert colors(img, (10, 10, 40, 40)) <= 36 < colors(before, (10, 10, 40, 40))
    assert img.crop((50, 50, 100, 100)).tobytes() == before.crop((50, 50, 100, 100)).tobytes()


def test_face_zones():
    # head detected: its lower 55 % and half a box below; other person: top 18 %; face-id box as is
    zones = face_zones(PERSON, [HEAD], [[400, 100, 450, 300]], [[1, 2, 3, 4]])
    assert zones == [(1, 2, 3, 4), (215, 113.5, 245, 145.0), (400, 100, 450, 136.0)]
    assert face_zones(PERSON, [], [], [])[0] == (200, 100, 260, 143.2)        # no head box: top of the person


def test_training_image_saved_with_the_alert(ctx):
    client, svc = ctx
    aid = raise_alert(client)
    folder = svc.evidence_dir / aid
    meta = json.loads((folder / "review.json").read_text())
    assert meta["visible"] == [185, 40, 275, 400]                 # person box + 25 %, clipped to the frame
    assert meta["person_box"] == PERSON and meta["detections"][0]["box"] == HEAD
    shot = Image.open(folder / "review.jpg")
    assert shot.size == (640, 480)                                 # frame size: heads keep their real scale
    face = (215, 114, 245, 130)                                    # lower part of the head box
    assert roughness(shot, face) < roughness(shot, (215, 200, 245, 216)) / 3
    assert roughness(shot, (300, 100, 400, 200)) < 2               # outside the person: flat grey


def test_labels_from_the_decision():
    review = {"visible": [185, 40, 275, 400], "detections": [
        {"label": "No-PPE", "item": "helmet", "box": [215, 30, 245, 130]},     # clipped to the visible area
        {"label": "PPE", "item": "vest", "box": [205, 150, 255, 230]}]}
    base = dict(id="al-1", camera_id="cam-1", rule_id="r-1", kind="missing_ppe", severity="warning",
                missing=["helmet"], detail="d", first_seen=T0, confirmed_at=T0, last_seen=T0, snapshot="/s")

    def alert(status, **d):
        return Alert(**base, status=status, decision=Decision(by="chef", at=T0, **d))

    got = labels(alert("confirmed", verdict="true_violation", action="verbal_reminder"), review)
    assert got.items == ["helmet"] and got.boxes == [("no_helmet", [215, 40, 245, 130])]
    got = labels(alert("rejected", verdict="false_alarm", reason="ppe_worn"), review)
    assert got.boxes == [("helmet", [215, 40, 245, 130])]                       # hard negative: the model's error
    assert "outside_zone" in labels(alert("rejected", verdict="false_alarm", reason="outside_zone"), review)
    assert "training image" in labels(alert("confirmed", verdict="true_violation", action="training"), None)
    goggles = Alert(**{**base, "missing": ["goggles"]}, status="confirmed",
                    decision=Decision(by="chef", at=T0, verdict="true_violation", action="training"))
    assert "privacy" in labels(goggles, review)


def test_export_zip(ctx, tmp_path):
    client, _ = ctx
    yes, worn, zone = raise_alert(client, 1), raise_alert(client, 2), raise_alert(client, 3)
    decide(client, yes, verdict="true_violation", action="ppe_provided")
    decide(client, worn, verdict="false_alarm", reason="ppe_worn")
    decide(client, zone, verdict="false_alarm", reason="outside_zone")
    raise_alert(client, 4)                                                   # not reviewed: left out
    r = client.get("/v1/export")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert r.headers["x-export-images"] == "2"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    coco = json.loads(z.read("train/_annotations.coco.json"))
    names = {im["file_name"]: im for im in coco["images"]}
    assert set(names) == {f"helmet__{yes}.jpg", f"helmet__{worn}.jpg"}
    cats = {c["id"]: c["name"] for c in coco["categories"]}
    by_image = {im["id"]: cats[a["category_id"]] for a in coco["annotations"] for im in coco["images"]
                if a["image_id"] == im["id"]}
    assert by_image == {names[f"helmet__{yes}.jpg"]["id"]: "no_helmet", names[f"helmet__{worn}.jpg"]["id"]: "helmet"}
    assert coco["annotations"][0]["bbox"] == [215, 100, 30, 30]              # COCO [x, y, w, h]
    assert names[f"helmet__{yes}.jpg"]["width"] == 640
    assert names[f"helmet__{worn}.jpg"]["reason"] == "ppe_worn"
    manifest = json.loads(z.read("manifest.json"))
    skipped = [m for m in manifest["alerts"] if not m["exported"]]
    assert [(m["alert_id"], m["reason"]) for m in skipped] == [(zone, "outside_zone")]
    assert client.get("/v1/export", params={"since": "2026-12-21T09:00:00"}).status_code == 422
    assert client.get("/v1/export", params={"until": T0.isoformat()}).headers["x-export-images"] == "0"

    # the prep notebook reads it as one more Roboflow COCO source
    if not NOTEBOOK.is_file():
        pytest.skip("kaggle/ppe/prepare_ppe_data.ipynb not found")
    z.extractall(tmp_path / "field")
    cells = json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]
    code = "\n".join("".join(c["source"]) for c in cells if c["cell_type"] == "code")
    start, end = code.index("@dataclass\nclass Rec"), code.index("def load_yolo")
    ns = {}
    exec("from collections import defaultdict\nfrom dataclasses import dataclass, field\nfrom pathlib import Path\n"
         "import json\nSPLIT_ALIASES = {'train': 'train', 'valid': 'val', 'test': 'test'}\n" + code[start:end], ns)
    recs = ns["load_coco"](tmp_path / "field", "field")
    assert sorted(r.boxes[0][0] for r in recs) == ["helmet", "no_helmet"]
    assert all(r.orig_split == "train" and r.path.is_file() for r in recs)


def test_retention(ctx):
    client, svc = ctx
    aid = raise_alert(client)
    assert svc.purge(T0 + timedelta(days=60)) == []                         # still open: kept
    decide(client, aid, verdict="false_alarm", reason="blurry_image")
    assert svc.purge(T0 + timedelta(days=29)) == []
    assert svc.purge(T0 + timedelta(days=31)) == [aid]
    assert not (svc.evidence_dir / aid).exists()
    assert client.get(f"/v1/alerts/{aid}/snapshot.jpg").status_code == 404
    assert client.get(f"/v1/alerts/{aid}").json()["status"] == "rejected"     # the alert itself stays
    assert client.get(f"/v1/alerts/{aid}/history").json()[-1]["note"] == "evidence deleted: retention 30 days"
    assert svc.purge(T0 + timedelta(days=90)) == []
