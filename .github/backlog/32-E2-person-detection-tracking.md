---
key: E2
title: [Epic] Person Detection & Tracking
labels: area:person, priority:high
milestone: 2
assignee: SKANDAR
status: draft
---
### Context
Owner splits this epic into task issues (use the Task template, label area:person, link them here).

### Scope
- [ ] Baseline: COCO-pretrained detector, class person
- [ ] Data: Open Images V7 Person (+ site images from persons.json), license checked and recorded in docs/datasets.md (commercial use only: CC BY / CC0 / MIT); private Kaggle Dataset safesiteai-person-data (SH17 excluded: non-commercial)
- [ ] Fine-tuning notebook in kaggle/person, metrics.json
- [ ] Service: person-service with real detector, POST /v1/persons/detect unchanged
- [ ] Tracking (track_id) for video
- [ ] Report section
