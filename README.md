# SafeSiteAI

AI safety monitoring for factories and construction sites, built as computer-vision microservices.
From one camera image it detects **persons**, checks **PPE** compliance (helmet / vest), detects **vehicles** and
person-vehicle **proximity**, and applies **zone rules** (forbidden areas, capacity limits). Innovation modules add
**fire / smoke**, **phone / cigarette** and **multi-view face identification**.

Models are trained on **Kaggle** (GPU), code lives on **GitHub**, work is tracked on the
**[SafeSiteAI Board](https://github.com/users/MohamedTrikii/projects/10)** (GitHub Project).

> **New on the team? Start with the [team guide (FR)](docs/guide-equipe.md).**

> Status: **skeleton**. Every service returns valid dummy data that matches the contracts; no ML is wired in yet.

## Team

| Member | GitHub | Main module | Owns |
|---|---|---|---|
| Mohamed Triki (lead) | @MohamedTrikii | PPE | `services/ppe-service/`, `kaggle/ppe/` |
| Ibrahim Ben Abdallah | @Ibrahim5501 | Vehicles & proximity | `services/vehicle-service/`, `kaggle/vehicle/` |
| Skandar Souissi | @skandarsouissi | Persons & tracking | `services/person-service/`, `kaggle/person/` |

Innovation tasks (fire, behaviour, face ID) and the orchestrator epic are unassigned: take the issue on the board.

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
| `dashboard/` | Streamlit UI |
| `shared/schemas.py` | Pydantic v2 contracts shared by all services |
| `kaggle/<module>/` | Kaggle notebooks + `kernel-metadata.json` |
| `docs/` | [API contracts](docs/api-contracts.md), [git workflow](docs/git-workflow.md), [datasets](docs/datasets.md) |
| `scripts/setup_github.sh` | creates repo, labels, milestones, board, issues, branch protection |

Each service has a README with its goal, routes and TODO.

## Run

Requirements: Docker + Docker Compose v2.

```bash
docker compose up --build        # add -d to run in the background
```

| URL | |
|---|---|
| http://localhost:8501 | Dashboard |
| http://localhost:8000/docs | Orchestrator Swagger UI |
| http://localhost:8001/docs … :8006/docs | Service Swagger UIs (person, ppe, vehicle, face-id, behavior, fire) |

Quick test:

```bash
curl -F "image=@any_image.jpg" http://localhost:8000/v1/analyze
```

Zones are configured in `services/orchestrator/zones.json` (pixels). Rebuild the orchestrator after editing it,
or pass a `zones` form field to `/v1/analyze` for a one-off override.
To disable an innovation service, set its `*_SERVICE_URL` to `""` in `docker-compose.yml`.

### Run one service without Docker

Services import `shared.schemas`, so run them with the repo root on `PYTHONPATH`:

```bash
pip install -r services/ppe-service/requirements.txt
PYTHONPATH=. uvicorn main:app --app-dir services/ppe-service --port 8002 --reload
```

## Train on Kaggle

Each `kaggle/<module>/` folder holds a notebook and a `kernel-metadata.json` (`enable_gpu: true`), pushed with the Kaggle CLI.

1. `pip install --user kaggle`, then `py -m kaggle auth login` (browser). Never commit a Kaggle token.
2. `git config safesiteai.kaggleUser <your-kaggle-username>`: `scripts/kaggle.sh` fills `<kaggle-username>`
   in `kernel-metadata.json` at push time, so every member pushes under their own account.
3. API keys (Roboflow) go in **Kaggle Secrets**, attached to the notebook, never in the code.
4. Prepare the data once and publish it as a **private Kaggle Dataset** shared with the team
   (see [docs/datasets.md](docs/datasets.md)); training notebooks read it from `/kaggle/input/`.
5. Push, follow, download:
   ```bash
   bash scripts/kaggle.sh push   ppe/train
   bash scripts/kaggle.sh status ppe/train
   bash scripts/kaggle.sh output ppe/train services/ppe-service/weights
   ```

Weights go to the service's git-ignored `weights/` folder, mounted read-only by `docker-compose.yml`.

## Git workflow

Summary (details in [docs/git-workflow.md](docs/git-workflow.md)):

* `main` is protected (PR + 1 approval) and always runnable.
* One branch per member: `feature/ppe`, `feature/vehicle`, `feature/person`. Pull `main` into it every day.
* Commits: `feat(ppe): ... closes #12`. Each PR says `Closes #N` so its card moves to Done automatically.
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
