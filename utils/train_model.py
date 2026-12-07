"""Train ONE nine-sign classifier and report how it does on people/recording groups it did not see.

Run:   python -m utils.train_model              build a CANDIDATE model and its report (nothing is replaced)
       python -m utils.train_model --promote    the same, then make the candidate the model the app uses
       python -m utils.train_model --comparison original vs new vs augmented; rewrites docs/MODEL_REPORT.md only
Reads: datasets/include/*.zip (INCLUDE, AI4Bharat, CC BY 4.0)
       datasets/my_videos/<signer code>/<sign name>/*.mp4|mov|webm   (your own, labelled by you)
       datasets/my_landmarks/<signer ID>/<sign>/*.npy                (saved by the Teach tab)
Writes: models/candidates/<id>.joblib and <id>.json. Promoting backs up the model it replaces.
The original model, models/sign_classifier.joblib, is only read.
"""
import argparse
import hashlib
import json
import re
import shutil
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

import numpy as np
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

from config import settings
from modules.signconnect import gesture_classifier as gc
from modules.signconnect.camera import video_frames
from modules.signconnect import teach
from modules.signconnect.dataset import sequence_features, sequence_features_v1
from modules.signconnect.hand_tracking import HandTracker
from services import access

GROUPS = json.loads((Path(__file__).parent / "include_groups.json").read_text())
CACHE = settings.ROOT / "datasets" / "cache"
THRESHOLD = 0.6  # same as the app's default
COPIES = 3       # augmented copies per clip in the comparison run only (rejected: see below)
# Augmented training is measured and reported but NOT saved: it nearly doubled false acceptances of
# untrained signs, probably because near-copies make the confidence estimate over-confident.


def augment(seq, rng):
    """Changes that keep the sign's meaning. No mirroring, no reversing, no cropping of the movement."""
    out = seq.copy()
    present = out.any(axis=(2, 3))
    angle = np.radians(rng.uniform(-7, 7))  # camera or body tilt, rotated in 16:9 picture units
    c, s = np.cos(angle), np.sin(angle)
    x, y = out[..., 0] * 16 - 8, out[..., 1] * 9 - 4.5
    out[..., 0], out[..., 1] = (c * x - s * y + 8) / 16, (s * x + c * y + 4.5) / 9
    out += rng.normal(0, .003, out.shape).astype(np.float32)  # tracking jitter
    out[~present] = 0
    warp = np.linspace(0, 1, len(out)) ** rng.uniform(.8, 1.25)  # signing speed changes within the clip
    out = out[np.round(warp * (len(out) - 1)).astype(int)]
    for hand in (0, 1):  # one short tracking dropout
        at = rng.integers(0, len(out) - 2)
        out[at:at + rng.integers(0, 3), hand] = 0
    return out


def landmarks_of(path, tracker):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:24]
    cached = CACHE / f"{digest}.npy"
    if cached.exists():
        return np.load(cached)
    frames = video_frames(path)
    if len(frames) < 4:
        return None
    marks = np.array([tracker.landmarks(f) for f in frames])
    CACHE.mkdir(parents=True, exist_ok=True)
    np.save(cached, marks)
    return marks


def include_clips():
    """[(sign, group, landmarks)]; also keeps one reference clip per sign for video replies."""
    cache = CACHE / "include_landmarks.npz"
    marks = dict(np.load(cache)) if cache.exists() else {}
    if not marks:
        tracker = HandTracker()
        with tempfile.TemporaryDirectory() as tmp:
            for zpath in sorted(settings.INCLUDE_DIR.glob("*.zip")):
                with zipfile.ZipFile(zpath) as z:
                    for name in z.namelist():
                        p = Path(name)
                        if p.suffix.lower() != ".mov":
                            continue
                        label = re.sub(r"^\d+\.\s*", "", p.parent.name)
                        clip = Path(tmp) / "clip.mov"
                        clip.write_bytes(z.read(name))
                        marks[f"{label}/{p.stem}"] = np.array([tracker.landmarks(f) for f in video_frames(clip)])
                        if not (settings.VIDEOS / f"{label}.mov").exists():
                            settings.VIDEOS.mkdir(parents=True, exist_ok=True)
                            shutil.copy(clip, settings.VIDEOS / f"{label}.mov")
        tracker.close()
        if marks:
            CACHE.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(cache, **marks)
    return [(key.split("/")[0], GROUPS.get(key, "include-other"), m) for key, m in sorted(marks.items())]


def my_clips():
    """Your own videos. The folder names are the labels; nothing is labelled automatically."""
    out, tracker = [], None
    for path in sorted(settings.MY_VIDEOS.glob("*/*/*")):
        if path.suffix.lower() not in (".mp4", ".mov", ".webm"):
            continue
        signer, label = path.parent.parent.name, path.parent.name
        if label not in settings.SIGNS:
            raise SystemExit(f"Unknown sign folder {label!r}. Use exactly one of: {', '.join(settings.SIGNS)}")
        tracker = tracker or HandTracker()
        marks = landmarks_of(path, tracker)
        if marks is None or sequence_features(marks) is None:
            print("skipped (hands not tracked well enough):", path)
            continue
        out.append((label, f"signer-{signer}", marks))
    return out + [(label, f"signer-{signer}", marks) for label, signer, marks in teach.load_clips()]


def fit(clips, copies=0, features=sequence_features, seed=0):
    rng = np.random.default_rng(seed)
    X, y = [], []
    for label, _, marks in clips:
        for i in range(copies + 1):
            f = features(augment(marks, rng) if i else marks)
            if f is not None:
                X.append(f)
                y.append(label)
    model = gc.train(np.array(X), np.array(y))
    if copies:  # copies sit next to their source, so set the distance limit from real clips only
        real = [(label, features(m)) for label, _, m in clips]
        real = np.array([f for _, f in real if f is not None])
        model["limit"] = gc.train(real, np.array([label for label, _, m in clips if features(m) is not None]))["limit"]
    return model


def judge(model, f):
    """(top guess, what the app would show)"""
    if f is None:
        return gc.UNKNOWN, gc.UNKNOWN
    top = model["labels"][int(model["svm"].predict_proba(model["scaler"].transform(f[None]))[0].argmax())]
    return str(top), gc.predict(model, f, THRESHOLD)["label"]


def validate(clips):
    """Refuse to start when the clips cannot support training plus a test, and say exactly what is missing."""
    if not clips:
        raise gc.NotEnoughData("No usable clips were found (no dataset clips and no taught examples).")
    have = {s: sum(c[0] == s for c in clips) for s in settings.SIGNS}
    missing = [s for s, n in have.items() if n == 0]
    if missing:
        raise gc.NotEnoughData(f"No clips for: {', '.join(missing)}. Available per sign: "
                               + ", ".join(f"{s} {n}" for s, n in have.items() if n)
                               + f". Put the INCLUDE zips in {settings.INCLUDE_DIR} or teach those signs.")
    groups = sorted({g for _, g, _ in clips})
    if len(groups) < 2:
        raise gc.NotEnoughData(f"Only one recording group/signer ({groups[0]}), so there is nothing to hold out for a test. "
                               f"Clips per sign: " + ", ".join(f"{s} {n}" for s, n in have.items()) + ".")


def evaluate(clips, copies, features):
    """Leave one recording group (or signer) out at a time."""
    validate(clips)
    truth, top, shown, where = [], [], [], []
    for group in sorted({g for _, g, _ in clips}):
        train = [c for c in clips if c[1] != group]
        if len({c[0] for c in train}) < 2:
            continue  # nothing to learn from without this group; skipped here, refused below if nothing is tested
        model = fit(train, copies, features)
        for label, g, marks in clips:
            if g == group:
                t, s = judge(model, features(marks))
                truth.append(label)
                top.append(t)
                shown.append(s)
                where.append(g)
    if not truth:
        raise gc.NotEnoughData("Every held-out test would leave fewer than two signs to train on, so nothing could be tested. "
                               "Clips per sign: " + ", ".join(f"{s} {sum(c[0] == s for c in clips)}" for s in settings.SIGNS) + ".")
    truth, top, shown, where = np.array(truth), np.array(top), np.array(shown), np.array(where)
    p, r, f1, n = precision_recall_fscore_support(truth, top, labels=settings.SIGNS, zero_division=0)
    accepted = shown != gc.UNKNOWN
    return {"clips": len(truth), "accuracy": float((top == truth).mean()), "macro_f1": float(f1.mean()),
            "by_group": {g: [int((top[where == g] == truth[where == g]).sum()), int((where == g).sum())]
                         for g in sorted(set(where))},
            "per_class": {s: {"precision": float(p[i]), "recall": float(r[i]), "f1": float(f1[i]), "clips": int(n[i]),
                              "accepted_correct": int(((truth == s) & (shown == s)).sum()),
                              "accepted_wrong_as_this": int(((truth != s) & (shown == s)).sum())}
                          for i, s in enumerate(settings.SIGNS)},
            "confusion": confusion_matrix(truth, top, labels=list(settings.SIGNS) + [gc.UNKNOWN])[:-1].tolist(),
            "accepted": int(accepted.sum()), "accepted_correct": int((shown == truth).sum())}


def untrained(clips, copies, features):
    """False acceptances for gestures the model was never taught."""
    out = {}
    wrong = total = 0
    for sign in settings.SIGNS:  # leave a whole sign out
        model = fit([c for c in clips if c[0] != sign], copies, features)
        got = [judge(model, features(m))[1] for label, _, m in clips if label == sign]
        wrong += sum(g != gc.UNKNOWN for g in got)
        total += len(got)
    out["left-out sign"] = [wrong, total]
    model = fit(clips, copies, features)
    rng = np.random.default_rng(5)
    made_up = {"played backwards": lambda m: m[::-1].copy(),
               "upper and lower halves of two different signs": None,
               "frames in random order": lambda m: m[rng.permutation(len(m))]}
    for name, change in made_up.items():
        got = []
        for i, (label, _, m) in enumerate(clips):
            if change is None:
                other = clips[(i + 37) % len(clips)][2]
                half = min(len(m), len(other)) // 2
                seq = np.concatenate([m[:half], other[-half:]])
            else:
                seq = change(m)
            got.append(judge(model, features(seq))[1])
        out[name] = [sum(g != gc.UNKNOWN for g in got), len(got)]
    return out


def markdown(report):
    names = list(settings.SIGNS)
    lines = ["# SignConnect model report (generated by `python -m utils.train_model`)", "",
             "Test method: train on all recording groups but one, test on that one, for every group. INCLUDE publishes",
             "no signer IDs here; groups were assigned by clothing and background, so treat them as probably, not",
             "certainly, different people. Nothing here is webcam testing. Feature and augmentation choices were",
             "made while looking at these same folds, so the numbers are likely optimistic.", "",
             "| | Original model method | New model |", "|---|---|---|"]
    o, n, a_ = report["original"], report["new"], report["new_with_augmentation"]
    lines[-2:] = ["| | Original model method | New model (saved) | New + augmentation (not saved) |", "|---|---|---|---|"]
    lines += [f"| Overall accuracy (top guess) | {o['accuracy']:.1%} | {n['accuracy']:.1%} | {a_['accuracy']:.1%} |",
              f"| Macro F1 | {o['macro_f1']:.2f} | {n['macro_f1']:.2f} | {a_['macro_f1']:.2f} |",
              f"| Accepted at 0.6 confidence | {o['accepted']}/{o['clips']} | {n['accepted']}/{n['clips']} | {a_['accepted']}/{a_['clips']} |",
              f"| ...of which correct | {o['accepted_correct']}/{o['accepted']} | {n['accepted_correct']}/{n['accepted']} | {a_['accepted_correct']}/{a_['accepted']} |"]
    for key in o["untrained"]:
        cells = " | ".join(f"{r['untrained'][key][0]}/{r['untrained'][key][1]}" for r in (o, n, a_))
        lines.append(f"| False acceptances: {key} | {cells} |")
    for tag, title in (("new", "New model"), ("original", "Original model method")):
        r = report[tag]
        lines += ["", f"## {title}: per sign", "", "| Sign | Precision | Recall | F1 | Clips | Accepted correct | Others accepted as this |",
                  "|---|---|---|---|---|---|---|"]
        lines += [f"| {s} | {v['precision']:.2f} | {v['recall']:.2f} | {v['f1']:.2f} | {v['clips']} | "
                  f"{v['accepted_correct']} | {v['accepted_wrong_as_this']} |" for s, v in r["per_class"].items()]
        lines += ["", f"## {title}: confusion matrix (rows = true sign, columns = top guess)", "",
                  "| | " + " | ".join(f"{i + 1}" for i in range(len(names))) + " | none |",
                  "|---" * (len(names) + 2) + "|"]
        lines += [f"| {i + 1}. {s} | " + " | ".join(map(str, r["confusion"][i])) + " |" for i, s in enumerate(names)]
    return "\n".join(lines) + "\n"


def load_clips():
    clips = include_clips() + my_clips()
    validate(clips)
    return clips


def build_candidate(progress=print):
    """Train on every clip with the recognition feature code, test leaving each group or signer out,
    and save the result as a candidate. The model the app uses is not touched."""
    access.require_owner()
    clips = load_clips()
    progress(f"{len(clips)} clips from {len({g for _, g, _ in clips})} groups or signers. Testing with each one left out...")
    result = evaluate(clips, 0, sequence_features)
    progress("Testing signs the model was never taught...")
    result["untrained"] = untrained(clips, 0, sequence_features)
    progress("Training the candidate on all clips...")
    model = fit(clips)
    stamp = datetime.now()
    name = f"candidate-{stamp:%Y%m%d-%H%M%S}"
    gc.CANDIDATES.mkdir(parents=True, exist_ok=True)
    gc.save(model, gc.CANDIDATES / f"{name}.joblib")
    mine = teach.counts()
    report = {"id": name, "created": f"{stamp:%Y-%m-%d %H:%M:%S}", "threshold": THRESHOLD, "limit": model["limit"],
              "clips": len(clips), "groups": sorted({g for _, g, _ in clips}),
              "your_examples": mine, "evaluation": result}
    (gc.CANDIDATES / f"{name}.json").write_text(json.dumps(report, indent=1))
    return name


def comparison():
    """The original-vs-new-vs-augmented study behind docs/MODEL_REPORT.md. Saves no model."""
    clips = load_clips()
    report = {"groups": sorted({g for _, g, _ in clips}), "augmented_copies": 0, "threshold": THRESHOLD}
    for tag, copies, features in (("original", 0, sequence_features_v1), ("new", 0, sequence_features),
                                  ("new_with_augmentation", COPIES, sequence_features)):
        report[tag] = evaluate(clips, copies, features)
        report[tag]["untrained"] = untrained(clips, copies, features)
        r = report[tag]
        print(tag, f"accuracy {r['accuracy']:.3f} f1 {r['macro_f1']:.3f} accepted {r['accepted_correct']}/{r['accepted']}",
              r["untrained"], flush=True)
    report["limit"] = fit(clips)["limit"]
    (settings.ROOT / "models" / "report_v2.json").write_text(json.dumps(report, indent=1))
    (settings.ROOT / "docs" / "MODEL_REPORT.md").write_text(markdown(report))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--promote", action="store_true", help="make the new candidate the model the app uses")
    parser.add_argument("--comparison", action="store_true", help="rewrite docs/MODEL_REPORT.md; saves no model")
    args = parser.parse_args()
    if args.comparison:
        return comparison()
    try:
        name = build_candidate()
    except gc.NotEnoughData as e:
        raise SystemExit(f"Not trained: {e}")
    print("candidate:", gc.CANDIDATES / f"{name}.joblib")
    if args.promote:
        print("promoted to", gc.promote(name), "(the previous model was kept under a dated name)")
    else:
        print("Read", gc.CANDIDATES / f"{name}.json", "then promote it in the Teach tab, or run this with --promote.")


if __name__ == "__main__":
    main()
