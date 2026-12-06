---
key: I1
title: [Innovation] Fire & smoke detection (D-Fire) — fire-service
labels: innovation, type:model, type:service
milestone: 3
assignee: 
status: draft
---
### Context
Open innovation task. fire-service stub exists (port 8006, POST /v1/fire/detect).

### Acceptance criteria
- [ ] D-Fire (CC0) prepared without its PublicDataset images (third-party terms), published as private Kaggle Dataset safesiteai-fire-data
- [ ] Detector trained in kaggle/fire, mAP@50 per class (fire, smoke)
- [ ] fire-service returns Hazard list, level danger for fire, warning for smoke
- [ ] Shown in the dashboard

{{DOD}}
