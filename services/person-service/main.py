"""person-service: detects (and later tracks) persons. Owner: Skandar Souissi.

STUB: returns fixed dummy persons. Replace `detect_persons` with the real model.
"""

import time
import uuid

from fastapi import FastAPI, File, Form, UploadFile

from shared.schemas import HealthResponse, Person, PersonDetectResponse

SERVICE_NAME = "person-service"

app = FastAPI(title="SafeSiteAI person-service", version="0.1.0")


def detect_persons(image_bytes: bytes) -> list[Person]:
    # TODO(person): run the detector + tracker on image_bytes.
    return [
        Person(id=1, box=[100, 150, 220, 480], score=0.92, track_id=1),
        Person(id=2, box=[500, 200, 610, 560], score=0.88, track_id=2),
    ]


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(service=SERVICE_NAME)


@app.post("/v1/persons/detect", response_model=PersonDetectResponse)
async def detect(
    image: UploadFile = File(..., description="Image file (jpg/png)"),
    image_id: str | None = Form(None),
) -> PersonDetectResponse:
    t0 = time.perf_counter()
    data = await image.read()
    persons = detect_persons(data)
    return PersonDetectResponse(
        image_id=image_id or uuid.uuid4().hex,
        persons=persons,
        processing_ms=round((time.perf_counter() - t0) * 1000, 2),
    )
