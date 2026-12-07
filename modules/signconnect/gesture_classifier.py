"""Small SVM with two rejection tests so unfamiliar movements are reported as unknown."""
from datetime import datetime

import json

import joblib
import numpy as np
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from config import settings
from modules.signconnect.dataset import FEATURES, SHAPE_VALUES
from services import access

UNKNOWN = "Unknown"


class NotEnoughData(ValueError):
    """Candidate training was refused before any model or test was built; the message says what is missing."""
MOTION_WEIGHT = 2.0  # movement values count double after scaling; hand shape has far more values


def motion_columns(size):
    i = np.arange(SHAPE_VALUES)
    return np.concatenate([i[(i % 66 == 63) | (i % 66 == 64)], np.arange(SHAPE_VALUES, size)])


def train(X, y):
    if len(set(y)) < 2:
        raise ValueError("need at least two signs to train")
    scaler = StandardScaler().fit(X)
    if X.shape[1] == FEATURES:
        scaler.scale_[motion_columns(FEATURES)] /= MOTION_WEIGHT
    Z = scaler.transform(X)
    svm = SVC(C=10, gamma="scale", probability=True, random_state=0).fit(Z, y)
    nn = NearestNeighbors(n_neighbors=2).fit(Z)
    # distance limit: how far real samples normally sit from their nearest neighbour
    limit = float(np.percentile(nn.kneighbors(Z)[0][:, 1], 97) * 1.1)
    return {"scaler": scaler, "svm": svm, "nn": nn, "limit": limit, "labels": list(svm.classes_)}


def mismatch_breakdown(model, features):
    """Average squared difference per value, by group, from the nearest training example.

    Averaged so that the large hand-shape group is not favoured just for having more values.
    """
    z = model["scaler"].transform(features[None])
    dist, idx = model["nn"].kneighbors(z, n_neighbors=1)
    nearest = model["nn"]._fit_X[idx[0, 0]]
    diff = (z[0] - nearest) ** 2
    sq = diff[:SHAPE_VALUES].reshape(-1, 66)  # 63 shape values, 2 movement, 1 presence
    groups = {"hand shape and orientation": sq[:, :63], "wrist movement": sq[:, 63:65], "hand presence": sq[:, 65],
              "speed and hand-to-hand movement": diff[SHAPE_VALUES:]}
    groups = {k: v for k, v in groups.items() if v.size}  # the original model has no extra movement values
    return {"distance": float(dist[0, 0]), "per_value": {k: round(float(v.mean()), 2) for k, v in groups.items()}}


def predict(model, features, threshold=0.6):
    if features is None:
        return {"label": UNKNOWN, "confidence": 0.0, "reason": "no hand tracked for long enough"}
    z = model["scaler"].transform(features[None])
    p = model["svm"].predict_proba(z)[0]
    i = int(p.argmax())
    guess, conf = str(model["svm"].classes_[i]), float(p[i])
    if model["nn"].kneighbors(z, n_neighbors=1)[0][0, 0] > model["limit"]:
        return {"label": UNKNOWN, "confidence": conf, "reason": "unlike any training example"}
    if conf < threshold:
        return {"label": UNKNOWN, "confidence": conf, "reason": "confidence below threshold"}
    return {"label": guess, "confidence": conf, "reason": ""}


def smooth(history, label, need=2):
    """Accept a sign only after `need` identical consecutive recognitions."""
    history = (history + [label])[-need:]
    ok = len(history) == need and len(set(history)) == 1 and label != UNKNOWN
    return history, ok


def save(model, path=None):
    """Write a model file safely: to a temporary file first, then moved into place. An existing file of the
    same name is kept under a dated name, and the original model can never be overwritten."""
    access.require_owner()
    path = path or settings.SIGN_MODEL_V2
    path.parent.mkdir(parents=True, exist_ok=True)
    if path == settings.SIGN_MODEL:
        raise ValueError("the original model is never overwritten")
    temporary = path.with_name(path.name + ".partial")
    try:
        joblib.dump(model, temporary)
        if path.exists():
            path.replace(path.with_name(f"{path.stem}.{datetime.now():%Y%m%d-%H%M%S}{path.suffix}"))
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def load(version=None):
    """version: "new" (the promoted model), "original" or None (promoted if usable, else original).
    A missing or unreadable file is skipped, so a failed training run cannot stop the app.
    Only files this app wrote are loaded (joblib files can execute code)."""
    paths = {"new": [settings.SIGN_MODEL_V2], "original": [settings.SIGN_MODEL]}.get(
        version, [settings.SIGN_MODEL_V2, settings.SIGN_MODEL])
    for path in paths:
        try:
            if path.exists():
                model = joblib.load(path)
                if model["scaler"].n_features_in_ in (SHAPE_VALUES, FEATURES):
                    return model
        except Exception:
            continue
    return None


CANDIDATES = settings.ROOT / "models" / "candidates"


def candidates():
    """Saved candidate models, newest first: [(id, report dict)]"""
    out = []
    for report in sorted(CANDIDATES.glob("*.json"), reverse=True):
        if report.with_suffix(".joblib").exists():
            out.append((report.stem, json.loads(report.read_text())))
    return out


def promote(candidate_id):
    """Make a candidate the model the app uses. The model it replaces is kept under a dated name."""
    access.require_owner()
    path = CANDIDATES / f"{candidate_id}.joblib"
    model = joblib.load(path)
    if sorted(map(str, model["labels"])) != sorted(settings.SIGNS) or model["scaler"].n_features_in_ != FEATURES:
        raise ValueError("this candidate does not have exactly the nine signs and the current feature layout")
    save(model)
    note = settings.SIGN_MODEL_V2.with_name("promoted.json")
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(json.dumps(
        {"candidate": candidate_id, "promoted": f"{datetime.now():%Y-%m-%d %H:%M:%S}"}))
    return settings.SIGN_MODEL_V2


def promoted():
    """(candidate id, its report) if the model in use came from a promoted candidate, else None."""
    try:
        note = json.loads(settings.SIGN_MODEL_V2.with_name("promoted.json").read_text())
        report = json.loads((CANDIDATES / f"{note['candidate']}.json").read_text())
        return note["candidate"], report
    except Exception:
        return None


def fingerprint(model):
    """Short id of what a model actually learned (not of its file), so a loaded model can be matched to a file."""
    import hashlib
    h = hashlib.sha1()
    for part in (model["scaler"].mean_, model["svm"].support_vectors_, np.float64(model["limit"]), np.array(model["labels"], str)):
        h.update(np.ascontiguousarray(part).tobytes())
    return h.hexdigest()[:12]


def which(model):
    """Say which saved model this loaded one is: the promoted candidate, the original, or neither."""
    fp = fingerprint(model)
    try:
        note = json.loads(settings.SIGN_MODEL_V2.with_name("promoted.json").read_text())
    except Exception:
        note = None
    if note:
        try:
            if fingerprint(joblib.load(CANDIDATES / f"{note['candidate']}.joblib")) == fp:
                return {"model": "promoted candidate", "candidate": note["candidate"], "promoted_at": note.get("promoted"),
                        "file": settings.SIGN_MODEL_V2.name, "fingerprint": fp}
        except Exception:
            pass
    try:
        if settings.SIGN_MODEL.exists() and fingerprint(joblib.load(settings.SIGN_MODEL)) == fp:
            return {"model": "original model", "file": settings.SIGN_MODEL.name, "fingerprint": fp}
    except Exception:
        pass
    return {"model": "shipped model (no promoted candidate on record)", "file": settings.SIGN_MODEL_V2.name, "fingerprint": fp}
