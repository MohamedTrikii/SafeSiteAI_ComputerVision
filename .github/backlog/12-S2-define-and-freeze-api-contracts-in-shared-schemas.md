---
key: S2
title: [Setup] Define and freeze API contracts in shared/schemas.py + docs/api-contracts.md
labels: area:infra, type:docs, priority:high
milestone: 1
assignee: MOHAMED
status: ready
---
### Context
Services communicate only through the Pydantic v2 models in shared/schemas.py. Freezing them early lets each member mock the others.

### Acceptance criteria
- [ ] Models: Person, Identity, PPEResult, Behavior, Vehicle, Proximity, Hazard, ZoneStatus, AnalyzeResponse
- [ ] Box = [xmin, ymin, xmax, ymax] in pixels, documented
- [ ] docs/api-contracts.md: every route with request / response example
- [ ] Reviewed and approved by all 3 members, then frozen (changes need all 3)

{{DOD}}
