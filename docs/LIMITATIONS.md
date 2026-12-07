# Current model
See [MODEL_REPORT.md](MODEL_REPORT.md). Webcam accuracy has not been measured.

# Status and limitations
**Tested (automated):** features, classifier code path and unknown/threshold handling (synthetic data), hazard rules, reports, comparison, detection parsing, YOLO on a blank image, database, alerts, caregiver requests, every page renders.
**Not tested:** real webcam signing, audible speech, new signers, offline with the network disconnected. See [VALIDATION.md](VALIDATION.md).
**Simulated:** all alerts and all caregiver delivery.
**Partial:** walking-path and doorway checks rely on zones you draw; clutter is a count of known loose items; recognition is one recorded sign at a time, not continuous.
**Planned:** sound classification, cable/spill detection, signer-independent evaluation with real signer IDs, more vocabulary.

- Not a translator, medical device, safety certification or emergency service.
- The classifier uses hands only, not face or body position, so some signs may be confused.
- Random movements can still be misread despite rejection tests.
- Mirrored or poorly lit video and left-handed signing may reduce accuracy.
