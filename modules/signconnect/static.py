"""Still-pose recognition from photos. A separate pipeline from the movement model.

A photo has no movement, so this never uses time, speed or trajectories. Features per hand: finger and palm
shape relative to the wrist (scaled by palm size, orientation kept), where the wrist sits in the picture, and a
presence flag. Its own examples, its own model file, its own candidates; the movement model never sees them,
and each loader refuses the other's files (different feature size and a "kind" marker).

Labels are only what you teach (with an optional meaning you type). Nothing is assumed about what a pose means.
"""
import json
import re
import uuid
from datetime import datetime

import joblib
import numpy as np
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import StratifiedKFold

from config import settings
from modules.signconnect import gesture_classifier as gc
from modules.signconnect.dataset import safe_label
from modules.signconnect.teach import valid_signer
from services import access

KIND = "static"
FEATURES = 2 * 66
MIN_PER_SIGN = 5          # photos needed per sign before a candidate can be trained
MIN_SIGNS = 2
EXAMPLES = settings.ROOT / "datasets" / "my_static"
MODEL = settings.ROOT / "models" / "static_classifier.joblib"
CANDIDATES = settings.ROOT / "models" / "static_candidates"
PROMOTED = settings.ROOT / "models" / "promoted_static.json"


def features(marks):
    """marks: (2, 21, 3) from HandTracker.landmarks(photo). None when no hand was found.
    One hand always goes in the first slot, so the same pose gives the same numbers on either side of the picture."""
    marks = np.asarray(marks, np.float32)
    hands = [h for h in marks if h.any()]
    if marks.shape != (2, 21, 3) or not hands:
        return None
    out = np.zeros((2, 66), np.float32)
    for i, hand in enumerate(hands[:2]):
        palm = float(np.linalg.norm(hand[9] - hand[0])) or 1.0
        out[i] = np.concatenate([((hand - hand[0]) / palm).ravel(), hand[0, :2] * 3, [3.0]])
    return out.ravel()


# ---- examples (landmark numbers only, never the photo) ----
def save_example(signer, label, marks, meaning=""):
    access.require_owner()
    if not valid_signer(signer):
        raise ValueError("signer ID: 1-20 letters, digits, - or _ (use a code, not a name)")
    label = safe_label(label)
    if features(marks) is None:
        raise ValueError("no hand was found in this photo")
    folder = EXAMPLES / signer / label
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}.npy"
    np.save(path, np.asarray(marks, np.float32))
    if meaning.strip():
        meanings = get_meanings()
        meanings[label] = meaning.strip()[:300]
        (EXAMPLES / "meanings.json").write_text(json.dumps(meanings, indent=1))
    return path


def get_meanings():
    try:
        return json.loads((EXAMPLES / "meanings.json").read_text())
    except Exception:
        return {}


def counts():
    """{signer: {sign: n}}"""
    out = {}
    for f in sorted(EXAMPLES.glob("*/*/*.npy")):
        out.setdefault(f.parent.parent.name, {}).setdefault(f.parent.name, 0)
        out[f.parent.parent.name][f.parent.name] += 1
    return out


def delete_signer(signer):
    access.require_owner()
    import shutil
    if valid_signer(signer) and (EXAMPLES / signer).is_dir():
        shutil.rmtree(EXAMPLES / signer)


def load_examples():
    return [(f.parent.name, f.parent.parent.name, np.load(f)) for f in sorted(EXAMPLES.glob("*/*/*.npy"))]


# ---- candidates ----
def _tally(rows):
    per = {}
    for label, signer, _ in rows:
        per.setdefault(label, {}).setdefault(signer, 0)
        per[label][signer] += 1
    return per


def validate(rows):
    """Refuse to start when the examples cannot support training plus a test. Says exactly what is missing."""
    if not rows:
        raise gc.NotEnoughData("Not enough data: no usable photos: none are saved, or the hand could not be measured in any of them.")
    per = _tally(rows)
    counts = ", ".join(f"{s}: {sum(v.values())}" for s, v in sorted(per.items()))
    short = [f"{s} has {sum(v.values())}" for s, v in sorted(per.items()) if sum(v.values()) < MIN_PER_SIGN]
    if len(per) < MIN_SIGNS:
        raise gc.NotEnoughData(f"Not enough poses: need at least {MIN_SIGNS} different poses, found {len(per)} ({counts}). "
                               f"Each needs {MIN_PER_SIGN} photos.")
    if short:
        raise gc.NotEnoughData(f"Not enough photos: each pose needs at least {MIN_PER_SIGN} usable photos. Short: {'; '.join(short)}. "
                               f"Available: {counts}.")


def plan_folds(rows):
    """Choose how to test. Returns (folds, method, notes); each fold is (train idx, test idx, name).

    Preferred: each signer left out in turn. A signer fold is only usable when the remaining signers still teach
    two or more poses including every pose being tested, and the usable folds together test every pose. Otherwise
    (typical when each person recorded different poses) it falls back to cross-validation over all photos, which is
    optimistic because the same person is in training and test, and the notes say why.
    """
    y = np.array([r[0] for r in rows])
    who = np.array([r[1] for r in rows])
    labels = sorted(set(y))
    notes, folds = [], []
    if len(set(who)) >= 2:
        for signer in sorted(set(who)):
            train, test = np.flatnonzero(who != signer), np.flatnonzero(who == signer)
            missing = sorted(set(y[test]) - set(y[train]))
            if len(set(y[train])) < 2:
                notes.append(f"signer {signer} not held out: the others taught only {len(set(y[train]))} pose")
            elif missing:
                notes.append(f"signer {signer} not held out: nobody else taught {', '.join(missing)}")
            else:
                folds.append((train, test, f"signer-{signer}"))
        if folds and set(y[np.concatenate([f[1] for f in folds])]) == set(labels):
            return folds, "each signer left out in turn", notes
        notes.append("leaving signers out cannot test every pose")
    smallest = int(min(np.bincount([labels.index(v) for v in y])))
    n = min(5, smallest)
    if n < 2:
        raise gc.NotEnoughData("Cannot test: a pose has fewer than 2 usable photos. "
                               + ", ".join(f"{s}: {int((y == s).sum())}" for s in labels))
    folds = [(a, b, f"fold-{i + 1}") for i, (a, b) in enumerate(StratifiedKFold(n, shuffle=True, random_state=0).split(np.zeros(len(y)), y))]
    who_note = "one signer" if len(set(who)) == 1 else "photos from several signers mixed"
    return folds, f"cross-validation over all photos ({who_note}; the same person is in training and test, so results are optimistic)", notes


def evaluate(rows):
    """rows: [(sign, signer, features)]. Never returns an empty test: it either tests or raises NotEnoughData."""
    validate(rows)
    labels = sorted({r[0] for r in rows})
    X = np.array([r[2] for r in rows])
    y = np.array([r[0] for r in rows])
    folds, method, notes = plan_folds(rows)
    truth, top, shown, where = [], [], [], []
    for train, test, name in folds:
        model = fit(X[train], y[train])
        for i in test:
            z = model["scaler"].transform(X[i:i + 1])
            top.append(str(model["svm"].predict(z)[0]))
            shown.append(gc.predict(model, X[i], 0.6)["label"])
            truth.append(y[i])
            where.append(name)
    if not truth:  # defensive: plan_folds guarantees tests, but never let sklearn fail with an empty array
        raise gc.NotEnoughData("The evaluation would have no test photos, so no result was produced.")
    truth, top, shown, where = map(np.array, (truth, top, shown, where))
    p, r, f1, n = precision_recall_fscore_support(truth, top, labels=labels, zero_division=0)
    accepted = shown != gc.UNKNOWN
    wrong = total = None
    if len(labels) >= 3:  # leave a whole sign out: it must come back as Unknown
        wrong = total = 0
        for sign in labels:
            m = fit(X[y != sign], y[y != sign])
            got = [gc.predict(m, x, 0.6)["label"] for x in X[y == sign]]
            wrong += sum(g != gc.UNKNOWN for g in got)
            total += len(got)
    return {"method": method, "notes": notes, "clips": len(truth), "accuracy": float((top == truth).mean()), "macro_f1": float(f1.mean()),
            "per_class": {s: {"precision": float(p[i]), "recall": float(r[i]), "f1": float(f1[i]), "clips": int(n[i])}
                          for i, s in enumerate(labels)},
            "confusion": confusion_matrix(truth, top, labels=labels).tolist(), "labels": labels,
            "by_group": {g: [int((top[where == g] == truth[where == g]).sum()), int((where == g).sum())] for g in sorted(set(where))},
            "accepted": int(accepted.sum()), "accepted_correct": int((shown == truth).sum()),
            "untrained": {"left-out sign": [wrong, total] if total else None}}


def fit(X, y):
    model = gc.train(np.asarray(X), np.asarray(y))
    model["kind"] = KIND
    return model


def build_candidate(progress=print):
    access.require_owner()
    rows = [(label, signer, features(marks)) for label, signer, marks in load_examples()]
    rows = [r for r in rows if r[2] is not None]
    validate(rows)
    per = {k: sum(v.values()) for k, v in _tally(rows).items()}
    progress(f"{len(rows)} photos, {len(per)} signs, {len({r[1] for r in rows})} signer(s). Testing...")
    result = evaluate(rows)
    progress("Training the candidate on all photos...")
    model = fit([r[2] for r in rows], [r[0] for r in rows])
    stamp = datetime.now()
    name = f"static-{stamp:%Y%m%d-%H%M%S}"
    CANDIDATES.mkdir(parents=True, exist_ok=True)
    gc.save(model, CANDIDATES / f"{name}.joblib")
    report = {"id": name, "created": f"{stamp:%Y-%m-%d %H:%M:%S}", "threshold": 0.6, "limit": model["limit"],
              "clips": len(rows), "signs": sorted(per), "your_examples": counts(), "evaluation": result}
    (CANDIDATES / f"{name}.json").write_text(json.dumps(report, indent=1))
    return name


def candidates():
    return [(p.stem, json.loads(p.read_text())) for p in sorted(CANDIDATES.glob("*.json"), reverse=True)
            if p.with_suffix(".joblib").exists()]


def usable(model):
    return (isinstance(model, dict) and model.get("kind") == KIND and model["scaler"].n_features_in_ == FEATURES
            and len(model["labels"]) >= MIN_SIGNS)


def promote(candidate_id):
    access.require_owner()
    model = joblib.load(CANDIDATES / f"{candidate_id}.joblib")
    if not usable(model):
        raise ValueError("this is not a still-photo model with the current feature layout")
    gc.save(model, MODEL)
    PROMOTED.write_text(json.dumps({"candidate": candidate_id, "promoted": f"{datetime.now():%Y-%m-%d %H:%M:%S}"}))
    return MODEL


def promoted():
    try:
        note = json.loads(PROMOTED.read_text())
        return note["candidate"], json.loads((CANDIDATES / f"{note['candidate']}.json").read_text())
    except Exception:
        return None


def load():
    """The promoted still-photo model, or None. Unreadable or wrong-kind files are ignored."""
    try:
        model = joblib.load(MODEL) if MODEL.exists() else None
        return model if usable(model) else None
    except Exception:
        return None


def recognise(model, marks):
    """{label, confidence, reason, meaning} for one photo's landmarks, same 0.6 threshold and mismatch check."""
    f = features(marks)
    if f is None:
        return {"label": gc.UNKNOWN, "confidence": 0.0, "reason": "no hand found", "meaning": ""}
    result = gc.predict(model, f, 0.6)
    result["meaning"] = get_meanings().get(result["label"], "")
    return result
