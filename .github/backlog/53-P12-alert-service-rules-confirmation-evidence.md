---
key: P12
title: [Product][Service] alert-service: zone rules, k-of-n confirmation, evidence, alert lifecycle
labels: area:orchestrator, type:service, priority:high
milestone: 3
assignee: MOHAMED
status: ready
---
### Context
**CRISP-DM phase 6, deployment** (planning the deployment, and monitoring (decisions and audit trail)): see docs/report/02-ppe-module.md, section 2.11.

### Acceptance criteria
- [ ] Rules per zone applied to each analysis (PPE required, forbidden, capacity, vehicle distance, active hours)
- [ ] Alert only when the violation is seen on k of the last n analyses (default 3 of 5), configurable
- [ ] No repeat notification for the same camera / rule / person within a cooldown
- [ ] Evidence saved: annotated snapshot and person crop
- [ ] Lifecycle New -> Seen -> Confirmed / Rejected -> Closed, escalation after a delay, every change logged
- [ ] SQLite storage, REST API for the console, pytest for the confirmation and cooldown rules

{{DOD}}
