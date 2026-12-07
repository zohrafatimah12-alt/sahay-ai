"""The four interactive demos on the Demo / Presentation page.

Every result shown here comes from a real run of something this project has (the sign model, the YOLO object detector,
the manual floor-plan editor) or is a clearly labelled SIMULATED event. Where a capability does not exist the demo says so;
nothing is faked, and nothing is saved or sent anywhere."""
import base64
import io
from html import escape
from pathlib import Path

import numpy as np
import streamlit as st
from PIL import Image

from components import home_ui
from components.household_ui import use_demo
from components.incident_ui import alerts_panel, household, run_bridge, simulate, state
from config import settings
from modules.homeguard import media
from services import database as db

CONF = 0.25
DEFAULT_ZONE = [0.25, 0.5, 0.75, 1.0]          # lower-middle of the picture: where someone would walk. Assumed, not measured.
SAMPLES = sorted(Path(settings.VIDEOS).glob("*.mov"))
PHOTO = ("jpg", "jpeg", "png")                 # the only picture types the demo page takes
SIGN_VIDEO = ("mp4", "mov", "webm")
UNKNOWN_MSG = "Unknown / Try again"


def _photo_ok(name, data):
    """(True, None) for a real JPG, JPEG or PNG; otherwise (False, reason). Checks the name and the contents."""
    if Path(name).suffix.lower().lstrip(".") not in PHOTO:
        return False, f"“{name}” is not a JPG, JPEG or PNG picture."
    kind, why = media.check(name, data)
    if why or kind != "image":
        return False, why or f"“{name}” is not a photo."
    return True, None


def _uri(png):
    return "data:image/png;base64," + base64.b64encode(png).decode()


def _scan(png, label):
    """The picture under a moving scan line. The line is decoration that runs only while the real analysis runs."""
    return (f'<div class="scan" role="img" aria-label="{escape(label)}"><img src="{_uri(png)}" alt=""><i></i></div>'
            f'<div class="scan-cap" role="status">{escape(label)}</div>')


def _png(img, size=720):
    img = img.copy()
    img.thumbnail((size, size))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


# ---------------------------------------------------------------- A: SignConnect
@st.cache_resource
def _tracker(api):
    from modules.signconnect.hand_tracking import HandTracker
    return HandTracker()


def _recognise(name, data):
    """Real recognition with the existing model. Returns a dict for display; never a guess when the model is unsure."""
    from modules.signconnect import gesture_classifier as gc
    from modules.signconnect.dataset import features_for
    from modules.signconnect.hand_tracking import TRACKER_API, draw
    from modules.signconnect.inputs import InputError, read_video
    model = gc.load(None)
    ext = Path(name).suffix.lower().lstrip(".")
    box = st.empty()
    bar = st.progress(0, text="Reading the file…")
    try:
        frames = read_video(data, "." + ext)
    except InputError as e:
        bar.empty()
        return {"error": str(e)}
    bar.progress(30, text=f"Looking for hands in {len(frames)} frames…")
    marks = _tracker(TRACKER_API).track(frames)
    seen = [i for i, m in enumerate(marks) if m.any()]
    mid = seen[len(seen) // 2] if seen else None
    shot = _png(Image.fromarray(draw(frames[mid], marks[mid]))) if seen else None
    bar.progress(65, text="Comparing the hand movement with the signs the model knows…")
    feats = features_for(model, marks)
    if feats is None or not seen:
        bar.progress(100, text="Finished")
        return {"label": gc.UNKNOWN, "confidence": 0.0, "hands": f"hands found in {len(seen)} of {len(frames)} frames", "shot": shot,
                "why": "Not enough clear hand movement was found to compare."}
    res = gc.predict(model, feats, db.get_setting("sign_threshold", 0.6))
    bar.progress(100, text="Finished")
    box.empty()
    return {"label": res["label"], "confidence": res["confidence"], "hands": f"hands found in {len(seen)} of {len(frames)} frames", "shot": shot,
            "why": ""}


def _photo_pose(name, data, model):
    """A real hand check on one picture, with the still-pose model only if one was taught. Never a movement-sign guess."""
    from modules.signconnect import gesture_classifier as gc
    from modules.signconnect import static
    from modules.signconnect.hand_tracking import TRACKER_API, draw
    img = media.open_image(data)
    frame = np.array(img)
    marks = _tracker(TRACKER_API).landmarks(frame)
    n = int(marks.any(axis=(1, 2)).sum())
    out = {"name": name, "orig": _png(img), "hands": n, "shot": _png(Image.fromarray(draw(frame, marks))) if n else None, "label": None, "msg": ""}
    if not n:
        out["msg"] = "No hand was detected in this photo. Unknown / Not recognized."
        return out
    sm = static.load()
    if sm is None:
        out["msg"] = ("Hand landmarks found, but no still-pose model has been taught and promoted, so no sign is predicted. "
                      "The nine trained greetings all involve movement and cannot be recognised from a photo.")
        return out
    r = static.recognise(sm, marks)
    out["label"], out["msg"], out["conf"] = r["label"], r["reason"], r["confidence"]
    if r["label"] == gc.UNKNOWN:
        out["msg"] = f"Unknown / Not recognized: {r['reason']}."
    return out


def _pa_clear():
    st.session_state.pa_photos = None
    st.session_state.pa_n = st.session_state.get("pa_n", 0) + 1


def sign_photos(model):
    st.markdown("**Sign photos.** Add one or more photos (JPG, JPEG or PNG) to check for a hand. The nine trained signs involve movement, so a photo "
                "can only be matched by a separate still-pose model, and only if one was taught.")
    ups = st.file_uploader("Add photos of a hand sign (JPG, JPEG or PNG)", list(PHOTO), accept_multiple_files=True,
                           key=f"pa_photos_up_{st.session_state.get('pa_n', 0)}")
    good = []
    for u in ups or []:
        data = u.getvalue()
        ok, why = _photo_ok(u.name, data)
        st.error(why) if not ok else good.append((u.name, data))
    if good:
        cols = st.columns(min(4, len(good)))
        for i, (n, d) in enumerate(good):
            cols[i % len(cols)].image(d, caption=n, width="stretch")
    c = st.columns(2)
    if c[0].button("Analyse photos", key="pa_photo_go", disabled=not good):
        with st.status("Analyzing photos…", expanded=True) as stat:
            res = []
            for n, d in good:
                try:
                    res.append(_photo_pose(n, d, model))
                except Exception as e:
                    st.write(f"Could not analyse {n} ({type(e).__name__}).")
            stat.update(label="Analysis finished" if res else "Nothing could be analysed", state="complete" if res else "error")
        st.session_state.pa_photos = res
    c[1].button("Remove all photos", key="pa_photo_clear", on_click=_pa_clear)
    for r in st.session_state.get("pa_photos") or []:
        a, b = st.columns(2)
        a.image(r["orig"], caption=f"Original: {r['name']}", width="stretch")
        if r["shot"]:
            b.image(r["shot"], caption=f"{r['hands']} hand(s) the tracker found", width="stretch")
        st.write(f"**{r['name']}:** " + (f"Recognised still pose: **{r['label']}** (model score {r['conf']:.0%}, not a guarantee)"
                                         if r["label"] and not r["msg"].startswith("Unknown") else r["msg"]))


def sign_demo():
    from modules.signconnect import gesture_classifier as gc
    model = gc.load(None)
    st.markdown("**Demo A · SignConnect.** Upload a short video of one sign, or try a sample clip that ships with this app. "
                "The existing model answers with one of nine isolated greetings, or Unknown when it is not sure. It is not a translator.")
    if model is None:
        st.warning("Recognition unavailable — demo placeholder. No trained sign model is installed, so nothing can be recognised.")
        return
    labels = [str(x) for x in model["labels"]]
    st.html('<div class="pr-box"><b>What this prototype recognises</b><br>' + escape(", ".join(labels)) +
            '.<br>Anything else should come back as <b>Unknown</b>. It reads isolated signs in good light with the hand in view; '
            'it has not been validated on many different signers, so treat every answer as a suggestion.</div>')
    up = st.file_uploader("Upload a video of one sign (MP4, MOV or WebM)", SIGN_VIDEO, key="pa_up")
    sample = st.selectbox("…or use a sample clip", ["None"] + [p.name for p in SAMPLES], key="pa_sample",
                          help="Reference clips bundled with the app. The file name is the sign it shows.")
    src = None
    if up:
        src = (up.name, up.getvalue())
    elif sample != "None":
        p = next(x for x in SAMPLES if x.name == sample)
        src = (p.name, p.read_bytes())
    if src:
        st.video(src[1])
    if st.button("Analyse sign", key="pa_go", type="primary", disabled=not src):
        with st.status("Analyzing sign…", expanded=True) as stat:
            r = _recognise(*src)
            stat.update(label="Analysis finished" if "error" not in r else "Could not analyse", state="complete" if "error" not in r else "error")
        st.session_state.pa_result = {**r, "src": src[0]}
    sign_photos(model)
    r = st.session_state.get("pa_result")
    if not r:
        st.caption("Nothing has been analysed yet. No result is shown until you press Analyse sign.")
        return
    if "error" in r:
        st.error(r["error"])
        return
    ok = r["label"] != gc.UNKNOWN
    a, b = st.columns([2, 3])
    if r["shot"]:
        a.image(r["shot"], caption=f"Hands the tracker found in {r['src']} ({r['hands']})", width="stretch")
    with b:
        if ok:
            st.html(f'<div class="result-big ok" aria-live="polite">{escape(str(r["label"]))}</div>'
                    f'<div class="pr-box">Recognised · model confidence {r["confidence"]:.0%} (a score from the model, not a guarantee). '
                    'The recording looked most like this sign among the nine it knows. It is a suggestion to check, not a translation.</div>')
        else:
            st.html(f'<div class="result-big bad" role="alert">{UNKNOWN_MSG}</div>'
                    f'<div class="pr-box">The model was not sure enough to name a sign. {escape(r["why"])} '
                    'Try once more, slower, with the whole sign in view.</div>')


# ---------------------------------------------------------------- B: HomeGuard image analysis
def _analyse_image(name, data):
    from modules.homeguard.detection import detect
    from modules.homeguard.hazard_assessment import assess
    from modules.homeguard.image_processing import annotate
    img = media.open_image(data)
    orig = _png(img)
    holder = st.empty()
    holder.html(_scan(orig, f"Scanning {name}: the detector is running on your picture now"))
    result = assess(detect(img, CONF), DEFAULT_ZONE, None)
    shot = _png(annotate(img, result["findings"], DEFAULT_ZONE, None))
    holder.empty()
    return {"name": name, "orig": orig, "png": shot, "findings": result["findings"]}


def _pb_files():
    return st.session_state.setdefault("pb_files", [])


def _pb_remove(i):
    _pb_files().pop(i)
    st.session_state.pb_results = None
    st.session_state.pb_confirmed = set()


def _pb_clear():
    st.session_state.pb_files = []
    st.session_state.pb_results = None
    st.session_state.pb_confirmed = set()
    st.session_state.pb_n = st.session_state.get("pb_n", 0) + 1       # a new key empties the uploader


def image_demo():
    st.markdown("**Demo B · HomeGuard image analysis.** Add one or more photos (JPG, JPEG or PNG) and press **Analyse images**. Pictures are read "
                "on this computer only, kept in memory for this session, and never sent anywhere.")
    has_model = settings.YOLO_MODEL.exists()
    files = _pb_files()
    up = st.file_uploader("Add photos of a room (JPG, JPEG or PNG)", list(PHOTO), accept_multiple_files=True,
                          key=f"pb_up_{st.session_state.get('pb_n', 0)}")
    have = {(f["name"], len(f["data"])) for f in files}
    for u in up or []:
        data = u.getvalue()
        ok, why = _photo_ok(u.name, data)
        if not ok:
            st.error(why)
        elif (u.name, len(data)) not in have:
            files.append({"name": u.name, "data": data})
            have.add((u.name, len(data)))
            st.session_state.pb_results = None
    if files:
        st.markdown(f"**Your photos ({len(files)})** — remove one, or replace by removing it and adding another")
        cols = st.columns(min(4, len(files)))
        for i, f in enumerate(files):
            with cols[i % len(cols)]:
                st.image(f["data"], caption=f["name"], width="stretch")
                st.button("Remove", key=f"pb_rm_{i}", on_click=_pb_remove, args=(i,))
        st.button("Remove all photos", key="pb_clear", on_click=_pb_clear)
    if not has_model:
        st.warning("Image analysis unavailable — no working object-detection model is installed, so nothing can be analysed. "
                   "Your pictures are not stored.")
    if st.button("Analyse images", key="pb_go", type="primary", disabled=not files or not has_model):
        out = []
        with st.status("Analyzing images…", expanded=True) as stat:
            for f in files:
                try:
                    out.append(_analyse_image(f["name"], f["data"]))
                except Exception as e:
                    st.write(f"Could not analyse {f['name']} ({type(e).__name__}). Nothing was found for it.")
            stat.update(label="Analysis finished" if out else "Nothing could be analysed", state="complete" if out else "error")
        st.session_state.pb_results = out
        st.session_state.pb_confirmed = set()
    results = st.session_state.get("pb_results")
    if not results:
        st.caption("No analysis yet. Nothing appears here until the detector has actually run on photos you added.")
        return
    confirmed = st.session_state.setdefault("pb_confirmed", set())
    st.caption("Detector: YOLOv8n, a general object detector (not trained or validated for homes). It lists objects only. It does not find "
               "cables, rugs, spills or missing handrails, and it does not know your room. The walking-path zone (lower middle of each "
               "picture) is an assumption, so an object inside it is only a possible hazard.")
    for n, r in enumerate(results):
        a, b = st.columns(2)
        a.image(r["orig"], caption=f"Original: {r['name']}", width="stretch")
        b.image(r["png"], caption="Detector result: boxes are where it saw objects (thick box = inside the walking-path zone)", width="stretch")
        objs = r["findings"]
        possible = [(i, f) for i, f in enumerate(objs) if f["status"] == "potential hazard"]
        other = [f for f in objs if f["status"] != "potential hazard"]
        if not objs:
            st.info("**No objects were found.** That does not mean the room is safe or empty.")
        st.markdown(f"**{r['name']} · possible hazards ({len(possible)})** — inside the walking-path zone, **not confirmed**")
        for i, f in possible:
            c = st.columns([4, 2])
            done = (n, i) in confirmed
            c[0].write(f"{'✅ Confirmed by you' if done else '⚠ Possible hazard — review required'}: **{f['label']}** "
                       f"(detector score {f['confidence']:.0%}).")
            if done:
                c[1].button("Undo", key=f"pb_un_{n}_{i}", on_click=confirmed.discard, args=((n, i),))
            else:
                c[1].button("I checked: confirm", key=f"pb_cf_{n}_{i}", on_click=confirmed.add, args=((n, i),))
        if not possible:
            st.write("None. No detected object sat inside the walking-path zone.")
        if other:
            st.write("Other objects the detector saw: " + "; ".join(f"{f['label']} ({f['confidence']:.0%}{', uncertain' if f['status'] == 'uncertain' else ''})" for f in other))
    st.markdown(f"**Confirmed hazards ({len(confirmed)})**" + (" — " + ", ".join(results[n]["findings"][i]["label"] for n, i in sorted(confirmed))
                                                              if confirmed else " — none. Only you can confirm a hazard, after looking at the room."))
    st.info("Everything above needs human review: the detector can miss things and can mislabel others.")


# ---------------------------------------------------------------- C: floor plan
def floor_demo():
    st.markdown("**Demo C · Home floor plan.** Add photos or a video of your home, then lay the rooms out yourself.")
    st.info(media.AUTO_PLAN_WHY)
    home_ui.render(list(PHOTO))


# ---------------------------------------------------------------- D: simulated fall
def fall_demo():
    st.markdown("**Demo D · Simulated fall alert.** This is a staged event for the presentation. **No camera detected anything.** "
                "Every alert here is labelled SIMULATED, and nobody is actually contacted or called.")
    h = household()
    if not h["contacts"]:
        st.warning("No contacts are set up. Load the demo contacts (fictional people), or add your own on the Emergency Contacts page.")
    st.button("Load demo contacts (fictional)", key="pd_contacts", on_click=use_demo)
    if h["contacts"]:
        st.write("Who would be told: " + ", ".join(f"{c['name']} ({c['role']})" for c in h["contacts"]))
    st.button("Run simulated fall", key="pd_run", type="primary", on_click=simulate, args=("possible_fall", True))
    run_bridge("notify", "pres_bridge")
    alerts_panel("pr")
    st.caption("Sound only plays after you press Enable alarm sound above, and Stop alarm silences it. "
               "The alarm icon swings only while the alert is open and not muted.")


DEMOS = {"A · SignConnect": sign_demo, "B · Image analysis": image_demo, "C · Floor plan": floor_demo, "D · Simulated fall": fall_demo}
