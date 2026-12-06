# orchestrator

Main module · port **8000** · owner: unassigned (epic E3), shared

> Status: **stub**. Returns valid dummy JSON matching `shared/schemas.py`. No ML yet.

## Goal

Single entry point. Calls person-service, then PPE + vehicle + innovation services in parallel, then applies zone and capacity rules.

## Routes

| Method | Route | Input | Output |
|---|---|---|---|
| `GET` | `/health` | | `HealthResponse` |
| `POST` | `/v1/analyze` | `image`, `zones` (opt. JSON array of ZoneConfig) | `AnalyzeResponse` |
| `GET` | `/v1/zones` |  | `list[ZoneConfig]` |

Contracts and examples: [docs/api-contracts.md](../../docs/api-contracts.md). Swagger: http://localhost:8000/docs

## Run alone

```bash
pip install -r services/orchestrator/requirements.txt
PYTHONPATH=. uvicorn main:app --app-dir services/orchestrator --port 8000 --reload
```

## TODO

- [ ] Zone editor / per-camera zones
- [ ] Capacity over time (tracking)
- [ ] Alert history / persistence
- [ ] Timeouts and retries per service
