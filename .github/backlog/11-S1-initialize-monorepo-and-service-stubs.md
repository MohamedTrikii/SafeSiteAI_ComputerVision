---
key: S1
title: [Setup] Initialize monorepo and service stubs
labels: area:infra, type:service, priority:high
milestone: 1
assignee: MOHAMED
status: ready
---
### Context
Monorepo skeleton so every member can work in parallel against stable stubs.

### Acceptance criteria
- [ ] services/{person,ppe,vehicle,orchestrator,face-id,behavior,fire} each with main.py (FastAPI, GET /health, stub POST /v1/...), requirements.txt, Dockerfile (python:3.11-slim), README.md
- [ ] dashboard/ Streamlit stub calling the orchestrator
- [ ] kaggle/{ppe,vehicle,person,fire,behavior}/ README.md + kernel-metadata.json (enable_gpu true)
- [ ] .gitignore covers weights, data, secrets

{{DOD}}
