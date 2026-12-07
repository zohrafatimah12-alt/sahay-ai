"""SAHAY AI - Smart Assistive & Home Accessibility System."""
import streamlit as st

from components import intro, presentation
from components.ui import load_css
from components import browserstore
from services import private_store

st.set_page_config(page_title="SAHAY AI", page_icon="🤝", layout="wide")
load_css()
private_store.pull_once()          # hosted: bring the owner's private models and recordings onto this server (once per start)
browserstore.run()                 # hosted: each visitor's own contacts, kept in their own browser

PAGES = [("home", "Home", "auto_awesome"), ("presentation", "Presentation", "slideshow"), ("dashboard", "Dashboard", "dashboard"), ("signconnect", "SignConnect", "sign_language"),
         ("homeguard", "HomeGuard", "home_health"), ("alerts", "Accessible Alerts", "notifications_active"),
         ("contacts", "Emergency Contacts", "contact_phone"), ("sos", "Caregiver SOS", "sos"),
         ("caregiver", "Caregiver Connect", "volunteer_activism"), ("reports", "Reports", "bar_chart"), ("settings", "Settings", "settings")]
pages = {f"views/{f}.py": st.Page(f"views/{f}.py", title=t, icon=f":material/{i}:", default=f == "home") for f, t, i in PAGES}
nav = st.navigation(list(pages.values()))
intro.show()
with st.sidebar:
    presentation.panel()
    st.button("↻ Replay intro", key="replay_intro", on_click=intro.replay)
goto = st.session_state.pop("goto", None)
if goto in pages and nav.url_path != pages[goto].url_path:
    st.switch_page(pages[goto])
nav.run()
