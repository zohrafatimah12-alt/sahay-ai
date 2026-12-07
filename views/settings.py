import streamlit as st

from components.ui import header
from config import settings
from modules.alerts import notification_manager as nm
from services import database as db

header("Settings", "Public demo: records are temporary and private to this browser session." if settings.PUBLIC
       else "Records are stored only on the computer running SAHAY AI.")


def setting(widget, key, default, label, **kw):
    value = db.get_setting(key, default)
    new = widget(label, value=value, **kw)
    if new != value:
        db.set_setting(key, new)


st.subheader("SignConnect")
setting(st.toggle, "save_history", False, "Save communication history")
setting(st.toggle, "confirm_twice", False, "Add a sign only after two matching recordings")
for key, default, label, lo, hi in (("sign_threshold", 0.6, "Minimum sign confidence", 0.3, 0.95),
                                    ("speech_rate", 0.95, "Speech speed", 0.5, 1.5),
                                    ("detect_conf", 0.25, "HomeGuard minimum detection confidence", 0.1, 0.8)):
    value = float(db.get_setting(key, default))
    new = st.slider(label, lo, hi, value, 0.05)
    if new != value:
        db.set_setting(key, new)

st.subheader("Alerts")
current = nm.enabled_events()
chosen = st.multiselect("Events to show", list(nm.EVENTS), current, format_func=lambda k: nm.EVENTS[k][1])
if chosen != current:
    db.set_setting("enabled_events", chosen)

st.subheader("Delete my data")
names = {"communications": "Communication history", "reports": "Safety reports", "requests": "Assistance requests", "alerts": "Alert history"}
which = st.multiselect("Records to delete", list(names), format_func=names.get)
sure = st.checkbox("I understand this cannot be undone")
if st.button("Delete selected records", disabled=not (which and sure)):
    for t in which:
        db.delete(t)
    st.success("Deleted.")
st.caption("Sign training samples are in datasets/samples_v2/user (older ones in datasets/samples/user).")
