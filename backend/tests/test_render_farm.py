"""Multi-VM parallel render farm: worker registry, per-VM FIFO queues, parallel
execution across VMs, queued-card cancellation, and ``auto`` shortest-queue routing.

The real Remotion/Colab render is replaced by a controllable fake executor and the
``/health`` ping by a fake probe, but the threading/queueing under test is the real
``RenderFarmManager`` + Studio farm endpoints (no network, no GPU).
"""
from __future__ import annotations

import socket
import sys
import threading
import time
from pathlib import Path

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

import pytest

from backend.app.services.render_queue import RenderFarmManager


def _wait_until(predicate, timeout: float = 5.0, step: float = 0.01) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(step)
    return predicate()


class _FakeFarm:
    """Controllable executor: records start/end order, optionally blocks on a gate."""

    def __init__(self):
        self.lock = threading.Lock()
        self.events: list[tuple[str, str, str]] = []  # (phase, worker_id, job_id)
        self.blocked_jobs: set[str] = set()
        self.release = threading.Event()
        self.release.set()  # non-blocking by default; blocking tests clear it

    def executor(self, item, worker, on_progress, on_stage):
        worker_id = str(worker.get("worker_id") or "")
        job_id = str(item.get("job_id") or "")
        with self.lock:
            self.events.append(("start", worker_id, job_id))
        on_stage("GPU rendering", frames_total=100)
        on_progress(0.5, frames_total=100)
        if job_id in self.blocked_jobs:
            self.release.wait(timeout=10)
        with self.lock:
            self.events.append(("end", worker_id, job_id))
        on_progress(1.0, frames_total=100)
        return {
            "output_url": f"/api/jobs/{job_id}/video",
            "frames_total": 100,
            "composition_id": item.get("composition_id") or "Cartoon3DShort",
        }

    def starts(self) -> list[tuple[str, str]]:
        with self.lock:
            return [(w, j) for phase, w, j in self.events if phase == "start"]


@pytest.fixture()
def farm(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from backend.app.api.routes import studio

    fake = _FakeFarm()
    manager = RenderFarmManager(
        workers_file=tmp_path / "render_workers.json",
        executor=fake.executor,
        probe_fn=lambda url: {"connected": True, "gpu": "T4", "url": url},
    )
    monkeypatch.setattr(studio, "farm_manager", manager)
    app = FastAPI()
    app.include_router(studio.router)
    client = TestClient(app)
    yield client, manager, fake
    fake.release.set()
    manager.shutdown()


def _add_vm(client, name: str, url: str):
    resp = client.post("/api/studio/farm/workers", json={"name": name, "url": url})
    assert resp.status_code == 200, resp.text
    return resp.json()["worker"]


# --------------------------------------------------------------------------------------
# (1) Adding vm1 and vm2 (+ persistence / update-in-place / farm snapshot shape)
# --------------------------------------------------------------------------------------


def test_add_vm1_and_vm2(farm, tmp_path):
    client, manager, _fake = farm
    vm1 = _add_vm(client, "vm1", "https://vm1.trycloudflare.com")
    vm2 = _add_vm(client, "vm2", "https://vm2.trycloudflare.com")

    assert vm1["worker_id"] == "vm1" and vm1["name"] == "vm1"
    assert vm1["status"] == "online" and vm1["gpu"] == "T4"
    assert vm2["worker_id"] == "vm2" and vm2["url"] == "https://vm2.trycloudflare.com"

    snap = client.get("/api/studio/farm").json()
    assert {w["worker_id"] for w in snap["workers"]} == {"vm1", "vm2"}
    assert snap["items"] == []
    for worker in snap["workers"]:
        assert set(worker) >= {"worker_id", "name", "url", "status", "gpu", "active_job_id", "queue"}

    # Persisted to the lightweight JSON registry + survives a fresh manager.
    persisted = tmp_path / "render_workers.json"
    assert persisted.is_file()
    reloaded = RenderFarmManager(
        workers_file=persisted,
        executor=lambda i, w, p, s: {},
        probe_fn=lambda url: {"connected": True},
        start_threads=False,
    )
    assert {w["worker_id"] for w in reloaded.snapshot()["workers"]} == {"vm1", "vm2"}

    # Re-posting the same name updates in place (no duplicate worker/queue thread reset).
    updated = _add_vm(client, "vm1", "https://vm1-new.trycloudflare.com")
    assert updated["worker_id"] == "vm1"
    snap = client.get("/api/studio/farm").json()
    assert len(snap["workers"]) == 2
    assert next(w for w in snap["workers"] if w["worker_id"] == "vm1")["url"] == "https://vm1-new.trycloudflare.com"


# --------------------------------------------------------------------------------------
# (2) Parallel execution across vm1 and vm2
# --------------------------------------------------------------------------------------


def test_parallel_execution_across_vm1_and_vm2(farm):
    client, manager, fake = farm
    _add_vm(client, "vm1", "https://vm1.trycloudflare.com")
    _add_vm(client, "vm2", "https://vm2.trycloudflare.com")

    fake.blocked_jobs = {"job-a", "job-b"}
    fake.release.clear()

    r1 = client.post("/api/studio/farm/enqueue", json={"worker_id": "vm1", "job_id": "job-a", "scale": 0.5})
    r2 = client.post("/api/studio/farm/enqueue", json={"worker_id": "vm2", "job_id": "job-b", "scale": 1.0})
    assert r1.status_code == 200 and r2.status_code == 200, (r1.text, r2.text)
    assert r1.json()["item"]["worker_id"] == "vm1"
    assert r2.json()["item"]["worker_id"] == "vm2"

    # Both renders must be *started* while neither has finished — a single shared
    # worker thread would leave job-b queued behind the blocked job-a forever.
    assert _wait_until(lambda: {j for _w, j in fake.starts()} == {"job-a", "job-b"}), fake.events
    snap = manager.snapshot()
    assert {i["job_id"]: i["status"] for i in snap["items"]} == {"job-a": "running", "job-b": "running"}
    running = next(i for i in snap["items"] if i["job_id"] == "job-a")
    assert running["frames_total"] == 100 and running["frames_rendered"] == 50
    assert "GPU" in running["stage"]

    fake.release.set()
    assert manager.wait_idle(timeout=5)
    snap = manager.snapshot()
    assert {i["status"] for i in snap["items"]} == {"done"}
    assert all(i["output_url"].endswith("/video") for i in snap["items"])


# --------------------------------------------------------------------------------------
# (3) FIFO order within vm1
# --------------------------------------------------------------------------------------


def test_fifo_order_within_vm1(farm):
    client, manager, fake = farm
    _add_vm(client, "vm1", "https://vm1.trycloudflare.com")

    fake.blocked_jobs = {"job-1"}
    fake.release.clear()
    for job_id in ("job-1", "job-2", "job-3"):
        resp = client.post("/api/studio/farm/enqueue", json={"worker_id": "vm1", "job_id": job_id})
        assert resp.status_code == 200, resp.text

    assert _wait_until(lambda: fake.starts() == [("vm1", "job-1")]), fake.events
    fake.release.set()
    assert manager.wait_idle(timeout=5)
    assert fake.starts() == [("vm1", "job-1"), ("vm1", "job-2"), ("vm1", "job-3")]


# --------------------------------------------------------------------------------------
# (4) Cancelling a queued card with DELETE (+ running guards)
# --------------------------------------------------------------------------------------


def test_cancel_queued_card_with_delete(farm):
    client, manager, fake = farm
    _add_vm(client, "vm1", "https://vm1.trycloudflare.com")

    fake.blocked_jobs = {"job-run"}
    fake.release.clear()
    running = client.post("/api/studio/farm/enqueue", json={"worker_id": "vm1", "job_id": "job-run"}).json()["item"]
    queued = client.post("/api/studio/farm/enqueue", json={"worker_id": "vm1", "job_id": "job-queued"}).json()["item"]
    assert _wait_until(lambda: fake.starts() == [("vm1", "job-run")]), fake.events

    # A running item and its VM cannot be cancelled/removed mid-render.
    assert client.delete(f"/api/studio/farm/queue/{running['queue_id']}").status_code == 409
    assert client.delete("/api/studio/farm/workers/vm1").status_code == 409

    # Cancelling the queued card: status becomes "cancelled" and it never executes.
    resp = client.delete(f"/api/studio/farm/queue/{queued['queue_id']}")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "cancelled"
    by_id = {i["queue_id"]: i for i in client.get("/api/studio/farm").json()["items"]}
    assert by_id[queued["queue_id"]]["status"] == "cancelled"

    # Deleting the cancelled card removes it entirely.
    resp = client.delete(f"/api/studio/farm/queue/{queued['queue_id']}")
    assert resp.status_code == 200 and resp.json()["status"] == "deleted"

    fake.release.set()
    assert manager.wait_idle(timeout=5)
    assert fake.starts() == [("vm1", "job-run")]  # cancelled job never started
    assert queued["queue_id"] not in {i["queue_id"] for i in manager.snapshot()["items"]}

    # Unknown ids are 404s; removing the (now idle) VM works.
    assert client.delete(f"/api/studio/farm/queue/{queued['queue_id']}").status_code == 404
    assert client.delete("/api/studio/farm/workers/vm1").status_code == 200
    remaining = client.get("/api/studio/farm").json()["workers"]
    assert [w["worker_id"] for w in remaining] == ["local"]  # built-in fallback only


# --------------------------------------------------------------------------------------
# (5) "auto" routing to the shorter queue
# --------------------------------------------------------------------------------------


def test_auto_routes_to_shorter_queue(farm):
    client, manager, fake = farm
    _add_vm(client, "vm1", "https://vm1.trycloudflare.com")
    _add_vm(client, "vm2", "https://vm2.trycloudflare.com")

    fake.blocked_jobs = {"job-a", "job-b"}
    fake.release.clear()
    client.post("/api/studio/farm/enqueue", json={"worker_id": "vm1", "job_id": "job-a"})
    client.post("/api/studio/farm/enqueue", json={"worker_id": "vm1", "job_id": "job-b"})
    assert _wait_until(lambda: fake.starts() == [("vm1", "job-a")]), fake.events

    # vm1 has 1 running + 1 queued; vm2 is empty -> auto must land on vm2.
    resp = client.post("/api/studio/farm/enqueue", json={"worker_id": "auto", "job_id": "job-c", "scale": 0.5})
    assert resp.status_code == 200, resp.text
    item = resp.json()["item"]
    assert item["worker_id"] == "vm2"
    assert item["status"] == "queued"
    assert item["scale"] == 0.5
    assert set(item) >= {
        "queue_id", "worker_id", "job_id", "episode_title", "composition_id", "scale",
        "concurrency", "status", "stage", "frames_rendered", "frames_total",
        "output_url", "error", "created_at",
    }

    fake.release.set()
    assert manager.wait_idle(timeout=5)
    assert ("vm2", "job-c") in fake.starts()


# --------------------------------------------------------------------------------------
# (6) Polling resilience: survives transient gaierror, recovers on success
# --------------------------------------------------------------------------------------


def test_poll_survives_3_gaierror_then_succeeds(tmp_path, monkeypatch):
    from backend.app.engines import colab_client

    props_file = tmp_path / "remotion_props.json"
    props_file.write_text("{}", encoding="utf-8")
    audio_wav = tmp_path / "mix.wav"
    audio_wav.write_bytes(b"RIFF....WAVE....")
    out_mp4 = tmp_path / "out.mp4"

    call_count = {"n": 0}

    class _Resp:
        def __init__(self, status_code=200, json_data=None, content=b""):
            self.status_code = status_code
            self._json = dict(json_data or {})
            self.content = content

        def json(self):
            return dict(self._json)

        def read(self):
            return self.content

        def iter_bytes(self, chunk_size=1024 * 256):
            yield b"x" * 20000

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_post(*args, **kwargs):
        return _Resp(status_code=200, json_data={"job_id": "render-abc"})

    def fake_get(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] <= 3:
            raise socket.gaierror(-2, "Name or service not known")
        return _Resp(status_code=200, json_data={"status": "done"})

    def fake_stream(*args, **kwargs):
        return _Resp(status_code=200, content=b"fake mp4 data " * 1000)

    monkeypatch.setattr(colab_client.httpx, "post", fake_post)
    monkeypatch.setattr(colab_client.httpx, "get", fake_get)
    monkeypatch.setattr(colab_client.httpx, "stream", fake_stream)

    result = colab_client.render_on_colab(
        props_file=props_file,
        audio_wav=audio_wav,
        out_mp4=out_mp4,
        url="https://example.trycloudflare.com",
    )
    assert result == out_mp4
    assert out_mp4.is_file()
    assert call_count["n"] == 4  # 3 transient gaierror failures + 1 success
