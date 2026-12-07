"""Per-frame picture checks and an opt-in, in-memory download of a recording.

The limits are rough guides, not validated. The nine INCLUDE reference clips measured
brightness 133-158 (0-255) and sharpness 682-1080; sharpness also depends on the scene.
"""
import io
import json
import zipfile

import cv2
import numpy as np
from PIL import Image

DARK, SOFT = 80, 150


def frame_quality(frames, marks):
    rows = []
    for i, (frame, lm) in enumerate(zip(frames, marks)):
        grey = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
        row = {"frame": i + 1, "brightness": round(float(grey.mean())),
               "sharpness": round(float(cv2.Laplacian(grey, cv2.CV_64F).var())), "hands": 0}
        for slot, name in enumerate(("left", "right")):
            seen = bool(lm[slot].any())
            row["hands"] += seen
            # wrist position as the stored features see it: 0 = left/top, 1 = right/bottom
            row[f"{name}_x"] = round(float(lm[slot, 0, 0]), 2) if seen else None
            row[f"{name}_y"] = round(float(lm[slot, 0, 1]), 2) if seen else None
        rows.append(row)
    return rows


def warnings_for(rows):
    out = []
    if np.median([r["brightness"] for r in rows]) < DARK:
        out.append("The picture is dark. Face a window or lamp and avoid bright light behind you.")
    missing = sum(r["hands"] == 0 for r in rows)
    if np.median([r["sharpness"] for r in rows]) < SOFT and missing > len(rows) / 4:  # soft alone is fine
        out.append("The picture is blurred and hands are being lost. Clean the lens, add light and move steadily.")
    if missing > len(rows) / 2:
        out.append(f"No hand was found in {missing} of {len(rows)} frames. Keep both hands inside the picture "
                   "and large enough to see clearly.")
    return out


def recording_zip(frames, rows):
    """Build a zip of the captured frames in memory. Nothing is written to disk by the app."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for i, frame in enumerate(frames):
            jpg = io.BytesIO()
            Image.fromarray(frame).save(jpg, "JPEG", quality=95)
            z.writestr(f"frame_{i + 1:02d}.jpg", jpg.getvalue())
        z.writestr("quality.json", json.dumps(rows, indent=1))
    return buf.getvalue()
