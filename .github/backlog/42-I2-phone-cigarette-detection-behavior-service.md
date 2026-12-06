---
key: I2
title: [Innovation] Phone & cigarette detection — behavior-service
labels: innovation, type:model, type:service
milestone: 3
assignee: 
status: draft
---
### Context
Open innovation task. behavior-service stub exists (port 8005, POST /v1/behaviors/detect).

### Acceptance criteria
- [ ] Phone: Open Images V7 Mobile phone; cigarette: a Roboflow dataset, license checked and recorded in docs/datasets.md (commercial use only: CC BY / CC0 / MIT)
- [ ] Detector trained in kaggle/behavior, per-class precision / recall
- [ ] Each detection associated to a person (person_id or null)
- [ ] Shown in the dashboard

{{DOD}}
