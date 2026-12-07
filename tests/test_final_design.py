"""Two-theme split and the interactive demos on the presentation page. Real model runs where the project has a model."""
import shutil
import tomllib
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from config import settings
from modules.homeguard import floorplan as fp
from modules.homeguard import media

SAMPLE = settings.ROOT / "assets" / "samples" / "artchapiz1.jpg"      # a sample room photo; absent on a clean checkout, so those tests skip


def app():
    at = AppTest.from_file(str(settings.ROOT / "app.py"), default_timeout=90)
    at.session_state["intro_seen"] = True
    return at.run()


def css(at):
    return " ".join(h.value for h in at.get("html"))


def test_config_is_light_orange():
    t = tomllib.loads((settings.ROOT / ".streamlit" / "config.toml").read_text())["theme"]
    assert t["base"] == "light" and t["primaryColor"] == "#B8481F"
    assert t["backgroundColor"].upper() in ("#FAF3EA",)


def test_brown_only_on_presentation_page():
    at = app()
    for page in ("views/dashboard.py", "views/signconnect.py", "views/homeguard.py", "views/alerts.py", "views/contacts.py",
                 "views/sos.py", "views/caregiver.py", "views/reports.py", "views/settings.py", "views/home.py"):
        at.switch_page(page).run()
        assert not at.exception, page
        assert "#7A3F14" not in css(at) and "pr-name" not in css(at), f"brown leaked onto {page}"
    at.switch_page("views/presentation.py").run()
    assert not at.exception and "#7A3F14" in css(at)


def test_theme_file_has_no_brown_background():
    t = (settings.ROOT / "assets" / "css" / "theme.css").read_text()
    assert "#693410" not in t and "#7A3F14" not in t and "--bg:#FAF3EA" in t


def test_demo_selector_and_states():
    at = app().switch_page("views/presentation.py").run()
    assert [b.label for b in at.button][0] == "Analyse sign"
    at.radio(key="pres_demo").set_value("B · Image analysis").run()
    assert "Analyse images" in [b.label for b in at.button]
    assert not at.exception


def test_demo_a_real_recognition_on_sample_clip():
    at = app().switch_page("views/presentation.py").run()
    at.selectbox(key="pa_sample").set_value("Hello.mov").run()
    [b for b in at.button if b.label == "Analyse sign"][0].click().run()
    assert not at.exception
    big = [h.value for h in at.get("html") if "result-big" in h.value and "<style>" not in h.value]
    assert big and ("Hello" in big[0] or "Unknown" in big[0])
    assert "Nothing has been analysed yet" not in " ".join(c.value for c in at.caption)


def test_demo_a_nothing_before_analyse():
    at = app().switch_page("views/presentation.py").run()
    assert any("Nothing has been analysed yet" in c.value for c in at.caption)
    assert not [h for h in at.get("html") if "result-big" in h.value and "<style>" not in h.value]


@pytest.mark.skipif(not (SAMPLE.exists() and settings.YOLO_MODEL.exists()), reason="needs the sample photo and the YOLO weights")
def test_demo_b_real_findings_possible_vs_confirmed():
    from streamlit.testing.v1 import AppTest as T

    def script():
        import streamlit as st
        from components import demos
        st.session_state.pb_results = [demos._analyse_image("home1.jpg", open(SAMPLE, "rb").read())]
        demos.image_demo()
    at = T.from_function(script, default_timeout=120).run()
    assert not at.exception
    text = " ".join(m.value for m in at.markdown)
    assert "possible hazards" in text and "Confirmed hazards (0)" in text and "Only you can confirm" in text
    labels = [b.label for b in at.button]
    if "I checked: confirm" in labels:
        [b for b in at.button if b.label == "I checked: confirm"][0].click().run()
        assert "Confirmed hazards (1)" in " ".join(m.value for m in at.markdown)


def test_demo_b_no_result_without_upload():
    at = app().switch_page("views/presentation.py").run()
    at.radio(key="pres_demo").set_value("B · Image analysis").run()
    assert any("No analysis yet" in c.value for c in at.caption)
    assert [b for b in at.button if b.label == "Analyse images"][0].disabled


def test_demo_c_exact_message_and_manual_editor():
    at = app().switch_page("views/presentation.py").run()
    at.radio(key="pres_demo").set_value("C · Floor plan").run()
    assert any(media.AUTO_PLAN_WHY in i.value for i in at.info)
    assert media.AUTO_PLAN_WHY.startswith("Automatic floor-plan conversion is not available")
    assert not media.AUTO_PLAN


def test_demo_d_is_simulated_with_buzzer_and_acknowledgement():
    at = app().switch_page("views/presentation.py").run()
    at.radio(key="pres_demo").set_value("D · Simulated fall").run()
    [b for b in at.button if b.label.startswith("Load demo")][0].click().run()
    [b for b in at.button if b.label == "Run simulated fall"][0].click().run()
    html = css(at)
    assert "SIMULATED" in html and "buzzer ring" in html and 'role="alert"' in html
    [b for b in at.button if "I’m checking" in b.label][0].click().run()
    assert "CHECKING" in css(at) and "buzzer ring" not in css(at)


def test_editor_rooms_and_user_marked_risks():
    plan = fp.blank_plan()
    a = fp.add_room(plan, "Kitchen", 0, 0, 6, 5)
    fp.update_room(plan, a["id"], "Kitchen 2", 1, 1, 7, 6)
    assert fp.room(plan, a["id"])["name"] == "Kitchen 2"
    m = fp.add_risk(plan, a["id"], "rug", "loose")
    assert fp.SOURCE_LABEL[m["source"]] == "User-marked risk"
    fp.update_risk(plan, m["id"], "cable", "moved", 2, 2)
    assert (fp.risk(plan, m["id"])["x"], fp.risk(plan, m["id"])["label"]) == (2, "Cable in walkway")
    fp.remove_risk(plan, m["id"])
    fp.remove_room(plan, a["id"])
    assert plan["rooms"] == [] and plan["risks"] == []


def test_floor_plan_editor_shows_uploaded_media_beside_it():
    def script():
        import streamlit as st
        from components import home_ui
        st.session_state.home_media = [{"name": "kitchen.jpg", "kind": "image", "data": open(SAMPLE, "rb").read()}]
        st.session_state.plan = {"rooms": [], "risks": [], "origin": "manual", "approved": False}
        home_ui.render()
    if not SAMPLE.exists():
        pytest.skip("sample photo missing")
    at = AppTest.from_function(script, default_timeout=60).run()
    assert not at.exception
    assert any("for reference while you edit" in e.label for e in at.expander)
    assert "Delete my uploaded media" in [b.label for b in at.button]


# ---- JPG, JPEG and PNG in both features -------------------------------------------------------------------------
def _formats():
    import io
    from PIL import Image
    img = Image.open(SAMPLE).convert("RGB")
    out = {}
    for name, fmt in (("room.jpg", "JPEG"), ("room.jpeg", "JPEG"), ("room.png", "PNG")):
        b = io.BytesIO()
        img.save(b, fmt)
        out[name] = b.getvalue()
    return out


need = pytest.mark.skipif(not (SAMPLE.exists() and settings.YOLO_MODEL.exists()), reason="needs sample photo and YOLO weights")


def test_validation_accepts_three_formats_and_rejects_the_rest():
    if not SAMPLE.exists():
        pytest.skip("sample photo missing")
    for name, data in _formats().items():
        assert media.check(name, data) == ("image", None), name
    good = _formats()["room.png"]
    assert media.check("room.gif", good)[1]                      # wrong type
    assert media.check("fake.jpg", b"not a picture")[1]          # right name, not a picture
    assert media.check("empty.png", b"")[1]
    assert "webp" in media.IMAGE_TYPES                      # the regular pages are unchanged
    from components import demos
    assert demos.PHOTO == ("jpg", "jpeg", "png") and not demos._photo_ok("room.webp", good)[0] and demos._photo_ok("room.jpg", good)[0]


@need
def test_image_analysis_runs_on_each_format_and_multiple_photos():
    def script():
        import streamlit as st
        from components import demos
        from tests.test_final_design import _formats
        if "pb_files" not in st.session_state:
            st.session_state.pb_files = [{"name": n, "data": d} for n, d in _formats().items()]
        demos.image_demo()
    at = AppTest.from_function(script, default_timeout=180).run()
    assert not at.exception
    assert len([b for b in at.button if b.label == "Remove"]) == 3
    [b for b in at.button if b.label == "Analyse images"][0].click().run()
    assert not at.exception
    text = " ".join(m.value for m in at.markdown)
    for n in ("room.jpg", "room.jpeg", "room.png"):
        assert f"**{n} · possible hazards" in text, n
    [b for b in at.button if b.label == "Remove"][0].click().run()        # remove one: results are cleared, two photos left
    assert len([b for b in at.button if b.label == "Remove"]) == 2
    assert any("No analysis yet" in c.value for c in at.caption)


@need
def test_floor_plan_shows_references_and_analyses_each_format():
    def script():
        import streamlit as st
        from components import home_ui
        from tests.test_final_design import _formats
        st.session_state.home_media = [{"name": n, "kind": "image", "data": d} for n, d in _formats().items()]
        st.session_state.plan = {"rooms": [], "risks": [], "origin": "manual", "approved": False}
        home_ui.render()
    at = AppTest.from_function(script, default_timeout=180).run()
    assert not at.exception
    assert any("for reference while you edit" in e.label for e in at.expander)
    [b for b in at.button if b.label == "Create floor plan"][0].click().run()
    assert any(media.AUTO_PLAN_WHY in w.value for w in at.warning)            # no invented conversion
    [b for b in at.button if b.label == "Analyze home media"][0].click().run()
    assert not at.exception
    assert not any(e.value for e in at.error)
    got = [x["source"] for x in at.session_state["home_result"]]
    assert got == ["room.jpg", "room.jpeg", "room.png"] and all(x["png"] for x in at.session_state["home_result"])


@need
def test_demo_a_photos_all_three_formats():
    def script():
        import streamlit as st
        from components import demos
        from tests.test_final_design import _formats
        demos._pa_photos = None
        for n, d in _formats().items():
            st.session_state.setdefault("res", []).append(demos._photo_pose(n, d, None))
        for r in st.session_state.res:
            st.write(r["name"], r["hands"], r["msg"][:40])
    at = AppTest.from_function(script, default_timeout=120).run()
    assert not at.exception
    names = [m.value for m in at.markdown]
    assert len(names) == 3 and all(("room." in n) for n in names)


def test_regular_pages_still_offer_original_types():
    from components import home_ui
    import inspect
    assert inspect.signature(home_ui.add_home).parameters["types"].default is None
    at = app().switch_page("views/homeguard.py").run()
    assert not at.exception
