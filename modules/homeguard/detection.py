from functools import lru_cache

from config import settings


@lru_cache(maxsize=1)
def load_model():
    if not settings.YOLO_MODEL.exists():
        raise FileNotFoundError(f"YOLO weights missing: {settings.YOLO_MODEL}")
    from ultralytics import YOLO
    return YOLO(str(settings.YOLO_MODEL))


def parse_result(result):
    """Turn a YOLO result into plain dicts with boxes normalised to 0..1."""
    h, w = result.orig_shape
    out = []
    for b in result.boxes:
        x1, y1, x2, y2 = (float(v) for v in b.xyxy[0])
        out.append({"label": result.names[int(b.cls[0])], "confidence": float(b.conf[0]),
                    "box": [x1 / w, y1 / h, x2 / w, y2 / h]})
    return out


def detect(image, min_conf=0.25):
    return parse_result(load_model().predict(image.convert("RGB"), conf=min_conf, verbose=False)[0])
