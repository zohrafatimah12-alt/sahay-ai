"""Plain-language help: hand distance, cut-off timing, and the single most useful next instruction.

Palm length (wrist to middle knuckle, as a fraction of picture height) measured on the 8,402 hand detections in the
190 INCLUDE training clips: 5th-95th percentile 0.039-0.076, max 0.086. Features are scaled by palm size, so distance is
not what the classifier reads; the limits below exist because the detector loses hands that are tiny or cut off.
The numeric limits are rough guides, not validated thresholds.
"""
import numpy as np

from modules.signconnect import temporal

TOO_FAR = 0.035    # below the 5th percentile of the training clips: hand is a few dozen pixels, detection becomes unreliable
TOO_CLOSE = 0.30   # a hand this large fills a third of the picture height and usually runs out of the frame
DARK, SOFT = 80, 150  # same rough limits as modules.signconnect.quality


def palm_size(points):
    """points: 21 (x, y) pairs as picture fractions."""
    p = np.asarray(points, np.float64)
    return float(np.hypot(*(p[0] - p[9])))


def size_issue(points, inside=True):
    """'far', 'close', 'cropped' or None for one hand."""
    if not inside:
        return "cropped"
    palm = palm_size(points)
    return "far" if palm < TOO_FAR else "close" if palm > TOO_CLOSE else None


def movement_advice(marks):
    """One hint about timing, from where the movement sits inside the recording window; None if nothing stands out."""
    marks = np.asarray(marks, np.float32)
    try:
        _, (first, last) = temporal.prepare(marks)
    except Exception:
        return None
    n = len(marks)
    if last >= n - 2:
        return "The sign was still going when the recording ended. Start the sign a little sooner after SIGN NOW."
    if first <= 1:
        return "The movement started right away. Rest your hands still for a moment, then sign."
    if (last - first + 1) / n < 0.2:
        return "The movement was very short. Sign a little more slowly and make the whole movement."
    return None


def one_instruction(info, rows, advice=None):
    """Exactly one instruction, most important first, for a recording that was not recognised."""
    frames = max(1, info.get("frames", 1))
    seen = max(info.get("left_slot_frames", 0), info.get("right_slot_frames", 0))
    dark = rows and np.median([r["brightness"] for r in rows]) < DARK
    soft = rows and np.median([r["sharpness"] for r in rows]) < SOFT
    if seen / frames < 0.5:
        if dark:
            return "Improve the lighting: face a window or lamp, with no bright light behind you."
        if soft:
            return "Clean the camera lens, add light, and keep your hands steady."
        return "Keep both hands inside the picture for the whole sign."
    if not info.get("hand_at_first_frame", True):
        return "Start the sign with your hands visible, resting near the dashed line."
    if not (info.get("left_slot_frames") and info.get("right_slot_frames")):
        return "Move back a little so both hands stay in the picture."
    if advice:
        return advice
    if info.get("wrist_travel", 0) < 4.0:
        return "Raise your hands to sign, then lower them again."
    return "Try once more, slightly slower, and make the whole sign."
