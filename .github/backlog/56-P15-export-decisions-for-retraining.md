---
key: P15
title: [Product][Data] Export reviewed alerts as annotated images (COCO) for retraining
labels: area:ppe, type:data, priority:medium
milestone: 3
assignee: MOHAMED
status: ready
---
### Context
**CRISP-DM phase 6, deployment** (monitoring and maintenance: back to phases 2 and 3 (data understanding and preparation)): see docs/report/02-ppe-module.md, section 2.11.

### Acceptance criteria
- [ ] Confirmed alerts -> positive examples, rejected alerts -> hard negatives, with the reason
- [ ] COCO export compatible with kaggle/ppe/prepare_ppe_data.ipynb as an extra source
- [ ] Faces blurred, retention respected

{{DOD}}
