"""ppe-service: checks PPE compliance for each detected person. Owner: Mohamed Triki.

The Faster R-CNN PPE / No-PPE detector (detector.py) runs once on the whole image; each detection is then assigned
to a person box and every person gets a status (association.py). Without weights the service still starts, in
degraded mode: every person is ``to_verify`` and a warning is logged.

Environment variables (all optional):

=========================  ======================================  ==============================================
Variable                   Default                                 Meaning
=========================  ======================================  ==============================================
PPE_WEIGHTS                ``weights/ppe_fasterrcnn_best.pth``     checkpoint (``/app/weights`` in Docker)
PPE_SCORE_THRESHOLD        checkpoint (per class if it has them)   min score of a PPE box
NO_PPE_SCORE_THRESHOLD     checkpoint (per class if it has them)   min score of a No-PPE box
PPE_ASSOC_MIN_IOA          0.5                                     min share of a box inside a person box
PPE_REQUIRED               ``helmet,vest``                         items a person must wear (models v2 / v3):
                                                                   helmet, vest (v2); also gloves, goggles, boots,
                                                                   mask (v3)
PPE_DEVICE                 ``auto``                                ``auto``, ``cpu`` or ``cuda``
PPE_NUM_THREADS            torch default                           CPU threads
PPE_MIN_SIZE / MAX_SIZE    checkpoint config (640 / 1024)          model resize; lower = faster, misses small heads
=========================  ======================================  ==============================================
"""

import logging
import os
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import TypeAdapter, ValidationError

from association import ITEMS, AssociationConfig, associate
from detector import CLASS_TO_LABEL, InvalidImage, PPEDetector
from shared.schemas import HealthResponse, Person, PPEDetection, PPEDetectResponse, PPEResult

SERVICE_NAME = "ppe-service"
DEFAULT_WEIGHTS = Path(__file__).resolve().parent / "weights" / "ppe_fasterrcnn_best.pth"

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger(SERVICE_NAME)

_persons_adapter = TypeAdapter(list[Person])
_state: dict = {}
_infer_lock = threading.Lock()   # one inference at a time: parallel runs only fight for the same CPU cores


def _threshold(name: str, default: float) -> float:
    v = os.getenv(name, "").strip()
    return float(v) if v else default


def _required_items() -> tuple[str, ...]:
    raw = os.getenv("PPE_REQUIRED", "helmet,vest")
    items = tuple(i.strip().lower() for i in raw.split(",") if i.strip())
    unknown = [i for i in items if i not in ITEMS]
    if unknown or not items:
        raise ValueError(f"PPE_REQUIRED={raw!r}: use a comma-separated subset of {', '.join(ITEMS)}")
    return items


def load_state() -> dict:
    detector = PPEDetector(os.getenv("PPE_WEIGHTS", str(DEFAULT_WEIGHTS)))
    # one threshold per class when the checkpoint has them; a variable set by the user wins for its label
    env_of = {"PPE": "PPE_SCORE_THRESHOLD", "No-PPE": "NO_PPE_SCORE_THRESHOLD"}
    item_thresholds = {CLASS_TO_LABEL[c]: t for c, t in detector.score_thresholds.items()
                       if not os.getenv(env_of[CLASS_TO_LABEL[c][0]], "").strip()}
    cfg = AssociationConfig(
        item_thresholds=item_thresholds,
        ppe_threshold=_threshold("PPE_SCORE_THRESHOLD", detector.score_threshold),
        no_ppe_threshold=_threshold("NO_PPE_SCORE_THRESHOLD", detector.score_threshold),
        min_ioa=_threshold("PPE_ASSOC_MIN_IOA", 0.5),
        required=_required_items(),
    )
    missing = [i for i in cfg.required if detector.has_items and i not in detector.items]
    if missing:
        log.warning("PPE_REQUIRED asks for %s but the model only detects %s: those persons stay to_verify",
                    ",".join(missing), ",".join(detector.items))
    log.info("association: PPE >= %.2f, No-PPE >= %.2f, IoA >= %.2f, required %s (%s), model loaded: %s",
             cfg.ppe_threshold, cfg.no_ppe_threshold, cfg.min_ioa, ",".join(cfg.required),
             "applied" if detector.has_items else "ignored by a 2-class model", detector.loaded)
    if item_thresholds:
        log.info("thresholds per class: %s",
                 ", ".join(f"{label} {item} {t:.2f}" for (label, item), t in item_thresholds.items()))
    return {"detector": detector, "assoc": cfg}


@asynccontextmanager
async def lifespan(_: FastAPI):
    _state.update(load_state())
    yield
    _state.clear()


app = FastAPI(title="SafeSiteAI ppe-service", version="0.2.0", lifespan=lifespan)


def check_ppe(image_bytes: bytes, persons: list[Person]) -> list[PPEResult]:
    detector: PPEDetector = _state["detector"]
    cfg: AssociationConfig = _state["assoc"]
    with _infer_lock:
        # no person: nothing to assign, only check the image (saves a full inference)
        detections, _ = detector.detect(image_bytes, min_score=cfg.min_threshold, run_model=bool(persons))
    results, unassigned = associate(detections, [(p.id, tuple(p.box)) for p in persons], cfg)
    if unassigned:
        log.info("%d PPE / No-PPE box(es) outside every person box (dropped)", unassigned)
    items = detector.has_items   # a 2-class model does not know which item is missing
    return [PPEResult(person_id=r.person_id, status=r.status,
                      missing=r.missing if items else [], not_seen=r.not_seen if items else [],
                      detections=[PPEDetection(label=d.label, box=list(d.box), score=d.score, item=d.item)
                                  for d in r.detections])
            for r in results]


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(service=SERVICE_NAME)


@app.post("/v1/ppe/detect", response_model=PPEDetectResponse)
async def detect(
    image: UploadFile = File(..., description="Image file (jpg/png)"),
    persons: str = Form("[]", description="JSON array of Person objects"),
    image_id: str | None = Form(None),
) -> PPEDetectResponse:
    t0 = time.perf_counter()
    try:
        person_list = _persons_adapter.validate_json(persons)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=f"invalid 'persons': {e}") from e
    data = await image.read()
    try:
        ppe = await run_in_threadpool(check_ppe, data, person_list)
    except InvalidImage as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return PPEDetectResponse(
        image_id=image_id or uuid.uuid4().hex,
        ppe=ppe,
        processing_ms=round((time.perf_counter() - t0) * 1000, 2),
    )
