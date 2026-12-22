# SafeSiteAI

AI safety monitoring for factories and construction sites, built as computer-vision microservices.
From one camera image, SafeSiteAI runs **3 core modules** (PPE, vehicles, persons) and the orchestrator applies
**zone rules** (forbidden areas, capacity limits). Two **innovation modules**, fire / smoke and behaviour, are built
separately on top of them. The **HSE console** watches the registered cameras continuously, raises confirmed alerts,
notifies the site managers (Telegram, e-mail) and records their decisions.

## Modules

### Core modules

These three modules make up the product. Each one has an owner, a service and a Kaggle notebook. They are required: if
one fails, the analysis fails.

| Module | What it does | Output | Service | Owner |
|---|---|---|---|---|
| **PPE** | Detects helmets and vests (worn or missing) and assigns them to each person | `compliant` / `non_compliant` / `to_verify` per person | `ppe-service` :8002 | Mohamed Triki |
| **Vehicles** | Detects vehicles and machinery (forklifts, excavators, trucks) and measures the distance to each person | `safe` / `warning` / `danger` per person-vehicle pair | `vehicle-service` :8003 | Ibrahim Ben Abdallah |
| **Persons** | Detects every person (and tracks them in video). The other modules and the zone rules all start from these detections | person boxes + `track_id` | `person-service` :8001 | Skandar Souissi |

### Innovation modules

These extensions sit outside the core scope. They are **best effort**: the orchestrator calls them when they are
enabled, and if one of them fails or is turned off, the core analysis still runs.

| Module | What it does | Output | Service | Dataset |
|---|---|---|---|---|
| **Fire / smoke** | Detects flames and smoke in the scene | `danger` for fire, `warning` for smoke only | `fire-service` :8006 | D-Fire (CC0) |
| **Behaviour** | Detects phone use and smoking, and assigns each detection to a person | `phone` / `cigarette` per person | `behavior-service` :8005 | Roboflow (see [datasets](docs/datasets.md)) |

Models are trained on **Kaggle** (GPU), code lives on **GitHub**, work is tracked on the
**[SafeSiteAI Board](https://github.com/users/MohamedTrikii/projects/10)** (GitHub Project).

### HSE console

Turns the analyses into decisions on site ([product vision](docs/product-vision.md), report section 1.5).

| Service | What it does | Port |
|---|---|---|
| `camera-worker` | analyses every registered camera continuously, newest frame at the camera's interval | :8009 |
| `alert-service` | zone rules (required PPE, forbidden zone, max persons, vehicle distance, active hours), alert on 3 of the last 5 analyses, evidence, lifecycle and audit trail, daily compliance, export of reviewed alerts for retraining | :8007 |
| `notifier` | Telegram (photo + *Vraie infraction* / *Fausse alerte* buttons), e-mail with the photo, escalation to the next level, daily e-mail summary | :8008 |
| `dashboard` | pages Alertes, Caméras et zones, Indicateurs, Notifications, Sources | :8501 |

> Status: the PPE model v2 (4 classes) runs in `ppe-service`; the HSE console V1 is in review (PRs to `develop`).
> The other modules follow their owners' issues on the board.

## Team

| Member | GitHub | Main module | Owns |
|---|---|---|---|
| Mohamed Triki (lead) | @MohamedTrikii | PPE | `services/ppe-service/`, `kaggle/ppe/` |
| Ibrahim Ben Abdallah | @Ibrahim5501 | Vehicles & proximity | `services/vehicle-service/`, `kaggle/vehicle/` |
| Skandar Souissi | @skandarsouissi | Persons & tracking | `services/person-service/`, `kaggle/person/` |

The innovation modules (fire, behaviour) and the orchestrator epic have no owner yet: take the issue on the board.

## Architecture

```
                ┌──────────────┐
  dashboard ──▶ │ orchestrator │ :8000   zone & capacity rules (Shapely)
   :8501        └──────┬───────┘
                       │ 1. persons
                       ▼
               person-service :8001
                       │ 2. all in parallel (asyncio.gather)
   ┌──────────────┬────┴─────────┬────────────────┬───────────────┐
   ▼              ▼              ▼                ▼               ▼
 ppe :8002   vehicle :8003   face-id :8004   behavior :8005   fire :8006
 (required)  (required)      └──────── innovation, best effort ──────┘
```

| Path | What |
|---|---|
| `services/person-service/` | person detection (+ tracking) |
| `services/ppe-service/` | PPE / No-PPE detection, status per person |
| `services/vehicle-service/` | vehicle detection + proximity |
| `services/orchestrator/` | `/v1/analyze`, zone rules, `zones.json` |
| `services/face-id-service/` | innovation: multi-view face recognition (FaceNet) |
| `services/behavior-service/` | innovation: phone / cigarette detection |
| `services/fire-service/` | innovation: fire / smoke detection (D-Fire) |
| `services/camera-worker/` | HSE console: continuous analysis of the registered cameras |
| `services/alert-service/` | HSE console: cameras, zone rules, alerts, decisions, statistics, retraining export |
| `services/notifier/` | HSE console: Telegram, e-mail, escalation, daily summary |
| `dashboard/` | Streamlit HSE console and one-off analysis (image, video, live camera) |
| `shared/schemas.py` | Pydantic v2 contracts shared by all services |
| `kaggle/<module>/` | Kaggle notebooks + `kernel-metadata.json` |
| `docs/` | [API contracts](docs/api-contracts.md), [git workflow](docs/git-workflow.md), [datasets](docs/datasets.md) |
| `scripts/setup_github.sh` | creates repo, labels, milestones, board, issues, branch protection |

Each service has a README with its goal, routes and TODO.

## Run

**On Windows, double-click `start.bat` to start and `stop.bat` to stop** (scripts in `scripts/`):

| Command | What runs | Open |
|---|---|---|
| `start.bat` | light mode, no Docker: PPE model (ppe-service, port 8012) + console (port 8502). Fits an 8 GB laptop; the **Test PPE** page works, the pages that need the other services say they cannot reach them | http://localhost:8502/ppe_test |
| `start.bat docker` | the full stack with Docker (images built one at a time the first time) | http://localhost:8501 |
| `stop.bat` | stops both modes (only this project's containers) | |

Light mode needs the Python packages once: `py -m pip install -r services/ppe-service/requirements.txt -r dashboard/requirements.txt`.
Logs: `.run/` (git-ignored).

By hand, requirements: Docker + Docker Compose v2.

```bash
docker compose up --build        # add -d to run in the background
```

On a laptop with 8 GB of RAM, build the images one at a time the first time (building them all in parallel can
crash the Docker engine), then start the stack. Running, it uses about 1.2 GB (ppe-service: about 470 MB).

```bash
for s in $(docker compose config --services); do docker compose build $s; done
docker compose up -d
```

| URL | |
|---|---|
| http://localhost:8501 | Dashboard |
| http://localhost:8000/docs | Orchestrator Swagger UI |
| http://localhost:8001/docs … :8009/docs | Service Swagger UIs (person, ppe, vehicle, face-id, behavior, fire, alert-service, notifier, camera-worker) |

Quick test:

```bash
curl -F "image=@any_image.jpg" http://localhost:8000/v1/analyze
```

Zones are configured in `services/orchestrator/zones.json` (pixels). Rebuild the orchestrator after editing it,
or pass a `zones` form field to `/v1/analyze` for a one-off override.
To disable an innovation service, set its `*_SERVICE_URL` to `""` in `docker-compose.yml`.

Secrets go in a git-ignored `.env` at the repo root, read by `docker compose`: `WORKER_TOKEN` (shared by
camera-worker and alert-service), `TELEGRAM_BOT_TOKEN`, `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `CONSOLE_URL`
(see [services/notifier/README.md](services/notifier/README.md)). Without them the console runs, with the internal
routes closed and the Telegram / e-mail channels off.

### HSE console

1. **Caméras et zones**: add a camera (RTSP / HTTP URL, site), test it, draw a zone on its image and choose its
   rule. camera-worker starts analysing it, console open or not.
2. **Notifications**: add the site manager (level 1) and the HSE manager (level 2) with their Telegram id (sent by
   the bot after `/start`) or e-mail; send a test message.
3. **Alertes**: confirmed alerts by severity, evidence, decision (true violation + action taken, or false alarm +
   reason), audit trail. The same decision can be taken from the Telegram buttons.
4. **Indicateurs**: compliance per zone and day, field precision, reaction time.

### Images, videos and live cameras

The dashboard has three sources. All of them call `POST /v1/analyze` one frame at a time.

| Source | Input | How |
|---|---|---|
| **Image** | upload, browser webcam photo, blank test frame | one analysis |
| **Video file** | mp4, avi, mov, mkv | one frame every N seconds of video, alerts per frame, event log, CSV export |
| **Live camera** | `rtsp://user:pass@ip:554/stream`, `http://ip:8080/video`, or a webcam index (`0`) | always the newest frame, reconnects when the stream is cut, Start / Stop |

* **Speed**: about 2.5 s per frame on a laptop CPU, so live analysis runs at about 1 frame every 3 s. That is enough
  to check PPE and zones; for smooth video, run ppe-service on a GPU (0.16 s per frame).
* **Laptop webcam**: Docker cannot reach it on Windows or macOS. Use the browser webcam photo, a phone camera app that
  streams over HTTP or RTSP, or run the dashboard on the host:
  `pip install -r dashboard/requirements.txt` then `ORCHESTRATOR_URL=http://localhost:8000 streamlit run dashboard/app.py`.
* An alert goes into the event log when it **appears**, not on every frame. Following one person across frames needs
  `track_id` from person-service (persons epic).

### Run one service without Docker

Services import `shared.schemas`, so run them with the repo root on `PYTHONPATH`:

```bash
pip install -r services/ppe-service/requirements.txt
PYTHONPATH=. uvicorn main:app --app-dir services/ppe-service --port 8002 --reload
```

## Train on Kaggle

Each `kaggle/<module>/` folder holds a notebook and a `kernel-metadata.json` (`enable_gpu: true`), pushed with the Kaggle CLI.

1. `pip install kaggle`, then `kaggle auth login` (browser sign-in, credentials cached in `~/.kaggle/`; run it again
   when the CLI answers "Authentication required"). On Windows, a user install puts `kaggle.exe` in
   `%APPDATA%\Python\Python3xx\Scripts`: add it to `PATH` or call it with that path. Never commit credentials.
2. Replace `<kaggle-username>` in `kaggle/<module>/kernel-metadata.json`.
3. API keys (Roboflow) go in **Kaggle Secrets**, attached to the notebook, never in the code.
4. Prepare the data once and publish it as a **private Kaggle Dataset** shared with the team
   (see [docs/datasets.md](docs/datasets.md)); training notebooks read it from `/kaggle/input/`.
5. Push, follow, download:
   ```bash
   kaggle kernels push -p kaggle/ppe
   kaggle kernels status <kaggle-username>/safesiteai-ppe-data-prep
   kaggle kernels output <kaggle-username>/<kernel-slug> -p services/ppe-service/weights
   ```

Weights go to the service's git-ignored `weights/` folder, mounted read-only by `docker-compose.yml`.

## Git workflow

Summary (details in [docs/git-workflow.md](docs/git-workflow.md)):

* Your work goes on your own `feature/...` branch. At the end of **each issue**, a PR to **`develop`** (the default
  branch) with `Closes #N`.
* At the end of **each module**, its owner opens the PR `develop` → **`main`** titled `Étape N — <module>`: `main`
  holds only finished steps, numbered and described (tag `etape-N` + release).
* Commits reference the issue number: `feat(ppe): ... (#22)`.
* Never commit weights, data or secrets. `shared/schemas.py` changes need all 3 members.

## GitHub setup and backlog

Issues, labels and sprints live in [`.github/backlog/`](.github/backlog/README.md), one Markdown file per issue.
Edit the files, then sync:

```bash
bash scripts/setup_github.sh --dry-run                 # check the files, no GitHub call
bash scripts/setup_github.sh                           # first time: repo, branches, board, issues, protection
bash scripts/setup_github.sh --issues-only             # create new / newly "ready" issues
bash scripts/setup_github.sh --issues-only --update    # also push file edits to existing issues
```
