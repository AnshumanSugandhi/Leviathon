"""Global pytest isolation: keep every test write out of the live `data/` directory.

The backend stores the Channel Library and the Instagram queue under
``settings.data_dir`` (``data/outputs``, ``data/jobs``, ``data/social`` and
``data/instagram.sqlite3``).  Several tests exercise the API with a real
``TestClient`` and would otherwise create real jobs / queue rows in the live
Studio library.  This autouse fixture redirects that root into pytest's
per-test ``tmp_path`` and empties the in-memory singletons that were populated
from the live directory at import time.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.core import upload_scheduler
from backend.app.core.config import settings
from backend.app.core.jobs import job_store
from backend.app.services import instagram_scheduler


@pytest.fixture(autouse=True)
def _isolate_live_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Redirect job storage + IG queue DB to ``tmp_path`` for every test.

    ``job_store``, the upload scheduler queue file and the Instagram SQLite DB
    all derive their on-disk location from ``settings.data_dir``.  A single
    redirect therefore isolates all of them.  The singleton stores are also
    cleared so nothing loaded from the live directory at import time can be
    written back to a live path by a test calling ``save()``/``delete()``.
    """
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "data_dir", data_dir)

    # job_store is created at import time and loaded the live jobs into memory.
    with job_store._lock:
        original_jobs = job_store._jobs
        job_store._jobs = {}

    # Upload scheduler persists to <data_dir>/social/schedule.json.
    with upload_scheduler._lock:
        original_items = upload_scheduler._items
        original_loaded = upload_scheduler._loaded
        upload_scheduler._items = []
        upload_scheduler._loaded = False

    # Force the IG scheduler to initialise against the isolated DB path.
    original_ig_initialized = instagram_scheduler._initialized_path
    instagram_scheduler._initialized_path = None

    # Never auto-start the background scheduler daemon during tests.
    monkeypatch.setattr(upload_scheduler, "start_scheduler", lambda: None)

    try:
        yield
    finally:
        with job_store._lock:
            job_store._jobs = original_jobs
        with upload_scheduler._lock:
            upload_scheduler._items = original_items
            upload_scheduler._loaded = original_loaded
        instagram_scheduler._initialized_path = original_ig_initialized
