# SAHAY AI: Smart Assistive & Home Accessibility System

A free assistive-technology prototype: ISL sign demonstration, home hazard checks, visual alerts and a caregiver view.

**SignConnect recognises nine isolated Indian Sign Language greetings only:** Alright, Good Morning, Good afternoon,
Good evening, Good night, Hello, How are you, Pleased, Thank you. It does not translate sentences.

## Install
Linux / WSL, Python 3.12 or 3.13, [uv](https://docs.astral.sh/uv/).

```bash
uv venv .venv && . .venv/bin/activate
```
```bash
uv pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
```
```bash
uv pip install -r requirements.txt
```
```bash
uv pip uninstall opencv-python opencv-contrib-python && uv pip install --reinstall opencv-python-headless
```
Model files go in `models/`:
- `hand_landmarker.task`: https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task
- `yolov8n.pt`: https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8n.pt

## Train the sign model
Put `Greetings_1of2.zip` and `Greetings_2of2.zip` from https://zenodo.org/records/4010759 in `datasets/include/`, then:
```bash
python -m utils.train_model
```
This writes `models/sign_classifier_v2.joblib` and [docs/MODEL_REPORT.md](docs/MODEL_REPORT.md).
The original model is never overwritten. To add your own videos see [docs/TRAINING.md](docs/TRAINING.md).

## Run
```bash
cd ~/sahay-ai && . .venv/bin/activate && streamlit run app.py --server.address localhost
```
Open http://localhost:8501 (camera access needs `localhost`, not an IP address).

## Test
```bash
uv pip install pytest
```
```bash
python -m pytest -q
```

## Deploy
See [docs/DEPLOY.md](docs/DEPLOY.md).

## Troubleshooting
| Problem | Fix |
|---|---|
| `libGL.so.1` missing | Run the OpenCV reinstall step above |
| Camera blocked | Allow camera in the browser, use `localhost`, or upload a video |
| "No trained model yet" | Run the training command |
| Intro does not appear | It plays once per session and is off with reduced motion |
| No speech | The browser/OS needs an installed voice |

More: [validation results](docs/VALIDATION.md), [HomeGuard photo test](docs/HOMEGUARD_TEST.md), [architecture](docs/ARCHITECTURE.md), [datasets and models](docs/DATASETS_AND_MODELS.md), [status and limitations](docs/LIMITATIONS.md), [demo and presentation](docs/DEMO.md).
