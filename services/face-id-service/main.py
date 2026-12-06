"""face-id-service (innovation, unassigned): multi-view face recognition of enrolled workers.

STUB: returns a dummy identity per person. Planned pipeline (see README.md):
face detection -> head pose (yaw/pitch/roll) -> view selection -> face embedding (commercially licensed weights)
-> cosine similarity against the enrollment gallery -> threshold calibrated on FAR/FRR.
"""

import time
import uuid

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import TypeAdapter, ValidationError

from shared.schemas import FaceIdResponse, HealthResponse, Identity, Person

SERVICE_NAME = "face-id-service"
MATCH_THRESHOLD = 0.70  # TODO(face-id): calibrate on the enrollment set (FAR/FRR curve)

app = FastAPI(title="SafeSiteAI face-id-service", version="0.1.0")

_persons_adapter = TypeAdapter(list[Person])


def identify(image_bytes: bytes, persons: list[Person]) -> list[Identity]:
    # TODO(face-id): real pipeline. Stub: first person matches "demo-worker", others are unknown.
    out: list[Identity] = []
    for i, p in enumerate(persons):
        xmin, ymin, xmax, ymax = p.box
        face = [xmin, ymin, xmax, round(ymin + (ymax - ymin) * 0.2, 2)]
        sim = 0.83 if i == 0 else 0.41
        out.append(Identity(
            person_id=p.id, name="demo-worker" if sim >= MATCH_THRESHOLD else None,
            similarity=sim, matched=sim >= MATCH_THRESHOLD, view="front", face_box=face,
        ))
    return out


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(service=SERVICE_NAME)


@app.post("/v1/faces/identify", response_model=FaceIdResponse)
async def identify_route(
    image: UploadFile = File(..., description="Image file (jpg/png)"),
    persons: str = Form("[]", description="JSON array of Person objects"),
    image_id: str | None = Form(None),
) -> FaceIdResponse:
    t0 = time.perf_counter()
    try:
        person_list = _persons_adapter.validate_json(persons)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=f"invalid 'persons': {e}") from e
    data = await image.read()
    return FaceIdResponse(
        image_id=image_id or uuid.uuid4().hex,
        identities=identify(data, person_list),
        processing_ms=round((time.perf_counter() - t0) * 1000, 2),
    )
