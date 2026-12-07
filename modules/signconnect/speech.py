"""Browser speech synthesis (uses the voices installed on the viewer's device)."""
import json

import streamlit.components.v1 as components

from config.settings import COLORS


def speak_button(text, rate=0.95):
    payload = json.dumps(text).replace("<", "\\u003c")
    components.html(f"""<button style="width:100%;white-space:nowrap;font:600 16px system-ui;padding:12px 8px;border-radius:10px;border:0;
    background:{COLORS['copper']};color:{COLORS['bg']};cursor:pointer">🔊 Speak</button>
    <script>document.querySelector('button').onclick=()=>{{speechSynthesis.cancel();
    const u=new SpeechSynthesisUtterance({payload});u.rate={float(rate)};speechSynthesis.speak(u)}}</script>""", height=64)


def copy_button(text):
    """Copies the text on the viewer's device. Falls back to a hidden text box where the clipboard API is blocked."""
    payload = json.dumps(text).replace("<", "\\u003c")
    components.html(f"""<button id=b style="width:100%;white-space:nowrap;font:600 16px system-ui;padding:12px 8px;border-radius:10px;border:1px solid {COLORS['copper']};
    background:transparent;color:{COLORS['copper']};cursor:pointer">Copy text</button>
    <script>const t={payload},b=document.getElementById('b');b.onclick=async()=>{{try{{await navigator.clipboard.writeText(t);b.textContent='Copied'}}
    catch(e){{const a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();
    b.textContent=document.execCommand('copy')?'Copied':'Copy failed: select the text yourself';a.remove()}}}}</script>""", height=64)
