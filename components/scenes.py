"""The four illustrative scenes used by the intro and the presentation page.

The images are generated artwork made for this prototype. They are not camera footage, not live detections,
and not evidence of model accuracy; every place that shows them says so."""
import base64
from functools import lru_cache

from config.settings import ROOT

NOTE = "Illustrative images made for this prototype. They are not live camera detections and do not show model accuracy."
SCENES = [
    ("signconnect", "signconnect.jpg", "01", "SignConnect", "Recognizes a limited set of supported ISL signs.",
     "A person demonstrating a sign. This is a general picture of signing; it is not labelled with any sign meaning."),
    ("homeguard", "homeguard-plan.jpg", "02", "HomeGuard", "Explore the home and mark possible safety hazards.",
     "Your own photo or video becomes a draft floor plan you review. Where automatic conversion is unavailable you draw it by hand."),
    ("fall", "possible-fall.jpg", "03", "Possible fall alert", "Demonstrates how a possible incident can trigger an alert.",
     "An illustration of a person who may have fallen, followed by an alert panel. Real events are never shown as certain."),
    ("response", "emergency-alert.jpg", "04", "Emergency response", "Notify selected contacts and track their response.",
     "Fictional contacts and placeholder numbers. Caregivers acknowledge, ask for more help or call it a false alarm."),
]


@lru_cache(maxsize=None)
def uri(file):
    data = (ROOT / "assets" / "scenes" / file).read_bytes()
    return "data:image/jpeg;base64," + base64.b64encode(data).decode()
