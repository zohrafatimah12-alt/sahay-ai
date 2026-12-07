"""Held-out 80/20 test, threshold trade-off, and rejection of signs the model never saw.

Run:  python -m utils.holdout
"""
import json

import numpy as np
from sklearn.model_selection import train_test_split

from config import settings
from modules.signconnect import gesture_classifier as gc
from modules.signconnect.dataset import load_samples


def main():
    X, y, _ = load_samples(("include",))
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=.2, stratify=y, random_state=0)
    model = gc.train(Xtr, ytr)
    raw = model["svm"].predict(model["scaler"].transform(Xte))
    out = {"train": len(ytr), "test": len(yte), "raw_accuracy": float((raw == yte).mean()),
           "per_sign": {c: f"{int((raw[yte == c] == c).sum())}/{int((yte == c).sum())}" for c in sorted(set(yte))},
           "thresholds": {}, "unseen_sign_rejected": {}}
    for t in (0.3, 0.45, 0.6):
        got = np.array([gc.predict(model, x, t)["label"] for x in Xte])
        acc = got != gc.UNKNOWN
        out["thresholds"][t] = {"accepted": int(acc.sum()), "correct": int((got == yte).sum())}
    rejected = total = 0
    for c in sorted(set(y)):  # leave one whole sign out; it should come back as Unknown
        m = gc.train(X[y != c], y[y != c])
        n = sum(gc.predict(m, x, 0.6)["label"] == gc.UNKNOWN for x in X[y == c])
        out["unseen_sign_rejected"][c] = f"{n}/{int((y == c).sum())}"
        rejected, total = rejected + n, total + int((y == c).sum())
    out["unseen_rejection_rate"] = rejected / total
    (settings.ROOT / "models" / "holdout.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out))


if __name__ == "__main__":
    main()
