"""Shared HomeGuard / Accessible Alerts widgets: notice, current alerts, caregiver actions, SOS, call links."""
from html import escape

import streamlit as st

from components.homeguard_cam import bridge
from modules.alerts import household as hh
from modules.alerts import incidents as inc


def state():
    if "hg" not in st.session_state:
        st.session_state.hg = inc.new_state()
    return st.session_state.hg


def household():
    if "household" not in st.session_state:
        st.session_state.household = hh.load()
    return st.session_state.household


def notice():
    st.html(f'<div class="hg-notice" role="note"><b>⚠ Prototype only.</b> {escape(inc.NOTICE.split(". ", 1)[1])}</div>')


def tel_links(options):
    """Tap-to-call links. Each one needs the user to click; nothing is dialled automatically."""
    if not options:
        st.caption("No call numbers are configured yet. Add contact numbers or helplines you have checked yourself in Household & contacts.")
        return
    items = "".join((f'<li><a class="tel" href="{escape(o["href"])}">📞 Call {escape(o["label"])}: {escape(o["phone"])}</a></li>' if o["href"] else
                     f'<li>📵 {escape(o["label"])}: {escape(o["phone"])} — fictional demo number, no call link</li>') for o in options)
    st.html(f'<ul class="hg-calls">{items}</ul><p class="hg-small">Tapping a link asks your device to start the call. '
            'Nothing is dialled automatically. Numbers are only the ones you configured.</p>')


def simulate(kind, auto_demo=False):
    """Raise a SIMULATED alert for the household. With auto_demo, fictional demo contacts are loaded first if
    the household is not set up (used by the presentation). Never presented as a camera detection."""
    h = household()
    if auto_demo and hh.validate(h["contacts"]):
        st.session_state.household = hh.demo_household()
        st.session_state.demo_household = True
        h = household()
    problems = hh.validate(h["contacts"])
    if problems:
        st.session_state.hg_msg = "Set up the household first: " + " ".join(problems)
        return None
    a = inc.create_alert(state(), kind, hh.recipients(h["contacts"]), simulated=True)
    st.session_state.hg_msg = ("" if a else "That alert was held back: the same kind is already active or was raised in the last "
                               f"{inc.COOLDOWN_SECONDS} seconds.")
    return a


def _ack(alert_id):
    inc.acknowledge(state(), alert_id, st.session_state.get(f"who_{alert_id}") or "Someone")


def _ask_dismiss(alert_id):
    st.session_state[f"confirm_{alert_id}"] = True


def _cancel(alert_id):
    st.session_state[f"confirm_{alert_id}"] = False


def _dismiss(alert_id):
    inc.dismiss(state(), alert_id, st.session_state.get(f"who_{alert_id}"), confirmed=True)
    st.session_state[f"confirm_{alert_id}"] = False


def _escalate(alert_id):
    h = household()
    inc.escalate(state(), alert_id, st.session_state.get(f"who_{alert_id}"), hh.call_options(h["contacts"], h["helplines"]))


def _mute(alert_id):
    inc.mute(state(), alert_id, st.session_state.get(f"who_{alert_id}") or "Someone")


def _resolve(alert_id):
    inc.resolve(state(), alert_id, st.session_state.get(f"who_{alert_id}"))


def buzzer(a):
    """The alarm icon. It swings only while the alert is open and not muted, a few times, then stops by itself."""
    ringing = a["status"] == inc.OPEN and not a["muted"]
    return f'<span class="buzzer{" ring" if ringing else ""}">🚨</span>' if a["kind"] != "sos" else a["icon"]


CLASS = {inc.OPEN: "s-open", inc.CHECKING: "s-checking", inc.NEEDS_HELP: "s-needs"}


def alerts_panel(prefix):
    """The current alerts with the caregiver actions. Keys carry a prefix because two pages use this."""
    s, h = state(), household()
    live = inc.active(s)
    closed = [a for a in s["alerts"] if a["status"] not in inc.ACTIVE]
    if closed:
        with st.expander(f"Closed alerts ({len(closed)})"):
            for a in closed:
                st.write(f"{a['time']} · {a['title']} · **{a['status'].upper()}**" + (" · SIMULATED" if a["simulated"] else ""))
    if not live:
        st.html('<div class="hg-none" role="status"><b>No active alert.</b> This does not mean anyone is safe: '
                'nothing is being detected by this prototype.</div>')
        return
    patient_name = (hh.patient(h["contacts"]) or {}).get("name")
    for a in live:
        sim = (f'<div class="hg-sim">🧪 {escape(inc.SIMULATED_LABEL)}</div>' if a["simulated"] else "")
        who = f' · responder: <b>{escape(a["responder"])}</b>' if a["responder"] else ""
        st.html(f'<div class="alert hg-alert {CLASS.get(a["status"], "s-closed")}" role="alert"><div class="icon" aria-hidden="true">{buzzer(a)}</div><div>'
                f'<div class="t">{escape(a["title"])}</div>{sim}'
                f'<div class="m">{escape(inc.message(a))}</div>'
                f'<div>Time {escape(a["time"])} · <span class="hg-badge">{escape(a["status"].upper())}</span>{who}</div>'
                f'<div>Alert shown to (simulated for caregivers): {escape(", ".join(a["recipients"]) or "nobody selected")}</div>'
                f'<div>Alarm: <b>{"ringing (stops when muted or answered)" if a["status"] == inc.OPEN and not a["muted"] else "stopped"}</b></div>'
                f'<div>Computer notification: {escape(a["notification"])}</div>'
                f'<div>Location: unknown</div>'
                f'<div class="hg-local">Local to this browser session.{" SIMULATED: caregivers are not actually contacted." if a["simulated"] else ""}</div></div></div>')
        k = f"{prefix}{a['id']}"
        st.selectbox("Who is responding?", sorted(a["recipients"], key=lambda n: n == patient_name) or ["Someone"], key=f"who_{a['id']}", help="Recorded on the alert.")
        if a["status"] == inc.OPEN and not a["muted"]:
            st.button("🔇 Stop alarm", key=f"mute{k}", on_click=_mute, args=(a["id"],), width="stretch")
        c = st.columns(4)
        c[0].button("✅ I’m checking", key=f"ack{k}", on_click=_ack, args=(a["id"],), type="primary", width="stretch")
        c[1].button("🚫 False alarm", key=f"fa{k}", on_click=_ask_dismiss, args=(a["id"],), width="stretch")
        c[2].button("🆘 Need more help", key=f"help{k}", on_click=_escalate, args=(a["id"],), width="stretch")
        c[3].button("☑ Mark resolved", key=f"res{k}", on_click=_resolve, args=(a["id"],), width="stretch")
        if st.session_state.get(f"confirm_{a['id']}"):
            st.warning("Dismiss this alert as a false alarm? Only do this if you have checked on the person.")
            d = st.columns(2)
            d[0].button("Yes, dismiss it", key=f"yes{k}", on_click=_dismiss, args=(a["id"],), width="stretch")
            d[1].button("Keep the alert", key=f"no{k}", on_click=_cancel, args=(a["id"],), width="stretch")
        if a["escalated"]:
            st.error("More help requested. Call someone yourself using a link below. No call has been placed.")
            tel_links(hh.call_options(h["contacts"], h["helplines"]))


def _sos(sender_id):
    h = household()
    sender = next((c for c in h["contacts"] if c["id"] == sender_id), None)
    if sender and inc.sos(state(), sender, h["contacts"]) is None:
        st.session_state.sos_msg = "An SOS from this person is already active or was just sent, so a second one was held back."


def sos_box(prefix):
    s, h = state(), household()
    people = [c for c in h["contacts"] if c["role"] != hh.ROLES[0]]
    st.subheader("Caregiver SOS / I need help")
    st.caption("SIMULATED: shows an SOS alert here for the patient and the other selected contacts. No message is sent to anyone.")
    if not people:
        st.info("Add a caregiver in Household & contacts to use SOS.")
        return
    who = st.selectbox("Who needs help?", [c["id"] for c in people], format_func=lambda i: next(c["name"] for c in people if c["id"] == i),
                       key=f"sos_who{prefix}")
    st.button("🆘 Send SOS (simulated)", key=f"sos{prefix}", on_click=_sos, args=(who,), width="stretch")
    if st.session_state.get("sos_msg"):
        st.warning(st.session_state.pop("sos_msg"))


def run_bridge(mode, key, allowed=False, reason=""):
    """Draw the camera and notification panel and fold in what the browser reports."""
    s = state()
    todo = inc.pending_notifications(s)
    ringing = inc.ringing(s)
    msg = bridge(mode=mode, allowed=allowed, reason=reason, height=860, alarm=str(ringing[0]["id"]) if ringing else "",
                 notify=[{"id": str(a["id"]), "title": ("SIMULATED · " if a["simulated"] else "") + a["title"],
                          "body": ("SIMULATED — not detected by the camera. " if a["simulated"] else "") + f"{a['time']} · {inc.message(a)}"}
                         for a in todo], key=key, default=None)
    if msg:
        st.session_state.camera_state = (msg.get("camera") or {}).get("state", "stopped")
        stop = msg.get("alarm_stop")
        if stop and stop.get("tok") != st.session_state.get("alarm_tok"):
            st.session_state.alarm_tok = stop["tok"]
            if stop.get("id"):
                inc.mute(s, int(stop["id"]), "Someone (sound control)")
        for aid, outcome in (msg.get("notes") or {}).items():
            inc.note_notification(s, int(aid), outcome)
    return msg
