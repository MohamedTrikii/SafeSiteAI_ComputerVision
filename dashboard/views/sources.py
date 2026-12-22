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
from render import EventLog, alerts_of, counters, draw, real_only, table
from stream import LiveSource, VideoFile, parse_source

MAX_EVENTS_SHOWN = 200

st.title("Sources")
st.caption(f"Analyse complète par l'orchestrateur, image par image · {ORCHESTRATOR_URL}")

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
        st.warning("Zones introuvables : elles ne sont pas dessinées.")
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
        st.subheader("Alertes sur cette image")
        if alerts:
            st.dataframe(table(alerts), hide_index=True, width="stretch")
        else:
            st.success("Aucune alerte")
    return alerts


def show_events(slots: dict, log: EventLog) -> None:
    with slots["events"].container():
        st.subheader("Événements")
        st.caption("Une alerte est notée quand elle apparaît, pas à chaque image.")
        st.dataframe(table(log.events[::-1][:MAX_EVENTS_SHOWN]), hide_index=True, width="stretch")


mode = st.radio("Source", ["Image", "Fichier vidéo", "Caméra en direct", "Caméras connectées"], horizontal=True)
if mode != "Caméra en direct" and st.session_state.get("live_running"):
    stop_live()

# ---------------------------------------------------------------- Image
if mode == "Image":
    how = st.radio("Image", ["Téléverser", "Photo webcam", "Image vide de test"], horizontal=True)
    img, filename = None, "image.jpg"
    if how == "Téléverser":
        uploaded = st.file_uploader("Image du chantier", type=["jpg", "jpeg", "png"])
        if uploaded is not None:
            img, filename = Image.open(uploaded).convert("RGB"), uploaded.name
    elif how == "Photo webcam":
        shot = st.camera_input("Prendre une photo")
        if shot is not None:
            img = Image.open(shot).convert("RGB")
    else:
        img, filename = Image.new("RGB", (1280, 720), (40, 44, 52)), "sample.jpg"

    if img is not None and st.button("Analyser", type="primary"):
        try:
            with st.spinner("Analyse..."):
                res = orch.analyze(img, filename)
        except AnalyzeError as e:
            st.error(str(e))
            st.page_link("views/ppe_test.py", label="Sans Docker : tester le modèle EPI seul (Test PPE)",
                         icon=":material/engineering:")
            st.stop()
        slots = layout()
        show(slots, img, res, load_zones(), f"Analysée en {res['processing_ms']:.0f} ms · image {res['image_id']}")
        with st.expander("JSON brut"):
            st.json(res)

# ---------------------------------------------------------------- Video file
elif mode == "Fichier vidéo":
    uploaded = st.file_uploader("Vidéo", type=["mp4", "avi", "mov", "mkv"])
    every_s = st.slider("Analyser une image toutes les ... secondes de vidéo", 0.2, 10.0, 1.0, 0.2,
                        help="Sur CPU, une image prend environ 3 s : une vidéo d'une minute à 1 image / s prend environ 3 minutes.")
    if uploaded is not None and st.button("Analyser la vidéo", type="primary"):
        with tempfile.NamedTemporaryFile(suffix=os.path.splitext(uploaded.name)[1], delete=False) as f:
            f.write(uploaded.getbuffer())
            path = f.name
        try:
            video = VideoFile(path, every_s)
        except ValueError as e:
            st.error(str(e))
            st.stop()
        st.caption(f"{video.duration_s:.1f} s à {video.fps:.1f} images/s : {video.n_samples} images à analyser")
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
                              f"Vidéo {stamp} · image {i + 1} / {video.n_samples} · {res['processing_ms']:.0f} ms")
                log.update(stamp, alerts)
                timeline.append({"time": stamp, **counters(res), "alerts": len(alerts)})
                show_events(slots, log)
                if video.n_samples:
                    progress.progress(min(1.0, (i + 1) / video.n_samples))
        finally:
            os.unlink(path)
        progress.progress(1.0)
        st.subheader("Bilan")
        c1, c2, c3 = st.columns(3)
        c1.metric("Images analysées", len(timeline))
        c2.metric("Images avec alerte", sum(1 for x in timeline if x["alerts"]))
        c3.metric("Événements", len(log.events))
        st.dataframe(timeline, hide_index=True)
        if log.events:
            out = io.StringIO()
            writer = csv.DictWriter(out, fieldnames=["time", "level", "type", "message"])
            writer.writeheader()
            writer.writerows(log.events)
            st.download_button("Télécharger les événements (CSV)", out.getvalue(), file_name=f"{uploaded.name}-events.csv")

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
        "Caméra", value=st.session_state.get("live_source_text", "0"),
        help="Flux RTSP ou HTTP (rtsp://user:pass@ip:554/stream, http://ip:8080/video) ou numéro de webcam (0). "
             "Une webcam locale n'est accessible que si le dashboard tourne sur le PC, pas dans Docker.")
    min_interval_s = st.slider("Analyser au plus une image toutes les ... secondes", 0.0, 10.0, 1.0, 0.5,
                               help="L'analyse prend toujours l'image la plus récente ; les anciennes sont ignorées.")
    running = st.session_state.get("live_running", False)
    start, stop = st.columns(2)
    if not running and start.button("Démarrer", type="primary"):
        try:
            st.session_state["live_source"] = LiveSource(parse_source(source_text))
        except ValueError as e:
            st.error(f"{e}. Vérifiez l'URL, le réseau, ou qu'aucune autre application n'utilise la webcam.")
            st.stop()
        st.session_state["live_source_text"] = source_text
        st.session_state["live_running"] = True
        st.session_state["live_log"] = EventLog()
        st.rerun()
    if running and stop.button("Arrêter"):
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
                slots["status"].error(f"{e} Nouvel essai...")
                time.sleep(2)
                continue
            lag_s = time.time() - last_frame_t
            now = datetime.now().strftime("%H:%M:%S")
            alerts = show(slots, frame, res, zones_cfg,
                          f"Direct {now} · analyse {res['processing_ms']:.0f} ms · âge de l'image {lag_s:.1f} s")
            log.update(now, alerts)
            show_events(slots, log)
    elif log is not None and log.events:
        st.subheader("Événements de la dernière session")
        st.dataframe(table(log.events[::-1]), hide_index=True, width="stretch")
