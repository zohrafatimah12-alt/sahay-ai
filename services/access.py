"""Owner-only access to sign learning on a hosted deployment.

On a hosted deployment (SAHAY_PUBLIC=1) only the owner may teach signs, upload teaching recordings, train, promote or delete.
The owner proves who they are with a passphrase. Only a salted scrypt hash of it is stored (as the host secret
SAHAY_OWNER_HASH); the passphrase itself is never stored or logged. Visitors cannot reach the owner state: it lives in the
server-side session, and every function that changes sign data checks it again (require_owner) so hiding a button is never
the only protection. On the owner's own computer (SAHAY_PUBLIC unset) nothing changes: everything is allowed."""
import hashlib
import hmac
import os
import secrets
import threading
import time

import streamlit as st

from config import settings

SESSION_SECONDS = 2 * 60 * 60        # an owner sign-in expires after two hours
MAX_FAILS, WINDOW, LOCK = 5, 600, 300  # 5 wrong passphrases in 10 minutes (counted for the whole server) lock sign-in for 5 minutes
MIN_LENGTH = 12
_fails, _lock = [], threading.Lock()


class OwnerOnly(ValueError):
    """Raised when someone other than the owner tries to change sign data. A ValueError so existing screens show its message."""


def _stored_hash():
    value = os.environ.get("SAHAY_OWNER_HASH", "")
    if not value:
        try:
            value = st.secrets.get("SAHAY_OWNER_HASH", "")
        except Exception:
            value = ""
    return value


def make_hash(passphrase):
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(passphrase.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${digest.hex()}"


def _matches(passphrase, stored):
    try:
        kind, salt, want = stored.split("$")
        if kind != "scrypt":
            return False
        got = hashlib.scrypt(passphrase.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1, dklen=32)
        return hmac.compare_digest(got, bytes.fromhex(want))
    except Exception:
        return False


def configured():
    return bool(_stored_hash())


def _ctx():
    from streamlit.runtime.scriptrunner import get_script_run_ctx
    return get_script_run_ctx()


def is_owner():
    if not settings.PUBLIC:
        return True                      # the owner's own computer
    if _ctx() is None:
        # No browser session. That is only legitimate for a command-line tool on the owner's own machine. If the Streamlit server is
        # running (a background thread inside the web app), there is no owner, so refuse.
        from streamlit import runtime
        return not runtime.exists()
    until = st.session_state.get("owner_until", 0)
    return bool(until) and until > time.time()


def require_owner():
    if not is_owner():
        raise OwnerOnly("Only the owner can change learned signs or training data. Signing in as owner is under Teach Signs.")


def _recent():
    now = time.time()
    _fails[:] = [t for t in _fails if now - t < WINDOW]
    return len(_fails)


def sign_in(passphrase):
    """(True, message) when the passphrase is right. Slows down guessing for everyone, not just one browser tab."""
    stored = _stored_hash()
    if not stored:
        return False, "Owner sign-in is not set up on this server, so sign learning stays locked."
    with _lock:
        if _recent() >= MAX_FAILS and time.time() - max(_fails) < LOCK:
            return False, "Too many wrong attempts. Sign-in is paused for a few minutes."
    if _matches(passphrase or "", stored):
        with _lock:
            _fails.clear()
        st.session_state.owner_until = time.time() + SESSION_SECONDS
        return True, "Signed in as owner."
    with _lock:
        _fails.append(time.time())
    time.sleep(1)                          # a small delay on every wrong guess
    return False, "That passphrase is not correct."


def sign_out():
    st.session_state.pop("owner_until", None)


def panel():
    """The owner sign-in box. Returns True when the owner is signed in (or the app is running on the owner's computer)."""
    if not settings.PUBLIC:
        return True
    if is_owner():
        a, b = st.columns([4, 1])
        a.success("Signed in as owner. Teaching, training and promotion are available for this session.")
        b.button("Sign out", key="owner_out", on_click=sign_out)
        return True
    st.info("Teaching, uploading teaching recordings, training, promotion and deleting learned signs are **owner-only** on this site. "
            "Everyone can use Sign Recognition with the signs already taught.")
    with st.form("owner_form", clear_on_submit=True):
        phrase = st.text_input("Owner passphrase", type="password")
        if st.form_submit_button("Sign in as owner"):
            ok, msg = sign_in(phrase)
            (st.success if ok else st.error)(msg)
            if ok:
                st.rerun()
    return False
