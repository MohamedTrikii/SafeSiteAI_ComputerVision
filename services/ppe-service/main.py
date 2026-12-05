"""ppe-service: checks PPE compliance for each detected person. Owner: Mohamed Triki.

STUB: derives dummy detections from the person boxes it receives.
Replace `check_ppe` with the real model.
"""

import time
import uuid

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import TypeAdapter, ValidationError

from shared.schemas import HealthResponse, Person, PPEDetection, PPEDetectResponse, PPEResult

SERVICE_NAME = "ppe-service"

app = FastAPI(title="SafeSiteAI ppe-service", version="0.1.0")

_persons_adapter = TypeAdapter(list[Person])


def _head_region(box: list[float]) -> list[float]:
    xmin, ymin, xmax, ymax = box
    return [xmin, ymin, xmax, round(ymin + (ymax - ymin) * 0.25, 2)]


def check_ppe(image_bytes: bytes, persons: list[Person]) -> list[PPEResult]:
    # TODO(ppe): run the PPE detector, match detections to persons.
    results: list[PPEResult] = []
    for i, p in enumerate(persons):
        match i % 3:
            case 0:
                results.append(PPEResult(
                    person_id=p.id, status="compliant",
                    detections=[PPEDetection(label="PPE", box=_head_region(p.box), score=0.81)],
                ))
            case 1:
                results.append(PPEResult(
                    person_id=p.id, status="non_compliant",
                    detections=[PPEDetection(label="No-PPE", box=_head_region(p.box), score=0.77)],
                ))
            case _:
                results.append(PPEResult(person_id=p.id, status="to_verify", detections=[]))
    return results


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
    return PPEDetectResponse(
        image_id=image_id or uuid.uuid4().hex,
        ppe=check_ppe(data, person_list),
        processing_ms=round((time.perf_counter() - t0) * 1000, 2),
    )
