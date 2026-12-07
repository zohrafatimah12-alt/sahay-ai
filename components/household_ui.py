"""Household and emergency-contact editor, used by the Emergency Contacts page and by HomeGuard."""
import streamlit as st

from components.incident_ui import household
from modules.alerts import household as hh


def _remove(contact_id):
    h = household()
    h["contacts"] = [c for c in h["contacts"] if c["id"] != contact_id]
    if not st.session_state.get("demo_household"):
        hh.save(h)


def _remove_line(line_id):
    h = household()
    h["helplines"] = [x for x in h["helplines"] if x["id"] != line_id]
    if not st.session_state.get("demo_household"):
        hh.save(h)


def use_demo():
    st.session_state.household = hh.demo_household()
    st.session_state.demo_household = True


def use_saved():
    st.session_state.household = hh.load()
    st.session_state.demo_household = False


def render(prefix=""):
    demo_mode = st.session_state.get("demo_household", False)
    h = household()
    if demo_mode:
        st.warning("Demo contacts (fictional people) are in use. They are not saved.")
        st.button("Go back to my saved household", on_click=use_saved)
    st.caption("Contacts stay on this computer. They are never logged or sent anywhere.")
    for c in h["contacts"]:
        a, b = st.columns([5, 1])
        a.write(f"**{c['name']}** · {c['role']} · {c['relationship'] or '—'} · {c['phone'] or 'no number'} · {c['method']} · "
                + ("receives alerts" if c["notify"] or c["role"] == hh.ROLES[0] else "does not receive alerts"))
        b.button("Remove", key=f"{prefix}rm{c['id']}", on_click=_remove, args=(c["id"],))
    st.subheader("Who should receive alerts?")
    count = st.number_input("How many people in total (the patient plus family members and caregivers)?", 1, 8,
                            max(len(h["contacts"]), 3), key=prefix+"hh_count")
    with st.form(prefix+"household_form"):
        rows = []
        for i in range(int(count)):
            old = h["contacts"][i] if i < len(h["contacts"]) else {}
            st.markdown(f"**Person {i + 1}**")
            r1 = st.columns(3)
            name = r1[0].text_input("Name", old.get("name", ""), key=f"{prefix}n{i}", max_chars=60)
            rel = r1[1].text_input("Relationship", old.get("relationship", ""), key=f"{prefix}r{i}", max_chars=40)
            phone = r1[2].text_input("Phone number", old.get("phone", ""), key=f"{prefix}p{i}", max_chars=20)
            r2 = st.columns(3)
            role = r2[0].selectbox("Role", hh.ROLES, index=hh.ROLES.index(old.get("role", hh.ROLES[0] if i == 0 else hh.ROLES[2])), key=f"{prefix}ro{i}")
            method = r2[1].selectbox("Preferred alert method", hh.METHODS, index=hh.METHODS.index(old.get("method", hh.METHODS[0])), key=f"{prefix}m{i}")
            notify = r2[2].checkbox("Receives alerts", old.get("notify", True), key=f"{prefix}no{i}")
            rows.append((old.get("id"), name, rel, phone, method, role, notify))
        saved = st.form_submit_button("Save household", type="primary", disabled=demo_mode)
    if saved:
        try:
            contacts = []
            for cid, name, rel, phone, method, role, notify in rows:
                if not name.strip():
                    continue
                c = hh.make_contact(name, rel, phone, method, role, notify)
                if cid:
                    c["id"] = cid
                contacts.append(c)
            bad = hh.validate(contacts)
            if bad:
                st.error(" ".join(bad))
            else:
                h["contacts"] = contacts
                hh.save(h)
                st.success("Household saved on this computer.")
                st.rerun()
        except ValueError as e:
            st.error(str(e))
    st.caption("Text message and WhatsApp are listed only as a preference: this prototype cannot send either.")
    st.subheader("Emergency helplines you have configured")
    st.caption("No helpline numbers are built in. Add only numbers you have checked yourself. Calls always need your own click.")
    for x in h["helplines"]:
        a, b = st.columns([5, 1])
        a.write(f"**{x['label']}** · {x['phone']}")
        b.button("Remove", key=f"{prefix}rl{x['id']}", on_click=_remove_line, args=(x["id"],))
    with st.form(prefix+"helpline_form", clear_on_submit=True):
        c1, c2 = st.columns(2)
        label, number = c1.text_input("Name (for example, your local ambulance service)", max_chars=60), c2.text_input("Number", max_chars=20)
        if st.form_submit_button("Add helpline", disabled=demo_mode):
            try:
                h["helplines"].append(hh.helpline(label, number))
                hh.save(h)
                st.rerun()
            except ValueError as e:
                st.error(str(e))

