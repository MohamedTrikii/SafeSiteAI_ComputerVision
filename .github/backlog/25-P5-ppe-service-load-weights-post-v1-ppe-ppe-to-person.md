---
key: P5
title: [PPE][Service] ppe-service: load weights, POST /v1/ppe, PPE-to-person association, status
labels: area:ppe, type:service, priority:high
milestone: 2
assignee: MOHAMED
status: ready
---
### Context
Replace the stub in services/ppe-service with the trained model.

### Acceptance criteria
- [ ] Weights loaded once at startup from /app/weights (mounted, git-ignored)
- [ ] POST /v1/ppe/detect returns PPEDetectResponse (contract unchanged)
- [ ] Each PPE / No-PPE box associated to a person box
- [ ] Status per person: compliant / non_compliant / to_verify, thresholds configurable by env vars
- [ ] Service still starts (degraded stub mode + log) when weights are missing

{{DOD}}
