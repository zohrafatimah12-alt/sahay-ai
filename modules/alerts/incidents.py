"""Possible-event alerts for HomeGuard.

Pure functions over a plain dict ``state`` (kept in the browser session by the page), so the flow
is easy to test. Nothing here detects anything: an alert is created either by the user pressing a
clearly labelled Simulate button, or by a real detector if one is ever plugged in (none is)."""
from datetime import datetime

EVENTS = {
    "possible_fall": ("🧍‍♂️⬇️", "Possible fall", True),
    "possible_faint": ("😶", "Possible fainting / unusual stillness", True),
    "possible_injury": ("🩹", "Possible visible injury", True),
    "no_event": ("➖", "No possible event detected", False),
    "unable": ("❔", "Unable to assess", False),
    "sos": ("🆘", "Caregiver SOS", True),
}
SIMULATED_LABEL = "SIMULATED — not detected by the camera"
NOTICE = "Prototype only. Camera detection and notifications may fail. Do not rely on this system for emergency response."
COOLDOWN_SECONDS = 60
OPEN, CHECKING, NEEDS_HELP, FALSE_ALARM, RESOLVED = "open", "checking", "needs help", "false alarm", "resolved"
ACTIVE = (OPEN, CHECKING, NEEDS_HELP)


def new_state():
    return {"alerts": [], "history": [], "seq": 0}


def _stamp(now):
    return (now or datetime.now()).strftime("%H:%M:%S")


def _log(state, alert_id, action, actor, detail, now=None):
    state["history"].append({"time": _stamp(now), "alert": alert_id, "action": action, "actor": actor, "detail": detail})


def get(state, alert_id):
    return next((a for a in state["alerts"] if a["id"] == alert_id), None)


def active(state):
    return [a for a in state["alerts"] if a["status"] in ACTIVE]


def is_duplicate(state, kind, sender, now):
    """The same kind from the same source is held back while one is still active or was raised
    within the cooldown, so a repeated click or a jittery detector cannot flood the screen."""
    for a in state["alerts"]:
        if a["kind"] != kind or a["sender"] != sender:
            continue
        if a["status"] in ACTIVE or (now - a["created_at"]).total_seconds() < COOLDOWN_SECONDS:
            return True
    return False


def create_alert(state, kind, recipients, simulated=True, sender=None, confidence=None, now=None):
    """Make an alert, or return None if the kind does not alert or it is a duplicate."""
    if kind not in EVENTS:
        raise ValueError(f"unknown event {kind}")
    if not EVENTS[kind][2]:
        return None
    now = now or datetime.now()
    if is_duplicate(state, kind, sender, now):
        return None
    state["seq"] += 1
    alert = {"id": state["seq"], "kind": kind, "title": EVENTS[kind][1], "icon": EVENTS[kind][0],
             "time": _stamp(now), "created_at": now, "simulated": bool(simulated), "sender": sender,
             "confidence": confidence, "status": OPEN, "responder": None, "recipients": [r["name"] for r in recipients],
             "notification": "not requested", "escalated": False, "muted": False}
    state["alerts"].insert(0, alert)
    _log(state, alert["id"], "Alert created", "System",
         ("SIMULATED — not detected by the camera. " if simulated else "") + f"Told: {', '.join(alert['recipients']) or 'nobody selected'}", now)
    return alert


def message(alert):
    return "Please check on the person."


def acknowledge(state, alert_id, responder, now=None):
    a = get(state, alert_id)
    if not a or a["status"] not in ACTIVE:
        return False
    a["status"], a["responder"] = (NEEDS_HELP if a["status"] == NEEDS_HELP else CHECKING), responder
    _log(state, alert_id, "I’m checking", responder, "Acknowledged the alert", now)
    return True


def dismiss(state, alert_id, responder, confirmed, now=None):
    """False alarm. Needs an explicit confirmation, otherwise nothing changes."""
    a = get(state, alert_id)
    if not confirmed or not a or a["status"] not in ACTIVE:
        return False
    a["status"] = FALSE_ALARM
    _log(state, alert_id, "False alarm", responder or "Someone", "Dismissed after confirmation", now)
    return True


def resolve(state, alert_id, responder, now=None):
    a = get(state, alert_id)
    if not a or a["status"] not in ACTIVE:
        return False
    a["status"] = RESOLVED
    _log(state, alert_id, "Resolved", responder or "Someone", "Marked as dealt with", now)
    return True


def escalate(state, alert_id, responder, options, now=None):
    """Need more help: records the step and returns the call options the user configured.
    Nothing is dialled; each option needs its own click."""
    a = get(state, alert_id)
    if not a or a["status"] not in ACTIVE:
        return None
    a["status"], a["escalated"] = NEEDS_HELP, True
    _log(state, alert_id, "Need more help", responder or "Someone",
         f"{len(options)} call option(s) shown; no call was placed", now)
    return options


def sos(state, sender, contacts, now=None):
    """Caregiver SOS: a simulated alert to the patient and the other selected contacts."""
    others = [c for c in contacts if c["id"] != sender["id"] and (c["role"] == "Patient" or c["notify"])]
    return create_alert(state, "sos", others, simulated=True, sender=sender["id"], now=now)


def ringing(state):
    """Alerts whose alarm (icon motion and, if enabled, sound) is still going: open and not muted.
    Acknowledging, dismissing, resolving, escalating or muting an alert ends it."""
    return [a for a in state["alerts"] if a["status"] == OPEN and not a["muted"]]


def mute(state, alert_id, who="Someone", now=None):
    a = get(state, alert_id)
    if not a or a["muted"] or a["status"] not in ACTIVE:
        return False
    a["muted"] = True
    _log(state, alert_id, "Alarm stopped", who, "The alarm motion and sound were stopped; the alert stays open", now)
    return True


def note_notification(state, alert_id, outcome, now=None):
    """Record what the browser reported about a desktop notification (shown / blocked / unsupported)."""
    a = get(state, alert_id)
    if a and a["notification"] != outcome:
        a["notification"] = outcome
        _log(state, alert_id, "Computer notification", "Browser", outcome, now)


def clear_demo(state):
    """Remove every simulated alert and its history. Real (non-simulated) alerts are kept."""
    gone = {a["id"] for a in state["alerts"] if a["simulated"]}
    state["alerts"] = [a for a in state["alerts"] if a["id"] not in gone]
    state["history"] = [h for h in state["history"] if h["alert"] not in gone]
    return len(gone)


def pending_notifications(state):
    """Alerts whose browser notification has not been tried yet."""
    return [a for a in state["alerts"] if a["status"] == OPEN and a["notification"] == "not requested"]


def assess_status(camera_state, detector=None):
    """What HomeGuard may say about the scene. With no detector it is never 'no event detected'."""
    if camera_state != "active":
        return "unable", "The camera is not active, so nothing is being assessed."
    if detector is None:
        return "unable", "The camera is on, but this prototype has no working fall or injury detector. Nothing is being assessed."
    return "unable", "Unable to assess."
