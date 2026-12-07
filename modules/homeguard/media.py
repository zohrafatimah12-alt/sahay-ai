"""Home photos and videos the user adds to HomeGuard.

Media is held in memory for the browser session only: it is never written to the database, never sent to an
external service, and is removed by the Delete button or when the session ends. Video is read with OpenCV on this
computer and a few still frames are sampled from it."""
import io
import os
import tempfile

from PIL import Image

IMAGE_TYPES = ("jpg", "jpeg", "png", "webp")
VIDEO_TYPES = ("mp4", "mov", "webm", "m4v")
MAX_MB = 100
MAX_FRAMES = 6

AUTO_PLAN = False
AUTO_PLAN_WHY = ("Automatic floor-plan conversion is not available in this prototype. No model here can reliably work out room "
                 "shapes, sizes or walls from photos or video, and a guessed layout would look more accurate than it is. "
                 "Nothing was generated. Use the layout editor below, and add more views or rooms as you go.")


def kind_of(name):
    ext = os.path.splitext(name or "")[1].lower().lstrip(".")
    return "image" if ext in IMAGE_TYPES else "video" if ext in VIDEO_TYPES else None


def validate(name, size):
    """('image' | 'video', None) when acceptable, otherwise (None, a plain-language reason)."""
    kind = kind_of(name)
    if kind is None:
        return None, f"“{name}” is not a supported file. Use a photo ({', '.join(IMAGE_TYPES)}) or a video ({', '.join(VIDEO_TYPES)})."
    if size == 0:
        return None, f"“{name}” is empty."
    if size > MAX_MB * 1024 * 1024:
        return None, f"“{name}” is larger than {MAX_MB} MB. Trim the video or use a few photos instead."
    return kind, None


def check(name, data):
    """validate() plus a look inside: a photo must really open as a JPEG or PNG, whatever its file name says."""
    kind, why = validate(name, len(data))
    if why or kind != "image":
        return kind, why
    try:
        fmt = Image.open(io.BytesIO(data)).format
        open_image(data)
    except Exception:
        return None, f"“{name}” could not be read as a picture. It may be damaged."
    if fmt not in ("JPEG", "MPO", "PNG", "WEBP"):
        return None, f"“{name}” is not really a JPG or PNG picture (it is {fmt or 'unknown'}). Convert it and try again."
    return kind, None


def open_image(data):
    img = Image.open(io.BytesIO(data))
    img.load()
    return img.convert("RGB")


def sample_frames(data, count=MAX_FRAMES):
    """Evenly spaced still frames from a video, as PIL images. Raises ValueError if the video cannot be read."""
    import cv2
    fd, path = tempfile.mkstemp(suffix=".mp4")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        cap = cv2.VideoCapture(path)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if not cap.isOpened() or total <= 0:
            raise ValueError("The video could not be read. Try an MP4 or MOV file.")
        frames = []
        for i in range(count):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * (i + .5) / count))
            ok, frame = cap.read()
            if ok:
                frames.append(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
        cap.release()
    finally:
        os.remove(path)
    if not frames:
        raise ValueError("No frames could be read from the video.")
    return frames


def suggestions(findings, source):
    """Turn object findings into hazard *suggestions* for the user to confirm. Each keeps its source image and the box
    where the detector saw the object in that image (a place in the picture, not a room on the plan)."""
    out = []
    for f in findings:
        if f["status"] != "potential hazard":
            continue
        out.append({"source": source, "label": f["label"], "box": f["box"], "confidence": f["confidence"],
                    "reason": f["reason"] or "visible object", "kind": "obstacle"})
    return out
