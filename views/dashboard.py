from html import escape

import streamlit as st

from components import dashboard
from components.incident_ui import household, state
from components.presentation import start
from components.ui import header
from modules.alerts import household as hh
from modules.alerts import incidents as inc

header("Overview", "SAHAY AI supports communication, home safety and caregiver response. This page shows what is live, what is simulated and what is not available.")

h = household()
people = len(h["contacts"])
alerts = state()["alerts"]
last_cam = st.session_state.get("camera_state")
cards = [
    ("Camera", "Off here", "The camera runs only while the HomeGuard page is open. "
     + (f"Last state reported this session: {last_cam}." if last_cam else "It has not been started this session.")),
    ("Household", f"{people} people" if people else "Not set up", "Patient and caregivers who receive alerts." if people else "Add contacts in Emergency Contacts."),
    ("Alerts this session", str(len(alerts)), "Local to this browser; cleared when the session ends." if alerts else "None yet."),
]
st.html('<div class="grid three">' + "".join(
    f'<div class="card"><h4>{escape(a)}</h4><div class="big">{escape(b)}</div><p>{escape(c)}</p></div>' for a, b, c in cards) + "</div>")

st.subheader("Shortcuts")
links = [("views/signconnect.py", "SignConnect", ":material/sign_language:"), ("views/homeguard.py", "HomeGuard", ":material/home_health:"),
         ("views/alerts.py", "Accessible Alerts", ":material/notifications_active:"), ("views/contacts.py", "Emergency Contacts", ":material/contact_phone:"),
         ("views/sos.py", "Caregiver SOS", ":material/sos:")]
for col, (page, label, icon) in zip(st.columns(5), links):
    with col.container(key=f"cta_{label.replace(' ', '_')}"):
        st.page_link(page, label=label, icon=icon)
st.button("▶ Start demo presentation", key="dash_demo", on_click=start)

st.subheader("Recent alerts")
if alerts:
    st.dataframe([{"Time": a["time"], "Event": a["title"], "Status": a["status"], "Source": "SIMULATED" if a["simulated"] else "Camera",
                   "Responder": a["responder"] or "—"} for a in alerts[:6]], hide_index=True, width="stretch")
else:
    st.info("No alerts in this session. Nothing is being detected by this prototype unless you simulate an event in HomeGuard.")

st.subheader("What is live, simulated or not available")
st.html('<div class="grid three">'
        '<div class="card"><h4><span class="tag live">LIVE</span></h4><ul><li>Camera permission and preview (in your browser)</li>'
        '<li>SignConnect recognition of nine isolated greetings</li><li>Computer notifications, if you allow them</li>'
        '<li>Tap-to-call links to numbers you configured</li></ul></div>'
        '<div class="card"><h4><span class="tag sim">SIMULATED</span></h4><ul><li>Fall, fainting and injury events</li>'
        '<li>Alerts to caregivers and Caregiver SOS</li><li>Text message and WhatsApp preferences</li></ul></div>'
        '<div class="card"><h4><span class="tag na">NOT AVAILABLE</span></h4><ul><li>Automatic fall or injury detection</li>'
        '<li>Messages to other devices</li><li>Full ISL translation or sentences</li><li>Emergency-service contact</li></ul></div></div>')

with st.expander("Stored records"):
    st.html(dashboard.body())
