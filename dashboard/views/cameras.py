"""Console page Cameras and zones: register and test a camera, draw its zones on its image and set their rules.

The zone is typed as points ("x,y; x,y; ...") with a live preview on the camera's newest frame (from camera-worker,
so the console never needs the stream password) and a pixel grid. Drawing with the mouse comes with V2.
"""

import io
import time

import streamlit as st
from PIL import Image, ImageDraw

from common import console
from console_client import ConsoleError
from indicators import DAYS, ITEM, parse_points
from stream import LiveSource, parse_source

st.title("Caméras et zones")
api = console()


def grab(url: str, wait_s: float = 8.0) -> Image.Image:
    """Open the stream from the console and return one frame (test before registering the camera)."""
    src = LiveSource(parse_source(url))
    try:
        end = time.time() + wait_s
        while time.time() < end:
            got = src.latest()
            if got is not None:
                return got[1]
            time.sleep(0.2)
        raise ValueError(src.error or f"aucune image reçue en {wait_s:.0f} s")
    finally:
        src.stop()


def preview(img: Image.Image, polygons: list[tuple[list[list[float]], tuple]], grid: bool) -> Image.Image:
    out = img.convert("RGB").copy()
    d = ImageDraw.Draw(out)
    if grid:
        step = 100
        for x in range(0, out.width, step):
            d.line([(x, 0), (x, out.height)], fill=(255, 255, 255), width=1)
            d.text((x + 2, 2), str(x), fill=(255, 255, 0))
        for y in range(0, out.height, step):
            d.line([(0, y), (out.width, y)], fill=(255, 255, 255), width=1)
            d.text((2, y + 2), str(y), fill=(255, 255, 0))
    w = max(2, round(min(out.size) / 250))
    for pts, color in polygons:
        d.line([tuple(p) for p in pts] + [tuple(pts[0])], fill=color, width=w)
    return out


# ---------------------------------------------------------------- cameras
try:
    cams = api.cameras()
except ConsoleError as e:
    st.error(str(e))
    st.stop()

with st.expander("Ajouter une caméra", expanded=not cams):
    with st.form("add-camera"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Nom", placeholder="Grue nord")
        site = c2.text_input("Site", placeholder="Chantier A")
        url = st.text_input("URL du flux", placeholder="rtsp://utilisateur:motdepasse@192.168.1.20:554/stream1",
                            help="RTSP ou HTTP. Le mot de passe est conservé par le serveur et n'est jamais réaffiché.")
        c3, c4 = st.columns(2)
        location = c3.text_input("Emplacement (facultatif)", placeholder="Aire de levage")
        interval = c4.number_input("Analyse toutes les ... secondes", 0.2, 3600.0, 3.0, 0.5)
        b1, b2 = st.columns(2)
        test = b1.form_submit_button("Tester la caméra")
        add = b2.form_submit_button("Enregistrer", type="primary")
    if test and url:
        try:
            with st.spinner("Connexion au flux..."):
                st.image(grab(url), caption="Image reçue : la caméra fonctionne", width="stretch")
        except ValueError as e:
            st.error(f"Test échoué : {e}. Vérifier l'URL, le réseau et le mot de passe.")
    if add:
        if not (name and site and url):
            st.error("Nom, site et URL sont obligatoires.")
        else:
            try:
                api.add_camera({"name": name, "site": site, "url": url, "location": location or None,
                                "analysis_interval_s": interval})
                st.success(f"Caméra « {name} » enregistrée : l'analyse continue démarre dans quelques secondes.")
                st.rerun()
            except ConsoleError as e:
                st.error(str(e))

if not cams:
    st.info("Aucune caméra : en ajouter une ci-dessus.")
    st.stop()

by_id = {c["id"]: c for c in cams}
cid = st.selectbox("Caméra", list(by_id), format_func=lambda i: f"{by_id[i]['name']} · {by_id[i]['site']}")
cam = by_id[cid]
state = {"online": "🟢 en ligne", "offline": "🔴 hors ligne"}.get(cam["status"], "⚪ inconnu")
st.caption(f"{state} · dernière image {(cam['last_frame_at'] or '—')[:19].replace('T', ' ')} · URL {cam['url']}")

with st.expander("Réglages de la caméra"):
    with st.form(f"edit-{cid}"):
        enabled = st.toggle("Analyse active", value=cam["enabled"])
        new_interval = st.number_input("Analyse toutes les ... secondes", 0.2, 3600.0,
                                       float(cam["analysis_interval_s"]), 0.5)
        new_name = st.text_input("Nom", value=cam["name"])
        if st.form_submit_button("Enregistrer les réglages"):
            try:
                api.edit_camera(cid, {"enabled": enabled, "analysis_interval_s": new_interval, "name": new_name})
                st.rerun()
            except ConsoleError as e:
                st.error(str(e))
    if st.button("Supprimer la caméra", type="secondary"):
        st.session_state["confirm_delete"] = cid
    if st.session_state.get("confirm_delete") == cid:
        st.warning("Supprimer la caméra et ses zones ? Ses alertes sont conservées.")
        if st.button("Oui, supprimer"):
            try:
                api.delete_camera(cid)
                st.session_state.pop("confirm_delete")
                st.rerun()
            except ConsoleError as e:
                st.error(str(e))

# ---------------------------------------------------------------- zones
st.subheader("Zones et règles")
try:
    rules = api.rules(cid)
except ConsoleError as e:
    st.error(str(e))
    st.stop()

background = None
try:
    background = Image.open(io.BytesIO(api.frame(cid)))
except ConsoleError:
    up = st.file_uploader("Pas encore d'image de cette caméra : importer une capture pour dessiner les zones",
                          type=["jpg", "jpeg", "png"])
    if up is not None:
        background = Image.open(up)

COLORS = [(255, 200, 0), (0, 200, 255), (255, 90, 200), (120, 255, 120)]
left, right = st.columns([3, 2])
with right:
    st.markdown("**Nouvelle zone**")
    points_text = st.text_area("Points (pixels) : x,y; x,y; x,y ...", key=f"pts-{cid}",
                               placeholder="120,340; 860,320; 900,700; 80,710",
                               help="Lire les coordonnées sur la grille de l'image. Au moins 3 points.")
    grid = st.toggle("Grille de coordonnées", value=True)
    try:
        new_pts = parse_points(points_text) if points_text.strip() else None
    except ValueError as e:
        new_pts = None
        st.error(str(e))
    with st.form(f"rule-{cid}"):
        rname = st.text_input("Nom de la zone", placeholder="Zone de levage")
        ppe = st.multiselect("EPI obligatoires", list(ITEM), format_func=ITEM.get)
        forbidden = st.checkbox("Zone interdite (toute personne y déclenche une alerte danger)")
        c1, c2 = st.columns(2)
        max_p = c1.number_input("Personnes au maximum (0 = pas de limite)", 0, 100, 0)
        min_d = c2.number_input("Distance minimale aux engins, m (0 = aucune)", 0.0, 50.0, 0.0, 0.5)
        hours = st.checkbox("Seulement à certaines heures")
        h1, h2 = st.columns(2)
        start = h1.time_input("De", value=None, step=1800)
        end = h2.time_input("À", value=None, step=1800)
        days = st.multiselect("Jours", list(range(7)), default=list(range(6)), format_func=lambda d: DAYS[d])
        if st.form_submit_button("Ajouter la zone", type="primary"):
            body = {"name": rname, "polygon": new_pts, "required_ppe": ppe, "forbidden": forbidden,
                    "max_persons": max_p or None, "min_vehicle_distance_m": min_d or None,
                    "active_hours": ({"start": start.isoformat(), "end": end.isoformat(), "days": days}
                                     if hours and start and end else None)}
            if not rname or not new_pts:
                st.error("Nom et points de la zone sont obligatoires.")
            elif hours and not (start and end):
                st.error("Donner l'heure de début et de fin.")
            else:
                try:
                    api.add_rule(cid, body)
                    st.session_state.pop(f"pts-{cid}", None)
                    st.rerun()
                except ConsoleError as e:
                    st.error(str(e))

with left:
    if background is not None:
        shapes = [(r["polygon"], COLORS[i % len(COLORS)]) for i, r in enumerate(rules)]
        if new_pts:
            shapes.append((new_pts, (255, 40, 40)))
        st.image(preview(background, shapes, grid), width="stretch",
                 caption=f"{background.width} × {background.height} px · zones existantes en couleur, "
                         "nouvelle zone en rouge")
    else:
        st.info("L'image de la caméra apparaît ici dès sa première analyse.")

for i, r in enumerate(rules):
    what = []
    if r["required_ppe"]:
        what.append("EPI : " + ", ".join(ITEM[x] for x in r["required_ppe"]))
    if r["forbidden"]:
        what.append("interdite")
    if r["max_persons"]:
        what.append(f"{r['max_persons']} personnes max")
    if r["min_vehicle_distance_m"]:
        what.append(f"engins à {r['min_vehicle_distance_m']:g} m min")
    if r["active_hours"]:
        h = r["active_hours"]
        what.append(f"{h['start'][:5]}–{h['end'][:5]} " + ",".join(DAYS[d] for d in h["days"]))
    c1, c2, c3 = st.columns([5, 1, 1])
    c1.markdown(f"**{r['name']}** · " + " · ".join(what))
    on = c2.toggle("Active", value=r["enabled"], key=f"on-{r['id']}")
    if on != r["enabled"]:
        try:
            api.edit_rule(r["id"], {"enabled": on})
            st.rerun()
        except ConsoleError as e:
            st.error(str(e))
    if c3.button("Supprimer", key=f"del-{r['id']}"):
        try:
            api.delete_rule(r["id"])
            st.rerun()
        except ConsoleError as e:
            st.error(str(e))
