"""Each visitor's emergency contacts, kept in THEIR OWN browser so they survive a server restart.

On a hosted deployment the server keeps no permanent contact data and has no accounts. Contacts are written to the visitor's browser
storage (localStorage) and read back when they return, on the same browser. Another visitor's browser cannot read it, and the server
never stores it permanently. On the owner's own computer (SAHAY_PUBLIC unset) contacts stay in the local database as before."""
import json
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from config import settings
from modules.alerts import household as hh

_component = components.declare_component("sahay_browserstore", path=str(Path(__file__).parent))
KEY = "sahay.household.v1"
MAX_PEOPLE = 20


def sanitize(raw):
    """Rebuild a household from text read back out of a browser. Only well-formed entries survive; nothing is trusted."""
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
        out = hh.blank()
        for c in (data.get("contacts") or [])[:MAX_PEOPLE]:
            try:
                out["contacts"].append(hh.make_contact(c.get("name"), c.get("relationship", ""), c.get("phone", ""), c.get("method", hh.METHODS[0]),
                                                       c.get("role", hh.ROLES[2]), c.get("notify", True)))
            except Exception:
                continue
        for x in (data.get("helplines") or [])[:MAX_PEOPLE]:
            try:
                out["helplines"].append(hh.helpline(x.get("label"), x.get("phone")))
            except Exception:
                continue
        return out
    except Exception:
        return hh.blank()


def hydrate(message):
    """Apply what the browser reported, once per session. Returns True if contacts were restored."""
    if st.session_state.get("bs_done"):
        return False
    st.session_state.bs_done = True
    raw = (message or {}).get("loaded")
    if not raw or st.session_state.get("household", {}).get("contacts"):
        return False
    restored = sanitize(raw)
    if not (restored["contacts"] or restored["helplines"]):
        return False
    st.session_state.household = restored
    hh.save(restored)
    return True


def run():
    """Called on every page load. Does nothing unless this is a hosted (public) deployment."""
    if not settings.PUBLIC:
        return
    done = st.session_state.get("bs_done", False)
    h = st.session_state.get("household")
    live = None
    if done and not st.session_state.get("demo_household"):          # demo contacts are never stored
        live = json.dumps({"contacts": (h or hh.load())["contacts"], "helplines": (h or hh.load()).get("helplines", [])})
    msg = _component(storage_key=KEY, value=live, key="bs", default=None)
    if msg and hydrate(msg):
        st.rerun()
