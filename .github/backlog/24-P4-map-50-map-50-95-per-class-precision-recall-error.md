---
key: P4
title: [PPE][Eval] mAP@50, mAP@50:95, per-class precision/recall, error analysis
labels: area:ppe, type:eval, priority:high
milestone: 2
assignee: MOHAMED
status: ready
---
### Context
For safety, a missed No-PPE is worse than a false alarm: No-PPE recall first.

### Acceptance criteria
- [ ] Test mAP@50 and mAP@50:95 in metrics.json
- [ ] Per-class precision / recall at the operating threshold
- [ ] No-PPE recall vs score threshold; threshold chosen for ppe-service
- [ ] Error analysis: false negatives grouped (small heads, occlusion, lighting...) with examples

{{DOD}}
