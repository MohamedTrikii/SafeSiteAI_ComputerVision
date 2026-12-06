"""orchestrator: single entry point. Fans out to the detection services and applies zone rules.

Pipeline for POST /v1/analyze:
  1. person-service                      (persons are needed by the next two)
  2. ppe-service || vehicle-service      (in parallel, asyncio.gather)
     || face-id / behavior / fire         (innovation services, best effort: a failure adds a warning)
  3. zone rules (Shapely) on each person's foot point = bottom-center of its box
"""

import asyncio
import json
import os
import time
import uuid
from pathlib import Path
from typing import TypeVar

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, TypeAdapter, ValidationError
from shapely.geometry import Point, Polygon

from shared.schemas import (
    AnalyzeResponse,
    BehaviorDetectResponse,
    FaceIdResponse,
    FireDetectResponse,
    HealthResponse,
    Person,
    PersonDetectResponse,
    PPEDetectResponse,
    VehicleDetectResponse,
    ZoneConfig,
    ZoneStatus,
    foot_point,
)

SERVICE_NAME = "orchestrator"
PERSON_SERVICE_URL = os.getenv("PERSON_SERVICE_URL", "http://localhost:8001").rstrip("/")
PPE_SERVICE_URL = os.getenv("PPE_SERVICE_URL", "http://localhost:8002").rstrip("/")
VEHICLE_SERVICE_URL = os.getenv("VEHICLE_SERVICE_URL", "http://localhost:8003").rstrip("/")
# Innovation services: empty URL = disabled.
FACE_ID_SERVICE_URL = os.getenv("FACE_ID_SERVICE_URL", "").rstrip("/")
BEHAVIOR_SERVICE_URL = os.getenv("BEHAVIOR_SERVICE_URL", "").rstrip("/")
FIRE_SERVICE_URL = os.getenv("FIRE_SERVICE_URL", "").rstrip("/")
HTTP_TIMEOUT_S = float(os.getenv("HTTP_TIMEOUT_S", "30"))
ZONES_FILE = Path(os.getenv("ZONES_FILE", Path(__file__).parent / "zones.json"))

app = FastAPI(title="SafeSiteAI orchestrator", version="0.1.0")

_zones_adapter = TypeAdapter(list[ZoneConfig])


def load_zones() -> list[ZoneConfig]:
    if not ZONES_FILE.exists():
        return []
    return _zones_adapter.validate_json(ZONES_FILE.read_bytes())


def apply_zone_rules(persons: list[Person], zones: list[ZoneConfig]) -> list[ZoneStatus]:
    statuses: list[ZoneStatus] = []
    feet = [Point(foot_point(p.box)) for p in persons]
    for z in zones:
        poly = Polygon(z.polygon)
        # covers() counts points lying exactly on the border as inside.
        count = sum(1 for f in feet if poly.covers(f))
        if z.type == "forbidden":
            alert = count > 0
        else:
            alert = z.max is not None and count > z.max
        statuses.append(ZoneStatus(zone=z.name, type=z.type, count=count, max=z.max, alert=alert))
    return statuses


T = TypeVar("T", bound=BaseModel)


async def _post(
    client: httpx.AsyncClient, url: str, model: type[T], files: dict, data: dict
) -> T:
    try:
        r = await client.post(url, files=files, data=data)
        r.raise_for_status()
        return model.model_validate(r.json())
    except httpx.HTTPStatusError as e:
        raise HTTPException(502, f"{url} returned {e.response.status_code}: {e.response.text}") from e
    except httpx.HTTPError as e:
        raise HTTPException(502, f"{url} unreachable: {e!r}") from e
    except ValidationError as e:
        raise HTTPException(502, f"{url} broke the contract: {e}") from e


async def _optional(name: str, coro_factory, warnings: list[str]):
    """Run an innovation-service call; on failure record a warning and return None."""
    try:
        return await coro_factory()
    except HTTPException as e:
        warnings.append(f"{name}: {e.detail}")
        return None


async def _skip():
    return None


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(service=SERVICE_NAME)


@app.get("/v1/zones", response_model=list[ZoneConfig])
def get_zones() -> list[ZoneConfig]:
    return load_zones()


@app.post("/v1/analyze", response_model=AnalyzeResponse)
async def analyze(
    image: UploadFile = File(..., description="Image file (jpg/png)"),
    zones: str | None = Form(None, description="Optional JSON array of ZoneConfig overriding zones.json"),
) -> AnalyzeResponse:
    t0 = time.perf_counter()
    image_id = uuid.uuid4().hex
    data = await image.read()
    file_part = (image.filename or "image.jpg", data, image.content_type or "application/octet-stream")

    try:
        zone_cfg = _zones_adapter.validate_json(zones) if zones else load_zones()
    except ValidationError as e:
        raise HTTPException(422, f"invalid 'zones': {e}") from e

    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT_S) as client:
        # 1. persons first: the other services need them.
        person_res = await _post(
            client, f"{PERSON_SERVICE_URL}/v1/persons/detect", PersonDetectResponse,
            files={"image": file_part}, data={"image_id": image_id},
        )
        persons_json = json.dumps([p.model_dump() for p in person_res.persons])
        common = {"image_id": image_id, "persons": persons_json}

        # 2. PPE and vehicles (required) + innovation services (optional), all in parallel.
        warnings: list[str] = []
        files = {"image": file_part}

        def opt(name: str, url: str, path: str, model, data: dict):
            if not url:
                return _skip()
            return _optional(name, lambda: _post(client, f"{url}{path}", model, files=files, data=data), warnings)

        ppe_res, vehicle_res, face_res, behavior_res, fire_res = await asyncio.gather(
            _post(client, f"{PPE_SERVICE_URL}/v1/ppe/detect", PPEDetectResponse, files=files, data=common),
            _post(client, f"{VEHICLE_SERVICE_URL}/v1/vehicles/detect", VehicleDetectResponse,
                  files=files, data=common),
            opt("face-id-service", FACE_ID_SERVICE_URL, "/v1/faces/identify", FaceIdResponse, common),
            opt("behavior-service", BEHAVIOR_SERVICE_URL, "/v1/behaviors/detect", BehaviorDetectResponse, common),
            opt("fire-service", FIRE_SERVICE_URL, "/v1/fire/detect", FireDetectResponse, {"image_id": image_id}),
        )

    # 3. zone rules.
    zone_statuses = apply_zone_rules(person_res.persons, zone_cfg)

    return AnalyzeResponse(
        image_id=image_id,
        persons=person_res.persons,
        ppe=ppe_res.ppe,
        vehicles=vehicle_res.vehicles,
        proximity=vehicle_res.proximity,
        zones=zone_statuses,
        identities=face_res.identities if face_res else [],
        behaviors=behavior_res.behaviors if behavior_res else [],
        hazards=fire_res.hazards if fire_res else [],
        warnings=warnings,
        processing_ms=round((time.perf_counter() - t0) * 1000, 2),
    )
