"""One renderer for both the real dashboard and the landing-page preview, built from local data."""
from components.ui import NAV, card, listing
from config import settings
from modules.caregiver.dashboard import summary


def body():
    s = summary()
    reports, alerts, reqs = s["reports"], s["alerts"], s["requests"]
    signs = settings.SIGNS if settings.SIGN_MODEL_V2.exists() or settings.SIGN_MODEL.exists() else []
    latest = reports[0] if reports else None
    status = (card("SignConnect", f"{len(signs)} signs" if signs else "Not trained",
                   "Model ready" if signs else "Train a model first", "Camera starts only when you ask")
              + card("HomeGuard", len(latest["data"]["hazards"]) if latest else "–",
                     "potential obstacles in last assessment" if latest else "No assessment yet",
                     f"Report saved {latest['created']}" if latest else "Upload a photo to begin")
              + card("Accessible Alerts", s["open_alerts"], "waiting for acknowledgement", f"{len(alerts)} in history · simulated")
              + card("Caregiver Connect", s["open_requests"], "open assistance requests",
                     f"{s['shared_reports']} shared reports · local demo"))
    left = (listing("Recent home assessments", [(r["title"], f"{len(r['data']['hazards'])} potential · {r['created']}") for r in reports[:4]], "No assessments yet.")
            + "<br>" + listing("Latest communication", [(c["message"], c["created"]) for c in s["communications"][:4]], "Nothing saved. History is off unless you enable it."))
    right = (listing("Recent alerts", [(a["kind"].title(), "acknowledged" if a["ack_at"] else "waiting") for a in alerts[:4]], "No alerts yet.")
             + "<br>" + listing("Assistance requests", [(r["kind"], "acknowledged" if r["ack_at"] else "waiting") for r in reqs[:4]], "No requests yet."))
    return f'<div class="grid">{status}</div><div class="grid two"><div>{left}</div><div>{right}</div></div>'


HEADING = '<h3>Your accessibility workspace</h3><p class="sub">Monitor accessibility, communication and safety in one place.</p>'


def preview():
    nav = "".join(f'<div class="{"on" if i == 0 else ""}">{n}</div>' for i, n in enumerate(NAV))
    actions = "".join(f'<span class="pill">{a}</span> ' for a in ("Record a sign", "Check a room", "Test an alert", "Ask for help"))
    return (f'<div class="frame"><div class="app" aria-label="Preview of the SAHAY AI dashboard"><nav><div class="brand">SAHAY<span> AI</span></div>{nav}</nav>'
            f"<main>{HEADING}<p>{actions}</p>{body()}</main></div></div>")
