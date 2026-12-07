"""Private, persistent storage for the owner's sign-learning data.

Taught-sign models, saved candidates and teaching recordings live in a PRIVATE store, never in the public code repository.
At start-up the app downloads them into the project folder; after the owner changes anything they are uploaded again, so
what the owner teaches survives restarts. Visitors never reach the store: only the host holds the token, nothing here lists
or serves files, and writes happen only after the owner check in services.access.

Configure with environment variables or host secrets:
  SAHAY_STORE = "hf:OWNER/REPO"   a private Hugging Face *dataset* repository (needs HF_TOKEN, a token limited to that repo)
              = "dir:/some/folder" a plain folder (used for tests and for trying this out on one computer)
Unset: the store is off and the app behaves exactly as it does locally."""
import json
import os
import shutil
import threading
import time
from pathlib import Path

from config import settings

ROOT = settings.ROOT
# What is private. Public weights (yolov8n.pt, hand_landmarker.task) are part of the code repository and are not listed here.
DIRS = ["models/candidates", "models/static_candidates", "datasets/my_landmarks", "datasets/my_static", "datasets/samples_v2"]
GLOBS = ["models/sign_classifier*.joblib", "models/static_classifier*.joblib", "models/promoted*.json",
         "models/report_v2.json", "models/holdout.json", "models/metrics.json"]
_state = {"pulled": False, "fp": None, "error": "", "last": ""}
_lock = threading.Lock()


def spec():
    value = os.environ.get("SAHAY_STORE", "")
    if not value:
        try:
            import streamlit as st
            value = st.secrets.get("SAHAY_STORE", "")
        except Exception:
            value = ""
    return value


def enabled():
    return bool(spec())


def _token():
    value = os.environ.get("HF_TOKEN", "")
    if not value:
        try:
            import streamlit as st
            value = st.secrets.get("HF_TOKEN", "")
        except Exception:
            value = ""
    return value


def files():
    """Every local file that belongs in the private store, as sorted relative POSIX paths."""
    out = set()
    for d in DIRS:
        if (ROOT / d).is_dir():
            out.update(p.relative_to(ROOT).as_posix() for p in (ROOT / d).rglob("*") if p.is_file())
    for g in GLOBS:
        out.update(p.relative_to(ROOT).as_posix() for p in ROOT.glob(g) if p.is_file())
    return sorted(out)


def fingerprint():
    out = []
    for rel in files():
        s = (ROOT / rel).stat()
        out.append((rel, s.st_size, s.st_mtime_ns))
    return out


# ---- backends: a folder, or a private Hugging Face dataset repository -----------------------------------------------------
class DirBackend:
    def __init__(self, folder):
        self.folder = Path(folder).expanduser()

    def list(self):
        return sorted(p.relative_to(self.folder).as_posix() for p in self.folder.rglob("*") if p.is_file()) if self.folder.is_dir() else []

    def download(self, rel, dest):
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.folder / rel, dest)

    def commit(self, add, delete, message):
        for rel, src in add.items():
            target = self.folder / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)
        for rel in delete:
            (self.folder / rel).unlink(missing_ok=True)


class HFBackend:
    def __init__(self, repo):
        from huggingface_hub import HfApi
        self.repo, self.api, self.token = repo, HfApi(token=_token()), _token()

    def list(self):
        return sorted(self.api.list_repo_files(self.repo, repo_type="dataset"))

    def download(self, rel, dest):
        from huggingface_hub import hf_hub_download
        got = hf_hub_download(self.repo, rel, repo_type="dataset", token=self.token)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(got, dest)

    def commit(self, add, delete, message):
        from huggingface_hub import CommitOperationAdd, CommitOperationDelete
        ops = [CommitOperationAdd(path_in_repo=r, path_or_fileobj=str(s)) for r, s in add.items()]
        ops += [CommitOperationDelete(path_in_repo=r) for r in delete]
        if ops:
            self.api.create_commit(self.repo, ops, repo_type="dataset", commit_message=message)


def backend():
    kind, _, target = spec().partition(":")
    if kind == "dir" and target:
        return DirBackend(target)
    if kind == "hf" and target:
        if not _token():
            raise RuntimeError("HF_TOKEN is not set, so the private store cannot be reached.")
        return HFBackend(target)
    raise RuntimeError("SAHAY_STORE must look like hf:OWNER/REPO or dir:/folder")


def _private(rel):
    return rel.startswith(tuple(d + "/" for d in DIRS)) or any(Path(rel).match(g) for g in GLOBS)


# ---- operations -------------------------------------------------------------------------------------------------------------
def pull_once():
    """Download the private files once per server start. Safe to call on every run."""
    if not enabled() or _state["pulled"]:
        return _state["pulled"]
    with _lock:
        if _state["pulled"]:
            return True
        try:
            b = backend()
            for rel in b.list():
                if _private(rel):
                    b.download(rel, ROOT / rel)
            _state.update(pulled=True, fp=fingerprint(), error="", last=time.strftime("%H:%M:%S"))
        except Exception as e:
            _state["error"] = f"Could not load the private store ({type(e).__name__}). Learned signs may be missing until this is fixed."
    return _state["pulled"]


def push_if_changed(message="Update from the app"):
    """Upload local changes (adds, edits and deletions). Returns (ok, text). It refuses to run unless this server first loaded the
    store, so a failed download can never be mistaken for 'everything was deleted' and wipe the private copy."""
    from services import access
    access.require_owner()
    if not enabled():
        return True, ""
    if not _state["pulled"]:
        return False, _state["error"] or "The private store has not been loaded yet, so nothing was uploaded."
    with _lock:
        now = fingerprint()
        if now == _state["fp"]:
            return True, ""
        try:
            b = backend()
            local = files()
            remote = [r for r in b.list() if _private(r)]
            b.commit({r: ROOT / r for r in local}, [r for r in remote if r not in set(local)], message)
            _state.update(fp=now, error="", last=time.strftime("%H:%M:%S"))
            return True, f"Saved to private storage at {_state['last']}."
        except Exception as e:
            _state["error"] = f"Saved on this server but NOT to private storage ({type(e).__name__}). It may be lost on restart; try again."
            return False, _state["error"]


def status():
    return dict(enabled=enabled(), loaded=_state["pulled"], error=_state["error"], last=_state["last"])
