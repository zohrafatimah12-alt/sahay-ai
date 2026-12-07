import streamlit as st

from components.incident_ui import alerts_panel, household, notice, sos_box, tel_links
from components.ui import header
from modules.alerts import household as hh

header("Caregiver SOS", "A caregiver or the patient asks for help. This is a simulation: nobody outside this browser is contacted.")
notice()
h = household()
if hh.validate(h["contacts"]):
    st.info("Set up the patient and at least one caregiver first (Emergency Contacts), or load the fictional demo contacts there.")
sos_box("s")
st.subheader("Current alert")
alerts_panel("sos")
st.subheader("Call options you configured")
tel_links(hh.call_options(h["contacts"], h["helplines"]))
