"""fire-service (innovation, unassigned): fire and smoke detection (trained on D-Fire).

STUB: returns one dummy smoke region. Replace `detect_hazards`.
"""

import time
import uuid

from fastapi import FastAPI, File, Form, UploadFile

from shared.schemas import FireDetectResponse, Hazard, HealthResponse

SERVICE_NAME = "fire-service"

app = FastAPI(title="SafeSiteAI fire-service", version="0.1.0")


def detect_hazards(image_bytes: bytes) -> list[Hazard]:
    # TODO(fire): run the fire/smoke detector. level = danger for fire, warning for smoke only.
    return [Hazard(label="smoke", box=[900.0, 40.0, 1100.0, 200.0], score=0.66, level="warning")]


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(service=SERVICE_NAME)


@app.post("/v1/fire/detect", response_model=FireDetectResponse)
async def detect(
    image: UploadFile = File(..., description="Image file (jpg/png)"),
    image_id: str | None = Form(None),
) -> FireDetectResponse:
    t0 = time.perf_counter()
    data = await image.read()
    return FireDetectResponse(
        image_id=image_id or uuid.uuid4().hex,
        hazards=detect_hazards(data),
        processing_ms=round((time.perf_counter() - t0) * 1000, 2),
    )
