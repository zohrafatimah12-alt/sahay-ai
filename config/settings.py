import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "database" / "sahay.db"
HAND_MODEL = ROOT / "models" / "hand_landmarker.task"
YOLO_MODEL = ROOT / "models" / "yolov8n.pt"
SIGN_MODEL = ROOT / "models" / "sign_classifier.joblib"
SAMPLES = ROOT / "datasets" / "samples_v2"   # landmark features only, never video
SIGN_MODEL_V2 = ROOT / "models" / "sign_classifier_v2.joblib"  # SIGN_MODEL stays as the original
MY_VIDEOS = ROOT / "datasets" / "my_videos"  # <signer code>/<sign name>/clip.mp4
SIGNS = ("Alright", "Good Morning", "Good afternoon", "Good evening", "Good night", "Hello", "How are you",
         "Pleased", "Thank you")
INCLUDE_DIR = ROOT / "datasets" / "include"
VIDEOS = ROOT / "assets" / "videos"

COLORS = dict(bg="#3B2416", card="#FFF8EE", card2="#F3E6D6", copper="#E07B39",
              deep="#8C3414", copper2="#B8481F", cream="#FFF8EE",
              muted="#8A6A55", grey="#D9C3AA")  # image-annotation and speech-button colours

# set SAHAY_PUBLIC = "1" (a Streamlit secret or environment variable) on a shared public deployment
def _public():
    """Hosted mode. Streamlit Community Cloud exposes top-level string secrets as environment variables; reading st.secrets as well
    means a differently-typed secret (for example the number 1) still switches hosted mode on instead of silently leaving it off."""
    value = os.environ.get("SAHAY_PUBLIC", "")
    if not value:
        try:
            import streamlit as st
            value = st.secrets.get("SAHAY_PUBLIC", "")
        except Exception:
            value = ""
    return str(value).strip().lower() in ("1", "true", "yes")


PUBLIC = _public()
