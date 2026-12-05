"""vehicle-service: detects vehicles and person-vehicle proximity. Owner: Ibrahim Ben Abdallah.

STUB: returns one fixed vehicle. Proximity uses a flat pixels-per-metre scale
(PIXELS_PER_METER) until a proper ground-plane calibration exists.
"""

import math
import os
import time
import uuid

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import TypeAdapter, ValidationError

from shared.schemas import (
    HealthResponse,
    Person,
    Proximity,
    Vehicle,
    VehicleDetectResponse,
    foot_point,
)

SERVICE_NAME = "vehicle-service"
PIXELS_PER_METER = float(os.getenv("PIXELS_PER_METER", "100"))
DANGER_M = float(os.getenv("DANGER_DISTANCE_M", "2.0"))
WARNING_M = float(os.getenv("WARNING_DISTANCE_M", "5.0"))

app = FastAPI(title="SafeSiteAI vehicle-service", version="0.1.0")

_persons_adapter = TypeAdapter(list[Person])


def detect_vehicles(image_bytes: bytes) -> list[Vehicle]:
    # TODO(vehicle): run the vehicle detector on image_bytes.
    return [Vehicle(id=1, label="forklift", box=[600, 300, 900, 600], score=0.90)]


def _distance_px(point: tuple[float, float], box: list[float]) -> float:
    """Distance from a point to the closest point of a box (0 if inside)."""
    x, y = point
    xmin, ymin, xmax, ymax = box
    dx = max(xmin - x, 0.0, x - xmax)
    dy = max(ymin - y, 0.0, y - ymax)
    return math.hypot(dx, dy)


def _level(distance_m: float) -> str:
    if distance_m < DANGER_M:
        return "danger"
    if distance_m < WARNING_M:
        return "warning"
    return "safe"


def compute_proximity(persons: list[Person], vehicles: list[Vehicle]) -> list[Proximity]:
    out: list[Proximity] = []
    for p in persons:
        fp = foot_point(p.box)
        for v in vehicles:
            d = round(_distance_px(fp, v.box) / PIXELS_PER_METER, 2)
            out.append(Proximity(person_id=p.id, vehicle_id=v.id, distance_m=d, level=_level(d)))
    return out


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(service=SERVICE_NAME)


@app.post("/v1/vehicles/detect", response_model=VehicleDetectResponse)
async def detect(
    image: UploadFile = File(..., description="Image file (jpg/png)"),
    persons: str = Form("[]", description="JSON array of Person objects"),
    image_id: str | None = Form(None),
) -> VehicleDetectResponse:
    t0 = time.perf_counter()
    try:
        person_list = _persons_adapter.validate_json(persons)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=f"invalid 'persons': {e}") from e
    data = await image.read()
    vehicles = detect_vehicles(data)
    return VehicleDetectResponse(
        image_id=image_id or uuid.uuid4().hex,
        vehicles=vehicles,
        proximity=compute_proximity(person_list, vehicles),
        processing_ms=round((time.perf_counter() - t0) * 1000, 2),
    )
