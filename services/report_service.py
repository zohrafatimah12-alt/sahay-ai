import json

from services import database as db


def save_report(title, report):
    return db.insert("reports", title=title, data=json.dumps(report))


def load_reports():
    out = db.rows("reports")
    for r in out:
        r["data"] = json.loads(r["data"])
    return out
