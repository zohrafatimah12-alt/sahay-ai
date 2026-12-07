"""Turn landmark sequences into fixed-length features and store them (no video is kept)."""
import re
import uuid

import numpy as np

from config import settings
from modules.signconnect import temporal
from services import access

STEPS = 16
SHAPE_VALUES = STEPS * 2 * 66
FEATURES = SHAPE_VALUES + STEPS * 9
MIN_HAND_FRAMES = 4


def sequence_features(seq):
    """seq: (frames,2,21,3) -> 1-D feature vector, or None if hands were not tracked well enough.

    Short tracking gaps are filled and jitter smoothed (see temporal.py), the signing part is cut
    out by movement, and it is resampled to STEPS time steps, so speed and resting time matter little.

    First STEPS x 2 x 66 values: hand shape relative to the wrist and scaled by palm size, wrist
    position relative to the start, presence. Then STEPS x 9 movement values: per hand the step
    velocity (x, y) and speed, and between hands the offset (x, y) and distance.
    """
    seq = np.asarray(seq, np.float32)
    if seq.ndim != 4 or not len(seq):
        return None
    if seq.any(axis=(1, 2, 3)).sum() < MIN_HAND_FRAMES or temporal.tracked_share(seq) < temporal.MIN_TRACKED:
        return None  # judged on real detections, before anything is filled in
    seq, (first, last) = temporal.prepare(seq)
    seq = seq[first:last + 1]
    present = seq.any(axis=(2, 3))
    when = np.linspace(0, len(seq) - 1, STEPS)
    low, frac = np.floor(when).astype(int), (when - np.floor(when))[:, None, None, None].astype(np.float32)
    high = np.minimum(low + 1, len(seq) - 1)
    near = np.round(when).astype(int)
    blend = (present[low] & present[high])[:, :, None, None]
    steps = np.where(blend, seq[low] * (1 - frac) + seq[high] * frac, seq[near])
    present = present[near] | blend[:, :, 0, 0]
    scales = np.linalg.norm(steps[:, :, 9] - steps[:, :, 0], axis=-1)[present]
    scale = float(np.median(scales)) or 1.0
    start = int(np.flatnonzero(present.any(axis=1))[0])
    origin = steps[start][present[start]][:, 0].mean(axis=0)
    out = np.zeros((STEPS, 2, 66), np.float32)
    pos = np.zeros((STEPS, 2, 2), np.float32)
    for t in range(STEPS):
        for h in range(2):
            if present[t, h]:
                wrist = steps[t, h, 0]
                pos[t, h] = (wrist - origin)[:2] / scale
                shape = ((steps[t, h] - wrist) / temporal.palm(steps[t, h])).ravel()
                out[t, h] = np.concatenate([shape, pos[t, h] * 3, [3.0]])
    velocity = np.zeros((STEPS, 2, 2), np.float32)
    both_steps = present[1:] & present[:-1]
    velocity[1:][both_steps] = (pos[1:] - pos[:-1])[both_steps]
    both = (present[:, 0] & present[:, 1])[:, None]
    offset = np.where(both, pos[:, 1] - pos[:, 0], 0)
    motion = np.concatenate([velocity.reshape(STEPS, 4), np.linalg.norm(velocity, axis=-1), offset,
                             np.linalg.norm(offset, axis=1, keepdims=True)], axis=1)
    return np.concatenate([out.ravel(), motion.ravel()]).astype(np.float32)


def sequence_features_v1(seq):
    """The original feature layout, unchanged, so the original model keeps working exactly as before.

    Per hand and time step: shape relative to the wrist and scaled by palm size (keeps
    orientation), wrist movement relative to the first hand seen, and a presence flag.
    """
    seq = np.asarray(seq, np.float32)
    if seq.ndim != 4 or not len(seq):
        return None
    present = seq.any(axis=(2, 3))
    active = np.flatnonzero(present.any(axis=1))
    if len(active) < MIN_HAND_FRAMES:
        return None
    seq, present = seq[active[0]:active[-1] + 1], present[active[0]:active[-1] + 1]
    idx = np.linspace(0, len(seq) - 1, STEPS).round().astype(int)
    seq, present = seq[idx], present[idx]
    scales = np.linalg.norm(seq[:, :, 9] - seq[:, :, 0], axis=-1)[present]
    scale = float(np.median(scales)) or 1.0
    origin = seq[0][present[0]][:, 0].mean(axis=0)
    out = []
    for t in range(STEPS):
        for h in range(2):
            if present[t, h]:
                wrist = seq[t, h, 0]
                palm = np.linalg.norm(seq[t, h, 9] - wrist) or 1.0
                shape = ((seq[t, h] - wrist) / palm).ravel()
                move = (wrist - origin)[:2] / scale
                out.append(np.concatenate([shape, move * 3, [3.0]]))
            else:
                out.append(np.zeros(66, np.float32))
    return np.concatenate(out).astype(np.float32)


def features_for(model, seq):
    """The features the given model was trained on."""
    old = model is not None and model["scaler"].n_features_in_ == SHAPE_VALUES
    return (sequence_features_v1 if old else sequence_features)(seq)


def safe_label(label):
    label = re.sub(r"[^A-Za-z0-9 '\-]", "", label).strip()[:40]
    if not label:
        raise ValueError("label is empty")
    return label


def save_sample(label, features, source="user"):
    access.require_owner()
    folder = settings.SAMPLES / source / safe_label(label)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}.npy"
    np.save(path, features)
    return path


def load_samples(sources=("include", "user")):
    X, y, src = [], [], []
    for source in sources:
        for f in sorted((settings.SAMPLES / source).glob("*/*.npy")):
            x = np.load(f)
            if x.size != FEATURES:
                continue  # saved by an older feature layout
            X.append(x)
            y.append(f.parent.name)
            src.append(source)
    return np.array(X), np.array(y), np.array(src)


def diagnostics(seq):
    """Compare one recording with what the INCLUDE training clips look like.

    Slot 0 is the hand on the image's left (usually a signer's right hand). Reference values
    were measured on the 190 training samples: 175 show both hands, and the wrist travels
    5.9 to 8.8 palm lengths (5th to 95th percentile); we warn below 4.
    """
    seq = np.asarray(seq, np.float32)
    present = seq.any(axis=(2, 3))
    info = {"frames": int(len(seq)), "left_slot_frames": int(present[:, 0].sum()),
            "right_slot_frames": int(present[:, 1].sum()),
            "hand_at_first_frame": bool(present[:1].any()), "wrist_travel": 0.0, "warnings": [],
            # one character per frame: # = hand tracked, . = not tracked
            "left_timeline": "".join("#" if p else "." for p in present[:, 0]),
            "right_timeline": "".join("#" if p else "." for p in present[:, 1])}
    feats = sequence_features(seq)
    if feats is None:
        info["warnings"].append("Hands were tracked in too few frames.")
        return info
    steps = feats[:SHAPE_VALUES].reshape(STEPS, 2, 66)
    seen = present
    info["wrist_heights"] = {  # 0 = top of picture, 1 = bottom; None = not tracked
        side: [round(float(seq[i, h, 0, 1]), 2) if seen[i, h] else None
               for i in (0, len(seq) // 4, len(seq) // 2, 3 * len(seq) // 4, len(seq) - 1)]
        for h, side in enumerate(("left_slot", "right_slot"))}
    for h in range(2):
        moves = steps[steps[:, h, 65] > 0, h, 63:65] / 3
        if len(moves):
            info["wrist_travel"] = max(info["wrist_travel"], round(float(np.ptp(moves, axis=0).max()), 1))
    if not info["hand_at_first_frame"]:
        info["warnings"].append("Hands were not visible at the start, so any movement made out of view was missed. "
                                "Rest both hands inside the picture, near the guide line, before recording.")
    elif info["wrist_travel"] < 1.0:
        info["warnings"].append("Your hands stayed still while frames were being captured. Play back the recording in "
                                "Diagnostics; if you did sign, you may have started too early or too late.")
    elif info["wrist_travel"] < 4.0:
        info["warnings"].append("Too little movement. Start with hands low (lap or waist), raise them to sign, then lower them.")
    if not (info["left_slot_frames"] and info["right_slot_frames"]):
        info["warnings"].append("Only one hand was seen. Move back so your waist and both resting hands are in view.")
    if info["right_slot_frames"] > info["left_slot_frames"]:
        info["warnings"].append("The main hand is on the right of the image. If you sign with your left hand, turn on the left-hand option.")
    return info
