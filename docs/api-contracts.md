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
| alert-service (HSE console, 0.4.0) | 8007 | Mohamed Triki |
| notifier (HSE console, 0.5.0) | 8008 | Mohamed Triki |
| camera-worker (HSE console) | 8009 | Mohamed Triki |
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

## alert-service (8007, HSE console)

Cameras, zone rules, alerts and decisions of the HSE console ([product vision](product-vision.md), sections 5 and 7).
camera-worker sends one `Observation` per analysed frame; the console and the notifier read and update the alerts.
All times are ISO 8601 **with a time zone**. Ids are strings chosen by the service.

| Route | Request | Response |
|---|---|---|
| `GET /v1/cameras` | | `Camera[]` |
| `POST /v1/cameras` | `CameraCreate` (JSON) | `Camera`, 201 |
| `GET /v1/cameras/{camera_id}` | | `Camera` (404 if unknown) |
| `PATCH /v1/cameras/{camera_id}` | any `CameraCreate` field | `Camera` |
| `DELETE /v1/cameras/{camera_id}` | | 204 (its rules too; its alerts are kept) |
| `GET /v1/cameras/{camera_id}/rules` | | `ZoneRule[]` |
| `POST /v1/cameras/{camera_id}/rules` | `ZoneRuleCreate` (JSON) | `ZoneRule`, 201 |
| `PATCH /v1/rules/{rule_id}` | any `ZoneRuleCreate` field | `ZoneRule` |
| `DELETE /v1/rules/{rule_id}` | | 204 |
| `POST /v1/observations` | multipart: `image` (file), `observation` (JSON `Observation`) | `{"alerts": Alert[]}`: alerts raised or updated by this frame |
| `GET /v1/alerts` | query: `status`, `camera_id`, `severity`, `since` (time), `limit` (default 50) | `Alert[]`, newest first |
| `GET /v1/alerts/{alert_id}` | | `Alert` |
| `POST /v1/alerts/{alert_id}/seen` | | `Alert` (`new` / `escalated` → `seen`) |
| `POST /v1/alerts/{alert_id}/decision` | `Decision` (JSON) | `Alert` (`seen` → `confirmed` or `rejected`; a `new` or `escalated` alert is marked `seen` first: decision from a notification) |
| `POST /v1/alerts/{alert_id}/close` | | `Alert` (`confirmed` → `closed`) |
| `GET /v1/stats` | query: `since` (date), `camera_id` | `ZoneDayStats[]`: daily counters per zone (compliance rate) |
| `GET /v1/alerts/{alert_id}/history` | | audit trail: `[{"at", "from_status", "to_status", "by", "note"}]`, oldest first |
| `GET /v1/alerts/{alert_id}/snapshot.jpg`, `/crop.jpg` | | JPEG (404 once deleted after the retention period) |
| `GET /v1/export` | query: `since`, `until` (times), `camera_id` | zip: reviewed missing-PPE alerts as COCO training data (below) |

**Internal routes** (camera-worker only, header `X-Worker-Token` = the shared `WORKER_TOKEN`; 401 if wrong, 403 if
the service has no token):

| Route | Request | Response |
|---|---|---|
| `GET /internal/cameras` | | `Camera[]` with the **full** stream URL (credentials included) |
| `POST /internal/cameras/{camera_id}/status` | `{"status": "online" \| "offline" \| "unknown"}` | `Camera` (URL masked) |

camera-worker (8009) serves only `GET /health`, `GET /v1/status` (state of each camera loop) and
`GET /v1/cameras/{camera_id}/frame.jpg` (newest analysed frame: background of the console's zone editor, 404 before
the first analysis).

**Export for retraining** (`GET /v1/export`, P15 #29): the layout of a Roboflow COCO export, read by
`kaggle/ppe/prepare_ppe_data.ipynb` as the source `field`:

```
train/_annotations.coco.json   categories 1-12 = helmet, vest, no_helmet, no_vest, gloves, no_gloves, goggles,
                               no_goggles, boots, no_boots, mask, no_mask; bbox = [x, y, width, height] in pixels;
                               each image also carries alert_id, camera_id, confirmed_at, missing, verdict, reason
train/<items>__<alert id>.jpg  the frame at its size, grey except the person (box + 25 %), faces pixelated
manifest.json                  every reviewed alert: exported or not, and why
```

Labels come from the decision: `true_violation` → the model's No-PPE box of each missing item becomes
`no_<item>`; `false_alarm` with reason `ppe_worn` → the same box becomes `<item>` (hard negative). Other false-alarm
reasons, alerts without a training image and mask / goggles alerts (worn on the face) are listed in the manifest only.
Response header `X-Export-Images`: number of images.

A status change not allowed by `ALERT_TRANSITIONS` returns **409**. A camera `url` holding credentials is returned
masked (`rtsp://***@10.0.0.5/stream1`): it is never sent back in clear.

Alert lifecycle (product vision 5.5):

```
new --> seen --> confirmed (Decision: true_violation) --> closed
 |        ^  \-> rejected  (Decision: false_alarm)
 v        |
escalated (no reaction within the escalation delay)
```

### `POST /v1/cameras`

```json
{ "name": "Grue nord", "url": "rtsp://user:pass@10.0.0.5/stream1", "site": "Chantier A", "location": "Aire de levage" }
```

**Response 201**: `Camera`

```json
{ "id": "cam-1", "name": "Grue nord", "url": "rtsp://***@10.0.0.5/stream1", "site": "Chantier A",
  "location": "Aire de levage", "enabled": true, "analysis_interval_s": 3.0, "status": "unknown",
  "last_frame_at": null }
```

### `POST /v1/cameras/{camera_id}/rules`

```json
{
  "name": "Aire de levage",
  "polygon": [[120, 340], [860, 320], [900, 700], [80, 710]],
  "required_ppe": ["helmet", "vest"],
  "forbidden": false,
  "max_persons": null,
  "min_vehicle_distance_m": 3.0,
  "active_hours": { "start": "07:00:00", "end": "18:00:00", "days": [0, 1, 2, 3, 4, 5] }
}
```

A rule needs at least one of `required_ppe`, `forbidden`, `max_persons`, `min_vehicle_distance_m` (else 422).
`active_hours: null` = always active; `end` before `start` spans midnight.

### `GET /v1/alerts/{alert_id}`

```json
{
  "id": "al-20261221-0042", "camera_id": "cam-1", "rule_id": "r-3",
  "kind": "missing_ppe", "severity": "warning", "status": "new",
  "person_track_id": 7, "missing": ["helmet"],
  "detail": "EPI manquant : casque · zone Aire de levage",
  "first_seen": "2026-12-21T09:14:02+01:00",
  "confirmed_at": "2026-12-21T09:14:05+01:00",
  "last_seen": "2026-12-21T09:14:06+01:00",
  "snapshot": "/v1/alerts/al-20261221-0042/snapshot.jpg",
  "crop": "/v1/alerts/al-20261221-0042/crop.jpg",
  "decision": null
}
```

`kind` → `severity`: `forbidden_zone` and `vehicle_proximity` are `danger`; `missing_ppe` and `capacity` are
`warning`. `confirmed_at` is when *k* of the last *n* analyses showed the violation (default 3 of 5): the alert does not
exist before.

### `POST /v1/alerts/{alert_id}/decision`

```json
{ "verdict": "true_violation", "action": "verbal_reminder", "comment": "rappel fait sur place",
  "by": "chef.chantier", "at": "2026-12-21T09:16:40+01:00" }
```

```json
{ "verdict": "false_alarm", "reason": "ppe_worn", "comment": "casque bien porté, mal vu de dos",
  "by": "chef.chantier", "at": "2026-12-21T09:17:10+01:00" }
```

A true violation needs `action`; a false alarm needs `reason` (else 422). **Response 200**: the `Alert`, `status`
`confirmed` or `rejected`, `decision` filled in.

---

## notifier (8008, HSE console)

Tells the right people about each alert (product vision 5.4). It reads the `new` and `escalated` alerts of
alert-service every few seconds: a `new` alert goes to the **level-1** recipients whose cameras, zones and severities
match; an `escalated` one (nobody reacted within the delay) to the **next level up** that has a matching recipient,
else to level 1 again. Each alert goes once per recipient, channel and event.

| Route | Request | Response |
|---|---|---|
| `GET /v1/status` | | `{"telegram": bool, "email": bool, "last_poll", "last_error"}`: channels configured on the server |
| `GET /v1/recipients` | | `Recipient[]` |
| `POST /v1/recipients` | `RecipientCreate` (JSON) | `Recipient`, 201 (422 without any channel) |
| `GET`, `PATCH`, `DELETE /v1/recipients/{id}` | `PATCH`: any `RecipientCreate` field | `Recipient` / 204 |
| `POST /v1/recipients/{id}/test` | | `Notification[]`: one test message per channel (409 if none is available) |
| `POST /v1/digest` | | `Notification[]`: today's summary e-mailed now (409 if e-mail is off) |
| `GET /v1/notifications` | query: `alert_id`, `since` (time), `limit` (default 200) | `Notification[]`, newest first: delivery log |

**Telegram**: annotated photo + caption (severity, kind, missing items, camera, site, zone, site time, detail) and
two buttons. *Vraie infraction* then asks the action taken, *Fausse alerte* the reason; the choice is sent to
`POST /v1/alerts/{id}/decision` of alert-service with the recipient's name (`by`) and the comment
`décidé depuis Telegram`, and the buttons disappear from every message about the alert. Only chats registered as a
recipient can decide. `/start` sent to the bot answers with the chat id to register. Long polling: the site server
needs no public address.

**E-mail**: subject `SafeSiteAI <severity> - <kind> - <camera>`, the same text, the annotated photo attached and a
link `CONSOLE_URL/?alert=<id>` that opens the alert in the console.

**Daily summary** (e-mail, every day after `DIGEST_TIME`, 18:00 site time): per recipient, the day's alerts of
their cameras and zones (count, danger, judged, field precision), the compliance rate per zone and the alerts still
open, with a link to the console.

`POST /v1/recipients` (`RecipientCreate`):

```json
{"name": "Leila Ben Salah", "level": 2, "telegram_chat_id": 123456789, "email": "leila@entreprise.tn",
 "camera_ids": ["cam-7f3a"], "rule_ids": [], "severities": ["danger", "warning"], "enabled": true}
```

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
| `CameraCreate` | `name: str`, `url: str`, `site: str`, `location: str \| null`, `enabled: bool = true`, `analysis_interval_s: float = 3.0` (0.2 to 3600) |
| `Camera` | `CameraCreate` + `id: str`, `status: "online" \| "offline" \| "unknown"`, `last_frame_at: time \| null` |
| `ActiveHours` | `start: "HH:MM:SS"`, `end: "HH:MM:SS"`, `days: int[]` (0 = Monday … 6 = Sunday, default all) |
| `ZoneRuleCreate` | `name: str`, `polygon: Point[] (≥3)`, `required_ppe: PPEItem[]`, `forbidden: bool`, `max_persons: int \| null`, `min_vehicle_distance_m: float \| null`, `active_hours: ActiveHours \| null`, `enabled: bool` |
| `ZoneRule` | `ZoneRuleCreate` + `id: str`, `camera_id: str` |
| `Decision` | `verdict: "true_violation" \| "false_alarm"`, `reason: "ppe_worn" \| "not_a_person" \| "outside_zone" \| "blurry_image" \| "other" \| null`, `action: "verbal_reminder" \| "task_stopped" \| "ppe_provided" \| "training" \| "other" \| null`, `comment: str \| null`, `by: str`, `at: time` |
| `Alert` | `id`, `camera_id`, `rule_id`, `kind: "missing_ppe" \| "forbidden_zone" \| "capacity" \| "vehicle_proximity"`, `severity: "danger" \| "warning"`, `status: "new" \| "seen" \| "escalated" \| "confirmed" \| "rejected" \| "closed"`, `person_track_id: int \| null`, `missing: PPEItem[]`, `detail: str`, `first_seen`, `confirmed_at`, `last_seen`, `snapshot: str`, `crop: str \| null`, `decision: Decision \| null` |
| `Observation` | `camera_id: str`, `captured_at: time`, `analysis: AnalyzeResponse` |
| `RecipientCreate` | `name`, `level: 1 \| 2 \| 3` (1 = site manager, 2 = HSE manager, 3 = director), `telegram_chat_id: int \| null`, `email: str \| null` (at least one of the two), `camera_ids: str[]`, `rule_ids: str[]` (empty = all), `severities: Severity[]`, `enabled: bool` |
| `Recipient` | `RecipientCreate` + `id` |
| `Notification` | `alert_id: str \| null` (null for a test), `recipient_id`, `channel: "telegram" \| "email"`, `event: "new" \| "escalated" \| "test" \| "digest"`, `at`, `ok: bool`, `detail: str` (error) |
| `ZoneDayStats` | `camera_id`, `rule_id`, `day: date`, `analyses: int`, `person_checks: int`, `violations: int`, `compliance_rate: float \| null` (computed: 1 − violations / person_checks) |

Schema version: `0.5.0` (`SCHEMA_VERSION`, returned by `/health`). 0.5.0 adds the notifier models (`Recipient`,
`RecipientCreate`, `Notification`), used by the notifier only: no existing model changes. 0.4.0 adds the HSE console models (`Camera`,
`ZoneRule`, `Alert`, `Decision`, `Observation` and their enums), used by alert-service only: no existing model
changes. Earlier: 0.3.0 adds `PPEDetection.item`,
`PPEResult.missing` and `PPEResult.not_seen`, all optional with defaults: clients of 0.2.0 keep working.
