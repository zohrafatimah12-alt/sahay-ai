"""HomeGuard home set-up: add my home (photos or video), review the layout, edit rooms and risk spots.

No layout is ever generated here (see modules.homeguard.media.AUTO_PLAN). Detector suggestions are shown only as
"Possible hazard — review required" and reach the plan only when the user confirms them."""
import io

import streamlit as st

from components.floorplan import floorplan
from components.incident_ui import state
from config import settings
from modules.homeguard import floorplan as fp
from modules.homeguard import media

CONF = 0.25


def _files():
    return st.session_state.setdefault("home_media", [])


def _delete_media():
    st.session_state.home_media = []
    st.session_state.home_sugg = []
    st.session_state.home_result = None
    st.session_state.home_up = st.session_state.get("home_up", 0) + 1     # a new key empties the uploader
    st.session_state.home_msg = "Your uploaded photos and videos were removed from this session."


def _save(plan):
    fp.save(plan)


def _create_plan():
    st.session_state.home_msg = ("Add a photo or a video first." if not _files()
                                 else media.AUTO_PLAN_WHY)


def _start_blank():
    st.session_state.plan = fp.blank_plan()
    _save(st.session_state.plan)
    st.session_state.plan_sel = None


def _start_example():
    st.session_state.plan = fp.default_plan()
    _save(st.session_state.plan)
    st.session_state.plan_sel = None


def _approve(plan):
    plan["approved"] = bool(st.session_state.get("plan_ok"))
    _save(plan)


def _flag(plan, room_id):
    fp.set_room_flag(plan, room_id, st.session_state.get("room_flag"))
    _save(plan)


def _zone():
    on = st.session_state.get("on_path", True)
    if not on:
        return None
    x, y = st.session_state.get("x_path", (25, 75)), st.session_state.get("y_path", (50, 100))
    return [x[0] / 100, y[0] / 100, x[1] / 100, y[1] / 100]


def run_analysis():
    """Run the object detector this project already has on every uploaded picture (and a few frames of each video).
    Everything shown afterwards comes from that run; nothing is invented. Returns nothing if no detector is installed."""
    from modules.homeguard.detection import detect
    from modules.homeguard.hazard_assessment import assess
    from modules.homeguard.image_processing import annotate
    items, sugg = [], []
    with st.status("Analyzing home…", expanded=True) as box:
        for f in _files():
            st.write(f"Reading {f['name']}…")
            try:
                pics = [media.open_image(f["data"])] if f["kind"] == "image" else media.sample_frames(f["data"])
            except Exception as e:
                st.write(f"Could not read {f['name']}: {e}")
                continue
            for i, img in enumerate(pics):
                source = f["name"] + (f" (frame {i + 1} of {len(pics)})" if f["kind"] == "video" else "")
                st.write(f"Looking for objects in {source}…")
                result = assess(detect(img, CONF), _zone(), None)
                hazards = media.suggestions(result["findings"], source)
                shot = annotate(img, result["findings"], _zone(), None)
                shot.thumbnail((720, 720))
                buf = io.BytesIO()
                shot.save(buf, "PNG")
                orig = io.BytesIO()
                img.thumbnail((720, 720))
                img.save(orig, "PNG")
                items.append({"source": source, "png": buf.getvalue(), "orig": orig.getvalue(),
                              "objects": [{"label": x["label"], "confidence": x["confidence"]} for x in result["findings"]],
                              "uncertain": [x["label"] for x in result["findings"] if x["status"] == "uncertain"]})
                for s in hazards:
                    sugg.append({**s, "id": f"{len(sugg)}", "png": buf.getvalue()})
        box.update(label="Analysis finished" if items else "Nothing could be analysed", state="complete" if items else "error")
    st.session_state.home_result = items
    st.session_state.home_sugg = sugg


def show_results():
    items = st.session_state.get("home_result")
    if items is None:
        return
    st.markdown("**What the analysis found, with the picture it came from**")
    st.caption("Detector: YOLOv8n, a general object detector (not trained or validated for homes). Scores are the detector's confidence "
               "that an object is present. It lists objects only; it does not name rooms, measure anything, or find cables, rugs, spills or stairs.")
    if not items:
        st.warning("Nothing could be analysed from these files.")
    for it in items:
        a, b, c = st.columns([2, 2, 3])
        a.image(it["orig"], caption=f"Original: {it['source']}", width="stretch")
        b.image(it["png"], caption="Analysis: boxes are where the detector saw objects", width="stretch")
        with c:
            if it["objects"]:
                counts = {}
                for o in it["objects"]:
                    counts.setdefault(o["label"], []).append(o["confidence"])
                st.write("**Visible objects the detector found:** " + "; ".join(
                    f"{k} ×{len(v)} ({max(v):.0%} best)" for k, v in sorted(counts.items())))
            else:
                st.write("**No objects found.** That does not mean the room is empty or safe.")
            if it["uncertain"]:
                st.caption("Uncertain, please check yourself: " + ", ".join(sorted(set(it["uncertain"]))))
    st.info("Everything above needs human review: the detector can miss things and can mislabel others.")


def _confirm(plan, sid):
    s = next((x for x in st.session_state.home_sugg if x["id"] == sid), None)
    room_id = st.session_state.get(f"sg_room_{sid}")
    if not s or not room_id:
        st.session_state.home_msg = "Choose a room first, then confirm."
        return
    note = (st.session_state.get(f"sg_note_{sid}") or f"{s['label']} seen in {s['source']}").strip()
    fp.add_risk(plan, room_id, st.session_state.get(f"sg_kind_{sid}", "obstacle"), note, source=fp.SUGGESTED)
    _save(plan)
    st.session_state.home_sugg = [x for x in st.session_state.home_sugg if x["id"] != sid]


def _dismiss(sid):
    st.session_state.home_sugg = [x for x in st.session_state.home_sugg if x["id"] != sid]


def gallery(title, width=None):
    """The user's uploaded photos and videos, shown for reference. Memory only."""
    files = _files()
    if not files:
        return
    st.markdown(title)
    cols = st.columns(min(4 if width else 3, len(files)))
    for i, f in enumerate(files):
        with cols[i % len(cols)]:
            st.caption(f"{f['name']} · {len(f['data']) / 1e6:.1f} MB")
            if f["kind"] == "image":
                try:
                    st.image(f["data"], width="stretch")
                except Exception:
                    st.error("This picture could not be displayed. It may be damaged.")
            else:
                st.video(f["data"])


def add_home(plan, types=None):
    """types: optional list of allowed file extensions (the demo page passes photos only). None keeps the original behaviour."""
    with st.expander("Add my home", expanded=not plan["rooms"]):
        st.markdown("**How your pictures are used.** Photos and video are read on this computer only. They are kept in memory "
                    "for this session, not saved to disk and not sent to any external service. Delete them any time below.")
        st.caption("One photo shows only part of a home. Add photos of each room, or a walkthrough video, and add any missing rooms yourself.")
        up = st.file_uploader(("Add photos (JPG, JPEG or PNG) of rooms or the whole home" if types else "Add photos of rooms or the whole home, or a video walkthrough"),
                              type=types or list(media.IMAGE_TYPES + media.VIDEO_TYPES), accept_multiple_files=True,
                              key=f"home_files_{st.session_state.get('home_up', 0)}")
        have = {(f["name"], len(f["data"])) for f in _files()}
        for u in up or []:
            data = u.getvalue()
            kind, why = media.check(u.name, data) if types else media.validate(u.name, u.size)
            if why:
                st.error(why)
                continue
            if (u.name, len(data)) not in have:
                _files().append({"name": u.name, "kind": kind, "data": data})
        files = _files()
        gallery("**Your uploaded media** (kept here for reference while you edit)")
        a, b, c = st.columns(3)
        a.button("Create floor plan", key="mk_plan", on_click=_create_plan, type="primary", width="stretch")
        has_model = settings.YOLO_MODEL.exists()
        analyse = b.button("Analyze home media", key="mk_sugg", disabled=not files or not has_model, width="stretch")
        c.button("Delete my uploaded media", key="del_media", on_click=_delete_media, disabled=not files, width="stretch")
        if analyse:
            run_analysis()
        if not has_model:
            st.warning("Analysis unavailable — demo placeholder. No object-detection model is installed, so nothing was analysed. "
                       "Your pictures stay available for reference; mark rooms and hazards by hand below.")
        else:
            st.caption("Hazard suggestions use a general object detector (YOLO) that has not been validated for home hazards. "
                       "It cannot see cables, rugs, spills or missing handrails, and it will miss things.")
        if st.session_state.get("home_msg"):
            st.warning(st.session_state.home_msg)
        show_results()
        for s in st.session_state.get("home_sugg", []):
            with st.container(border=True):
                st.markdown(f"**Possible hazard — review required**: {s['label']}")
                st.image(s["png"], width=420, caption="Source picture with the detector's box")
                x = (s["box"][0] + s["box"][2]) / 2
                side = "left" if x < .33 else "right" if x > .66 else "middle"
                st.caption(f"Source: {s['source']}. Seen in the {side} of that picture ({s['reason']}). "
                           f"Detector score for the object: {s['confidence']:.0%}. This is not a hazard score and not a room location.")
                if plan["rooms"]:
                    r = st.columns([2, 2, 3])
                    r[0].selectbox("Which room?", [x["id"] for x in plan["rooms"]], key=f"sg_room_{s['id']}",
                                   format_func=lambda i: fp.room(plan, i)["name"])
                    r[1].selectbox("Type", list(fp.RISKS), key=f"sg_kind_{s['id']}", index=list(fp.RISKS).index("obstacle"),
                                   format_func=lambda k: fp.RISKS[k][1])
                    r[2].text_input("Your note", key=f"sg_note_{s['id']}", max_chars=200)
                    d = st.columns(2)
                    d[0].button("Confirm and add to plan", key=f"cf_{s['id']}", on_click=_confirm, args=(plan, s["id"]), width="stretch")
                    d[1].button("Dismiss", key=f"ds_{s['id']}", on_click=_dismiss, args=(s["id"],), width="stretch")
                else:
                    st.info("Add a room to the plan first, then confirm or dismiss this suggestion.")


def _room_forms(plan, r):
    with st.form("room_edit"):
        name = st.text_input("Room name", r["name"], max_chars=40)
        g = st.columns(4)
        x, y = g[0].number_input("Left", 0, fp.COLS - 2, int(r["x"])), g[1].number_input("Top", 0, fp.ROWS - 2, int(r["y"]))
        w, h = g[2].number_input("Width", 2, fp.COLS, int(r["w"])), g[3].number_input("Height", 2, fp.ROWS, int(r["h"]))
        if st.form_submit_button("Save room changes"):
            try:
                fp.update_room(plan, r["id"], name, int(x), int(y), int(w), int(h))
                _save(plan)
                st.rerun()
            except ValueError as err:
                st.error(str(err))
    st.checkbox("Mark this room as a possible risk location", value=r.get("flag", False), key="room_flag",
                on_change=_flag, args=(plan, r["id"]), help="Your own judgement. It is not detected.")
    with st.form("risk_form", clear_on_submit=True):
        kind = st.selectbox("Risk type", list(fp.RISKS), format_func=lambda k: f"{fp.RISKS[k][0]} {fp.RISKS[k][1]}")
        note = st.text_input("Your note", max_chars=200, placeholder="For example: loose rug by the door")
        if st.form_submit_button("Mark risk spot here"):
            fp.add_risk(plan, r["id"], kind, note)
            _save(plan)
            st.rerun()
    if st.button("Remove this room", key="rm_room"):
        fp.remove_room(plan, r["id"])
        _save(plan)
        st.session_state.plan_sel = None
        st.rerun()


def _risk_forms(plan, m):
    room = fp.room(plan, m["room"])
    st.write(f"{m['icon']} **{m['label']}** in {room['name']}")
    st.caption(fp.SOURCE_LABEL.get(m.get("source", fp.USER)))
    with st.form("risk_edit"):
        kind = st.selectbox("Risk type", list(fp.RISKS), index=list(fp.RISKS).index(m["kind"]) if m["kind"] in fp.RISKS else 0,
                            format_func=lambda k: f"{fp.RISKS[k][0]} {fp.RISKS[k][1]}")
        note = st.text_input("Your note", m["note"], max_chars=200)
        rid = st.selectbox("Room", [r["id"] for r in plan["rooms"]], index=[r["id"] for r in plan["rooms"]].index(room["id"]),
                           format_func=lambda i: fp.room(plan, i)["name"])
        g = st.columns(2)
        x, y = g[0].number_input("Left–right (grid)", 0.0, float(fp.COLS), float(m["x"]), step=0.5), g[1].number_input(
            "Top–bottom (grid)", 0.0, float(fp.ROWS), float(m["y"]), step=0.5)
        if st.form_submit_button("Save changes"):
            try:
                target = fp.room(plan, rid)
                if rid != m["room"]:
                    x, y = target["x"] + target["w"] / 2, target["y"] + target["h"] / 2     # moved rooms: start at the centre
                fp.update_risk(plan, m["id"], kind, note, x, y, rid)
                _save(plan)
                st.rerun()
            except ValueError as err:
                st.error(str(err))
    if st.button("Remove this risk spot", key="rm_risk"):
        fp.remove_risk(plan, m["id"])
        _save(plan)
        st.session_state.plan_sel = None
        st.rerun()


def render(types=None):
    """The Home map section of HomeGuard."""
    plan = st.session_state.setdefault("plan", fp.load())
    st.subheader("My home")
    add_home(plan, types)
    pick = st.session_state.get("floor") or {}
    if pick and pick.get("t") != st.session_state.get("plan_t"):
        st.session_state.plan_t = pick["t"]
        st.session_state.plan_sel = {"type": pick["type"], "id": pick["id"]}
    sel = st.session_state.get("plan_sel")
    if sel and not (fp.room(plan, sel["id"]) if sel["type"] == "room" else fp.risk(plan, sel["id"])):
        sel = st.session_state.plan_sel = None
    st.html(f'<div class="hg-status" role="note"><b>{fp.status_label(plan)}</b> · Rooms and risk spots are entered or confirmed by you. '
            'The live camera does not identify rooms or hazards and does not place events on this map.</div>')
    if _files():
        with st.expander("Your photos and videos, for reference while you edit (not part of the plan)", expanded=True):
            gallery("Use these to remember each room. Nothing here is placed on the map automatically.", width=1)
            st.button("Delete my uploaded media", key="del_media_ref", on_click=_delete_media)
    shown = {**plan, "risks": [{**m, "source_label": fp.SOURCE_LABEL.get(m.get("source", fp.USER))} for m in plan["risks"]]}
    mapcol, side = st.columns([3, 2])
    with mapcol:
        with st.container(key="floor_panel"):
            floorplan(plan=shown, selected=sel, key="floor", default=None)
        st.checkbox("I have reviewed this layout and it matches my home well enough to use", value=plan.get("approved", False),
                    key="plan_ok", on_change=_approve, args=(plan,))
    with side:
        st.markdown("**Selected area**")
        if not sel:
            st.info("Select a room or a risk marker on the map." if plan["rooms"] else "Add your first room below.")
        elif sel["type"] == "risk":
            _risk_forms(plan, fp.risk(plan, sel["id"]))
        else:
            r = fp.room(plan, sel["id"])
            st.write(f"**{r['name']}**" + ("  ·  ⚠ possible risk area" if r.get("flag") else ""))
            for m in (m for m in plan["risks"] if m["room"] == r["id"]):
                st.write(f"{m['icon']} {m['label']}: {m['note'] or 'no note'} — *{fp.SOURCE_LABEL.get(m.get('source', fp.USER))}*")
            _room_forms(plan, r)
        st.markdown("**Alert history for this area**")
        n = len(state()["alerts"])
        st.write(f"{n} alert(s) this session. None has a known location, so none is placed on the map: **Location unknown**."
                 if n else "No alerts this session.")
        with st.expander("Add a room, or start over", expanded=not plan["rooms"]):
            with st.form("room_form", clear_on_submit=True):
                name = st.text_input("Room name", max_chars=40)
                g = st.columns(4)
                x, y = g[0].number_input("Left", 0, fp.COLS - 2, 0), g[1].number_input("Top", 0, fp.ROWS - 2, 0)
                w, h = g[2].number_input("Width", 2, fp.COLS, 4), g[3].number_input("Height", 2, fp.ROWS, 4)
                if st.form_submit_button("Add room"):
                    try:
                        fp.add_room(plan, name, int(x), int(y), int(w), int(h))
                        _save(plan)
                        st.rerun()
                    except ValueError as err:
                        st.error(str(err))
            c = st.columns(2)
            c[0].button("Use an example layout", key="ex_plan", on_click=_start_example, width="stretch",
                        help="A made-up starting point, not generated from your home.")
            c[1].button("Clear plan and hazards", key="clear_plan", on_click=_start_blank, width="stretch")
