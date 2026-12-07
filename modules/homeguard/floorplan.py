"""An editable floor plan with risk spots.

Every room and risk spot is entered or confirmed by the user. Nothing here is detected by a live camera, scored, or
ranked. A plan only carries the label "AI-generated draft" if a generator produced it; none exists in this prototype,
so every plan is a manual layout (origin "manual")."""
import uuid

from services import database as db

KEY = "floorplan"
COLS, ROWS = 20, 14
RISKS = {"stairs": ("🪜", "Stairs"), "slippery": ("💧", "Slippery area"), "narrow": ("↔️", "Narrow passage"),
         "obstacle": ("🧱", "Obstacle"), "rug": ("🟫", "Loose rug"), "cable": ("🔌", "Cable in walkway"),
         "other": ("⚠️", "Other risk")}
USER, SUGGESTED = "user", "suggested"
SOURCE_LABEL = {USER: "User-marked risk", SUGGESTED: "Possible hazard — confirmed by you"}


def blank_plan():
    return {"rooms": [], "risks": [], "origin": "manual", "approved": False}


def default_plan():
    """An example layout the user can start from. It is not generated from their home."""
    rooms = [("Living room", 0, 0, 9, 7), ("Kitchen", 9, 0, 6, 5), ("Bedroom", 0, 7, 8, 7), ("Bathroom", 15, 0, 5, 5), ("Hallway", 8, 5, 12, 3)]
    plan = blank_plan()
    plan["rooms"] = [dict(id=uuid.uuid4().hex[:6], name=n, x=x, y=y, w=w, h=h, flag=False) for n, x, y, w, h in rooms]
    return plan


def _check_box(name, x, y, w, h):
    name = (name or "").strip()[:40]
    if not name:
        raise ValueError("A room needs a name.")
    if w < 2 or h < 2 or x < 0 or y < 0 or x + w > COLS or y + h > ROWS:
        raise ValueError(f"A room must be at least 2 wide and 2 tall and stay inside the {COLS} × {ROWS} grid.")
    return name


def add_room(plan, name, x, y, w, h):
    name = _check_box(name, x, y, w, h)
    plan["rooms"].append(dict(id=uuid.uuid4().hex[:6], name=name, x=x, y=y, w=w, h=h, flag=False))
    plan["approved"] = False
    return plan["rooms"][-1]


def update_room(plan, room_id, name, x, y, w, h):
    """Rename and move/resize a room. Risk spots move with it so they stay inside the room."""
    r = room(plan, room_id)
    if not r:
        raise ValueError("That room no longer exists.")
    name = _check_box(name, x, y, w, h)
    dx, dy = x - r["x"], y - r["y"]
    r.update(name=name, x=x, y=y, w=w, h=h)
    for m in plan["risks"]:
        if m["room"] == room_id:
            m["x"] = min(max(m["x"] + dx, x + .3), x + w - .3)
            m["y"] = min(max(m["y"] + dy, y + .3), y + h - .3)
    plan["approved"] = False


def set_room_flag(plan, room_id, flag):
    """Mark a room as a possible risk location (the user's own judgement)."""
    r = room(plan, room_id)
    if r:
        r["flag"] = bool(flag)


def remove_room(plan, room_id):
    plan["rooms"] = [r for r in plan["rooms"] if r["id"] != room_id]
    plan["risks"] = [m for m in plan["risks"] if m["room"] != room_id]


def room(plan, room_id):
    return next((r for r in plan["rooms"] if r["id"] == room_id), None)


def risk(plan, risk_id):
    return next((m for m in plan["risks"] if m["id"] == risk_id), None)


def add_risk(plan, room_id, kind, note="", source=USER):
    r = room(plan, room_id)
    if not r:
        raise ValueError("Choose a room for the risk spot.")
    if kind not in RISKS:
        raise ValueError(f"Unknown risk type: {kind}")
    if source not in SOURCE_LABEL:
        raise ValueError(f"Unknown source: {source}")
    n = sum(m["room"] == room_id for m in plan["risks"])
    m = dict(id=uuid.uuid4().hex[:6], room=room_id, kind=kind, label=RISKS[kind][1], icon=RISKS[kind][0], note=(note or "").strip()[:200],
             source=source, x=min(r["x"] + r["w"] - .8, r["x"] + r["w"] / 2 + .9 * n), y=r["y"] + r["h"] / 2 + .3)
    plan["risks"].append(m)
    return m


def update_risk(plan, risk_id, kind, note, x, y, room_id=None):
    """Edit a risk spot: its type, note and position (grid units); optionally move it to another room."""
    m = risk(plan, risk_id)
    if not m:
        raise ValueError("That risk spot no longer exists.")
    if kind not in RISKS:
        raise ValueError(f"Unknown risk type: {kind}")
    target = room(plan, room_id or m["room"])
    if not target:
        raise ValueError("Choose a room for the risk spot.")
    if not (target["x"] <= x <= target["x"] + target["w"] and target["y"] <= y <= target["y"] + target["h"]):
        raise ValueError(f"The spot must lie inside {target['name']}.")
    m.update(kind=kind, label=RISKS[kind][1], icon=RISKS[kind][0], note=(note or "").strip()[:200], x=x, y=y, room=target["id"])


def remove_risk(plan, risk_id):
    plan["risks"] = [m for m in plan["risks"] if m["id"] != risk_id]


def status_label(plan):
    """What the plan may be called. Only a generated, unapproved layout is an 'AI-generated draft'."""
    if plan.get("origin") == "generated" and not plan.get("approved"):
        return "AI-generated draft — review required"
    return "Manual layout — reviewed by you" if plan.get("approved") else "Manual layout — not yet marked as reviewed"


def load():
    data = db.get_setting(KEY, None)
    if not (isinstance(data, dict) and data.get("rooms") is not None):
        return blank_plan()
    data.setdefault("origin", "manual")
    data.setdefault("approved", False)
    for r in data["rooms"]:
        r.setdefault("flag", False)
    for m in data["risks"]:
        m.setdefault("source", USER)
    return data


def save(plan):
    db.set_setting(KEY, plan)
