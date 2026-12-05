# SafeSiteAI

Computer-vision safety platform for construction and industrial sites, built as microservices.
From one camera image it detects **persons**, checks **PPE** compliance (helmet / vest), detects **vehicles**
and person-vehicle **proximity**, and applies **zone rules** (forbidden areas, capacity limits).

> Status: **skeleton**. Every service returns valid dummy data that matches the contracts; no ML is wired in yet.

## Architecture

```
                ┌──────────────┐
  dashboard ──▶ │ orchestrator │ :8000   zone & capacity rules (Shapely)
   :8501        └──────┬───────┘
                       │ 1. persons
                       ▼
               person-service :8001
                       │ 2. in parallel (asyncio.gather)
            ┌──────────┴──────────┐
            ▼                     ▼
     ppe-service :8002     vehicle-service :8003
```

| Path | What |
|---|---|
| `services/person-service/` | FastAPI, person detection (+ tracking) |
| `services/ppe-service/` | FastAPI, PPE / No-PPE detection per person |
| `services/vehicle-service/` | FastAPI, vehicle detection + proximity |
| `services/orchestrator/` | FastAPI, `/v1/analyze`, zone rules, `zones.json` |
| `dashboard/` | Streamlit UI |
| `shared/schemas.py` | Pydantic v2 models shared by all services |
| `kaggle/{ppe,vehicle,person}/` | Kaggle training notebooks + `kernel-metadata.json` |
| `docs/api-contracts.md` | Every route with request/response examples |

## Team

| Member | Area | Owns |
|---|---|---|
| Mohamed Triki | PPE | `services/ppe-service/`, `kaggle/ppe/` |
| Ibrahim Ben Abdallah | Vehicles | `services/vehicle-service/`, `kaggle/vehicle/` |
| Skandar Souissi | Persons | `services/person-service/`, `kaggle/person/` |

`shared/`, `services/orchestrator/`, `dashboard/` and `docs/` are shared: changes there need a review from another member.

## Run

Requirements: Docker + Docker Compose v2.

```bash
docker compose up --build        # add -d to run in the background
```

| URL | |
|---|---|
| http://localhost:8501 | Dashboard |
| http://localhost:8000/docs | Orchestrator Swagger UI |
| http://localhost:8001/docs, :8002/docs, :8003/docs | Service Swagger UIs |

Quick test:

```bash
curl -F "image=@any_image.jpg" http://localhost:8000/v1/analyze
```

Zones are configured in `services/orchestrator/zones.json` (pixels). Rebuild the orchestrator after editing it,
or pass a `zones` form field to `/v1/analyze` for a one-off override.

### Run one service without Docker

Services import `shared.schemas`, so run them with the repo root on `PYTHONPATH`:

```bash
pip install -r services/ppe-service/requirements.txt
PYTHONPATH=. uvicorn main:app --app-dir services/ppe-service --port 8002 --reload
```

The orchestrator reads `PERSON_SERVICE_URL`, `PPE_SERVICE_URL`, `VEHICLE_SERVICE_URL` (defaults: `http://localhost:800{1,2,3}`).

## Git workflow

* `main` is always runnable (`docker compose up` works). No direct pushes: everything goes through a pull request.
* One long-lived branch per member:
  * `feature/ppe`: Mohamed Triki
  * `feature/vehicle`: Ibrahim Ben Abdallah
  * `feature/person`: Skandar Souissi
* Flow:
  ```bash
  git checkout feature/ppe
  git pull origin main             # stay up to date with main
  # ... work, commit ...
  git push origin feature/ppe
  # open a pull request feature/ppe -> main, get one review, merge
  ```
* A contract change (`shared/schemas.py`) must update `docs/api-contracts.md` in the same PR and be reviewed by
  the members whose services consume it.
* Never commit weights (`*.pt`, `*.pth`), datasets (`data/`), `.env` or `kaggle.json`: they are in `.gitignore`.
* Commit messages: `feat(ppe): ...`, `fix(orchestrator): ...`, `docs: ...`, `chore: ...`.

## Training on Kaggle

Each `kaggle/<area>/` folder holds a notebook and a `kernel-metadata.json`, pushed with the Kaggle CLI.

1. `pip install kaggle`, then create an API token (Kaggle > Settings > API > *Create New Token*) and put
   `kaggle.json` in `~/.kaggle/` (Linux/macOS) or `C:\Users\<you>\.kaggle\` (Windows). Never commit it.
2. In `kaggle/<area>/kernel-metadata.json`, replace `<kaggle-username>` with your Kaggle username.
3. Push and run on Kaggle's GPU:
   ```bash
   kaggle kernels push -p kaggle/ppe
   kaggle kernels status <kaggle-username>/safesiteai-ppe-training
   ```
4. Download the outputs into the service's git-ignored `weights/` folder:
   ```bash
   kaggle kernels output <kaggle-username>/safesiteai-ppe-training -p services/ppe-service/weights
   ```

API keys used by notebooks (e.g. Roboflow) go in **Kaggle Secrets**, never in the notebook.
See `kaggle/<area>/README.md` for area-specific details.
