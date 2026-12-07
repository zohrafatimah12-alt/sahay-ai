"""HomeGuard household set-up and possible-event alerts. Nothing here uses a camera."""
from datetime import datetime, timedelta

import pytest
from streamlit.testing.v1 import AppTest

from config import settings
from modules.alerts import household as hh
from modules.alerts import incidents as inc

T0 = datetime(2026, 12, 6, 12, 0, 0)


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DB_PATH", tmp_path / "t.db")


@pytest.fixture
def home():
    return hh.demo_household()["contacts"]


def test_household_validation_and_phone_handling():
    me = hh.make_contact("Asha", role="Patient")
    nobody = hh.validate([me])
    assert any("receive alerts" in p for p in nobody)
    kin = hh.make_contact("Ravi", "Son", "+91 98765 43210", role="Primary caregiver")
    assert hh.validate([me, kin]) == []
    assert hh.validate([kin])[0].startswith("Choose who the patient")
    with pytest.raises(ValueError):
        hh.make_contact("", role="Patient")
    with pytest.raises(ValueError):
        hh.make_contact("X", phone="call me")
    assert hh.tel_href("+91 98765-43210") == "tel:+919876543210"
    assert hh.tel_href("abc") is None and hh.tel_href("") is None


def test_household_is_saved_locally_and_edited_or_removed():
    h = {"contacts": [hh.make_contact("Asha", role="Patient"), hh.make_contact("Ravi", phone="12345")], "helplines": []}
    hh.save(h)
    again = hh.load()
    assert [c["name"] for c in again["contacts"]] == ["Asha", "Ravi"]
    again["contacts"] = [c for c in again["contacts"] if c["name"] != "Ravi"]
    hh.save(again)
    assert len(hh.load()["contacts"]) == 1


def test_no_helpline_is_ever_built_in_and_calls_come_only_from_configuration(home):
    assert hh.blank()["helplines"] == [] and hh.load()["helplines"] == []
    assert all(o["href"] is None for o in hh.call_options(home, []))      # fictional numbers never become call links
    line = hh.helpline("Local ambulance (checked by me)", "108")
    opts = hh.call_options(home, [line])
    assert [o["href"] for o in opts if o["href"]] == ["tel:108"]
    real = hh.make_contact("Ravi", phone="+91 99999 11111")
    assert hh.call_options([real], [])[0]["href"] == "tel:+919999911111"
    with pytest.raises(ValueError):
        hh.helpline("", "108")


def test_alert_creation_names_recipients_and_labels_a_simulation(home):
    s = inc.new_state()
    a = inc.create_alert(s, "possible_fall", hh.recipients(home), now=T0)
    assert a["simulated"] and a["status"] == inc.OPEN and a["time"] == "12:00:00"
    assert a["recipients"] == ["Demo Patient", "Demo Caregiver A", "Demo Caregiver B"]
    assert inc.message(a) == "Please check on the person."
    assert "SIMULATED — not detected by the camera" in s["history"][0]["detail"]
    assert inc.SIMULATED_LABEL.startswith("SIMULATED")


def test_only_unselected_contacts_are_left_out(home):
    home[2]["notify"] = False
    a = inc.create_alert(inc.new_state(), "possible_injury", hh.recipients(home), now=T0)
    assert "Demo Caregiver B" not in a["recipients"] and "Demo Patient" in a["recipients"]


def test_statuses_that_are_not_events_create_no_alert(home):
    s = inc.new_state()
    assert inc.create_alert(s, "no_event", home) is None and inc.create_alert(s, "unable", home) is None
    assert s["alerts"] == []
    with pytest.raises(ValueError):
        inc.create_alert(s, "made_up", home)


def test_duplicate_alerts_do_not_flood(home):
    s = inc.new_state()
    r = hh.recipients(home)
    assert inc.create_alert(s, "possible_fall", r, now=T0)
    assert inc.create_alert(s, "possible_fall", r, now=T0 + timedelta(seconds=5)) is None   # still active
    assert inc.create_alert(s, "possible_faint", r, now=T0 + timedelta(seconds=5))           # different kind
    inc.dismiss(s, 1, "Demo Caregiver A", True, now=T0 + timedelta(seconds=10))
    assert inc.create_alert(s, "possible_fall", r, now=T0 + timedelta(seconds=20)) is None   # inside cooldown
    assert inc.create_alert(s, "possible_fall", r, now=T0 + timedelta(seconds=inc.COOLDOWN_SECONDS + 1))
    assert len(s["alerts"]) == 3


def test_acknowledgement_records_who_responded(home):
    s = inc.new_state()
    a = inc.create_alert(s, "possible_fall", hh.recipients(home), now=T0)
    assert inc.acknowledge(s, a["id"], "Demo Caregiver A", now=T0)
    assert a["status"] == inc.CHECKING and a["responder"] == "Demo Caregiver A"
    assert s["history"][-1]["actor"] == "Demo Caregiver A"
    assert not inc.acknowledge(s, 999, "x")


def test_dismissal_needs_confirmation(home):
    s = inc.new_state()
    a = inc.create_alert(s, "possible_faint", hh.recipients(home), now=T0)
    assert not inc.dismiss(s, a["id"], "Demo Caregiver A", confirmed=False)
    assert a["status"] == inc.OPEN
    assert inc.dismiss(s, a["id"], "Demo Caregiver A", confirmed=True)
    assert a["status"] == inc.FALSE_ALARM and a not in inc.active(s)
    assert not inc.dismiss(s, a["id"], "Demo Caregiver A", confirmed=True)   # already closed


def test_escalation_returns_configured_options_and_places_no_call(home):
    s = inc.new_state()
    a = inc.create_alert(s, "possible_fall", hh.recipients(home), now=T0)
    opts = hh.call_options(home, [hh.helpline("My helpline", "112")])
    assert inc.escalate(s, a["id"], "Demo Caregiver A", opts, now=T0) == opts
    assert a["status"] == inc.NEEDS_HELP and a["escalated"]
    assert "no call was placed" in s["history"][-1]["detail"]
    assert inc.acknowledge(s, a["id"], "Demo Caregiver B") and a["status"] == inc.NEEDS_HELP   # help is not downgraded
    assert inc.escalate(s, 42, "x", []) is None


def test_caregiver_sos_alerts_patient_and_the_other_contacts(home):
    s = inc.new_state()
    sender = home[1]
    a = inc.sos(s, sender, home, now=T0)
    assert a["simulated"] and a["kind"] == "sos"
    assert sender["name"] not in a["recipients"] and "Demo Patient" in a["recipients"] and "Demo Caregiver B" in a["recipients"]
    assert inc.sos(s, sender, home, now=T0 + timedelta(seconds=3)) is None                     # held back
    assert inc.sos(s, home[2], home, now=T0 + timedelta(seconds=3))                            # someone else may


def test_clear_demo_removes_simulated_alerts_only(home):
    s = inc.new_state()
    inc.create_alert(s, "possible_fall", hh.recipients(home), simulated=True, now=T0)
    inc.create_alert(s, "possible_faint", hh.recipients(home), simulated=False, now=T0)
    assert inc.clear_demo(s) == 1
    assert [a["kind"] for a in s["alerts"]] == ["possible_faint"] and all(x["alert"] == 2 for x in s["history"])


def test_notification_outcome_comes_only_from_the_browser(home):
    s = inc.new_state()
    a = inc.create_alert(s, "possible_fall", hh.recipients(home), now=T0)
    assert a["notification"] == "not requested" and inc.pending_notifications(s) == [a]
    inc.note_notification(s, a["id"], "not shown: notifications are blocked in this browser")
    assert inc.pending_notifications(s) == [] and "blocked" in a["notification"]


def test_status_never_says_no_event_or_safe_without_a_detector():
    for cam in ("stopped", "denied", "unavailable", "active"):
        kind, why = inc.assess_status(cam)
        assert kind == "unable" and "safe" not in why.lower().replace("fall or injury", "")
    assert "no working" in inc.assess_status("active")[1]


# ---------------------------------------------------------------- the page itself
def _page():
    at = AppTest.from_file(str(settings.ROOT / "app.py"), default_timeout=60).run()
    at.switch_page("views/homeguard.py").run()
    return at


def _html(at):
    return " ".join(str(e.proto.body) for e in at.get("html"))


def _button(at, label):
    return next(b for b in at.button if label in b.label)


def test_page_shows_notice_and_refuses_to_simulate_without_a_household():
    at = _page()
    assert not at.exception
    assert "Prototype only" in _html(at)
    _button(at, "Simulate: Possible fall").click().run()
    assert any("Set up the household first" in i.value for i in at.info)
    assert 'role="alert"' not in _html(at)


def test_page_full_demo_flow_labels_simulation_and_supports_responses():
    at = _page()
    _button(at, "Load demo contacts").click().run()
    _button(at, "Simulate: Possible fall").click().run()
    html = _html(at)
    assert "SIMULATED — not detected by the camera" in html and "Please check on the person." in html
    _button(at, "Simulate: Possible fall").click().run()          # duplicate
    assert html.count('role="alert"') == _html(at).count('role="alert"')
    _button(at, "I’m checking").click().run()
    assert "CHECKING" in _html(at)
    _button(at, "False alarm").click().run()
    assert any("Dismiss this alert" in w.value for w in at.warning)      # asks first
    _button(at, "Yes, dismiss it").click().run()
    assert 'role="alert"' not in _html(at)
    _button(at, "Send SOS").click().run()
    assert "Caregiver SOS" in _html(at)
    _button(at, "Reset the whole demo").click().run()
    assert 'role="alert"' not in _html(at)
    assert not at.exception
