"""Hosted deployment: owner-only sign learning, private store, visitors' contacts. Runs with SAHAY_PUBLIC patched on in-process."""
import json
import os
import shutil
from pathlib import Path

import numpy as np
import pytest
from streamlit.testing.v1 import AppTest

from config import settings
from services import access, private_store

PASS = "correct horse battery staple"
SEED = Path(os.environ.get("SAHAY_TEST_SEED", Path.home() / "sahay-private-seed"))
needs_seed = pytest.mark.skipif(not (SEED / "models" / "sign_classifier_v2.joblib").exists(), reason="private seed folder not present")


@pytest.fixture(autouse=True)
def _clean_session_databases():
    """Hosted mode keeps a temporary database per browser session; AppTest reuses one session id, so clear them around each test."""
    import tempfile
    folder = Path(tempfile.gettempdir()) / "sahay-sessions"
    for f in folder.glob("*.db"):
        f.unlink(missing_ok=True)
    yield
    for f in folder.glob("*.db"):
        f.unlink(missing_ok=True)


@pytest.fixture
def hosted(monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC", True)
    monkeypatch.setenv("SAHAY_OWNER_HASH", access.make_hash(PASS))
    access._fails.clear()
    monkeypatch.setattr(access.time, "sleep", lambda s: None)


def app():
    at = AppTest.from_file(str(settings.ROOT / "app.py"), default_timeout=120)
    at.session_state["intro_seen"] = True
    return at


# ---- the passphrase ---------------------------------------------------------------------------------------------------------
def test_hash_roundtrip_and_malformed():
    h = access.make_hash(PASS)
    assert h.startswith("scrypt$") and PASS not in h
    assert access._matches(PASS, h) and not access._matches("wrong", h)
    for bad in ("", "x", "scrypt$zz$zz", "md5$aa$bb"):
        assert not access._matches(PASS, bad)
    assert access.make_hash(PASS) != h                      # salted


def test_local_use_is_unrestricted(monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC", False)
    assert access.is_owner()
    access.require_owner()


# ---- every sign-changing function refuses a visitor ----------------------------------------------------------------------------
def test_visitor_cannot_change_signs_anywhere(hosted, tmp_path):
    def script():
        import numpy as np
        import streamlit as st
        from modules.signconnect import dataset, static, teach
        from modules.signconnect import gesture_classifier as gc
        from services.access import OwnerOnly
        from utils import train_model
        calls = {"gc.save": lambda: gc.save({}, None), "gc.promote": lambda: gc.promote("x"),
                 "dataset.save_sample": lambda: dataset.save_sample("Hello", np.zeros(4)),
                 "static.save_example": lambda: static.save_example("s9", "Hello", np.zeros((1, 21, 3))),
                 "static.delete_signer": lambda: static.delete_signer("s01"), "static.promote": lambda: static.promote("x"),
                 "static.build": lambda: static.build_candidate(), "teach.save": lambda: teach.save_example("s9", "Hello", np.zeros((2, 3))),
                 "teach.delete": lambda: teach.delete_signer("s01"), "train.build": lambda: train_model.build_candidate()}
        out = {}
        for name, fn in calls.items():
            try:
                fn()
                out[name] = "ALLOWED"
            except OwnerOnly:
                out[name] = "refused"
            except Exception as e:
                out[name] = "other:" + type(e).__name__
        st.session_state.out = out
    at = AppTest.from_function(script, default_timeout=60).run()
    assert not at.exception
    assert set(at.session_state["out"].values()) == {"refused"}, at.session_state["out"]


# ---- the owner sign-in screen ---------------------------------------------------------------------------------------------------
@needs_seed
def test_signin_flow_and_visitor_view(hosted, monkeypatch, store_copy):
    monkeypatch.setenv("SAHAY_STORE", f"dir:{store_copy}")
    private_store._state.update(pulled=False, fp=None, error="")
    at = app().run()
    at.switch_page("views/signconnect.py").run()
    assert not at.exception
    assert [t for t in at.text_input if t.label == "Owner passphrase"]
    assert not [r for r in at.radio if r.label == "What are you teaching?"]              # no teaching controls for a visitor
    assert any("owner-only" in i.value for i in at.info)
    [t for t in at.text_input if t.label == "Owner passphrase"][0].set_value("not it")
    [b for b in at.get("form_submit_button")][0].click().run()
    assert any("not correct" in e.value for e in at.error)
    assert not [r for r in at.radio if r.label == "What are you teaching?"]
    [t for t in at.text_input if t.label == "Owner passphrase"][0].set_value(PASS)
    [b for b in at.get("form_submit_button")][0].click().run()
    assert [r for r in at.radio if r.label == "What are you teaching?"]                  # owner now sees the teaching controls
    assert any("Signed in as owner" in s.value for s in at.success)


def test_lockout_after_repeated_wrong_guesses(hosted):
    def script():
        import streamlit as st
        from services import access
        st.session_state.res = [access.sign_in("nope")[1] for _ in range(7)]
    at = AppTest.from_function(script, default_timeout=60).run()
    assert not at.exception
    assert "paused" in at.session_state["res"][-1] and "not correct" in at.session_state["res"][0]


def test_signin_locked_when_no_hash_is_set(hosted, monkeypatch):
    monkeypatch.delenv("SAHAY_OWNER_HASH")
    def script():
        import streamlit as st
        from services import access
        st.session_state.res = access.sign_in("anything")
    at = AppTest.from_function(script, default_timeout=60).run()
    assert at.session_state["res"][0] is False and "not set up" in at.session_state["res"][1]


def test_owner_session_expires(hosted):
    def script():
        import time
        import streamlit as st
        from services import access
        st.session_state.owner_until = time.time() + 60
        a = access.is_owner()
        st.session_state.owner_until = time.time() - 1
        st.session_state.res = (a, access.is_owner())
    at = AppTest.from_function(script, default_timeout=60).run()
    assert at.session_state["res"] == (True, False)


# ---- visitors can still recognise what was taught ---------------------------------------------------------------------------
@needs_seed
def test_visitor_recognition_uses_the_private_models(hosted, monkeypatch, store_copy):
    monkeypatch.setenv("SAHAY_STORE", f"dir:{store_copy}")
    private_store._state.update(pulled=False, fp=None, error="")
    at = app().run()
    at.switch_page("views/presentation.py").run()
    at.selectbox(key="pa_sample").set_value("Hello.mov").run()
    [b for b in at.button if b.label == "Analyse sign"][0].click().run()
    assert not at.exception
    big = [h.value for h in at.get("html") if "result-big" in h.value and "<style>" not in h.value]
    assert big and "Hello" in big[0]


# ---- the private store ------------------------------------------------------------------------------------------------------------
def _fake_root(tmp_path, monkeypatch):
    root = tmp_path / "proj"
    (root / "models" / "candidates").mkdir(parents=True)
    (root / "datasets" / "my_landmarks" / "s01" / "Hello").mkdir(parents=True)
    (root / "models" / "sign_classifier_v2.joblib").write_bytes(b"model")
    (root / "models" / "candidates" / "c1.json").write_text("{}")
    (root / "datasets" / "my_landmarks" / "s01" / "Hello" / "a.npy").write_bytes(b"rec")
    (root / "models" / "yolov8n.pt").write_bytes(b"public weights")           # must never be treated as private
    monkeypatch.setattr(private_store, "ROOT", root)
    monkeypatch.setenv("SAHAY_STORE", f"dir:{tmp_path / 'store'}")
    private_store._state.update(pulled=False, fp=None, error="", last="")
    return root, tmp_path / "store"


def test_store_push_pull_and_deletion(tmp_path, monkeypatch):
    root, store = _fake_root(tmp_path, monkeypatch)
    assert "models/yolov8n.pt" not in private_store.files()
    private_store._state.update(pulled=True, fp=[])                              # pretend the start-up download happened
    ok, note = private_store.push_if_changed()
    assert ok and (store / "models" / "sign_classifier_v2.joblib").exists() and (store / "datasets/my_landmarks/s01/Hello/a.npy").exists()
    assert not (store / "models" / "yolov8n.pt").exists()
    (root / "datasets/my_landmarks/s01/Hello/a.npy").unlink()                    # the owner deletes a recording
    ok, _ = private_store.push_if_changed()
    assert ok and not (store / "datasets/my_landmarks/s01/Hello/a.npy").exists()
    assert private_store.push_if_changed() == (True, "")                         # nothing changed, nothing uploaded
    shutil.rmtree(root / "models")                                               # a brand-new server: nothing local
    private_store._state.update(pulled=False)
    assert private_store.pull_once()
    assert (root / "models" / "sign_classifier_v2.joblib").read_bytes() == b"model"
    assert not (root / "models" / "yolov8n.pt").exists()


def test_push_refused_when_the_download_failed(tmp_path, monkeypatch):
    root, store = _fake_root(tmp_path, monkeypatch)
    store.mkdir()
    (store / "models").mkdir()
    (store / "models" / "sign_classifier_v2.joblib").write_bytes(b"precious")
    shutil.rmtree(root / "models")
    private_store._state.update(pulled=False)
    ok, msg = private_store.push_if_changed()                                    # never pulled: must not wipe the store
    assert not ok and (store / "models" / "sign_classifier_v2.joblib").read_bytes() == b"precious"


def test_push_needs_the_owner(hosted, tmp_path, monkeypatch):
    root, store = _fake_root(tmp_path, monkeypatch)
    def script():
        import streamlit as st
        from services import access, private_store
        private_store._state.update(pulled=True, fp=[])
        try:
            private_store.push_if_changed()
            st.session_state.res = "ALLOWED"
        except access.OwnerOnly:
            st.session_state.res = "refused"
    at = AppTest.from_function(script, default_timeout=60).run()
    assert at.session_state["res"] == "refused" and not store.exists()


def test_store_off_by_default(monkeypatch):
    monkeypatch.delenv("SAHAY_STORE", raising=False)
    private_store._state.update(pulled=False)
    assert not private_store.enabled() and private_store.pull_once() is False


# ---- contacts: each visitor's own, in their own browser ---------------------------------------------------------------------------
def test_sanitize_drops_junk_and_caps():
    from components.browserstore import sanitize
    good = {"name": "Asha", "phone": "+91 98765 43210", "role": "Patient"}
    raw = json.dumps({"contacts": [good, {"name": "", "phone": "1"}, {"name": "X", "phone": "<script>"}, "nonsense"] + [good] * 40,
                      "helplines": [{"label": "Clinic", "phone": "12345"}, {"label": "", "phone": ""}]})
    out = sanitize(raw)
    assert 0 < len(out["contacts"]) <= 20 and all(c["demo"] is False for c in out["contacts"]) and len(out["helplines"]) == 1
    assert sanitize("not json") == {"contacts": [], "helplines": []} and sanitize(None) == {"contacts": [], "helplines": []}


def test_contacts_restore_once(hosted):
    def script():
        import json
        import streamlit as st
        from components import browserstore
        msg = {"loaded": json.dumps({"contacts": [{"name": "Asha", "phone": "+91 98765 43210"}], "helplines": []})}
        st.session_state.restored = browserstore.hydrate(msg)
        st.session_state.again = browserstore.hydrate(msg)
    at = AppTest.from_function(script, default_timeout=60).run()
    assert not at.exception and at.session_state["restored"] is True and at.session_state["again"] is False


def test_visitors_cannot_see_each_others_contacts(hosted, monkeypatch):
    """Each browser session gets its own temporary database, so one visitor's contacts are invisible to another."""
    import types
    from streamlit.runtime import scriptrunner
    from modules.alerts import household as hh
    me = {"id": "visitor-A"}
    monkeypatch.setattr(scriptrunner, "get_script_run_ctx", lambda *a, **k: types.SimpleNamespace(session_id=me["id"]))
    try:
        hh.save({"contacts": [hh.make_contact("Asha", phone="+91 98765 43210")], "helplines": []})
        assert [c["name"] for c in hh.load()["contacts"]] == ["Asha"]
        me["id"] = "visitor-B"
        assert hh.load()["contacts"] == []
        hh.save({"contacts": [hh.make_contact("Ben", phone="+91 91234 56789")], "helplines": []})
        me["id"] = "visitor-A"
        assert [c["name"] for c in hh.load()["contacts"]] == ["Asha"]
    finally:
        from services import database as db
        for v in ("visitor-A", "visitor-B"):
            (Path(__import__("tempfile").gettempdir()) / "sahay-sessions" / f"{v}.db").unlink(missing_ok=True)


def test_all_pages_load_hosted(hosted):
    at = app().run()
    for page in ("views/contacts.py", "views/homeguard.py", "views/alerts.py", "views/presentation.py", "views/signconnect.py", "views/settings.py"):
        at.switch_page(page).run()
        assert not at.exception, page


def test_no_session_inside_a_running_server_is_not_the_owner(hosted, monkeypatch):
    """A background thread in the live web app has no browser session; it must never be treated as the owner."""
    from streamlit import runtime
    monkeypatch.setattr(access, "_ctx", lambda: None)
    monkeypatch.setattr(runtime, "exists", lambda: True)
    assert not access.is_owner()
    monkeypatch.setattr(runtime, "exists", lambda: False)            # a command-line tool on the owner's own computer
    assert access.is_owner()


def test_hosted_flag_reads_secrets_too(monkeypatch):
    import importlib
    import streamlit as st
    monkeypatch.delenv("SAHAY_PUBLIC", raising=False)
    monkeypatch.setattr(st, "secrets", {"SAHAY_PUBLIC": 1})
    assert settings._public() is True
    monkeypatch.setattr(st, "secrets", {"SAHAY_PUBLIC": "0"})
    assert settings._public() is False
