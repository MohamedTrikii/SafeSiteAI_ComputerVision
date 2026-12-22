"""Console page Sources: analyse an image, a video file or a live camera through the orchestrator, and see the
connected cameras (analysed continuously by camera-worker).

Every mode calls the same route, POST /v1/analyze, one frame at a time: video and live need no API change.
"""

import csv
import io
import os
import tempfile
import time
from datetime import datetime

import streamlit as st
from PIL import Image

from client import AnalyzeError
from common import ORCHESTRATOR_URL, SIMULATED, console, orchestrator
from console_client import ConsoleError
from render import EventLog, alerts_of, counters, draw, real_only
from stream import LiveSource, VideoFile, parse_source

MAX_EVENTS_SHOWN = 200

st.title("Sources")
st.caption(f"Orchestrator: {ORCHESTRATOR_URL}")

orch = orchestrator()

if SIMULATED:
    st.warning(
        "**Résultats simulés.** Ces services répondent encore avec des résultats fixes (stubs), les mêmes pour "
        f"toute image : **{', '.join(sorted(SIMULATED))}**. Leurs résultats, et ceux qui en dépendent (EPI par "
        "personne, zones, proximité), sont masqués. Pour voir le vrai modèle EPI sur une image : page **Test PPE**.")
    show_simulated = st.toggle("Afficher quand même les résultats simulés", value=False)
else:
    show_simulated = True


def stop_live() -> None:
    src = st.session_state.pop("live_source", None)
    if src is not None:
        src.stop()
    st.session_state["live_running"] = False


def load_zones() -> list[dict]:
    zones = orch.zones()
    if zones is None:
        st.warning("Zone polygons could not be loaded: zones are not drawn.")
        return []
    return zones


def layout() -> dict:
    """Placeholders updated frame after frame."""
    left, right = st.columns([3, 2])
    return {
        "image": left.empty(),
        "status": left.empty(),
        "metrics": right.empty(),
        "alerts": right.empty(),
        "events": right.empty(),
    }


def show(slots: dict, img: Image.Image, res: dict, zones_cfg: list[dict], status: str) -> list[dict]:
    if not show_simulated:
        res = real_only(res, SIMULATED)
    slots["image"].image(draw(img, res, zones_cfg), width="stretch")
    slots["status"].caption(status)
    with slots["metrics"].container():
        for col, (label, value) in zip(st.columns(4), counters(res).items()):
            col.metric(label, value)
        for w in res.get("warnings", []):
            st.warning(w)
    alerts = alerts_of(res)
    with slots["alerts"].container():
        st.subheader("Alerts on this frame")
        if alerts:
            st.dataframe(alerts, hide_index=True)
        else:
            st.success("No alert")
    return alerts


def show_events(slots: dict, log: EventLog) -> None:
    with slots["events"].container():
        st.subheader("Events")
        st.caption("An alert is logged when it appears, not on every frame.")
        st.dataframe(log.events[::-1][:MAX_EVENTS_SHOWN], hide_index=True)


mode = st.radio("Source", ["Image", "Video file", "Live camera", "Caméras connectées"], horizontal=True)
if mode != "Live camera" and st.session_state.get("live_running"):
    stop_live()

# ---------------------------------------------------------------- Image
if mode == "Image":
    how = st.radio("Image from", ["Upload", "Webcam photo", "Blank test frame"], horizontal=True)
    img, filename = None, "image.jpg"
    if how == "Upload":
        uploaded = st.file_uploader("Image", type=["jpg", "jpeg", "png"])
        if uploaded is not None:
            img, filename = Image.open(uploaded).convert("RGB"), uploaded.name
    elif how == "Webcam photo":
        shot = st.camera_input("Take a photo")
        if shot is not None:
            img = Image.open(shot).convert("RGB")
    else:
        img, filename = Image.new("RGB", (1280, 720), (40, 44, 52)), "sample.jpg"

    if img is not None and st.button("Analyze", type="primary"):
        try:
            with st.spinner("Analyzing..."):
                res = orch.analyze(img, filename)
        except AnalyzeError as e:
            st.error(str(e))
            st.stop()
        slots = layout()
        show(slots, img, res, load_zones(), f"Processed in {res['processing_ms']} ms · image_id {res['image_id']}")
        with st.expander("Raw JSON"):
            st.json(res)

# ---------------------------------------------------------------- Video file
elif mode == "Video file":
    uploaded = st.file_uploader("Video", type=["mp4", "avi", "mov", "mkv"])
    every_s = st.slider("Analyze one frame every ... seconds of video", 0.2, 10.0, 1.0, 0.2,
                        help="On CPU one frame takes about 3 s: a 1-minute video at 1 frame / s takes about 3 minutes.")
    if uploaded is not None and st.button("Analyze the video", type="primary"):
        with tempfile.NamedTemporaryFile(suffix=os.path.splitext(uploaded.name)[1], delete=False) as f:
            f.write(uploaded.getbuffer())
            path = f.name
        try:
            video = VideoFile(path, every_s)
        except ValueError as e:
            st.error(str(e))
            st.stop()
        st.caption(f"{video.duration_s:.1f} s at {video.fps:.1f} fps: {video.n_samples} frames to analyze")
        zones_cfg = load_zones()
        progress = st.progress(0.0)
        slots = layout()
        log, timeline = EventLog(), []
        try:
            for i, (t, frame) in enumerate(video.frames()):
                try:
                    res = orch.analyze(frame, f"{uploaded.name}@{t:.1f}s.jpg")
                except AnalyzeError as e:
                    st.error(f"t = {t:.1f} s: {e}")
                    break
                stamp = f"{int(t // 60):02d}:{t % 60:04.1f}"
                alerts = show(slots, frame, res, zones_cfg,
                              f"Video time {stamp} · frame {i + 1} / {video.n_samples} · {res['processing_ms']:.0f} ms")
                log.update(stamp, alerts)
                timeline.append({"time": stamp, **counters(res), "alerts": len(alerts)})
                show_events(slots, log)
                if video.n_samples:
                    progress.progress(min(1.0, (i + 1) / video.n_samples))
        finally:
            os.unlink(path)
        progress.progress(1.0)
        st.subheader("Summary")
        c1, c2, c3 = st.columns(3)
        c1.metric("Frames analyzed", len(timeline))
        c2.metric("Frames with an alert", sum(1 for x in timeline if x["alerts"]))
        c3.metric("Events", len(log.events))
        st.dataframe(timeline, hide_index=True)
        if log.events:
            out = io.StringIO()
            writer = csv.DictWriter(out, fieldnames=["time", "level", "type", "message"])
            writer.writeheader()
            writer.writerows(log.events)
            st.download_button("Download the events (CSV)", out.getvalue(), file_name=f"{uploaded.name}-events.csv")

# ---------------------------------------------------------------- Connected cameras (camera-worker)
elif mode == "Caméras connectées":
    st.caption("Caméras enregistrées, analysées en continu par le serveur, console ouverte ou non. "
               "Ajout et zones : page « Caméras et zones ».")
    try:
        cams = console().cameras()
    except ConsoleError as e:
        st.error(str(e))
        st.stop()
    try:
        loops = console().worker_status()["cameras"]
    except ConsoleError as e:
        st.warning(f"{e} (état des boucles d'analyse indisponible)")
        loops = {}
    if not cams:
        st.info("Aucune caméra enregistrée.")
    rows = []
    for c in cams:
        loop = loops.get(c["id"], {})
        rows.append({"Caméra": c["name"], "Site": c["site"], "Active": c["enabled"],
                     "État": {"online": "en ligne", "offline": "hors ligne"}.get(c["status"], "inconnu"),
                     "Dernière image": (c["last_frame_at"] or "")[:19].replace("T", " "),
                     "Intervalle (s)": c["analysis_interval_s"], "Analyses": loop.get("analyses", 0),
                     "Alertes": loop.get("alerts", 0), "Erreur": loop.get("last_error") or ""})
    if rows:
        st.dataframe(rows, hide_index=True)

# ---------------------------------------------------------------- Live camera
else:
    source_text = st.text_input(
        "Camera", value=st.session_state.get("live_source_text", "0"),
        help="RTSP or HTTP stream (rtsp://user:pass@ip:554/stream, http://ip:8080/video) or a webcam index (0). "
             "A local webcam is only reachable when the dashboard runs on the host, not in Docker.")
    min_interval_s = st.slider("Analyze at most one frame every ... seconds", 0.0, 10.0, 1.0, 0.5,
                               help="The analysis always takes the newest frame; old frames are dropped.")
    running = st.session_state.get("live_running", False)
    start, stop = st.columns(2)
    if not running and start.button("Start", type="primary"):
        try:
            st.session_state["live_source"] = LiveSource(parse_source(source_text))
        except ValueError as e:
            st.error(f"{e}. Check the URL, the network, or that no other app uses the webcam.")
            st.stop()
        st.session_state["live_source_text"] = source_text
        st.session_state["live_running"] = True
        st.session_state["live_log"] = EventLog()
        st.rerun()
    if running and stop.button("Stop"):
        stop_live()
        st.rerun()

    log: EventLog | None = st.session_state.get("live_log")
    if running:
        src: LiveSource = st.session_state["live_source"]
        zones_cfg = load_zones()
        slots = layout()
        if log.events:
            show_events(slots, log)
        last_frame_t, last_analysis = 0.0, 0.0
        while st.session_state.get("live_running"):
            wait = min_interval_s - (time.time() - last_analysis)
            if wait > 0:
                time.sleep(wait)
            got = src.latest(newer_than=last_frame_t)
            if got is None:
                if src.error:
                    slots["status"].warning(src.error)
                time.sleep(0.1)
                continue
            last_frame_t, frame = got
            last_analysis = time.time()
            try:
                res = orch.analyze(frame, "live.jpg")
            except AnalyzeError as e:
                slots["status"].error(f"{e} Retrying...")
                time.sleep(2)
                continue
            lag_s = time.time() - last_frame_t
            now = datetime.now().strftime("%H:%M:%S")
            alerts = show(slots, frame, res, zones_cfg,
                          f"Live {now} · analysis {res['processing_ms']:.0f} ms · frame age {lag_s:.1f} s")
            log.update(now, alerts)
            show_events(slots, log)
    elif log is not None and log.events:
        st.subheader("Events of the last session")
        st.dataframe(log.events[::-1], hide_index=True)
