"""Local demonstration only: no message leaves this computer."""
from services import database as db

KINDS = ["I need help", "Please call me", "Help with communication", "Check on me"]


def create_request(kind, note=""):
    if kind not in KINDS:
        raise ValueError(f"unknown request type {kind}")
    return db.insert("requests", kind=kind, note=note.strip()[:500])


def acknowledge(request_id):
    db.acknowledge("requests", request_id)
