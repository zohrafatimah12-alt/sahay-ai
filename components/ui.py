from html import escape

import streamlit as st

from config.settings import ROOT

NAV = ["Dashboard", "SignConnect", "HomeGuard", "Accessible Alerts", "Caregiver Connect", "Reports", "Settings"]


def load_css():
    st.html(f"<style>{(ROOT / 'assets/css/theme.css').read_text()}</style>")


def header(title, subtitle):
    st.title(title)
    st.html(f'<p class="sub">{escape(subtitle)}</p>')


def card(title, big, *lines):
    return (f'<div class="card"><h4>{escape(title)}</h4><div class="big">{escape(str(big))}</div>'
            + "".join(f"<p>{escape(str(x))}</p>" for x in lines) + "</div>")


def listing(title, items, empty):
    body = "".join(f"<li><b>{escape(str(a))}</b> · {escape(str(b))}</li>" for a, b in items)
    return f'<div class="card"><h4>{escape(title)}</h4>{f"<ul>{body}</ul>" if body else f"<p>{escape(empty)}</p>"}</div>'


def alert_card(icon, title, message, when):
    st.html(f'<div class="alert" role="alert"><div class="icon" aria-hidden="true">{icon}</div><div>'
            f'<div class="t">{escape(title)}</div><div class="m">{escape(message)}</div>'
            f'<div>Simulated event · {escape(when)}</div></div></div>')
