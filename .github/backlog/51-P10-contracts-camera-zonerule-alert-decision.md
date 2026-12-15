---
key: P10
title: [Product][Contract] Camera, ZoneRule, Alert, Decision in shared/schemas.py
labels: area:infra, type:docs, priority:high
milestone: 3
assignee: MOHAMED
status: draft
---
### Context
New contracts for the HSE console (docs/product-vision.md, sections 5 and 7). Existing contracts are unchanged.

### Acceptance criteria
- [ ] Pydantic models: Camera (id, name, url, site, enabled, status), ZoneRule (camera_id, polygon, helmet / vest required, forbidden, max_persons, min_vehicle_distance_m, active hours), Alert (camera, rule, severity, first_seen, confirmed_at, snapshot, crop, status), Decision (verdict, reason, action, comment, by, at)
- [ ] docs/api-contracts.md: routes of alert-service with examples
- [ ] Approved by all 3 members

{{DOD}}
