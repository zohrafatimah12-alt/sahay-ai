"""Simulated household events. Nothing here listens to real sensors."""
from services import database as db

EVENTS = {
    "doorbell": ("🔔", "Doorbell", "Someone is at the door."),
    "alarm": ("🚨", "Alarm", "An alarm is sounding. Check your surroundings."),
    "timer": ("⏲️", "Timer", "Your timer has finished."),
    "medicine": ("💊", "Reminder", "Scheduled reminder."),
}


def enabled_events():
    return db.get_setting("enabled_events", list(EVENTS))


def simulate(kind):
    """Create a simulated alert. Returns its id, or None if the user muted this kind."""
    if kind not in EVENTS:
        raise ValueError(f"unknown event {kind}")
    if kind not in enabled_events():
        return None
    return db.insert("alerts", kind=kind, message=EVENTS[kind][2])


def pending():
    return [a for a in db.rows("alerts") if not a["ack_at"]]
