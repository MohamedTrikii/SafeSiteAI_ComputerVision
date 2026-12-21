---
key: P11
title: [Product][Service] camera-worker: registered cameras analysed continuously
labels: area:infra, type:service, priority:high
milestone: 3
assignee: MOHAMED
status: ready
---
### Context
**CRISP-DM phase 6, deployment** (planning the deployment): see docs/report/02-ppe-module.md, section 2.11.

Live analysis today runs in the browser tab. A site needs analysis that runs 24/7, console open or not.

### Acceptance criteria
- [ ] One loop per enabled camera (RTSP / HTTP), newest frame only, automatic reconnection (reuse dashboard/stream.py)
- [ ] Analysis interval per camera; results sent to alert-service
- [ ] Camera status: online / offline / last frame time
- [ ] Runs in docker compose; cameras added or removed without restart

{{DOD}}
