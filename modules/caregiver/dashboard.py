from services import database as db
from services.report_service import load_reports


def summary():
    requests, alerts, reports = db.rows("requests"), db.rows("alerts"), load_reports()
    return {
        "open_requests": sum(not r["ack_at"] for r in requests),
        "open_alerts": sum(not a["ack_at"] for a in alerts),
        "shared_reports": sum(r["shared"] for r in reports),
        "requests": requests, "alerts": alerts, "reports": reports,
        "communications": db.rows("communications"),
    }
