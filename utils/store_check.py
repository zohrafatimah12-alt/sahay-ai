"""Check the private store BEFORE the event.   Run:  python -m utils.store_check
Needs SAHAY_STORE and HF_TOKEN in the environment (the same values you put in Streamlit Secrets) and `pip install huggingface_hub`.
It lists the store, downloads one small file, and does a write test (adds then removes a tiny marker file). It never prints the token."""
import sys
import tempfile
from pathlib import Path

from services import private_store as ps

if not ps.enabled():
    sys.exit("SAHAY_STORE is not set.")
b = ps.backend()
names = [r for r in b.list() if ps._private(r)]
print(f"Reachable. {len(names)} private files in the store.")
if not names:
    sys.exit("The store is empty: upload your files (see docs/PRIVATE_STORE_FILES.txt) before deploying.")
small = min(names, key=lambda r: len(r))
with tempfile.TemporaryDirectory() as tmp:
    b.download(small, Path(tmp) / "x")
    print(f"Download works ({small}).")
    marker = Path(tmp) / "marker"
    marker.write_text("write test")
    b.commit({".store_check": marker}, [], "store_check: write test")
    b.commit({}, [".store_check"], "store_check: remove write test")
print("Write works. The token can read and write this store.")
