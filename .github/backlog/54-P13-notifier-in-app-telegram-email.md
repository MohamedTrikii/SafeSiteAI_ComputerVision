---
key: P13
title: [Product][Service] notifier: in-app, Telegram (photo + decision buttons), e-mail, escalation
labels: area:infra, type:service, priority:high
milestone: 3
assignee: MOHAMED
status: draft
---
### Acceptance criteria
- [ ] Telegram bot: annotated photo, camera, zone, time, rule; buttons "Vraie infraction" / "Fausse alerte" update the alert
- [ ] E-mail with the snapshot attached and a link to the alert
- [ ] In-app: new alerts appear in the console queue
- [ ] Channels and zones chosen per user; escalation to the next level after the delay
- [ ] Bot token and SMTP password in environment variables, never committed
- [ ] WhatsApp / SMS left for V2 (paid providers)

{{DOD}}
