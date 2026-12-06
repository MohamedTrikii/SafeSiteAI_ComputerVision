---
key: I3
title: [Innovation] Multi-view face recognition — face-id-service
labels: innovation, type:model, type:service
milestone: 3
assignee: 
status: draft
---
### Context
Open innovation task. face-id-service stub exists (port 8004, POST /v1/faces/identify).

### Acceptance criteria
- [ ] FaceNet (facenet-pytorch, pretrained, frozen) embeddings
- [ ] Enrollment: 4 views per team member, with written consent; photos never committed
- [ ] Head pose yaw / pitch / roll used to pick the closest enrolled view
- [ ] Cosine similarity; threshold calibrated with FAR / FRR on a held-out set, curve in the report
- [ ] Unknown faces returned with matched = false

{{DOD}}
