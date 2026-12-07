# Dataset and training

## The nine signs
Alright, Good Morning, Good afternoon, Good evening, Good night, Hello, How are you, Pleased, Thank you.

## How the data is organised
| Path | Contents |
|---|---|
| `datasets/include/*.zip` | INCLUDE "Greetings" videos (190 clips, 21-22 per sign), folder per sign |
| `utils/include_groups.json` | Recording group of each clip (judged by clothing and background; no signer IDs) |
| `datasets/my_videos/<signer code>/<sign name>/` | Your own videos |
| `datasets/cache/` | Hand landmarks already extracted |
| `datasets/samples_v2/` | Feature vectors written by training (and Teach signs) |
| `datasets/samples/` | Original model's features, left as they were |

## Plan used
One nine-class SVM. MediaPipe hand landmarks → short-gap filling and light smoothing → signing part cut out
by movement → 16 time steps of hand shape, wrist path, velocity, speed and hand-to-hand offset.
Evaluation holds out one whole group or signer at a time. Augmentation was measured and rejected (see report).

## Add videos and retrain
1. Check each sign against a verified ISL source (for example the ISLRTC dictionary) or a fluent signer.
2. Get each person's consent. Use a code, not a name: `s01`, `s02`.
3. One sign per clip, 2-4 seconds, head to waist, hands resting at the start and end. MP4, MOV or WebM.
4. Watch every clip, then put it in the folder for the sign it actually shows, for example
   `datasets/my_videos/s01/Thank you/take1.mp4`. Folder names must match the nine names exactly.
5. Retrain:
```bash
python -m utils.train_model
```
6. Read `docs/MODEL_REPORT.md`. The previous new model is kept with a date in its name; to go back, rename it to
   `models/sign_classifier_v2.joblib`.

Aim for at least 8 signers with 10 clips of each sign. Each signer is tested without any of their own clips
in training. Nothing is labelled automatically and no examples are invented.

Do not publish a model trained on your own videos without consent: it stores features of the training clips.
A tenth sign is not supported by this script.

## Teach a sign, retrain, promote, test (SignConnect > Teach a sign)

Moving signs (nine supported) and still poses are separate: each has its own model and its own promote step.

1. Run locally (teaching is disabled when `SAHAY_PUBLIC=1`): `.venv/bin/streamlit run app.py`, open SignConnect > Teach a sign.
2. "What are you teaching?" > Moving sign. Pick the sign, type a Signer ID (e.g. `s01`), record with the webcam (3.5 s) or upload / link a video, tick the confirmation box that you watched it shows that sign, press Save example. Repeat; use several signers if you can, since one held-out signer is what makes the report meaningful.
3. Press "Train candidate". It saves `models/candidates/candidate-<time>.joblib` and shows a per-sign report. Nothing in use changes.
4. Read the report. Tick the confirmation box and press "Promote this candidate". The previous model is kept as a dated backup; `models/promoted.json` records the choice.
5. Test: SignConnect > webcam, record the sign, check the result and the diagnostics. Uploads and links use the same promoted model.

Still poses: choose "Still pose", upload photos (>= 5 per pose, >= 2 poses), train, promote, then use the Photo tab. The photo model never sees video features and vice versa.

Tested end to end through the page (temp folder, no real data touched): save example, train candidate, live model unchanged until promotion, promote, recognition loads the promoted model. Not tested: a real person on a real webcam, browser file upload of photos, and any photo accuracy (no real labelled photos exist).

## Webcam capture checks (live hand preview)

While the camera is on, a still every ~0.5 s goes to the server, is checked by the same hand detector and left/right slot rule as a recording, and the hands are drawn over the video (green/blue = inside the picture, red = cut off at the edge). **Record stays locked** until the needed hands (both, unless you switch "Both hands are needed" off) have been seen fully inside the picture and still for 5 checks in a row. If they leave during the countdown the recording cancels; if they leave during the sign you get a red warning and the result page lists the missing frames. The panel shows the camera name, delivered resolution and fps and lets you pick another camera. Recordings are now sent at up to 960 px wide, JPEG 0.85 (measured: 640 px, quality 0.7 lost hands the source video still showed, e.g. "Good night" 78% -> 50%; a 320 px still lost most). Diagnostics now name the model file/candidate and the camera.
