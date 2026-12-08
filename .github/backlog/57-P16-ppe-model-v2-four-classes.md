---
key: P16
title: [PPE][Model] Model v2: helmet, vest, no_helmet, no_vest, 800 px input, compared with v1
labels: area:ppe, type:model, priority:high
milestone: 3
assignee: MOHAMED
status: ready
---
### Context
v1 merges helmet and vest: it cannot require both. See docs/ppe-model.md (limits) and docs/product-vision.md (section 6).

### Acceptance criteria
- [ ] Data prep keeps 4 classes (Hard Hat Workers has no vest labels: vest classes ignored for that source)
- [ ] Training at 800 px input, more epochs
- [ ] Same test set as v1: per-class recall and precision, comparison table v1 / v2
- [ ] ppe-service status per rule (helmet required, vest required)

{{DOD}}
