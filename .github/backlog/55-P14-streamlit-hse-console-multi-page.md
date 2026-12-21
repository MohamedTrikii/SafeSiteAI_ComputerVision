---
key: P14
title: [Product][Dashboard] Streamlit HSE console: sources, alert queue and decision, cameras and zones, KPIs
labels: area:dashboard, type:service, priority:high
milestone: 3
assignee: MOHAMED
status: ready
---
### Context
**CRISP-DM phase 6, deployment** (planning the deployment, and monitoring (field precision indicator)): see docs/report/02-ppe-module.md, section 2.11.

V1 interface (Streamlit). V2 migrates to a web and mobile app on the same API.

### Acceptance criteria
- [ ] Page Sources: import image, import video, live, connected cameras (kept from P7 / P9)
- [ ] Page Alerts: queue sorted by severity, snapshot, decision Vraie infraction (action, comment) / Fausse alerte (reason)
- [ ] Page Cameras and zones: add a camera, test it, draw zones and set their rules
- [ ] Page Indicators: compliance rate per zone / camera / day, field precision (share of confirmed alerts), reaction time

{{DOD}}
