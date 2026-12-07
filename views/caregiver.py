import streamlit as st

from components.ui import header
from modules.caregiver import requests as req
from modules.caregiver.dashboard import summary
from services import database as db

header("Caregiver Connect", "Local demonstration. Nothing is sent to anyone, and no emergency service is ever contacted.")
st.warning("In an emergency, call your local emergency number yourself.")
mine, theirs = st.tabs(["My side", "Caregiver view (simulated)"])
s = summary()
with mine:
    with st.form("ask", clear_on_submit=True):
        kind = st.selectbox("What do you need?", req.KINDS)
        note = st.text_input("Note (optional)", max_chars=500)
        if st.form_submit_button("Send simulated request", type="primary"):
            req.create_request(kind, note)
            st.rerun()
    st.subheader("Share safety reports")
    if not s["reports"]:
        st.info("Save a report in HomeGuard first.")
    for r in s["reports"]:
        on = st.toggle(f"Share “{r['title']}” ({r['created']})", value=bool(r["shared"]), key=f"share{r['id']}")
        if on != bool(r["shared"]):
            db.set_shared(r["id"], on)
            st.rerun()
with theirs:
    st.subheader("Assistance requests")
    for r in s["requests"][:10]:
        st.write(f"**{r['kind']}** · {r['created']}")
        if r["note"]:
            st.text(r["note"])
        if r["ack_at"]:
            st.caption(f"Acknowledged {r['ack_at']}")
        else:
            st.button("Acknowledge request", key=f"r{r['id']}", on_click=req.acknowledge, args=(r["id"],))
    st.subheader("Shared reports")
    shared = [r for r in s["reports"] if r["shared"]]
    if not shared:
        st.info("Nothing has been shared.")
    for r in shared:
        with st.expander(f"{r['title']} · {len(r['data']['hazards'])} potential hazards"):
            for a in r["data"]["actions"]:
                st.write("- " + a)
            if r["ack_at"]:
                st.caption(f"Acknowledged {r['ack_at']}")
            else:
                st.button("Acknowledge report", key=f"p{r['id']}", on_click=db.acknowledge, args=("reports", r["id"]))
    st.subheader("Notification history")
    st.dataframe([{"Time": a["created"], "Event (simulated)": a["kind"], "Acknowledged": a["ack_at"] or "waiting"} for a in s["alerts"]],
                 hide_index=True, width="stretch")
