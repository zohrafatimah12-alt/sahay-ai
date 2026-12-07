import streamlit as st

from components.incident_ui import alerts_panel, notice, run_bridge, state
from components.ui import alert_card, header
from modules.alerts import notification_manager as nm
from services import database as db

header("Accessible Alerts", "Large visual notifications. All events here are simulated; no sensor or microphone is used.")
notice()
st.subheader("HomeGuard alerts (this session)")
run_bridge("notify", "alerts_bridge")
alerts_panel("al")
st.page_link("views/homeguard.py", label="Open HomeGuard to set up contacts or run the demo", icon=":material/home_health:")
if state()["history"]:
    st.dataframe([{"Time": x["time"], "Alert": x["alert"], "Action": x["action"], "By": x["actor"], "Detail": x["detail"]}
                  for x in reversed(state()["history"])], hide_index=True, width="stretch")
st.subheader("Household event simulations")
enabled = nm.enabled_events()
for col, (kind, (icon, name, _)) in zip(st.columns(len(nm.EVENTS)), nm.EVENTS.items()):
    if col.button(f"{icon} Simulate {name.lower()}", disabled=kind not in enabled, width="stretch"):
        nm.simulate(kind)

pending = nm.pending()
if not pending:
    st.info("No alerts waiting.")
for a in pending[:5]:
    icon, name, _ = nm.EVENTS[a["kind"]]
    alert_card(icon, name, a["message"], a["created"])
    st.button("Acknowledge", key=f"ack{a['id']}", type="primary", on_click=db.acknowledge, args=("alerts", a["id"]))

st.subheader("History")
history = db.rows("alerts")
if history:
    st.dataframe([{"Time": a["created"], "Event": a["kind"], "Acknowledged": a["ack_at"] or "waiting"} for a in history],
                 hide_index=True, width="stretch")
