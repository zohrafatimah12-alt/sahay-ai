"""Floor plan data, intro skip/replay and the presentation walkthrough."""
import pytest
from streamlit.testing.v1 import AppTest

from config import settings
from modules.homeguard import floorplan as fp


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DB_PATH", tmp_path / "t.db")


def _app():
    return AppTest.from_file(str(settings.ROOT / "app.py"), default_timeout=60).run()


def _btn(at, text):
    return next(b for b in at.button if text in b.label)


def _html(at):
    return " ".join(str(e.proto.body) for e in at.get("html"))


def test_floor_plan_has_rooms_but_no_invented_hazards():
    plan = fp.default_plan()
    assert len(plan["rooms"]) >= 4 and plan["risks"] == []


def test_floor_plan_risk_spots_are_user_provided_and_editable():
    plan = fp.default_plan()
    room = plan["rooms"][0]
    m = fp.add_risk(plan, room["id"], "slippery", "  wet floor near sink ")
    assert m["note"] == "wet floor near sink" and m["label"] == "Slippery area"
    assert "score" not in m and "confidence" not in m
    fp.remove_risk(plan, m["id"])
    assert plan["risks"] == []
    with pytest.raises(ValueError):
        fp.add_risk(plan, "nope", "stairs")
    with pytest.raises(ValueError):
        fp.add_risk(plan, room["id"], "made-up")


def test_rooms_validate_and_removing_a_room_removes_its_risks():
    plan = fp.default_plan()
    with pytest.raises(ValueError):
        fp.add_room(plan, "", 0, 0, 3, 3)
    with pytest.raises(ValueError):
        fp.add_room(plan, "Too big", 15, 10, 9, 9)
    r = fp.add_room(plan, "Study", 0, 0, 3, 3)
    fp.add_risk(plan, r["id"], "stairs")
    fp.remove_room(plan, r["id"])
    assert fp.room(plan, r["id"]) is None and all(m["room"] != r["id"] for m in plan["risks"])


def test_floor_plan_is_saved_locally():
    plan = fp.default_plan()
    fp.add_risk(plan, plan["rooms"][1]["id"], "narrow", "tight corner")
    fp.save(plan)
    assert fp.load()["risks"][0]["note"] == "tight corner"


def test_intro_shows_once_can_be_skipped_and_replayed():
    at = _app()
    assert "Enter SAHAY AI" in [b.label for b in at.button] and 'id="intro"' in _html(at)
    _btn(at, "Skip intro").click().run()
    assert 'id="intro"' not in _html(at)
    at.switch_page("views/dashboard.py").run()
    assert 'id="intro"' not in _html(at)                       # does not come back on navigation
    _btn(at, "Replay intro").click().run()
    assert 'id="intro"' in _html(at)
    _btn(at, "Enter SAHAY AI").click().run()
    assert 'id="intro"' not in _html(at) and not at.exception


def test_intro_can_start_the_presentation():
    at = _app()
    _btn(at, "Start demo presentation").click().run()
    assert at.session_state["present"] == 0 and not at.exception


def test_presentation_steps_back_next_exit_and_simulated_event():
    at = _app()
    _btn(at, "Skip intro").click().run()
    _btn(at, "Demo presentation").click().run()
    assert at.session_state["present"] == 0
    for step in (1, 2, 3):
        _btn(at, "Next").click().run()
        assert at.session_state["present"] == step
    _btn(at, "Run simulated fall").click().run()
    alerts = at.session_state["hg"]["alerts"]
    assert len(alerts) == 1 and alerts[0]["simulated"] and alerts[0]["kind"] == "possible_fall"
    assert "SIMULATED — not detected by the camera" in _html(at) or at.session_state["hg"]["history"][0]["detail"].startswith("SIMULATED")
    _btn(at, "Back").click().run()
    assert at.session_state["present"] == 2
    _btn(at, "Exit").click().run()
    assert at.session_state["present"] is None and not at.exception


def test_dashboard_reports_no_invented_activity():
    at = _app()
    _btn(at, "Skip intro").click().run()
    at.switch_page("views/dashboard.py").run()
    html = _html(at)
    assert "Not set up" in html and "None yet." in html and "Off here" in html
    assert any("No alerts in this session" in i.value for i in at.info)


# ---------------------------------------------------------------- add my home, plan editing, alarm
from modules.alerts import household as hh  # noqa: E402
from modules.alerts import incidents as inc  # noqa: E402
from modules.homeguard import media  # noqa: E402


def test_media_validation_gives_plain_reasons():
    assert media.validate("room.JPG", 1000) == ("image", None)
    assert media.validate("walk.mov", 1000) == ("video", None)
    assert "not a supported file" in media.validate("notes.pdf", 10)[1]
    assert "empty" in media.validate("a.png", 0)[1]
    assert "larger than" in media.validate("big.mp4", 101 * 1024 * 1024)[1]


def test_video_frames_are_sampled_and_bad_video_is_refused():
    clip = next(iter(sorted(settings.VIDEOS.glob("*.mov")) + sorted(settings.VIDEOS.glob("*.mp4"))), None)
    if clip is None:
        pytest.skip("no sample video")
    frames = media.sample_frames(clip.read_bytes(), 3)
    assert 1 <= len(frames) <= 3 and frames[0].size[0] > 0
    with pytest.raises(ValueError):
        media.sample_frames(b"not a video")


def test_no_automatic_floor_plan_is_claimed():
    assert media.AUTO_PLAN is False and "not available" in media.AUTO_PLAN_WHY
    assert fp.load()["rooms"] == [] and fp.status_label(fp.load()).startswith("Manual layout")
    generated = {**fp.blank_plan(), "origin": "generated"}
    assert fp.status_label(generated) == "AI-generated draft — review required"
    assert fp.status_label({**generated, "approved": True}).startswith("Manual layout")


def test_suggestions_keep_their_source_and_only_hazards():
    found = [{"label": "chair", "confidence": .8, "box": [.1, .5, .3, .9], "status": "potential hazard", "reason": "in the walking path you marked"},
             {"label": "tv", "confidence": .9, "box": [0, 0, .2, .2], "status": "detected object", "reason": ""}]
    out = media.suggestions(found, "room.jpg")
    assert len(out) == 1 and out[0]["source"] == "room.jpg" and out[0]["label"] == "chair"


def test_rooms_can_be_renamed_moved_and_flagged_and_risks_follow():
    plan = fp.default_plan()
    r = plan["rooms"][0]
    m = fp.add_risk(plan, r["id"], "rug", "curled corner")
    fp.update_room(plan, r["id"], "Lounge", r["x"] + 1, r["y"] + 1, r["w"] - 1, r["h"] - 1)
    assert r["name"] == "Lounge" and r["x"] <= m["x"] <= r["x"] + r["w"]
    fp.set_room_flag(plan, r["id"], True)
    assert r["flag"] is True
    with pytest.raises(ValueError):
        fp.update_room(plan, r["id"], "Huge", 0, 0, 40, 40)


def test_risk_spots_can_be_edited_moved_and_labelled_by_source():
    plan = fp.default_plan()
    a, b = plan["rooms"][0], plan["rooms"][1]
    m = fp.add_risk(plan, a["id"], "stairs", source=fp.SUGGESTED)
    assert fp.SOURCE_LABEL[m["source"]] == "Possible hazard — confirmed by you"
    assert fp.SOURCE_LABEL[fp.add_risk(plan, a["id"], "cable")["source"]] == "User-marked risk"
    fp.update_risk(plan, m["id"], "slippery", "wet", b["x"] + 1, b["y"] + 1, b["id"])
    assert m["room"] == b["id"] and m["label"] == "Slippery area"
    with pytest.raises(ValueError):
        fp.update_risk(plan, m["id"], "slippery", "", 0, 13, b["id"])      # outside the room
    with pytest.raises(ValueError):
        fp.add_risk(plan, a["id"], "stairs", source="detected")


def test_alarm_rings_until_muted_answered_or_dismissed():
    home = hh.demo_household()["contacts"]
    s = inc.new_state()
    a = inc.create_alert(s, "possible_fall", hh.recipients(home))
    assert inc.ringing(s) == [a]
    assert inc.mute(s, a["id"]) and inc.ringing(s) == [] and a["status"] == inc.OPEN
    assert not inc.mute(s, a["id"])
    b = inc.create_alert(s, "possible_faint", hh.recipients(home))
    inc.acknowledge(s, b["id"], "Demo Caregiver A")
    assert inc.ringing(s) == []
    c = inc.create_alert(s, "possible_injury", hh.recipients(home))
    inc.dismiss(s, c["id"], "x", True)
    assert inc.ringing(s) == []


def test_home_panel_never_pretends_to_convert_and_media_can_be_deleted():
    at = _app()
    _btn(at, "Skip intro").click().run()
    at.switch_page("views/homeguard.py").run()
    _btn(at, "Create floor plan").click().run()
    assert any("Add a photo or a video first" in w.value for w in at.warning)
    at.session_state["home_media"] = [{"name": "r.jpg", "kind": "image", "data": b"x"}]
    at.run()
    _btn(at, "Create floor plan").click().run()
    assert any("Automatic floor-plan conversion is not available" in w.value for w in at.warning)
    assert at.session_state["plan"]["rooms"] == []                  # nothing generated
    _btn(at, "Delete my uploaded media").click().run()
    assert at.session_state["home_media"] == [] and not at.exception


def test_fall_alert_shows_alarm_stop_and_stops_when_muted():
    at = _app()
    _btn(at, "Skip intro").click().run()
    at.switch_page("views/homeguard.py").run()
    _btn(at, "Load demo contacts").click().run()
    _btn(at, "Simulate: Possible fall").click().run()
    html = _html(at)
    assert 'class="buzzer ring"' in html and "ringing" in html
    _btn(at, "Stop alarm").click().run()
    html = _html(at)
    assert 'class="buzzer"' in html and 'class="buzzer ring"' not in html
    assert 'role="alert"' in html                                   # the alert itself stays


def test_presentation_page_and_signconnect_vocabulary_render():
    at = _app()
    _btn(at, "Skip intro").click().run()
    at.switch_page("views/presentation.py").run()
    html = _html(at)
    assert not at.exception and html.count('class="pr-scene"') == 4
    at.switch_page("views/signconnect.py").run()
    assert "What this prototype recognises" in _html(at) and "limited-vocabulary" in _html(at)


def test_analysis_of_an_uploaded_photo_is_real_and_tied_to_that_photo():
    sample = next(iter(sorted(settings.SAMPLES.glob("*.jpg"))), None) if hasattr(settings, "SAMPLES") else None
    sample = sample or next(iter(sorted((settings.ROOT / "assets" / "samples").glob("*.jpg"))), None)
    if sample is None or not settings.YOLO_MODEL.exists():
        pytest.skip("no sample photo or detector weights")
    at = _app()
    _btn(at, "Skip intro").click().run()
    at.switch_page("views/homeguard.py").run()
    at.session_state["home_media"] = [{"name": sample.name, "kind": "image", "data": sample.read_bytes()}]
    at.run()
    _btn(at, "Analyze home media").click().run()
    res = at.session_state["home_result"]
    assert not at.exception and len(res) == 1 and res[0]["source"] == sample.name
    assert res[0]["png"][:4] == b"\x89PNG" and res[0]["orig"][:4] == b"\x89PNG"
    assert all(0 <= o["confidence"] <= 1 and o["label"] for o in res[0]["objects"])
    assert at.session_state["plan"]["rooms"] == []                    # analysis never creates a floor plan
    _btn(at, "Delete my uploaded media").click().run()
    assert at.session_state["home_result"] is None and at.session_state["home_media"] == []
