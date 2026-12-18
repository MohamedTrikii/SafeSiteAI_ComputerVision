---
key: P17
title: [PPE][Model] Model v3: six items (helmet, vest, gloves, goggles, boots, mask), partial labels handled, compared with v2
labels: area:ppe, type:model, priority:high
milestone: 3
assignee: MOHAMED
status: ready
---
### Context
Model v2 (#17) detects a missing helmet well (recall 0.94) but not a missing vest (precision 0.43). The sources do not
label the same items: Hard Hat Workers labels heads only, and PPE-Unified merges several datasets. An item that a
source does not label is learned as background and counted as an error. Gloves, goggles, boots and masks are labelled
in Ultralytics Construction-PPE and PPE-Unified. See docs/ppe-model.md (model v2, known limit).

### Acceptance criteria
- [ ] Data prep: 12 classes (each item worn / missing), the items each source (and PPE-Unified sub-source) labels stored per image, same test images as v2 for helmet and vest
- [ ] Training: an image only learns the classes its source labels (federated loss), evaluation per class only on the images that label it
- [ ] Comparison with v2 on the same test images (helmet and vest merged into PPE / No-PPE), per-class recall and precision for the six items
- [ ] ppe-service accepts the 12-class checkpoint; `PPE_REQUIRED` accepts the six items

{{DOD}}
