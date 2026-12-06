"""behavior-service (innovation, unassigned): phone and cigarette detection, linked to persons.

STUB: returns one dummy phone detection for the first person. Replace `detect_behaviors`.
"""

import time
import uuid

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import TypeAdapter, ValidationError

from shared.schemas import Behavior, BehaviorDetectResponse, HealthResponse, Person

SERVICE_NAME = "behavior-service"

app = FastAPI(title="SafeSiteAI behavior-service", version="0.1.0")

_persons_adapter = TypeAdapter(list[Person])


def detect_behaviors(image_bytes: bytes, persons: list[Person]) -> list[Behavior]:
    # TODO(behavior): run the detector, associate each detection to the person box that contains it.
    if not persons:
        return []
    xmin, ymin, xmax, ymax = persons[0].box
    h = ymax - ymin
    box = [xmin + (xmax - xmin) * 0.6, ymin + h * 0.1, xmax, ymin + h * 0.25]
    return [Behavior(person_id=persons[0].id, label="phone", box=[round(v, 2) for v in box], score=0.74)]


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(service=SERVICE_NAME)


@app.post("/v1/behaviors/detect", response_model=BehaviorDetectResponse)
async def detect(
    image: UploadFile = File(..., description="Image file (jpg/png)"),
    persons: str = Form("[]", description="JSON array of Person objects"),
    image_id: str | None = Form(None),
) -> BehaviorDetectResponse:
    t0 = time.perf_counter()
    try:
        person_list = _persons_adapter.validate_json(persons)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=f"invalid 'persons': {e}") from e
    data = await image.read()
    return BehaviorDetectResponse(
        image_id=image_id or uuid.uuid4().hex,
        behaviors=detect_behaviors(data, person_list),
        processing_ms=round((time.perf_counter() - t0) * 1000, 2),
    )
