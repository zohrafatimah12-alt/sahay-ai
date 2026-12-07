# Architecture
`app.py` router → `views/` (screens; deliberately not named `pages/`, which makes Streamlit add its own navigation) → `modules/` (logic, no UI) → `services/` (SQLite).
`components/` holds shared UI: theme helpers, dashboard renderer (also used by the landing preview), intro, artwork, camera recorder.

- Sign pipeline: browser records 32 frames → MediaPipe landmarks → 16-step features (hand shape, orientation, movement) → SVM → unknown rejection (distance and confidence) → text → browser speech.
- Hazard pipeline: photo → YOLOv8n → boxes → rules over user-marked path/doorway zones → report.
- Stored: settings, optional message history, reports (text only), requests, alerts. No photos or video. Taught signs are stored as landmark numbers.
- Offline: no cloud AI. Fonts and icons are local. Streamlit usage statistics are off.
