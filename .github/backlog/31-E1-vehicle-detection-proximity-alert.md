---
key: E1
title: [Epic] Vehicle Detection & Proximity Alert
labels: area:vehicle, priority:high
milestone: 2
assignee: IBRAHIM
status: draft
---
### Context
Owner splits this epic into task issues (use the Task template, label area:vehicle, link them here).

### Scope
- [ ] Data: Roboflow Universe forklift / machinery datasets, license checked and recorded in docs/datasets.md (commercial use only: CC BY / CC0 / MIT); private Kaggle Dataset safesiteai-vehicle-data
- [ ] No AGPL model (Ultralytics YOLO, Construction-Hazard-Detection) unless a commercial license is bought
- [ ] Model: training notebook in kaggle/vehicle, metrics.json
- [ ] Service: vehicle-service with real detector, POST /v1/vehicles/detect unchanged
- [ ] Proximity: person foot point to vehicle distance, calibration, safe / warning / danger
- [ ] Tests for the proximity computation
- [ ] Report section
