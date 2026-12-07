"""Guided hackathon walkthrough. Captions only explain; the one action it offers raises a clearly labelled
SIMULATED event. It never fabricates a recognition, a detection or a notification delivery."""
import streamlit as st

from components.incident_ui import simulate
from modules.alerts import incidents as inc

STEPS = [
    ("views/signconnect.py", "SignConnect", "Choose a sample clip or record with the camera. The model returns one of nine isolated greetings, or Unknown when it is not sure. It does not translate ISL."),
    ("views/homeguard.py", "HomeGuard: my home", "Open Add my home and upload a photo or video of a real room. Press Analyze home media. The results come only from that upload and "
     "the object detector this project has; they need your review. No floor plan is generated: edit the layout by hand."),
    ("views/homeguard.py", "HomeGuard: camera", "Confirm consent, then press Start monitoring. The preview stays in this browser. This prototype has no fall detector, so the status stays Unable to assess."),
    ("views/homeguard.py", "HomeGuard: simulated event", "Press the button below. The alert is labelled SIMULATED — not detected by the camera. Its location is unknown."),
    ("views/alerts.py", "Accessible Alerts", "Respond as a caregiver: I’m checking, False alarm (asks you to confirm) or Need more help. Enable computer notifications to see a real desktop notification on this computer."),
    ("views/sos.py", "Caregiver SOS", "Send a simulated SOS. Nobody outside this browser is contacted."),
]


def start():
    st.session_state.present = 0
    st.session_state.goto = STEPS[0][0]


def _move(delta):
    i = st.session_state.get("present")
    if i is None:
        return
    j = min(max(i + delta, 0), len(STEPS) - 1)
    st.session_state.present = j
    st.session_state.goto = STEPS[j][0]


def _exit():
    st.session_state.present = None


def _run():
    simulate("possible_fall", auto_demo=True)


def _sos():
    from components.incident_ui import household, state
    h = household()
    people = [c for c in h["contacts"] if c["role"] != "Patient"]
    if people:
        inc.sos(state(), people[0], h["contacts"])


def panel():
    """The presentation controls, drawn in the sidebar."""
    i = st.session_state.get("present")
    if i is None:
        st.button("▶ Demo presentation", key="pres_start", on_click=start, width="stretch")
        return
    _, title, caption = STEPS[i]
    with st.container(border=True, key="presentation"):
        st.caption(f"DEMO PRESENTATION · step {i + 1} of {len(STEPS)}")
        st.markdown(f"**{title}**")
        st.write(caption)
        if i == 3:
            st.button("🧪 Run simulated fall", key="pres_sim", on_click=_run, width="stretch")
        if i == 5:
            st.button("🧪 Send simulated SOS", key="pres_sos", on_click=_sos, width="stretch")
        a, b, c = st.columns(3)
        a.button("Back", key="pres_back", on_click=_move, args=(-1,), disabled=i == 0, width="stretch")
        b.button("Next", key="pres_next", on_click=_move, args=(1,), disabled=i == len(STEPS) - 1, type="primary", width="stretch")
        c.button("Exit", key="pres_exit", on_click=_exit, width="stretch")
