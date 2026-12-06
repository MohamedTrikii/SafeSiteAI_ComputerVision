---
key: P3
title: [PPE][Model] Kaggle notebook: Faster R-CNN ResNet50-FPN v2 fine-tuning (2 classes)
labels: area:ppe, type:model, priority:high
milestone: 2
assignee: MOHAMED
status: ready
---
### Context
torchvision fasterrcnn_resnet50_fpn_v2, COCO-pretrained, new head with 3 outputs (background, PPE, No-PPE).

### Acceptance criteria
- [ ] Reads safesiteai-ppe-data from /kaggle/input, GPU enabled
- [ ] Best checkpoint by val mAP@50 saved as ppe_fasterrcnn_best.pth (+ classes + config)
- [ ] Loss and mAP curves saved
- [ ] Kaggle notebook version noted in the PR

{{DOD}}
