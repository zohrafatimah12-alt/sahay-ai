"""Household set-up: who is the patient, who is told, and which numbers the user has configured.

Everything here is plain data kept on this computer (a settings row in the local database).
Nothing is logged, sent, or dialled. Helpline numbers are never built in: only numbers the
user types are ever shown."""
import re
import uuid

from services import database as db

KEY = "household"
ROLES = ["Patient", "Primary caregiver", "Additional contact"]
METHODS = ["Computer notification (this browser)", "Phone call (tap to call)",
           "Text message (simulated only)", "WhatsApp (simulated only)"]
PHONE = re.compile(r"^\+?[0-9][0-9 ()\-]{1,18}[0-9]$")

# Fictional people and numbers (555-01xx style) so the flow can be shown without real data.
DEMO = [
    {"name": "Demo Patient", "relationship": "Self", "phone": "", "method": METHODS[0], "role": ROLES[0], "notify": True},
    {"name": "Demo Caregiver A", "relationship": "Daughter", "phone": "+1 555 0100", "method": METHODS[1],
     "role": ROLES[1], "notify": True},
    {"name": "Demo Caregiver B", "relationship": "Neighbour", "phone": "+1 555 0101", "method": METHODS[2],
     "role": ROLES[2], "notify": True},
]


def blank():
    return {"contacts": [], "helplines": []}


def clean_phone(text):
    """A phone number the user typed, tidied; '' if empty; None if it does not look like a number."""
    text = (text or "").strip()
    if not text:
        return ""
    return text if PHONE.match(text) and sum(c.isdigit() for c in text) >= 3 else None


def tel_href(number):
    """A tel: link for a configured number. Following it needs a click: nothing is ever dialled for the user."""
    number = clean_phone(number)
    if not number:
        return None
    return "tel:" + ("+" if number.startswith("+") else "") + "".join(c for c in number if c.isdigit())


def make_contact(name, relationship="", phone="", method=METHODS[0], role=ROLES[2], notify=True, demo=False):
    name = (name or "").strip()[:60]
    if not name:
        raise ValueError("Every person needs a name.")
    if role not in ROLES:
        raise ValueError(f"Unknown role: {role}")
    if method not in METHODS:
        raise ValueError(f"Unknown alert method: {method}")
    tidy = clean_phone(phone)
    if tidy is None:
        raise ValueError(f"“{phone}” does not look like a phone number for {name}.")
    return {"id": uuid.uuid4().hex[:8], "name": name, "relationship": (relationship or "").strip()[:40],
            "phone": tidy, "method": method, "role": role, "notify": bool(notify), "demo": bool(demo)}


def validate(contacts):
    """Problems that stop monitoring from starting; an empty list means the set-up is usable."""
    problems = []
    patients = [c for c in contacts if c["role"] == ROLES[0]]
    if not patients:
        problems.append("Choose who the patient is.")
    if len(patients) > 1:
        problems.append("Only one person can be the patient.")
    if sum(c["role"] == ROLES[1] for c in contacts) > 1:
        problems.append("Only one person can be the primary caregiver.")
    if not any(c["notify"] and c["role"] != ROLES[0] for c in contacts):
        problems.append("Select at least one caregiver or contact to receive alerts.")
    return problems


def helpline(label, number):
    label = (label or "").strip()[:60]
    tidy = clean_phone(number)
    if not label or not tidy:
        raise ValueError("A helpline needs a name and a valid number that you have checked yourself.")
    return {"id": uuid.uuid4().hex[:8], "label": label, "phone": tidy}


def load():
    data = db.get_setting(KEY, None)
    return data if isinstance(data, dict) and "contacts" in data else blank()


def save(data):
    db.set_setting(KEY, {"contacts": data["contacts"], "helplines": data.get("helplines", [])})


def demo_household():
    return {"contacts": [make_contact(**d, demo=True) for d in DEMO], "helplines": []}


def patient(contacts):
    return next((c for c in contacts if c["role"] == ROLES[0]), None)


def recipients(contacts):
    """The patient plus every contact selected for alerts (names only are kept on an alert)."""
    return [c for c in contacts if c["role"] == ROLES[0] or c["notify"]]


def call_options(contacts, helplines):
    """Configured contacts and helplines. Only real numbers get a tel: link; fictional demo contacts are
    listed without one, and contacts without a number are skipped."""
    out = [{"label": f"{c['name']} ({c['relationship'] or c['role']})", "phone": c["phone"],
            "href": None if c["demo"] else tel_href(c["phone"]), "demo": c["demo"]}
           for c in contacts if c["phone"]]
    out += [{"label": h["label"], "phone": h["phone"], "href": tel_href(h["phone"]), "demo": False} for h in helplines]
    return out
