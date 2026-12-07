# Deploying to Streamlit Community Cloud (free)

## Can the webcam work on a server?
Yes in principle, without WebRTC, TURN or STUN. The recorder is a small component running **in the visitor's
browser**: it opens their camera, takes 32 still frames and sends them to the app, which processes them on the
server. The server never touches a camera. It needs HTTPS (the cloud provides it) and the visitor's permission.
**This has not been tested on the cloud.** The sample clips and video upload work without a camera.

**Privacy:** on a public deployment, recorded frames and uploads are processed on Streamlit's servers, not on the
visitor's device. The app does not save them. Say this when demonstrating; do not ask people to record faces
they would not want sent to a server.

## Checklist
- [ ] A GitHub account and a Streamlit Community Cloud account (you create these)
- [ ] `models/sign_classifier_v2.joblib`, `hand_landmarker.task`, `yolov8n.pt` are in the commit
- [ ] `models/sign_classifier.joblib`, `datasets/`, `database/`, `backups/` are **not** (see `.gitignore`)
- [ ] No Git LFS needed (largest file about 20 MB; the nine sample clips total about 130 MB)
- [ ] Python version set to **3.13** under "Advanced settings"
- [ ] Secret set: `SAHAY_PUBLIC = "1"` (private temporary records per visitor; teaching/retraining off)
- [ ] No API keys are needed

## Push to GitHub
Create an empty repository on github.com first, then, in `~/sahay-ai`:
```bash
git init -b main
```
```bash
git add . && git status --short
```
Read that list before continuing. Then:
```bash
git commit -m "SAHAY AI prototype"
```
```bash
git remote add origin https://github.com/YOUR-USERNAME/sahay-ai.git
```
```bash
git push -u origin main
```

## Deploy
1. share.streamlit.io → Create app → choose the repository, branch `main`, main file `app.py`.
2. Advanced settings: Python 3.13; Secrets: `SAHAY_PUBLIC = "1"`.
3. Deploy, then watch the log. The first build takes several minutes.
4. Test: each page, a sample clip, a video upload, a room photo, then the webcam from a laptop and a phone.

## Limits and risks
- `requirements.txt` was resolved for Linux + Python 3.13 but **not installed on the cloud yet**.
- `packages.txt` lists the system libraries MediaPipe and OpenCV are expected to need.
- Memory: the local server used about 640 MB with models loaded; the free tier is limited and may restart.
- The app sleeps when unused; open it a few minutes before presenting.
- Storage is temporary: records disappear on restart.
- Licences: INCLUDE clips CC BY 4.0 (keep the credit); YOLOv8n/Ultralytics is AGPL-3.0, so keep the repository's
  source public if you deploy it.
