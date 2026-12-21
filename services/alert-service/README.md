# alert-service (HSE console, #26)

Turns analyses into alerts a manager can act on. camera-worker (#25) posts one `Observation` per analysed frame;
the service applies the camera's **zone rules**, raises an **alert** only when the violation is seen on **k of the
last n** analyses, saves the **evidence**, and keeps each alert's **lifecycle** with an audit trail. The console (#28)
and the notifier (#27) read and update the alerts.

Contract 0.4.0: models in [`shared/schemas.py`](../../shared/schemas.py), routes and examples in
[`docs/api-contracts.md`](../../docs/api-contracts.md#alert-service-8007-hse-console). Port **8007**.

## How an alert is born

1. **Rules** ([`rules.py`](rules.py)): a person is in a zone when their foot point is inside the polygon. Per person:
   missing required PPE (`PPEResult.missing`), forbidden zone, vehicle closer than the minimum distance. Per zone:
   more persons than allowed. Only during the rule's active hours (site time zone, `SITE_TZ`).
2. **Confirmation** ([`confirm.py`](confirm.py)): a violation (same rule, same kind, same person: `track_id` when
   tracking runs) must be seen on `CONFIRM_K` of the last `CONFIRM_N` analyses of the camera (3 of 5).
3. **Cooldown**: the same violation raises no new alert for `COOLDOWN_S` (600 s); the open alert's `last_seen` is
   updated instead.
4. **Evidence** ([`evidence.py`](evidence.py)): the annotated frame (zone in yellow, persons in green, the person
   concerned in red with the detail) and a close-up of the person, in `EVIDENCE_DIR/<alert id>/`. A missing-PPE
   alert also keeps a **training image** (`review.jpg`: the frame, grey except the person, faces pixelated) and the
   model's boxes for the person (`review.json`): see [Retraining data](#retraining-data-p15-29).
5. **Lifecycle**: `new → seen → confirmed / rejected → closed`; a `new` alert is `escalated` after
   `ESCALATION_DANGER_S` (120 s) or `ESCALATION_WARNING_S` (300 s). A decision sent straight from a notification
   marks the alert seen first. Every change is logged: `GET /v1/alerts/{id}/history` (who, when, from, to, note).

The confirmation state is in memory: after a restart, confirmation starts again from the next analyses. Cameras,
rules, alerts and the audit trail are in SQLite (`ALERT_DB`).

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `ALERT_DB` | `data/alerts.db` (`/app/data/alerts.db` in Docker) | SQLite file |
| `EVIDENCE_DIR` | `data/evidence` | annotated frames and close-ups |
| `CONFIRM_K` / `CONFIRM_N` | 3 / 5 | k of the last n analyses |
| `COOLDOWN_S` | 600 | seconds without a new alert for the same violation |
| `ESCALATION_DANGER_S` / `ESCALATION_WARNING_S` | 120 / 300 | escalation delay of a `new` alert |
| `ESCALATION_CHECK_S` | 15 | escalation check period |
| `SITE_TZ` | `Africa/Tunis` | time zone of the rules' active hours |
| `RETENTION_DAYS` | 90 | evidence of `rejected` / `closed` alerts is deleted after this many days (0 = kept) |
| `WORKER_TOKEN` | (empty: internal routes closed) | shared secret with camera-worker |

## Retraining data (P15, #29)

CRISP-DM phase 6 (monitoring and maintenance) back to phases 2 and 3: the manager's decisions become labelled data
for the next PPE model ([report, section 2.11](../../docs/report/02-ppe-module.md)).

| Decision | Label of the model's No-PPE box of each missing item |
|---|---|
| `true_violation` | `no_<item>` (positive example) |
| `false_alarm`, reason `ppe_worn` | `<item>` (hard negative: what the model got wrong) |
| `false_alarm`, other reasons | not exported (no box can be labelled), listed in `manifest.json` with the reason |

```bash
curl -o field.zip "http://localhost:8007/v1/export?since=2027-01-01T00:00:00%2B01:00"
```

Then upload the zip's content as the private Kaggle Dataset `safesiteai-field-reviews`, attach it to
`kaggle/ppe/prepare_ppe_data.ipynb` (source `field`, train only) and run the prep: see
[kaggle/ppe/README.md](../../kaggle/ppe/README.md).

* **Only the reviewed items are labelled.** The other boxes near the person are the model's and were not checked.
  The file name prefix (`helmet__`, `helmet+vest__`) is the notebook's annotation group, so the other classes are
  not counted as background on these images.
* **The frame, grey except the person** (box + 25 %): the other persons of the frame were not reviewed, so they are
  hidden. The frame keeps its size: the training resizes the shorter side to 800 px, and a close-up alone would be
  enlarged about 9 times; here the heads keep their real scale (v4 lost recall on small heads, report section 2.10).
* **Faces** are pixelated before `review.jpg` is written: face-id-service face boxes, the face zone of each head
  box (lower 55 % and half a box below; the top of the head, where the helmet is, stays sharp) and the top 18 % of
  every person without a detected head. Mask and goggles are worn on the face: their alerts are never exported.
* **Retention**: once an hour, the evidence folder (snapshot, close-up, training image) of `rejected` and
  `closed` alerts older than `RETENTION_DAYS` is deleted, and the deletion is logged in the alert's history. An
  export only holds what is still kept; the Kaggle copy then follows the training data rules
  ([docs/datasets.md](../../docs/datasets.md)).

## Run and test

```bash
cd services/alert-service
pip install -r requirements-dev.txt
py -m pytest -q                                            # rules, k-of-n, cooldown, API lifecycle, export
PYTHONPATH=../.. uvicorn main:app --port 8007              # API docs: http://localhost:8007/docs
```

With Docker: `docker compose up alert-service` (data kept in `services/alert-service/data/`, git-ignored).
