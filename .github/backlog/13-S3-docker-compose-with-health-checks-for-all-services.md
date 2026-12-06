---
key: S3
title: [Setup] docker-compose with health checks for all services
labels: area:infra, priority:high
milestone: 1
assignee: MOHAMED
status: ready
---
### Context
Everything must start with `docker compose up`.

### Acceptance criteria
- [ ] Ports: orchestrator 8000, person 8001, ppe 8002, vehicle 8003, face-id 8004, behavior 8005, fire 8006, dashboard 8501
- [ ] HEALTHCHECK on every container; orchestrator waits for healthy dependencies
- [ ] Weights mounted read-only from git-ignored folders
- [ ] `curl -F image=@x.jpg localhost:8000/v1/analyze` returns a valid AnalyzeResponse

{{DOD}}
