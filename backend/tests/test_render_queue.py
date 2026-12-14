"""Two-lane (colab/local) background RenderQueueManager.

Covers FIFO ordering within a lane, lane independence (a local render and a
Colab render running at the same time), and cancelling a queued item before
it starts. Executors are fakes gated on threading.Events so the assertions
are deterministic without sleeping.
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

import pytest

from backend.app.services.render_queue import RenderQueueManager, WorkerBusyError


def test_lane_resolution_explicit_hints():
    assert RenderQueueManager.resolve_lane({"render_mode": "colab"}) == "colab"
    assert RenderQueueManager.resolve_lane({"render_mode": "kaggle"}) == "colab"
    assert RenderQueueManager.resolve_lane({"render_mode": "local"}) == "local"
    assert RenderQueueManager.resolve_lane({"use_remote": True}) == "colab"
    assert RenderQueueManager.resolve_lane({"use_remote": False}) == "local"
    assert RenderQueueManager.resolve_lane({"remote_url": "https://worker.example"}) == "colab"
    # Explicit lane wins over everything else.
    assert RenderQueueManager.resolve_lane({"lane": "local", "render_mode": "colab"}) == "local"
    assert RenderQueueManager.resolve_lane({"lane": "colab", "render_mode": "local"}) == "colab"


def test_fifo_ordering_within_single_lane():
    executed: list[str] = []
    blocker_started = threading.Event()
    release_blocker = threading.Event()

    def fake_executor(item, payload, on_progress, on_stage):
        executed.append(item["job_id"])
        on_stage("Rendering")
        on_progress(0.5, frames_total=100)
        if item["job_id"] == "blocker":
            blocker_started.set()
            assert release_blocker.wait(timeout=5)
        on_progress(1.0, frames_total=100)
        return {"video_url": f"/api/jobs/{item['job_id']}/video", "frames_total": 100}

    manager = RenderQueueManager(executor=fake_executor)
    try:
        blocker = manager.enqueue(job_id="blocker", lane="local")
        assert blocker_started.wait(timeout=5)
        queued = [manager.enqueue(job_id=f"job-{n}", lane="local") for n in (2, 3, 4)]
        # The lane is busy with the blocker, so the rest must still be queued in order.
        assert [i["job_id"] for i in manager.list_items()] == ["blocker", "job-2", "job-3", "job-4"]
        assert all(manager.get_item(i["queue_id"])["status"] == "queued" for i in queued)

        release_blocker.set()
        assert manager.wait_idle(timeout=5)
        assert executed == ["blocker", "job-2", "job-3", "job-4"]
        snap = manager.snapshot()
        assert snap["active_count"] == 0
        assert snap["queued_count"] == 0
        assert all(i["status"] == "done" for i in snap["items"])
        assert snap["items"][0]["frames_rendered"] == 100
        assert snap["items"][0]["output_url"] == "/api/jobs/blocker/video"
    finally:
        release_blocker.set()
        manager.shutdown()


def test_colab_and_local_lanes_run_concurrently():
    local_started = threading.Event()
    colab_started = threading.Event()
    release_local = threading.Event()
    release_colab = threading.Event()
    executed: list[str] = []

    def fake_executor(item, payload, on_progress, on_stage):
        executed.append(item["job_id"])
        if item["lane"] == "local":
            local_started.set()
            assert release_local.wait(timeout=5)
        else:
            colab_started.set()
            assert release_colab.wait(timeout=5)
        on_progress(1.0, frames_total=10)
        return {"frames_total": 10}

    manager = RenderQueueManager(executor=fake_executor)
    try:
        manager.enqueue(job_id="local-job", lane="local", payload={"visual_render_mode": "2d_frames"})
        manager.enqueue(job_id="colab-job", lane="colab", payload={"render_mode": "colab"})
        # Both lanes must be inside their executors at the same time: if the lanes
        # shared a worker, the second started-event would never fire here.
        assert local_started.wait(timeout=5)
        assert colab_started.wait(timeout=5)

        snap = manager.snapshot()
        assert snap["active_count"] == 2
        by_job = {i["job_id"]: i for i in snap["items"]}
        assert by_job["local-job"]["lane"] == "local"
        assert by_job["local-job"]["composition_id"] == "Deadlock2DShort"
        assert by_job["local-job"]["status"] == "running"
        assert by_job["colab-job"]["lane"] == "colab"
        assert by_job["colab-job"]["status"] == "running"

        release_local.set()
        release_colab.set()
        assert manager.wait_idle(timeout=5)
        assert set(executed) == {"local-job", "colab-job"}
        assert all(i["status"] == "done" for i in manager.list_items())
    finally:
        release_local.set()
        release_colab.set()
        manager.shutdown()


def test_cancelling_queued_item_skips_execution():
    executed: list[str] = []
    blocker_started = threading.Event()
    release_blocker = threading.Event()

    def fake_executor(item, payload, on_progress, on_stage):
        executed.append(item["job_id"])
        if item["job_id"] == "blocker":
            blocker_started.set()
            assert release_blocker.wait(timeout=5)
        return {"frames_total": 10}

    manager = RenderQueueManager(executor=fake_executor)
    try:
        blocker = manager.enqueue(job_id="blocker", lane="local")
        assert blocker_started.wait(timeout=5)
        victim = manager.enqueue(job_id="victim", lane="local")
        assert manager.get_item(victim["queue_id"])["status"] == "queued"
        # A running item cannot be cancelled.
        with pytest.raises(WorkerBusyError):
            manager.cancel(blocker["queue_id"])

        cancelled = manager.cancel(victim["queue_id"])
        assert cancelled["status"] == "cancelled"
        assert cancelled["finished_at"] is not None
        assert manager.get_item(victim["queue_id"])["status"] == "cancelled"

        release_blocker.set()
        assert manager.wait_idle(timeout=5)
        # The cancelled item was skipped entirely; only the blocker executed.
        assert executed == ["blocker"]
        assert manager.get_item(victim["queue_id"])["status"] == "cancelled"
        assert manager.get_item(blocker["queue_id"])["status"] == "done"
    finally:
        release_blocker.set()
        manager.shutdown()


def test_deleting_finished_item_removes_it():
    def fake_executor(item, payload, on_progress, on_stage):
        return {"frames_total": 10}

    manager = RenderQueueManager(executor=fake_executor)
    try:
        item = manager.enqueue(job_id="quick", lane="colab")
        assert manager.wait_idle(timeout=5)
        assert manager.get_item(item["queue_id"])["status"] == "done"
        result = manager.cancel_or_delete(item["queue_id"])
        assert result["status"] == "deleted"
        assert manager.get_item(item["queue_id"]) is None
        assert manager.list_items() == []
    finally:
        manager.shutdown()
