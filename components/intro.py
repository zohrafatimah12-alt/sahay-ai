"""Opening screen: four separate scenes, plays once per session, short, skippable, replayable and static when
motion is reduced. Brown and cream with an italic display serif, after the architecture reference.

The overlay sits on top of the app. Every control is a real button, so nothing depends on the animation."""
import streamlit as st

from components.scenes import NOTE, SCENES, uri

TAGLINE = "Communication, home safety and caregiver support, in one accessible place."
BROWN, CREAM, TAUPE = "#7A3F14", "#F7E9E3", "#8F867D"

CSS = f"""<style>
#intro{{position:fixed;inset:0;z-index:1000000;overflow:auto;background:{BROWN};color:{CREAM};animation:introIn .5s both;
 background-image:radial-gradient(rgba(247,233,227,.07) 1.2px,transparent 1.6px);background-size:7px 7px}}
#intro .lines{{height:22px;margin:14px 5vw 0;border-top:3px solid {CREAM};border-bottom:3px solid {CREAM};position:relative}}
#intro .lines:after{{content:"";position:absolute;left:0;right:0;top:50%;border-top:3px solid {CREAM}}}
#intro nav{{display:flex;justify-content:space-between;margin:14px 5vw 0;font:600 .78rem/1 "Helvetica Neue",Arial,sans-serif;letter-spacing:.16em;text-transform:uppercase}}
#intro .hero{{margin:10px 5vw 0;display:grid;grid-template-columns:1.05fr 1fr;gap:3vw;align-items:center}}
#intro .name{{font:italic 400 clamp(4.2rem,13vw,10rem)/.9 "Playfair Display","Bodoni 72",Didot,"Palatino Linotype",Georgia,serif;letter-spacing:-.035em;color:#fff;animation:rise .8s .15s both}}
#intro .name b{{font-weight:400;font-size:.42em;letter-spacing:.02em;margin-left:.15em;color:{CREAM}}}
#intro .tagline{{font:800 clamp(1.3rem,2.6vw,2.2rem)/1.02 "Helvetica Neue",Arial,sans-serif;letter-spacing:-.04em;text-transform:uppercase;color:{CREAM};max-width:22ch;margin-top:14px;animation:rise .8s .4s both}}
#intro .stage{{position:relative;aspect-ratio:16/10;background:{CREAM};border-radius:6px;overflow:hidden;color:#2a1a0e;box-shadow:0 18px 40px rgba(0,0,0,.35)}}
#intro .scene{{position:absolute;inset:0;opacity:0;animation:scene 16s infinite both}}
#intro .scene:nth-child(2){{animation-delay:4s}}#intro .scene:nth-child(3){{animation-delay:8s}}#intro .scene:nth-child(4){{animation-delay:12s}}
#intro .scene img{{width:100%;height:100%;object-fit:cover;animation:drift 4.6s ease-out both;animation-iteration-count:1}}
#intro .scene .cap{{position:absolute;left:0;right:0;bottom:0;padding:14px 18px;background:linear-gradient(0deg,rgba(26,14,6,.88),rgba(26,14,6,.0));color:#fff}}
#intro .scene .num{{font:300 clamp(1.8rem,4vw,3rem)/1 Georgia,serif;opacity:.8;margin-right:12px}}
#intro .scene h2{{display:inline;font:800 clamp(1rem,2vw,1.5rem)/1.05 "Helvetica Neue",Arial,sans-serif;letter-spacing:-.03em;text-transform:uppercase;color:#fff;margin:0;padding:0}}
#intro .scene p{{margin:4px 0 0;font-size:clamp(.85rem,1.3vw,1.05rem);color:{CREAM}}}
#intro .trail{{position:absolute;inset:0;pointer-events:none;background:linear-gradient(100deg,transparent 35%,rgba(255,255,255,.22) 50%,transparent 65%);transform:translateX(-120%);animation:trail 4s infinite}}
#intro .alertpanel{{position:absolute;right:4%;top:8%;width:46%;background:#1b2a47;color:#fff;border-radius:10px;padding:10px 14px;font:700 clamp(.7rem,1.3vw,1rem)/1.2 "Helvetica Neue",Arial,sans-serif;box-shadow:0 8px 20px rgba(0,0,0,.4);animation:panel 4s both infinite;animation-delay:8s}}
#intro .alertpanel small{{display:block;font-weight:500;opacity:.85;margin-top:3px}}
#intro .note{{margin:14px 5vw 0;font-size:.85rem;color:{CREAM};opacity:.85}}
#intro .space{{height:120px}}
.st-key-intro_btns{{position:fixed;left:0;right:0;bottom:3vh;z-index:1000001;display:flex!important;flex-direction:row!important;justify-content:center;gap:14px;flex-wrap:wrap;animation:rise .6s .6s both}}
.st-key-intro_btns>div{{width:auto!important}}
.st-key-intro_btns button{{min-height:52px;padding:0 26px;font-weight:800;border-radius:999px;border:2px solid {CREAM};background:transparent;color:{CREAM}}}
.st-key-intro_btns button[kind=primary]{{background:{CREAM};color:{BROWN}}}
.st-key-intro_btns button p{{color:inherit}}
@keyframes introIn{{from{{opacity:0}}}}@keyframes rise{{from{{opacity:0;transform:translateY(14px)}}}}
@keyframes scene{{0%{{opacity:0}}4%,23%{{opacity:1}}27%,100%{{opacity:0}}}}
@keyframes drift{{from{{transform:scale(1.07)}}}}@keyframes trail{{40%{{transform:translateX(120%)}}100%{{transform:translateX(120%)}}}}
@keyframes panel{{0%,8%{{opacity:0;transform:translateY(-8px)}}16%,24%{{opacity:1;transform:none}}28%,100%{{opacity:0}}}}
@media(max-width:820px){{#intro .hero{{grid-template-columns:1fr}}#intro nav{{display:none}}}}
@media(prefers-reduced-motion:reduce){{#intro,#intro *,.st-key-intro_btns{{animation:none!important}}
 #intro .stage{{aspect-ratio:auto;background:none;display:grid;grid-template-columns:1fr 1fr;gap:10px;box-shadow:none}}
 #intro .scene{{position:relative;opacity:1;aspect-ratio:16/10;border-radius:6px;overflow:hidden}}#intro .trail{{display:none}}
 #intro .alertpanel{{opacity:1}}}}
</style>"""


def _scene(key, file, num, title, caption, detail):
    panel = ('<div class="alertpanel">POSSIBLE FALL — PLEASE CHECK<small>Illustration only · fictional contacts</small></div>' if key == "fall" else "")
    return (f'<div class="scene" aria-label="{title}"><img src="{uri(file)}" alt="{title}: {detail}">{panel}'
            f'<div class="cap"><span class="num">{num}</span><h2>{title}</h2><p>{caption}</p></div></div>')


def _enter(demo=False):
    st.session_state.intro_seen = True
    if demo:
        st.session_state.present = 0


def show():
    """Draw the opening screen unless it was already dismissed in this session."""
    if st.session_state.get("intro_seen"):
        return
    scenes = "".join(_scene(*s) for s in SCENES)
    st.html(CSS + f'<div id="intro" role="dialog" aria-label="Welcome to SAHAY AI"><div class="lines"></div>'
            '<nav><span>SignConnect</span><span>HomeGuard</span><span>Accessible Alerts</span><span>Emergency Contacts</span><span>Caregiver SOS</span></nav>'
            f'<div class="hero"><div><div class="name">Sahay<b>AI</b></div><div class="tagline">{TAGLINE}</div></div>'
            f'<div class="stage">{scenes}<div class="trail"></div></div></div>'
            f'<div class="note">{NOTE} A prototype: it does not replace professional help or emergency services.</div><div class="space"></div></div>')
    with st.container(key="intro_btns"):
        st.button("Enter SAHAY AI", key="intro_enter", type="primary", on_click=_enter)
        st.button("Start demo presentation", key="intro_demo", on_click=_enter, args=(True,))
        st.button("Skip intro", key="intro_skip", on_click=_enter)


def replay():
    st.session_state.intro_seen = False
