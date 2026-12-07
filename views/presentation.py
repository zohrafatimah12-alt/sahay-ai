from html import escape

import streamlit as st

from components.demos import DEMOS
from components import presentation as pres
from components.scenes import NOTE, SCENES, uri

BROWN, CREAM = "#7A3F14", "#F7E9E3"
# The brown theme lives ONLY here. Every other page uses the light orange theme in assets/css/theme.css.
st.html(f"""<style>
.stApp{{background:{BROWN};background-image:radial-gradient(rgba(247,233,227,.07) 1.2px,transparent 1.6px);background-size:7px 7px}}
section[data-testid="stSidebar"]{{background:#5f2f0e}}
section[data-testid="stSidebar"] *{{color:{CREAM}}}
.stApp h1,.stApp h2,.stApp h3,.stApp [data-testid="stMarkdownContainer"] p,.stApp [data-testid="stMarkdownContainer"] li,
.stApp [data-testid="stCaptionContainer"],.stApp label,.stApp label p,.stApp details summary,.stApp details summary p,.stApp [data-testid="stStatusWidget"] *{{color:{CREAM}}}
.stApp [data-testid="stFileUploaderDropzone"]{{background:rgba(247,233,227,.1);border:2px dashed {CREAM}}}
.stApp [data-testid="stFileUploaderDropzone"] *{{color:{CREAM}!important}}
.stApp button[data-testid="stBaseButton-secondary"],.stApp button[data-testid="stBaseButton-secondaryFormSubmit"]{{background:transparent;border:2px solid {CREAM}}}
.stApp button[data-testid="stBaseButton-secondary"] *,.stApp button[data-testid="stBaseButton-secondaryFormSubmit"] *{{color:{CREAM}!important}}
.stApp button[data-testid="stBaseButton-primary"]{{background:{CREAM}!important;border-color:{CREAM}!important}}
.stApp button[data-testid="stBaseButton-primary"] *{{color:{BROWN}!important}}
.stApp button:disabled{{opacity:.55}}
details{{border-color:rgba(247,233,227,.5)!important}}
*:focus-visible{{outline:3px solid #fff!important}}
.pr-name{{font:italic 400 clamp(4rem,12vw,9rem)/.9 "Playfair Display","Bodoni 72",Didot,"Palatino Linotype",Georgia,serif;letter-spacing:-.035em;color:#fff;padding-bottom:.18em}}
.pr-name b{{font-weight:400;font-size:.4em;margin-left:.15em}}
.pr-tag{{font:800 clamp(1.2rem,2.4vw,2rem)/1.05 "Helvetica Neue",Arial,sans-serif;letter-spacing:-.04em;text-transform:uppercase;max-width:26ch;margin:10px 0 24px;color:{CREAM}}}
.pr-scene{{display:grid;grid-template-columns:1.4fr 1fr;gap:28px;align-items:center;padding:34px 0;border-top:3px solid {CREAM};color:{CREAM}}}
.pr-scene img{{width:100%;border-radius:6px;box-shadow:0 18px 40px rgba(0,0,0,.35)}}
.pr-num{{font:300 4rem/1 Georgia,serif;opacity:.7}}
.pr-scene h2{{font:800 clamp(1.6rem,3vw,2.6rem)/1 "Helvetica Neue",Arial,sans-serif;letter-spacing:-.04em;text-transform:uppercase;margin:6px 0 10px;padding:0;color:{CREAM}}}
.pr-scene .cap{{font-size:1.15rem}}.pr-scene .det{{opacity:.9}}
.pr-alert{{background:#1b2a47;color:#fff;border-radius:10px;padding:12px 16px;font:700 1rem "Helvetica Neue",Arial,sans-serif;margin-top:10px}}
.pr-alert small{{display:block;font-weight:500;opacity:.85}}
.pr-box{{border:2px solid {CREAM};border-radius:12px;padding:12px 16px;margin:8px 0;color:{CREAM};background:rgba(0,0,0,.18)}}
.pr-head{{font:800 clamp(1.4rem,2.6vw,2.2rem)/1 "Helvetica Neue",Arial,sans-serif;letter-spacing:-.04em;text-transform:uppercase;margin:28px 0 8px;color:{CREAM}}}
.result-big{{background:{CREAM};color:#2a1a0e}}.result-sub{{color:{CREAM}}}
.scan{{position:relative;display:inline-block;max-width:460px;overflow:hidden;border-radius:8px;border:2px solid {CREAM}}}
.scan img{{display:block;width:100%}}
.scan i{{position:absolute;left:0;right:0;top:0;height:4px;background:#fff;box-shadow:0 0 18px 6px rgba(255,255,255,.7);animation:scanline 1.8s ease-in-out infinite alternate}}
@keyframes scanline{{from{{top:0}}to{{top:calc(100% - 4px)}}}}
.scan-cap{{font-weight:700;margin:6px 0}}
.alert,.hg-none,.hg-status{{color:#3B2416}}
[class*="st-key-cta"] a{{border-color:{CREAM};color:{CREAM}!important}}
@media(max-width:820px){{.pr-scene{{grid-template-columns:1fr}}}}
@media(prefers-reduced-motion:reduce){{.scan i{{animation:none;top:50%}}}}
</style>
<div class="pr-name">Sahay<b>AI</b></div><div class="pr-tag">Communication, home safety and caregiver support, in one accessible place.</div>""")
st.caption(NOTE)
st.html('<div class="pr-box" role="note"><b>Prototype only.</b> Camera detection and notifications may fail. Do not rely on this system for emergency response.</div>')
st.html('<div class="pr-head">Try it yourself</div>')
st.caption("Four separate demos. Each uses the real model or tool where one exists, says so plainly where one does not, and labels anything staged as SIMULATED.")
demo = st.radio("Demo", list(DEMOS), horizontal=True, key="pres_demo", label_visibility="collapsed")
DEMOS[demo]()
st.html('<div class="pr-head">The story in four scenes</div>')
for key, file, num, title, caption, detail in SCENES:
    extra = ('<div class="pr-alert">POSSIBLE FALL — PLEASE CHECK<small>Illustration only · fictional contacts · '
             'SIMULATED demo events say so on screen</small></div>' if key == "fall" else "")
    st.html(f'<div class="pr-scene"><img src="{uri(file)}" alt="{escape(title)}: {escape(detail)}"><div><div class="pr-num">{num}</div>'
            f'<h2>{escape(title)}</h2><div class="cap">{escape(caption)}</div><p class="det">{escape(detail)}</p>{extra}</div></div>')
    page = {"signconnect": "views/signconnect.py", "homeguard": "views/homeguard.py", "fall": "views/homeguard.py", "response": "views/alerts.py"}[key]
    with st.container(key=f"cta_pres_{key}"):
        st.page_link(page, label=f"Open {title} →")
st.button("▶ Start the guided demo", key="pres_page_start", on_click=pres.start)
