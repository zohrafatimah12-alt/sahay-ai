"""Examples you record yourself: saved as hand landmarks (numbers, never video) with a sign label and a signer ID.

datasets/my_landmarks/<signer ID>/<sign>/<id>.npy holds the landmarks exactly as the recogniser sees them
(after mirroring and tracking). Features are computed from them at training time by the same code as recognition.
"""
import re
import shutil
import uuid

import numpy as np

from config import settings
from modules.signconnect.dataset import sequence_features
from services import access

SIGNER_RE = re.compile(r"[A-Za-z0-9_-]{1,20}")
ROOT = settings.ROOT / "datasets" / "my_landmarks"


def valid_signer(signer):
    return bool(SIGNER_RE.fullmatch(signer or ""))


def save_example(signer, label, marks):
    """Save one confirmed example. Refuses unknown signs, bad IDs and recordings with too little tracking."""
    access.require_owner()
    if label not in settings.SIGNS:
        raise ValueError("choose one of the nine supported signs")
    if not valid_signer(signer):
        raise ValueError("signer ID: 1-20 letters, digits, - or _ (use a code, not a name)")
    marks = np.asarray(marks, np.float32)
    if sequence_features(marks) is None:
        raise ValueError("hands were not tracked well enough in this recording")
    folder = ROOT / signer / label
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}.npy"
    np.save(path, marks)
    return path


def counts():
    """{signer: {sign: number of examples}}"""
    out = {}
    for f in sorted(ROOT.glob("*/*/*.npy")):
        out.setdefault(f.parent.parent.name, {}).setdefault(f.parent.name, 0)
        out[f.parent.parent.name][f.parent.name] += 1
    return out


def delete_signer(signer):
    access.require_owner()
    if valid_signer(signer) and (ROOT / signer).is_dir():
        shutil.rmtree(ROOT / signer)


def load_clips():
    """[(sign, signer, landmarks)] for training."""
    return [(f.parent.name, f.parent.parent.name, np.load(f)) for f in sorted(ROOT.glob("*/*/*.npy"))
            if f.parent.name in settings.SIGNS]
