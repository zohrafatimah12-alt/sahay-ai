import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from streamlit.testing.v1 import AppTest

from config import settings
from modules.alerts import notification_manager as nm
from modules.caregiver import requests as req
from modules.caregiver.dashboard import summary
from modules.homeguard.detection import detect, parse_result
from modules.homeguard.hazard_assessment import assess
from modules.homeguard.image_processing import annotate
from modules.homeguard.safety_report import build_report, compare, to_markdown
from modules.signconnect import gesture_classifier as gc
from modules.signconnect.camera import video_frames
from modules.signconnect.dataset import sequence_features
from services import database as db
from services.report_service import load_reports, save_report

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DB_PATH", tmp_path / "t.db")


def hand_seq(seed=0, shift=0.0, frames=20):
    s = np.zeros((frames, 2, 21, 3), np.float32)
    s[:, 0] = np.random.default_rng(seed).random((21, 3)) * .2 + .3 + shift
    return s


def test_features_shape_and_position_invariance():
    a, b = sequence_features(hand_seq()), sequence_features(hand_seq(shift=.2))
    assert a.shape == (16 * 2 * 66 + 16 * 9,)
    assert np.allclose(a, b, atol=1e-4)


def test_features_reject_missing_hands():
    assert sequence_features(np.zeros((20, 2, 21, 3))) is None
    assert sequence_features([]) is None


def synthetic_model():
    # synthetic numbers only: tests the code path, says nothing about ISL accuracy
    rng = np.random.default_rng(1)
    X = np.vstack([rng.normal(m, .1, (20, 8)) for m in (0, 3)]).astype(np.float32)
    return gc.train(X, np.array(["a"] * 20 + ["b"] * 20))


def test_classifier_known_unknown_threshold():
    m = synthetic_model()
    assert gc.predict(m, np.full(8, 3.0), 0.5)["label"] == "b"
    assert gc.predict(m, np.full(8, 40.0))["label"] == gc.UNKNOWN
    assert gc.predict(m, np.full(8, 3.0), 1.01)["label"] == gc.UNKNOWN
    assert gc.predict(m, None)["label"] == gc.UNKNOWN


def test_smoothing():
    h, ok = gc.smooth([], "a")
    assert not ok
    assert gc.smooth(h, "a")[1] and not gc.smooth(h, "b")[1]


def det(label, conf=.9, box=(.4, .6, .6, .9)):
    return {"label": label, "confidence": conf, "box": list(box)}


PATH = [.25, .5, .75, 1]


def test_hazard_rules():
    r = assess([det("backpack"), det("chair", .3), det("tv"), det("bottle", box=(0, 0, .1, .1))], PATH)
    assert [f["status"] for f in r["findings"]] == ["potential hazard", "uncertain", "detected object", "detected object"]
    assert assess([det("backpack")])["findings"][0]["status"] == "detected object"


def test_item_on_furniture_is_not_flagged():
    table = det("dining table", box=(.2, .5, .8, 1))
    laptop = det("laptop", box=(.4, .5, .6, .65))
    assert assess([table, laptop], PATH)["findings"][1]["status"] == "uncertain"
    assert assess([table, det("backpack", box=(.4, .7, .6, .95))], PATH)["findings"][1]["status"] == "potential hazard"


def test_report_comparison_and_annotation():
    before = build_report(assess([det("backpack")], PATH))
    after = build_report(assess([], PATH))
    assert "backpack" in to_markdown(before, "t")
    assert compare(before, after) == {"before": 1, "after": 0, "no_longer_flagged": {"backpack": 1}, "newly_flagged": {}}
    img = Image.new("RGB", (200, 200))
    assert annotate(img, assess([det("backpack")], PATH)["findings"], PATH).getbbox()


def test_detection_output_parsing():
    class Box:
        xyxy, cls, conf = [[10, 20, 50, 80]], [0], [0.5]

    class Result:
        orig_shape, names, boxes = (100, 100), {0: "chair"}, [Box()]

    assert parse_result(Result()) == [{"label": "chair", "confidence": .5, "box": [.1, .2, .5, .8]}]


def test_real_yolo_on_blank_image():
    assert detect(Image.new("RGB", (320, 320), "gray")) == []


def test_database_sharing_and_delete():
    rid = save_report("r", build_report(assess([], PATH)))
    db.set_shared(rid, True)
    db.acknowledge("reports", rid)
    assert load_reports()[0]["ack_at"]
    db.set_shared(rid, False)
    assert not load_reports()[0]["ack_at"]
    db.delete("reports")
    assert load_reports() == []
    with pytest.raises(ValueError):
        db.rows("settings; drop")


def test_notifications():
    a = nm.simulate("doorbell")
    assert len(nm.pending()) == 1
    db.acknowledge("alerts", a)
    assert nm.pending() == []
    db.set_setting("enabled_events", [])
    assert nm.simulate("alarm") is None


def test_caregiver_requests():
    rid = req.create_request(req.KINDS[0], " hi ")
    assert summary()["open_requests"] == 1
    req.acknowledge(rid)
    assert summary()["open_requests"] == 0
    with pytest.raises(ValueError):
        req.create_request("nope")


@pytest.mark.parametrize("page", ["home", "presentation", "dashboard", "signconnect", "homeguard", "alerts", "contacts", "sos", "caregiver", "reports", "settings"])
def test_page_renders(page):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    at.switch_page(f"views/{page}.py").run()
    assert not at.exception, [e.value for e in at.exception]


def test_trained_model_on_reference_clip():
    # sanity check of the video pipeline; this clip was in training, so it is not an accuracy test
    clip = settings.VIDEOS / "Alright.mov"
    if not (clip.exists() and settings.SIGN_MODEL.exists()):
        pytest.skip("sign model not trained")
    from modules.signconnect.camera import video_frames
    from modules.signconnect.hand_tracking import HandTracker
    tracker = HandTracker()
    feats = sequence_features([tracker.landmarks(f) for f in video_frames(clip)])
    tracker.close()
    assert gc.predict(gc.load(), feats)["label"] == "Alright"


def test_diagnostics_flags_a_still_single_hand():
    from modules.signconnect.dataset import diagnostics
    info = diagnostics(hand_seq())
    assert info["wrist_travel"] == 0 and len(info["warnings"]) >= 2


def test_diagnostics_reports_hands_missing_at_start():
    from modules.signconnect.dataset import diagnostics
    seq = hand_seq()
    seq[:8] = 0
    info = diagnostics(seq)
    assert info["left_timeline"] == "." * 8 + "#" * 12
    assert "not visible at the start" in info["warnings"][0]
    assert not any("Too little movement" in w for w in info["warnings"])


def test_far_input_gives_same_scores_and_breakdown_sums_to_one():
    m = synthetic_model()
    a, b = gc.predict(m, np.full(8, 400.0)), gc.predict(m, np.full(8, -900.0))
    assert a["label"] == b["label"] == gc.UNKNOWN
    assert a["confidence"] == pytest.approx(b["confidence"])
    big = gc.train(np.random.default_rng(0).random((10, 132)), np.array(["a", "b"] * 5))
    same = gc.mismatch_breakdown(big, big["scaler"].mean_.astype(np.float32))
    assert set(same["per_value"]) == {"hand shape and orientation", "wrist movement", "hand presence"}


def test_still_hands_warning():
    from modules.signconnect.dataset import diagnostics
    info = diagnostics(hand_seq())
    assert "stayed still" in info["warnings"][0]
    assert info["wrist_heights"]["right_slot"] == [None] * 5


def test_frame_quality_and_zip():
    import io, zipfile
    from modules.signconnect.quality import frame_quality, recording_zip, warnings_for
    frames = [np.full((36, 64, 3), 20, np.uint8)] * 4
    rows = frame_quality(frames, hand_seq(frames=4))
    assert rows[0]["hands"] == 1 and rows[0]["right_x"] is None and rows[0]["brightness"] == 20
    assert any("dark" in w for w in warnings_for(rows))
    assert any("No hand" in w for w in warnings_for(frame_quality(frames, np.zeros((4, 2, 21, 3)))))
    names = zipfile.ZipFile(io.BytesIO(recording_zip(frames, rows))).namelist()
    assert len(names) == 5 and "quality.json" in names


class _Tracker:
    def track(self, frames):
        return [self.landmarks(f) for f in frames]

    def landmarks(self, frame):
        return hand_seq(frames=1)[0] * (1 if frame[0, 0, 0] else 0)


def _export(**info):
    import json
    from modules.signconnect.export import landmark_export
    frame = np.zeros((36, 64, 3), np.uint8)
    frame[:, -1] = 255  # reaches column 0 only when mirrored
    blank = np.zeros_like(frame)
    text = landmark_export([blank] + [frame] * 7, _Tracker(), {"mirrored": True, **info},
                           [{"frame": 1, "brightness": 3, "thumbnail": "SECRET"}], switch_now=False)
    return text, json.loads(text)


def test_landmark_export_structure():
    _, data = _export(wrist_travel=1.0)
    assert [f["frame"] for f in data["frames"]] == list(range(1, 9))
    assert data["frames"][0]["left_slot"] is None and data["frames"][0]["right_slot"] is None
    assert np.array(data["frames"][1]["left_slot"]).shape == (21, 3)
    assert len(data["features"]) == 2256 and len(data["frames_used_for_time_steps"]) == 16
    assert data["frames_used_for_time_steps"][0] == 2 and data["frames_used_for_time_steps"][-1] == 8
    assert data["left_hand_switch_at_capture"] and not data["left_hand_switch_at_export"]
    assert data["diagnostics"] == {"wrist_travel": 1.0}


def test_landmark_export_excludes_images_and_identity(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    text, data = _export(name="SECRET", image="SECRET", user="SECRET")
    assert "SECRET" not in text and "base64" not in text and "data:image" not in text
    assert set(data) == {"notice", "left_hand_switch_at_capture", "left_hand_switch_at_export",
                         "frames_mirrored_before_detection", "layout", "frames", "frames_used_for_time_steps",
                         "features", "scaled_model_input", "recomputed_mismatch_score", "diagnostics",
                         "frame_quality"}
    assert list(tmp_path.iterdir()) == []  # nothing written to disk


def test_signconnect_says_when_no_capture_is_in_memory():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    at.switch_page("views/signconnect.py").run()
    assert any("No capture is in memory" in c.value for c in at.caption)
    assert not any("export" in c.label for c in at.checkbox)


def test_aspect_correction():
    from modules.signconnect.hand_tracking import aspect_factor
    assert aspect_factor(np.zeros((360, 640, 3))) == pytest.approx(1)
    assert aspect_factor(np.zeros((480, 640, 3))) == pytest.approx(.75)


def test_no_pages_folder():
    # a folder named pages/ makes direct links bypass app.py (no theme, wrong sidebar)
    assert not (ROOT / "pages").exists()
    assert all((ROOT / "views" / f"{n}.py").exists() for n in ("home", "dashboard", "signconnect", "settings"))


def signing_seq(rest=5, move=18):
    """Both hands rest, rise, come back down and rest."""
    lift = np.concatenate([np.zeros(rest), np.sin(np.linspace(0, np.pi, move)), np.zeros(rest)])
    seq = np.zeros((len(lift), 2, 21, 3), np.float32)
    for t, up in enumerate(lift):
        for h in range(2):
            seq[t, h] = np.linspace(0, .1, 63).reshape(21, 3) + (.35 + .3 * h)
            seq[t, h, :, 1] += .3 - .3 * up
    return seq


def test_resting_time_does_not_change_features():
    seq = signing_seq()
    longer = np.concatenate([np.repeat(seq[:1], 9, 0), seq, np.repeat(seq[-1:], 14, 0)])
    assert np.allclose(sequence_features(seq), sequence_features(longer), atol=.05)


def test_short_gaps_are_filled_and_long_or_implausible_ones_are_not():
    from modules.signconnect import temporal
    seq = signing_seq()
    gappy = seq.copy()
    gappy[10:12, 0] = 0          # two frames: filled
    gappy[15:22, 1] = 0          # seven frames: left empty
    out = temporal.fill_gaps(gappy)
    assert out[10:12, 0].any(axis=(1, 2)).all() and not out[15:22, 1].any()
    assert np.allclose(out[10, 0], seq[10, 0], atol=.03)
    jump = np.zeros((3, 2, 21, 3), np.float32)
    jump[0, 0] = seq[0, 0]
    jump[2, 0] = seq[0, 0] + .6  # too far to trust
    assert not temporal.fill_gaps(jump)[1].any()


def test_mostly_untracked_recording_gives_no_features():
    seq = signing_seq()
    sparse = np.zeros_like(seq)
    sparse[::4] = seq[::4]
    assert sequence_features(sparse) is None


def test_original_model_still_works_and_cannot_be_overwritten():
    from modules.signconnect.dataset import features_for
    old = gc.load("original")
    if old is None:
        pytest.skip("original model not present")
    assert features_for(old, signing_seq()).size == 2112
    with pytest.raises(ValueError):
        gc.save(old, settings.SIGN_MODEL)


def test_new_model_has_exactly_the_nine_signs():
    model = gc.load("new")
    if model is None:
        pytest.skip("new model not trained")
    assert sorted(map(str, model["labels"])) == sorted(settings.SIGNS)


def test_public_mode_keeps_sessions_apart(monkeypatch):
    from types import SimpleNamespace
    from streamlit.runtime import scriptrunner
    monkeypatch.setattr(settings, "PUBLIC", True)
    paths = []
    for sid in ("a", "b"):
        monkeypatch.setattr(scriptrunner, "get_script_run_ctx", lambda sid=sid: SimpleNamespace(session_id=sid))
        paths.append(db._path())
    assert paths[0] != paths[1] and settings.DB_PATH not in paths


def test_sample_clip_is_analysed_by_the_new_model():
    if not (settings.VIDEOS / "Alright.mov").exists() or gc.load("new") is None:
        pytest.skip("sample clip or model missing")
    at = AppTest.from_file(str(settings.ROOT / "app.py"), default_timeout=120).run()
    at.switch_page("views/signconnect.py").run()
    next(b for b in at.button if b.label == "Analyse this sample").click().run()
    assert not at.exception
    assert any("result-big ok" in h.value and "Alright" in h.value for h in at.get("html"))  # the result card


def test_hand_tracker_interface_used_by_the_page():
    """Every method the page and the export call on the tracker exists, on a real frame."""
    from modules.signconnect.hand_tracking import HandTracker
    clip = settings.VIDEOS / "Alright.mov"
    if not clip.exists():
        pytest.skip("reference clip not present")
    tracker = HandTracker()
    frames = video_frames(clip)[:4]
    try:
        assert callable(tracker.track) and callable(tracker.landmarks) and callable(tracker.close)
        marks = tracker.track(frames)  # raised AttributeError when the tracker object was out of date
        assert len(marks) == len(frames) and all(m.shape == (2, 21, 3) for m in marks)
        assert isinstance(tracker.rescued, bool)
        assert tracker.landmarks(frames[0]).shape == (2, 21, 3)
    finally:
        tracker.close()


def test_page_tracker_cache_is_keyed_by_interface_version():
    source = (settings.ROOT / "views" / "signconnect.py").read_text()
    assert "def _tracker(api)" in source and "_tracker(TRACKER_API)" in source


def test_video_and_webcam_paths_share_one_tracker_call():
    """Uploaded video, link, sample clip and webcam frames all go through process(), which calls tracker().track."""
    source = (settings.ROOT / "views" / "signconnect.py").read_text()
    assert source.count("tracker().track(frames)") == 1
    assert "tracker().landmarks(" in source and source.count("process(read()") >= 2


# ---- Teach a Sign: save, candidate, promote ----

@pytest.fixture
def teach_dirs(tmp_path, monkeypatch):
    """Point every teach/model path at a temporary folder so real data and models are untouched."""
    from modules.signconnect import teach
    monkeypatch.setattr(teach, "ROOT", tmp_path / "my_landmarks")
    monkeypatch.setattr(gc, "CANDIDATES", tmp_path / "candidates")
    monkeypatch.setattr(settings, "SIGN_MODEL_V2", tmp_path / "promoted.joblib")
    monkeypatch.setattr(settings, "ROOT", tmp_path)
    return tmp_path


def test_teach_saves_only_confirmed_valid_examples(teach_dirs):
    from modules.signconnect import teach
    seq = signing_seq()
    path = teach.save_example("s01", "Hello", seq)
    assert path.parent.name == "Hello" and path.parent.parent.name == "s01" and np.load(path).shape == seq.shape
    assert teach.counts() == {"s01": {"Hello": 1}}
    for signer, label in (("../x", "Hello"), ("", "Hello"), ("s01", "Banana"), ("a b", "Hello")):
        with pytest.raises(ValueError):
            teach.save_example(signer, label, seq)
    with pytest.raises(ValueError):
        teach.save_example("s01", "Hello", np.zeros_like(seq))   # no hands tracked
    assert teach.counts() == {"s01": {"Hello": 1}}
    assert [(c[0], c[1]) for c in teach.load_clips()] == [("Hello", "s01")]
    teach.delete_signer("s01")
    assert teach.counts() == {}


def test_candidate_is_separate_and_promotion_backs_up_the_model_in_use(teach_dirs):
    from modules.signconnect import teach
    rng = np.random.default_rng(0)
    X = rng.normal(size=(40, 2256)).astype(np.float32)
    y = np.array([settings.SIGNS[i % 9] for i in range(40)])
    first, second = gc.train(X, y), gc.train(X + .01, y)
    gc.CANDIDATES.mkdir()
    for name, model in (("candidate-a", first), ("candidate-b", second)):
        gc.save(model, gc.CANDIDATES / f"{name}.joblib")
        (gc.CANDIDATES / f"{name}.json").write_text(json.dumps({"id": name, "clips": 40, "evaluation": {}}))
    assert not settings.SIGN_MODEL_V2.exists()                      # a candidate alone changes nothing
    gc.promote("candidate-a")
    live = gc.load("new")
    assert live is not None and gc.promoted()[0] == "candidate-a"
    gc.promote("candidate-b")
    backups = list(teach_dirs.glob("promoted.2*.joblib"))            # the replaced model was kept
    assert len(backups) == 1 and gc.promoted()[0] == "candidate-b"
    bad = gc.train(X[:, :100], y)
    gc.save(bad, gc.CANDIDATES / "candidate-c.joblib")
    with pytest.raises(ValueError):
        gc.promote("candidate-c")                                    # wrong feature layout is refused
    assert gc.promoted()[0] == "candidate-b"


def test_failed_save_and_broken_file_do_not_break_loading(teach_dirs, monkeypatch):
    import joblib
    X = np.random.default_rng(1).normal(size=(20, 2256)).astype(np.float32)
    model = gc.train(X, np.array([settings.SIGNS[i % 9] for i in range(20)]))
    gc.save(model)
    good = settings.SIGN_MODEL_V2.read_bytes()

    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(joblib, "dump", boom)
    with pytest.raises(OSError):
        gc.save(model)
    assert settings.SIGN_MODEL_V2.read_bytes() == good and not list(teach_dirs.glob("*.partial"))
    settings.SIGN_MODEL_V2.write_bytes(b"corrupt")
    assert gc.load() is None or gc.load("new") is None               # a corrupt file is skipped, not raised
    with pytest.raises(ValueError):
        gc.save(model, settings.SIGN_MODEL)                           # the original is protected


def test_candidate_training_uses_recognition_features_and_reports_per_sign(teach_dirs, monkeypatch):
    """Whole build_candidate run on synthetic signs: same feature function, candidate saved, nothing promoted."""
    from modules.signconnect import teach
    from utils import train_model

    def fake_sign(index, jitter):
        seq = signing_seq()
        seq[:, :, :, 0] += .02 * index
        seq[:, :, :, 1] += .01 * jitter
        for t in range(len(seq)):
            seq[t, :, 5:9, 0] += .03 * index * (t % 3)
        return seq

    clips = [(label, f"g{g}", fake_sign(i, g)) for i, label in enumerate(settings.SIGNS) for g in range(3)]
    monkeypatch.setattr(train_model, "include_clips", lambda: clips)
    for i, label in enumerate(settings.SIGNS[:2]):
        teach.save_example("s09", label, fake_sign(i, 4))
    seen = []
    name = train_model.build_candidate(seen.append)
    report = json.loads((gc.CANDIDATES / f"{name}.json").read_text())
    ev = report["evaluation"]
    assert set(ev["per_class"]) == set(settings.SIGNS) and "signer-s09" in ev["by_group"]
    assert report["threshold"] == 0.6 and report["your_examples"] == {"s09": {settings.SIGNS[0]: 1, settings.SIGNS[1]: 1}}
    model = joblib_load(gc.CANDIDATES / f"{name}.joblib")
    assert model["scaler"].n_features_in_ == 2256 and not settings.SIGN_MODEL_V2.exists() and seen


def joblib_load(path):
    import joblib
    return joblib.load(path)


# ---- Still-photo pipeline (separate from the movement model) ----

def pose(kind, seed=0):
    """Synthetic hand landmarks (2, 21, 3): kind 0 = open hand, 1 = fist, 2 = pointing."""
    rng = np.random.default_rng(seed)
    hand = np.zeros((21, 3), np.float32)
    hand[0] = (.5, .8, 0)
    for finger in range(5):
        for joint in range(4):
            reach = {0: .11, 1: .03, 2: .11 if finger == 1 else .03}[kind] * (joint + 1) / 4 + .02
            hand[1 + finger * 4 + joint] = (.4 + finger * .05, .8 - reach * (joint + 1), 0)
    hand[9] = hand[0] + (0, -.1, 0)
    hand += rng.normal(0, .002, hand.shape).astype(np.float32)
    out = np.zeros((2, 21, 3), np.float32)
    out[0] = hand
    return out


@pytest.fixture
def still_dirs(tmp_path, monkeypatch):
    from modules.signconnect import static
    monkeypatch.setattr(static, "EXAMPLES", tmp_path / "my_static")
    monkeypatch.setattr(static, "CANDIDATES", tmp_path / "static_candidates")
    monkeypatch.setattr(static, "MODEL", tmp_path / "static_classifier.joblib")
    monkeypatch.setattr(static, "PROMOTED", tmp_path / "promoted_static.json")
    return tmp_path


def test_still_features_have_no_movement_and_do_not_depend_on_the_side(still_dirs):
    from modules.signconnect import static
    left, right = pose(0), np.zeros((2, 21, 3), np.float32)
    right[1] = left[0]                       # the same hand, found in the other slot
    a, b = static.features(left), static.features(right)
    assert a.shape == (static.FEATURES,) == (132,) and np.allclose(a, b)
    assert static.features(np.zeros((2, 21, 3))) is None
    assert not np.allclose(static.features(pose(0)), static.features(pose(1)))


def test_still_examples_are_saved_with_label_signer_and_meaning(still_dirs):
    from modules.signconnect import static
    path = static.save_example("s01", "Open hand", pose(0), "five fingers shown")
    assert path.parent.name == "Open hand" and path.parent.parent.name == "s01"
    assert static.counts() == {"s01": {"Open hand": 1}} and static.get_meanings() == {"Open hand": "five fingers shown"}
    for signer in ("../x", "", "a b"):
        with pytest.raises(ValueError):
            static.save_example(signer, "Open hand", pose(0))
    with pytest.raises(ValueError):
        static.save_example("s01", "Open hand", np.zeros((2, 21, 3)))


def test_still_candidate_needs_enough_photos(still_dirs):
    from modules.signconnect import static
    for name in ("Open", "Fist"):
        for i in range(static.MIN_PER_SIGN - 1):
            static.save_example("s01", name, pose(0 if name == "Open" else 1, seed=i))
    with pytest.raises(ValueError, match="Not enough"):
        static.build_candidate(lambda m: None)
    assert not list(static.CANDIDATES.glob("*")) if static.CANDIDATES.exists() else True


def test_still_candidate_report_promotion_and_unknown(still_dirs):
    from modules.signconnect import static
    for signer in ("s01", "s02"):
        for kind, name in ((0, "Open"), (1, "Fist"), (2, "Point")):
            for i in range(5):
                static.save_example(signer, name, pose(kind, seed=100 * kind + 10 * (signer == "s02") + i))
    name = static.build_candidate(lambda m: None)
    report = json.loads((static.CANDIDATES / f"{name}.json").read_text())["evaluation"]
    assert report["method"] == "each signer left out in turn" and set(report["per_class"]) == {"Open", "Fist", "Point"}
    assert report["accuracy"] > .9 and "signer-s02" in report["by_group"]
    assert static.load() is None                                      # a candidate alone is not used
    static.promote(name)
    model = static.load()
    assert model is not None and static.promoted()[0] == name
    assert static.recognise(model, pose(0, seed=999))["label"] == "Open"
    assert static.recognise(model, np.zeros((2, 21, 3)))["label"] == "Unknown"
    odd = pose(1, seed=3)
    odd[0, 5:, :2] += np.random.default_rng(1).normal(0, .25, (16, 2)).astype(np.float32)   # not any taught pose
    assert static.recognise(model, odd)["label"] == "Unknown"
    static.promote(name)
    assert len(list(still_dirs.glob("static_classifier.2*.joblib"))) == 1   # the replaced model was backed up


def test_still_and_movement_models_cannot_be_mixed_up(still_dirs, teach_dirs):
    from modules.signconnect import static
    rng = np.random.default_rng(0)
    still = static.fit(rng.normal(size=(20, 132)), np.array(["a", "b"] * 10))
    movement = gc.train(rng.normal(size=(20, 2256)).astype(np.float32), np.array([settings.SIGNS[i % 9] for i in range(20)]))
    assert static.usable(still) and not static.usable(movement)
    gc.save(still, settings.SIGN_MODEL_V2)
    assert gc.load("new") is None                                      # movement loader refuses a photo model
    gc.CANDIDATES.mkdir(exist_ok=True)
    gc.save(still, gc.CANDIDATES / "candidate-x.joblib")
    with pytest.raises(ValueError):
        gc.promote("candidate-x")
    static.CANDIDATES.mkdir(exist_ok=True)
    gc.save(movement, static.CANDIDATES / "static-x.joblib")
    with pytest.raises(ValueError):
        static.promote("static-x")


def test_which_model_names_the_promoted_candidate(teach_dirs, monkeypatch):
    """The diagnostics must say which saved model produced a result, not guess."""
    import joblib
    from config import settings
    from modules.signconnect import gesture_classifier as gc
    shipped = Path(__file__).resolve().parents[1] / "models" / "sign_classifier_v2.joblib"
    if not shipped.exists():
        pytest.skip("no shipped model in this checkout")
    model = joblib.load(shipped)
    live = settings.SIGN_MODEL_V2.parent / "sign_classifier_v2.joblib"
    monkeypatch.setattr(settings, "SIGN_MODEL_V2", live)
    gc.CANDIDATES.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, gc.CANDIDATES / "candidate-x.joblib")
    (gc.CANDIDATES / "candidate-x.json").write_text("{}")
    assert gc.which(model)["model"] != "promoted candidate"  # nothing promoted yet
    joblib.dump(model, live)
    live.with_name("promoted.json").write_text('{"candidate": "candidate-x", "promoted": "now"}')
    who = gc.which(model)
    assert who["model"] == "promoted candidate" and who["candidate"] == "candidate-x"
    assert gc.fingerprint(model) == gc.fingerprint(joblib.load(live))


def _hand(x, y, size=0.1):
    pts = np.zeros((21, 3), np.float32)
    pts[:, 0] = x + np.linspace(0, size, 21)
    pts[:, 1] = y + np.linspace(0, size, 21)
    return pts


class _FakeTracker:
    def __init__(self, *hands):
        self.hands = hands

    def landmarks(self, rgb):
        out = np.zeros((2, 21, 3), np.float32)
        for h in self.hands:
            out[int(h[0, 0] > 0.5)] = h
        return out


def test_live_preview_reports_hands_edges_and_unmirrors():
    from modules.signconnect.camera import live_preview
    frame = np.full((360, 640, 3), 120, np.uint8)
    both = live_preview(frame, _FakeTracker(_hand(0.2, 0.5), _hand(0.7, 0.5)))
    assert [h["slot"] for h in both["hands"]] == [0, 1] and all(h["inside"] for h in both["hands"])
    cut = live_preview(frame, _FakeTracker(_hand(0.2, 0.5), _hand(0.95, 0.5)))
    assert [h["inside"] for h in cut["hands"]] == [True, False]  # hand running off the right edge
    none = live_preview(frame, _FakeTracker())
    assert none["hands"] == [] and not none["dark"]
    flipped = live_preview(frame, _FakeTracker(_hand(0.2, 0.5)), flip=True)
    assert abs(flipped["hands"][0]["points"][0][0] - 0.8) < 1e-6  # drawn where the person sees it, not where the model reads it
    assert live_preview(np.zeros((360, 640, 3), np.uint8), _FakeTracker())["dark"]


# ---- candidate training must never reach evaluation with nothing to test ----
def _rows(spec):
    """spec: [(sign, signer, count)] -> still-photo rows with real synthetic poses."""
    from modules.signconnect import static
    kinds = {"Open": 0, "Fist": 1, "Point": 2}
    return [(sign, signer, static.features(pose(kinds[sign], seed=i))) for sign, signer, n in spec for i in range(n)]


def test_empty_dataset_is_refused_with_a_clear_message(still_dirs):
    from modules.signconnect import static
    with pytest.raises(gc.NotEnoughData, match="no usable photos"):
        static.evaluate([])
    with pytest.raises(gc.NotEnoughData, match="no usable photos"):
        static.build_candidate(lambda m: None)
    assert not list(static.CANDIDATES.glob("*")) if static.CANDIDATES.exists() else True


def test_one_sample_dataset_is_refused_and_names_the_pose(still_dirs):
    from modules.signconnect import static
    with pytest.raises(gc.NotEnoughData, match="at least 2 different poses, found 1 .Open: 1"):
        static.evaluate(_rows([("Open", "s01", 1)]))


def test_insufficient_per_sign_samples_lists_each_short_pose(still_dirs):
    from modules.signconnect import static
    rows = _rows([("Open", "s01", 5), ("Fist", "s01", 2), ("Point", "s02", 1)])
    with pytest.raises(gc.NotEnoughData) as e:
        static.evaluate(rows)
    assert "Fist has 2" in str(e.value) and "Point has 1" in str(e.value) and "Open: 5" in str(e.value)


def test_two_signers_with_different_poses_no_longer_gives_an_empty_test(still_dirs):
    """The reported failure: each signer taught a different pose, so leaving one signer out left one class."""
    from modules.signconnect import static
    rows = _rows([("Open", "s01", 5), ("Fist", "s03", 5)])
    result = static.evaluate(rows)
    assert result["clips"] == 10 and "optimistic" in result["method"]
    assert any("not held out" in n for n in result["notes"])
    assert all(c["clips"] == 5 for c in result["per_class"].values())  # every pose really was tested


def test_signer_split_is_used_when_it_can_test_every_pose(still_dirs):
    from modules.signconnect import static
    rows = _rows([("Open", "s01", 5), ("Open", "s02", 5), ("Fist", "s01", 5), ("Fist", "s02", 5)])
    result = static.evaluate(rows)
    assert result["method"] == "each signer left out in turn" and set(result["by_group"]) == {"signer-s01", "signer-s02"}


def test_failed_validation_leaves_the_active_model_untouched(still_dirs, teach_dirs):
    from modules.signconnect import static
    live = settings.SIGN_MODEL_V2
    live.write_bytes(b"active model")
    with pytest.raises(gc.NotEnoughData):
        static.build_candidate(lambda m: None)
    assert live.read_bytes() == b"active model" and not static.MODEL.exists()


def test_moving_model_validation_for_empty_missing_and_single_group():
    from utils import train_model
    with pytest.raises(gc.NotEnoughData, match="No usable clips"):
        train_model.evaluate([], 0, lambda m: None)
    one_group = [("Hello", "g1", signing_seq())] * 3
    with pytest.raises(gc.NotEnoughData, match="No clips for: .*Alright.*Hello 3"):
        train_model.validate(one_group)
    every_sign = [(s, "only-group", signing_seq()) for s in settings.SIGNS]
    with pytest.raises(gc.NotEnoughData, match="Only one recording group"):
        train_model.validate(every_sign)


# ---- guidance, Text to Sign and the quick board ----
def test_size_issue_far_close_cropped():
    from modules.signconnect import guidance
    def hand(palm):
        h = np.zeros((21, 2)); h[0] = (.5, .5); h[9] = (.5, .5 - palm); return h
    assert guidance.size_issue(hand(.06)) is None
    assert guidance.size_issue(hand(.02)) == "far" and guidance.size_issue(hand(.35)) == "close"
    assert guidance.size_issue(hand(.06), inside=False) == "cropped"


def test_one_instruction_is_a_single_ordered_message():
    from modules.signconnect import guidance
    rows = [{"brightness": 40, "sharpness": 900}] * 4
    info = {"frames": 32, "left_slot_frames": 3, "right_slot_frames": 0, "hand_at_first_frame": False, "wrist_travel": 0}
    assert "lighting" in guidance.one_instruction(info, rows)           # lost hands + dark: lighting first
    ok = {"frames": 32, "left_slot_frames": 30, "right_slot_frames": 30, "hand_at_first_frame": False, "wrist_travel": 6}
    assert "visible" in guidance.one_instruction(ok, [])                 # then the start position
    ok["hand_at_first_frame"] = True
    assert guidance.one_instruction(ok, [], "Start the sign a little sooner.") == "Start the sign a little sooner."
    ok["wrist_travel"] = 1
    assert "Raise your hands" in guidance.one_instruction(ok, [])
    assert isinstance(guidance.one_instruction(ok, []), str)


def test_text_to_sign_only_matches_real_clips_and_reports_the_rest():
    from modules.signconnect import phrases
    got = phrases.plan("Hello, how are you? I am hungry")
    assert got[:2] == [("hello", "Hello"), ("how are you", "How are you")]
    assert [w for w, lab in got if lab is None] == ["i", "am", "hungry"]
    assert phrases.plan("Good morning!") == [("good morning", "Good Morning")]  # not just "good"
    assert phrases.plan("good") == [("good", None)] and phrases.plan("") == []
    assert set(phrases.ALIASES.values()) <= set(settings.SIGNS)                 # every alias points at a trained sign
    assert len(phrases.QUICK) == 10 and "I need help." in phrases.QUICK
