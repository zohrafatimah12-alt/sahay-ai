import streamlit as st

from components import home_ui, household_ui
from components.incident_ui import simulate, alerts_panel, household, notice, run_bridge, sos_box, state, tel_links
from components.ui import header
from modules.alerts import household as hh
from modules.alerts import incidents as inc
from modules.homeguard.detection import detect
from modules.homeguard.hazard_assessment import assess
from modules.homeguard.image_processing import annotate, load_image
from modules.homeguard.safety_report import build_report, compare, to_markdown
from services import database as db
from services.report_service import save_report

header("HomeGuard", "A home-safety assistant prototype: live camera preview, possible-event alerts, and caregiver responses.")
notice()


# ---------------------------------------------------------------- set-up callbacks
def _clear_demo():
    inc.clear_demo(state())
    st.session_state.pop("hg_msg", None)


def _reset_demo():
    st.session_state.hg = inc.new_state()
    st.session_state.pop("hg_msg", None)
    st.session_state.pop("consent", None)
    household_ui.use_saved()


h = household()
demo_mode = st.session_state.get("demo_household", False)
problems = hh.validate(h["contacts"])
consent = st.session_state.get("consent", False)

# ---------------------------------------------------------------- current alerts
if st.session_state.get("hg_msg"):
    st.info(st.session_state.hg_msg)
# ---------------------------------------------------------------- current alerts
st.subheader("Current alert")
alerts_panel("hg")

# ---------------------------------------------------------------- my home and map
home_ui.render()

# ---------------------------------------------------------------- camera, status, emergency options
left, right = st.columns([3, 2])
with left:
    st.subheader("Camera")
    st.checkbox("I confirm that everyone who may be seen has agreed to camera monitoring, and I understand that this prototype "
                "can miss events or fail.", key="consent")
    reason = ("Set up the household first: " + " ".join(problems)) if problems else ("Tick the consent box to enable Start." if not st.session_state.get("consent") else "")
    msg = run_bridge("camera", "hg_bridge", allowed=bool(st.session_state.get("consent")) and not problems, reason=reason)
camera = (msg or {}).get("camera", {}).get("state", "stopped")
with right:
    st.subheader("Event status")
    kind, why = inc.assess_status(camera)
    icon, title, _ = inc.EVENTS[kind]
    st.html(f'<div class="hg-status" role="status"><b>{icon} {title}</b><br>{why}<br>'
            '“No possible event detected” would never mean the person is safe.</div>')
    with st.expander("What HomeGuard can show"):
        for k, (i, name, _) in inc.EVENTS.items():
            if k != "sos":
                st.write(f"{i} **{name}**" + (" — demo only: simulated with the Demo tab, never detected by this camera" if k.startswith("possible") else ""))
    st.subheader("Emergency options")
    h = household()
    tel_links(hh.call_options(h["contacts"], h["helplines"]))
    sos_box("m")

tab_house, tab_demo, tab_hist, tab_photo = st.tabs(["Household & contacts", "Demo", "Session history", "Photo hazard check"])

# ---------------------------------------------------------------- household
with tab_house:
    household_ui.render()

# ---------------------------------------------------------------- demo
with tab_demo:
    st.info("Every simulated event is labelled **SIMULATED — not detected by the camera**.")
    st.markdown("**1. Set up the patient and caregivers**")
    st.write("Use your own household above, or load fictional demo contacts (not saved).")
    st.button("Load demo contacts", on_click=household_ui.use_demo, disabled=demo_mode)
    st.markdown("**2. Start camera monitoring** — tick consent, then press Start monitoring beside the “Camera” heading. The live preview appears there.")
    st.markdown("**3. Trigger a simulated event**")
    c = st.columns(3)
    for col, kind in zip(c, ("possible_fall", "possible_faint", "possible_injury")):
        col.button(f"🧪 Simulate: {inc.EVENTS[kind][1]}", key=f"sim_{kind}", on_click=simulate, args=(kind,), width="stretch")
    st.markdown("**4. Patient’s alert and desktop notification** — see “Current alert”. Press “Enable computer notifications” in the camera panel first to see a desktop notification.")
    st.markdown("**5. Selected caregivers’ alert (simulated)** — the “Alert shown to” line lists who was told. Nobody’s separate device is contacted.")
    st.markdown("**6. Caregiver response** — use I’m checking, False alarm (asks you to confirm) or Need more help (shows call links).")
    st.markdown("**7. Caregiver SOS**")
    sos_box("d")
    st.markdown("**8. Clear and reset**")
    c = st.columns(2)
    c[0].button("Clear demo alerts", on_click=_clear_demo, width="stretch")
    c[1].button("Reset the whole demo", on_click=_reset_demo, width="stretch")
    st.subheader("What is real and what is simulated")
    st.table([
        {"Part": "Camera permission and live preview", "Status": "Real (your browser; video never leaves this tab)"},
        {"Part": "Fall / fainting / injury detection", "Status": "Not implemented. Only simulated events exist"},
        {"Part": "In-app alert on this page", "Status": "Real"},
        {"Part": "Computer notification", "Status": "Real when you allow it; this browser on this computer only"},
        {"Part": "Alerts to caregivers", "Status": "Simulated: shown here; no SMS, WhatsApp or push is sent"},
        {"Part": "Caregiver SOS", "Status": "Simulated"},
        {"Part": "Tap-to-call links", "Status": "Real links that need your click; only numbers you configured"},
    ])

# ---------------------------------------------------------------- history
with tab_hist:
    s = state()
    st.caption("Kept only for this browser session. Contact numbers are never written here.")
    if s["history"]:
        st.dataframe([{"Time": x["time"], "Alert": x["alert"], "Action": x["action"], "By": x["actor"], "Detail": x["detail"]}
                      for x in reversed(s["history"])], hide_index=True, width="stretch")
    else:
        st.info("No alerts yet in this session.")


# ---------------------------------------------------------------- photo check (existing feature)
def zone(label, key, default_x, default_y, default_on):
    if not st.checkbox(f"Mark the {label}", value=default_on, key=f"on_{key}"):
        return None
    x = st.slider(f"{label.title()}: left and right edge (%)", 0, 100, default_x, key=f"x_{key}")
    y = st.slider(f"{label.title()}: top and bottom edge (%)", 0, 100, default_y, key=f"y_{key}")
    return [x[0] / 100, y[0] / 100, x[1] / 100, y[1] / 100]


@st.cache_data(max_entries=8, show_spinner="Detecting objects…")
def run(data, conf):
    import io
    img = load_image(io.BytesIO(data))
    return img, detect(img, conf)


def analyse(file, path, door):
    try:
        img, found = run(file.getvalue(), db.get_setting("detect_conf", 0.25))
    except Exception as e:
        st.error(f"Could not analyse this image: {e}")
        return None
    result = assess(found, path, door)
    st.image(annotate(img, result["findings"], path, door), width="stretch")
    return build_report(result)


def show(report):
    if not report["objects"]:
        st.warning("No supported objects detected. This does not mean the area is safe.")
    st.write("**Detected objects:** " + (", ".join(f"{k} ×{v}" for k, v in report["objects"].items()) or "none"))
    for hz in report["hazards"]:
        st.error(f"Potential hazard: {hz['label']} ({hz['confidence']:.0%}) {hz['reason']}")
    if report["uncertain"]:
        st.warning("Uncertain, please check yourself: " + ", ".join(report["uncertain"]))
    if report["actions"]:
        st.write("**Suggested actions**")
        for a in report["actions"]:
            st.write("- " + a)
    st.info("Not checked (unsupported): " + "; ".join(report["unsupported"]))


with tab_photo:
    st.caption("Finds common objects in a photo and flags those inside areas you mark. Photos are not saved.")
    c1, c2 = st.columns(2)
    with c1:
        path = zone("walking path", "path", (25, 75), (50, 100), True)
    with c2:
        door = zone("doorway", "door", (35, 65), (15, 80), False)

    single, both = st.tabs(["Assess a room", "Before and after"])
    with single:
        source = st.radio("Photo source", ["Upload", "Webcam"], horizontal=True)
        file = (st.file_uploader("Household photo", ["jpg", "jpeg", "png", "webp"]) if source == "Upload"
                else st.camera_input("Take a photo"))
        if file:
            report = analyse(file, path, door)
            if report:
                show(report)
                title = st.text_input("Report title", "Room assessment", max_chars=60)
                a, b = st.columns(2)
                if a.button("Save report", type="primary"):
                    save_report(title, report)
                    st.success("Report saved. Sharing is off until you turn it on.")
                b.download_button("Download report", to_markdown(report, title), "safety-report.md")
    with both:
        reports = []
        for col, name in zip(st.columns(2), ("Before", "After")):
            with col:
                f = st.file_uploader(f"{name} photo", ["jpg", "jpeg", "png", "webp"], key=name)
                if f:
                    reports.append(analyse(f, path, door))
        if len(reports) == 2 and all(reports):
            d = compare(*reports)
            a, b = st.columns(2)
            a.metric("Potential hazards before", d["before"])
            b.metric("Potential hazards after", d["after"], d["after"] - d["before"], delta_color="inverse")
            st.write("No longer flagged:", d["no_longer_flagged"] or "none")
            st.write("Newly flagged:", d["newly_flagged"] or "none")
            st.caption("Use the same viewpoint for both photos. A missed detection can look like an improvement.")
