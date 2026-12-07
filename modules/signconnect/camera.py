"""Decode frames from the in-browser recorder or from a video file."""
import base64
import io

import numpy as np
from PIL import Image


def decode_data_urls(urls, limit=48):
    return [np.array(Image.open(io.BytesIO(base64.b64decode(u.split(",", 1)[1]))).convert("RGB"))
            for u in urls[:limit]]


def video_frames(path, count=32, width=640):
    import cv2
    cap = cv2.VideoCapture(str(path))
    frames = []
    while True:
        ok, f = cap.read()
        if not ok or len(frames) > 600:
            break
        h, w = f.shape[:2]
        if w > width:
            f = cv2.resize(f, (width, h * width // w))
        frames.append(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
    cap.release()
    if not frames:
        return []
    return [frames[i] for i in np.linspace(0, len(frames) - 1, min(count, len(frames))).astype(int)]


def live_preview(frame, tracker, flip=False, need=2):
    """One still from the live camera, checked by the same detector and slot rule as a recording.

    Returns landmarks in the camera's own picture (x, y as 0-1 fractions, so the browser can draw them
    over the video) plus what the browser needs to decide whether recording may start. Nothing is stored.
    """
    import cv2
    from modules.signconnect.hand_tracking import aspect_factor
    from modules.signconnect.guidance import size_issue
    from modules.signconnect.quality import DARK, SOFT
    used = frame[:, ::-1].copy() if flip else frame
    marks = tracker.landmarks(used)
    grey = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
    bright, sharp = round(float(grey.mean())), round(float(cv2.Laplacian(grey, cv2.CV_64F).var()))
    scale = aspect_factor(used)
    hands = []
    for slot in range(2):
        if not marks[slot].any():
            continue
        xy = marks[slot, :, :2] / np.array([scale, 1.0])
        if flip:  # undo the mirror so the drawing lines up with the picture the person sees
            xy[:, 0] = 1 - xy[:, 0]
        inside = bool(((xy > 0.01) & (xy < 0.99)).all())
        hands.append({"slot": slot, "points": np.round(xy, 3).tolist(), "inside": inside,
                      "issue": size_issue(xy, inside)})
    return {"hands": hands, "brightness": bright, "sharpness": sharp, "dark": bright < DARK,
            "soft": sharp < SOFT, "need": need, "size": f"{frame.shape[1]}x{frame.shape[0]}"}
