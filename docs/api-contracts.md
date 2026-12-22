# SafeSiteAI API contracts

Source of truth for the models: [`shared/schemas.py`](../shared/schemas.py).
**A change to a contract = a change to `shared/schemas.py` + this file, in the same pull request.**

## Conventions

| Item | Convention |
|---|---|
| Box | `[xmin, ymin, xmax, ymax]`, pixels of the original image, origin top-left |
| Point | `[x, y]`, pixels |
| score | float in `[0, 1]` |
| Foot point | bottom-center of a person box: `((xmin+xmax)/2, ymax)` |
| Image upload | `multipart/form-data`, field `image` |
| `persons` form field | JSON-encoded array of `Person` (string) |
| Errors | FastAPI standard: `{"detail": "..."}`; 422 = invalid input, 502 = downstream service failure (orchestrator) |

## Services and ports

| Service | Port | Owner |
|---|---|---|
| orchestrator | 8000 | shared |
| person-service | 8001 | Skandar Souissi |
| ppe-service | 8002 | Mohamed Triki |
| vehicle-service | 8003 | Ibrahim Ben Abdallah |
| face-id-service (innovation) | 8004 | unassigned |
| behavior-service (innovation) | 8005 | unassigned |
| fire-service (innovation) | 8006 | unassigned |
| dashboard (Streamlit) | 8501 | shared |

Each FastAPI service also serves interactive docs at `/docs` (Swagger UI) and its schema at `/openapi.json`.

---

## Common: `GET /health` (all services)

**Response 200**

```json
{ "status": "ok", "service": "person-service", "version": "0.1.0" }
```

---

## orchestrator (8000)

### `POST /v1/analyze`

Full pipeline: person-service, then ppe-service, vehicle-service and the innovation services **in parallel**,
then zone rules. Innovation services are best effort: if one is disabled (empty `*_SERVICE_URL`) or fails,
its list is empty and a message is added to `warnings`; the request still succeeds.

**Request** (`multipart/form-data`)

| Field | Type | Required | Description |
|---|---|---|---|
| `image` | file | yes | jpg/png image |
| `zones` | string (JSON array of `ZoneConfig`) | no | Overrides `zones.json` for this call |

```bash
curl -F "image=@site.jpg" http://localhost:8000/v1/analyze
```

**Response 200**: `AnalyzeResponse` (current stub output)

```json
{
  "image_id": "3f2b9c0e8d7a4b1c9e6f5a4d3c2b1a00",
  "persons": [
    { "id": 1, "box": [100.0, 150.0, 220.0, 480.0], "score": 0.92, "track_id": 1 },
    { "id": 2, "box": [500.0, 200.0, 610.0, 560.0], "score": 0.88, "track_id": 2 }
  ],
  "ppe": [
    { "person_id": 1, "status": "compliant",
      "detections": [ { "label": "PPE", "box": [100.0, 150.0, 220.0, 232.5], "score": 0.81 } ] },
    { "person_id": 2, "status": "non_compliant",
      "detections": [ { "label": "No-PPE", "box": [500.0, 200.0, 610.0, 290.0], "score": 0.77 } ] }
  ],
  "vehicles": [
    { "id": 1, "label": "forklift", "box": [600.0, 300.0, 900.0, 600.0], "score": 0.9 }
  ],
  "proximity": [
    { "person_id": 1, "vehicle_id": 1, "distance_m": 4.4, "level": "warning" },
    { "person_id": 2, "vehicle_id": 1, "distance_m": 0.45, "level": "danger" }
  ],
  "zones": [
    { "zone": "machinery_area", "type": "forbidden", "count": 1, "max": null, "alert": true },
    { "zone": "loading_bay", "type": "capacity", "count": 2, "max": 1, "alert": true }
  ],
  "identities": [
    { "person_id": 1, "name": "demo-worker", "similarity": 0.83, "matched": true, "view": "front",
      "face_box": [100.0, 150.0, 220.0, 216.0] },
    { "person_id": 2, "name": null, "similarity": 0.41, "matched": false, "view": "front",
      "face_box": [500.0, 200.0, 610.0, 272.0] }
  ],
  "behaviors": [
    { "person_id": 1, "label": "phone", "box": [172.0, 183.0, 220.0, 232.5], "score": 0.74 }
  ],
  "hazards": [
    { "label": "smoke", "box": [900.0, 40.0, 1100.0, 200.0], "score": 0.66, "level": "warning" }
  ],
  "warnings": [],
  "processing_ms": 18.42
}
```

**Zone rules**

* A person is in a zone when its foot point is inside the polygon or on its border (Shapely `Polygon.covers`).
* `forbidden`: `alert = count > 0`, `max = null`.
* `capacity`: `alert = count > max`.

**Errors**: `422` invalid `zones` JSON or missing `image`; `502` a downstream service is unreachable, returned non-2xx, or returned JSON that does not match the contract.

### `GET /v1/zones`

Returns the configured zones (`zones.json`, path set by `ZONES_FILE`).

**Response 200**: `list[ZoneConfig]`

```json
[
  { "name": "machinery_area", "type": "forbidden",
    "polygon": [[450, 450], [750, 450], [750, 700], [450, 700]], "max": null },
  { "name": "loading_bay", "type": "capacity",
    "polygon": [[0, 0], [1280, 0], [1280, 720], [0, 720]], "max": 1 }
]
```

`ZoneConfig` rules: at least 3 points; `max` is required for `capacity` zones.

---

## person-service (8001)

### `POST /v1/persons/detect`

**Request** (`multipart/form-data`)

| Field | Type | Required | Description |
|---|---|---|---|
| `image` | file | yes | jpg/png image |
| `image_id` | string | no | Propagated by the orchestrator; generated if absent |

**Response 200**: `PersonDetectResponse`

```json
{
  "image_id": "3f2b9c0e8d7a4b1c9e6f5a4d3c2b1a00",
  "persons": [
    { "id": 1, "box": [100.0, 150.0, 220.0, 480.0], "score": 0.92, "track_id": 1 },
    { "id": 2, "box": [500.0, 200.0, 610.0, 560.0], "score": 0.88, "track_id": 2 }
  ],
  "processing_ms": 0.12
}
```

`track_id` is `null` when tracking is not available (single image).

---

## ppe-service (8002)

### `POST /v1/ppe/detect`

**Request** (`multipart/form-data`)

| Field | Type | Required | Description |
|---|---|---|---|
| `image` | file | yes | jpg/png image |
| `persons` | string (JSON array of `Person`) | no (default `[]`) | Persons from person-service |
| `image_id` | string | no | |

```bash
curl -F "image=@site.jpg" \
     -F 'persons=[{"id":1,"box":[100,150,220,480],"score":0.92,"track_id":1}]' \
     http://localhost:8002/v1/ppe/detect
```

**Response 200**: `PPEDetectResponse`

```json
{
  "image_id": "3f2b9c0e8d7a4b1c9e6f5a4d3c2b1a00",
  "ppe": [
    { "person_id": 1, "status": "non_compliant",
      "detections": [ { "label": "No-PPE", "item": "helmet", "box": [130.0, 150.0, 190.0, 210.0], "score": 0.88 },
                      { "label": "PPE", "item": "vest", "box": [110.0, 220.0, 215.0, 330.0], "score": 0.79 } ],
      "missing": ["helmet"], "not_seen": [] }
  ],
  "processing_ms": 0.08
}
```

| `status` | Meaning |
|---|---|
| `compliant` | every required item (`PPE_REQUIRED`, default helmet and vest) is seen worn, none is seen missing |
| `non_compliant` | at least one required item is seen missing (listed in `missing`) |
| `to_verify` | nothing conclusive: a required item is not seen at all (listed in `not_seen`), or no detection: human review |

`label` is exactly `"PPE"` (item worn) or `"No-PPE"` (item missing). `item` (`helmet`, `vest`, `gloves`, `goggles`,
`boots`, `mask`) says which item a box is about; it is `null`, and `missing` / `not_seen` are empty, with the 2-class
model v1, which does not tell the items apart (its rule: any `No-PPE` = `non_compliant`, any `PPE` = `compliant`).
**Errors**: `422` if `persons` is not a valid `Person` array.

---

## vehicle-service (8003)

### `POST /v1/vehicles/detect`

**Request**: same fields as `ppe-service` (`image`, `persons`, `image_id`). `persons` is used to compute proximity.

**Response 200**: `VehicleDetectResponse`

```json
{
  "image_id": "3f2b9c0e8d7a4b1c9e6f5a4d3c2b1a00",
  "vehicles": [
    { "id": 1, "label": "forklift", "box": [600.0, 300.0, 900.0, 600.0], "score": 0.9 }
  ],
  "proximity": [
    { "person_id": 1, "vehicle_id": 1, "distance_m": 4.4, "level": "warning" },
    { "person_id": 2, "vehicle_id": 1, "distance_m": 0.45, "level": "danger" }
  ],
  "processing_ms": 0.1
}
```

**Proximity** (stub calibration): distance from a person's foot point to the closest point of the vehicle box,
divided by `PIXELS_PER_METER` (default 100). `danger` if `< DANGER_DISTANCE_M` (2.0), `warning` if `< WARNING_DISTANCE_M` (5.0), else `safe`.
One entry per (person, vehicle) pair.

---

## face-id-service (8004, innovation)

### `POST /v1/faces/identify`

**Request**: `image`, `persons`, `image_id` (same as ppe-service). **Response 200**: `FaceIdResponse`

```json
{
  "image_id": "3f2b9c0e8d7a4b1c9e6f5a4d3c2b1a00",
  "identities": [
    { "person_id": 1, "name": "demo-worker", "similarity": 0.83, "matched": true, "view": "front",
      "face_box": [100.0, 150.0, 220.0, 216.0] }
  ],
  "processing_ms": 0.05
}
```

`matched = similarity >= threshold` (threshold calibrated on FAR/FRR). `name` is `null` when not matched.
`view` is the enrolled view used for the comparison, chosen from the head pose (yaw / pitch / roll).

## behavior-service (8005, innovation)

### `POST /v1/behaviors/detect`

**Request**: `image`, `persons`, `image_id`. **Response 200**: `BehaviorDetectResponse`

```json
{
  "image_id": "3f2b9c0e8d7a4b1c9e6f5a4d3c2b1a00",
  "behaviors": [ { "person_id": 1, "label": "phone", "box": [172.0, 183.0, 220.0, 232.5], "score": 0.74 } ],
  "processing_ms": 0.04
}
```

`label` is `"phone"` or `"cigarette"`. `person_id` is `null` if the detection is not inside any person box.

## fire-service (8006, innovation)

### `POST /v1/fire/detect`

**Request**: `image`, `image_id`. **Response 200**: `FireDetectResponse`

```json
{
  "image_id": "3f2b9c0e8d7a4b1c9e6f5a4d3c2b1a00",
  "hazards": [ { "label": "smoke", "box": [900.0, 40.0, 1100.0, 200.0], "score": 0.66, "level": "warning" } ],
  "processing_ms": 0.03
}
```

`level`: `danger` for fire, `warning` for smoke only.

---

## Model reference

| Model | Fields |
|---|---|
| `Person` | `id: int`, `box: Box`, `score: float`, `track_id: int \| null` |
| `PPEDetection` | `label: "PPE" \| "No-PPE"`, `box: Box`, `score: float`, `item: PPEItem \| null` |
| `PPEResult` | `person_id: int`, `status: "compliant" \| "non_compliant" \| "to_verify"`, `detections: PPEDetection[]`, `missing: PPEItem[]`, `not_seen: PPEItem[]` |
| `PPEItem` | `"helmet" \| "vest" \| "gloves" \| "goggles" \| "boots" \| "mask"` |
| `Vehicle` | `id: int`, `label: str`, `box: Box`, `score: float` |
| `Proximity` | `person_id: int`, `vehicle_id: int`, `distance_m: float`, `level: "safe" \| "warning" \| "danger"` |
| `ZoneStatus` | `zone: str`, `type: "forbidden" \| "capacity"`, `count: int`, `max: int \| null`, `alert: bool` |
| `ZoneConfig` | `name: str`, `type: "forbidden" \| "capacity"`, `polygon: Point[] (≥3)`, `max: int \| null` |
| `Identity` | `person_id: int`, `name: str \| null`, `similarity: float [-1, 1]`, `matched: bool`, `view: "front" \| "left" \| "right" \| "up" \| "unknown"`, `face_box: Box \| null` |
| `Behavior` | `person_id: int \| null`, `label: "phone" \| "cigarette"`, `box: Box`, `score: float` |
| `Hazard` | `label: "fire" \| "smoke"`, `box: Box`, `score: float`, `level: "warning" \| "danger"` |
| `AnalyzeResponse` | `image_id`, `persons`, `ppe`, `vehicles`, `proximity`, `zones`, `identities`, `behaviors`, `hazards`, `warnings: str[]`, `processing_ms` |

Schema version: `0.3.0` (`SCHEMA_VERSION`, returned by `/health`). 0.3.0 adds `PPEDetection.item`,
`PPEResult.missing` and `PPEResult.not_seen`, all optional with defaults: clients of 0.2.0 keep working.
