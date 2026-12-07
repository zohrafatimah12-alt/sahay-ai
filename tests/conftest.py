"""The owner's sign models are not in the code repository; on a hosted server they come from the private store. For the tests, a COPY of the
private seed folder plays the store, so the real seed can never be modified, and anything pulled into the project is removed afterwards."""
import os
import shutil
from pathlib import Path

import pytest

SEED = Path(os.environ.get("SAHAY_TEST_SEED", Path.home() / "sahay-private-seed"))


@pytest.fixture(scope="session")
def store_copy(tmp_path_factory):
    if not (SEED / "models" / "sign_classifier_v2.joblib").exists():
        return None
    dest = tmp_path_factory.mktemp("private-store") / "store"
    shutil.copytree(SEED, dest)
    return dest


@pytest.fixture(scope="session", autouse=True)
def sign_models_from_store(store_copy):
    """Load the private models into the project folder once, the way a hosted start-up does, then remove them at the end."""
    from config import settings
    from services import private_store
    if store_copy is None or settings.SIGN_MODEL_V2.exists():
        yield
        return
    old = os.environ.get("SAHAY_STORE")
    os.environ["SAHAY_STORE"] = f"dir:{store_copy}"
    private_store._state.update(pulled=False)
    private_store.pull_once()
    pulled = private_store.files()
    if old is None:
        os.environ.pop("SAHAY_STORE", None)
    else:
        os.environ["SAHAY_STORE"] = old
    private_store._state.update(pulled=False, fp=None)
    yield
    for rel in pulled:
        (settings.ROOT / rel).unlink(missing_ok=True)
    for d in ("datasets", "models/candidates", "models/static_candidates"):
        shutil.rmtree(settings.ROOT / d, ignore_errors=True)
