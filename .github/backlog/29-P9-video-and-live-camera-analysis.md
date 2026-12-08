---
key: P9
title: [Dashboard] Video files and live cameras (RTSP / HTTP / webcam)
labels: area:dashboard, type:service, priority:high
milestone: 3
assignee: MOHAMED
status: ready
---
### Context
The system must handle images, video files and live cameras. No API change: the dashboard samples frames and calls
`POST /v1/analyze` on each one, so every module works on video as soon as it works on an image.

### Acceptance criteria
- [ ] Image mode: upload, webcam photo (browser), blank test frame
- [ ] Video file mode: one frame every N seconds of video, progress, alerts per frame, event log, summary, CSV export
- [ ] Live mode: RTSP / HTTP stream or webcam index, always the newest frame (no buffer lag), reconnects when the stream is cut, Start / Stop
- [ ] Events logged when an alert appears, not on every frame
- [ ] Readable error when the camera cannot be opened
- [ ] Limits documented: CPU speed, webcam not reachable from Docker, tracking depends on person-service (E2)

{{DOD}}
