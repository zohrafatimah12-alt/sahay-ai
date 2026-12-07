# SignConnect audit and plan (2026-12-06)

Read-only audit. Nothing was changed to produce it; the active model is byte-identical (`models/sign_classifier_v2.joblib`, md5 b51d2d4f...).

## Audit findings
**Active model.** `models/sign_classifier_v2.joblib` = promoted `candidate-20261206-090113` (promoted 09:03:44, fingerprint 4f017b56e66e). Nine labels (the required vocabulary), 2256 features (16 steps x 2 slots x 66 shape/position + 16 x 9 movement), SVC(C=10, probabilities) + nearest-neighbour mismatch limit 83.0, 191 training rows. Original model `sign_classifier.joblib` (10 labels incl. "thank u", 2112 features) is protected and untouched. Several dated backups exist in `models/`.

**Data.** 190 INCLUDE clips (21-22 per sign) in 6 recording groups (grouped by clothing/background; INCLUDE has no signer IDs) + 1 taught clip (signer s03, Alright). No webcam-style recordings by real signers exist in training, and no real webcam accuracy has ever been measured.

**Thresholds/logic.** Accept only if SVM confidence >= 0.6 and mismatch score <= 83.0. Unchanged since the start. Optional "confirm twice" smoothing exists (off by default).

**Measured quality (leave-one-recording-group-out, optimistic).** 69.5% top-1, macro F1 0.70; only 64 of 190 clips pass the 0.6 threshold (62 correct). So most correct signs currently display as "not recognised". Weakest: Good evening (F1 0.49), Good Morning (0.55). False acceptance of unseen gestures is not zero (left-out sign 23/190, reversed clip 46/190). This is a data limit (about 21 clips/sign, one camera style), not something the interface can fix.

**Candidate-training error.** Root cause: still-photo evaluation left one signer out at a time; with two signers who taught different poses every fold had one class and was skipped, leaving an empty test, and sklearn raised the error. Fixed in the previous step (validation with counts, safe fallback, 7 regression tests). The moving-sign path got the same guards.

**Webcam vs upload vs training parity.** All three go through `process()` -> `HandTracker.track` (same detector, gap fill, smoothing, rescue pass) -> `features_for(model)`. Differences that remain: webcam = 32 frames over a fixed 3.5 s window at <=960 px JPEG 0.85; uploads/training = 32 frames sampled over the whole clip at 640 px, no JPEG. The movement trimming (`active_span`) absorbs rest time, but a sign that starts late or is cut off by the window still changes the result. Left/right: slot = side of the picture; the left-hand switch mirrors before detection; the live preview applies the same rule.

**Interface today.** Tabs: Recognise, Reply, Teach signs, Vocabulary. Exists: live hand preview with gated recording and countdown, large message + Speak (Reply tab), text reply, a dropdown of the nine verified INCLUDE videos, teach/candidate/promote with report, still-photo recognition. Missing versus your list: Copy and Retry buttons, a phrase box that finds a verified video, quick communication board, plain-language failure guidance with one instruction at a time, the five-section layout (Sign Recognition / Text to Sign / Quick Communication / Teach Signs / Model Performance), hand too-close/too-far and speed guidance.

## Plan (risk and whether it changes the model)
| Phase | Work | Model changed? | Risk |
|---|---|---|---|
| 2 | Training reliability: class-balance and per-sign/per-signer minimum checks with exact shortfalls, signer-held-out reporting wherever signer IDs exist, rollback button for the last backup | No | Low |
| 3a | Guidance: hand too close/far/cropped from landmark size and position, speed too fast/slow, "start from a visible position", one instruction at a time | No | Low |
| 3b | Sequence-level stability: score several overlapping windows of one recording and require agreement. Evaluated offline on held-out groups FIRST; enabled only if false acceptances do not rise | No retrain; changes prediction logic | Medium, needs your approval after seeing numbers |
| 4 | Five-section UI; Sign-to-Text card (large text, confidence, Speak, Copy, Retry); Text to Sign (phrase -> one of the nine verified INCLUDE clips, else "no verified demonstration"); Quick board with ten phrases + speech + full-screen show; unknown-sign help + board shortcut | No | Low |
| 5 | Test protocol and results sheet with four separate columns: training data, held-out, unseen signers, real webcam. I can run uploads and fake-camera replays; real people, rooms and lighting need you and volunteers | No | n/a |

**What will not be possible:** recognition that is reliably easy for first-time users with about 21 clips/sign. The biggest lever is more real webcam recordings from several signers. Plan: a guided "collect examples" mode (9 signs x N takes per signer, with the gate and countdown), then a candidate evaluated with signers held out, and promotion only after you read the report. No synthetic data and no invented ISL gestures.

## Needs your decision
1. Start Phase 4 and 3a now (no model impact)? 
2. Can you get two or more other people to record each sign a few times (needed before any honest accuracy claim)?
3. Approve evaluating 3b offline (no model change) before anything is enabled?
