import streamlit as st

from components import household_ui
from components.incident_ui import household, notice, tel_links
from components.ui import header
from modules.alerts import household as hh

header("Emergency Contacts", "Who is the patient, who is told, and which numbers you have configured. Stored only on this computer.")
notice()
household_ui.render("c_")
st.subheader("Tap-to-call")
h = household()
tel_links(hh.call_options(h["contacts"], h["helplines"]))
