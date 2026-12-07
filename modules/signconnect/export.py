"""Numbers-only export of the capture held in memory: hand landmarks and model inputs, no images."""
import json

import numpy as np

from modules.signconnect import temporal
from modules.signconnect.dataset import STEPS, features_for

# only these diagnostic values are copied, so nothing unexpected can slip into the file
DIAGNOSTIC_KEYS = ("frames", "left_slot_frames", "right_slot_frames", "hand_at_first_frame", "wrist_travel",
                   "warnings", "left_timeline", "right_timeline", "wrist_heights", "frame_size", "seconds",
                   "camera", "model", "advice", "instruction", "mismatch_score", "mismatch_limit", "mismatch_per_value", "top_guesses", "feature_count")
QUALITY_KEYS = ("frame", "brightness", "sharpness", "hands", "left_x", "left_y", "right_x", "right_y")


def _round(values):
    return np.round(np.asarray(values, np.float64), 6).tolist()


def sampled_frames(marks):
    """Frame numbers (from 1) that sequence_features turns into its 16 time steps."""
    _, (first, last) = temporal.prepare(np.asarray(marks, np.float32))
    return (first + np.linspace(0, last - first, STEPS).round().astype(int) + 1).tolist()


def landmark_export(frames, tracker, info, quality, model=None, switch_now=False):
    """Recompute landmarks from frames in memory and return JSON text. Writes nothing."""
    mirrored = bool(info.get("mirrored"))
    if mirrored:
        frames = [f[:, ::-1].copy() for f in frames]
    marks = tracker.track(frames)
    features = features_for(model, marks)
    scaled = recomputed = None
    if model is not None and features is not None:
        z = model["scaler"].transform(features[None])
        scaled = _round(z[0])
        recomputed = round(float(model["nn"].kneighbors(z, n_neighbors=1)[0][0, 0]), 1)
    return json.dumps({
        "notice": "Hand landmarks are personal data. This file contains no images or video.",
        "left_hand_switch_at_capture": mirrored,
        "left_hand_switch_at_export": bool(switch_now),
        "frames_mirrored_before_detection": mirrored,
        "layout": {"landmark": "[x, y, z], x rescaled to a 16:9 frame; slot left/right = side of the picture",
                   "features": "one vector per recording: 16 time steps x 2 slots x 66 "
                               "(63 hand shape, 2 wrist movement, 1 presence), then 16 x 9 movement values; "
                               "frames[] are as tracked, features are after gap filling and smoothing"},
        "frames": [{"frame": i + 1,
                    "left_slot": _round(m[0]) if m[0].any() else None,
                    "right_slot": _round(m[1]) if m[1].any() else None} for i, m in enumerate(marks)],
        "frames_used_for_time_steps": None if features is None else sampled_frames(marks),
        "features": None if features is None else _round(features),
        "scaled_model_input": scaled,
        "recomputed_mismatch_score": recomputed,
        "diagnostics": {k: info[k] for k in DIAGNOSTIC_KEYS if k in info},
        "frame_quality": [{k: row[k] for k in QUALITY_KEYS if k in row} for row in quality],
    })
