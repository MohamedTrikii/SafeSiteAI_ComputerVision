---
key: P2
title: [PPE][Data] Map classes to PPE / No-PPE, split, stats, publish private Kaggle Dataset safesiteai-ppe-data
labels: area:ppe, type:data, priority:high
milestone: 1
assignee: MOHAMED
status: ready
---
### Context
One prepared dataset, published once, used by every PPE training run.

### Acceptance criteria
- [ ] CLASS_MAP: Hardhat, Safety Vest, SHWD hat -> PPE; NO-Hardhat, NO-Safety Vest, SHWD person -> No-PPE; Person -> persons.json; others dropped
- [ ] Empty, duplicate and unreadable images removed
- [ ] Split 70/15/15 by image (existing split kept), no leakage
- [ ] COCO files ppe_{train,val,test}.json, categories 1=PPE, 2=No-PPE (0 = background)
- [ ] stats.json per split and class; warning if No-PPE < 20%
- [ ] Published as private Kaggle Dataset safesiteai-ppe-data, shared with the team
- [ ] docs/datasets.md updated with the final counts

{{DOD}}
