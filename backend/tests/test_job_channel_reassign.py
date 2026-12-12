"""Tests for `PATCH /api/jobs/{job_id}/channel` (per-job channel reassignment)."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.core import upload_scheduler
from backend.app.core.config import settings
from backend.app.core.jobs import job_store
from backend.app.main import app
from backend.app.services import instagram_scheduler


@pytest.fixture()
def isolated_job(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    data_dir = tmp_path / "data"
    monkeypatch.setattr(settings, "data_dir", data_dir)

    job_id = "20261210-120000-channeljob"
    job_dir = data_dir / "outputs" / "chupchaap" / job_id
    video_path = job_dir / "clips" / "final.mp4"
    video_path.parent.mkdir(parents=True)
    video_path.write_bytes(bytes(range(256)))

    job = {
        "id": job_id,
        "dir": str(job_dir),
        "channel_id": "chupchaap",
        "title": "Channel Reassign Test",
        "status": "done",
        "options": {"channel_id": "chupchaap"},
    }
    with job_store._lock:
        original_jobs = job_store._jobs
        job_store._jobs = {job_id: job}

    with upload_scheduler._lock:
        original_items = list(upload_scheduler._items)
        original_loaded = upload_scheduler._loaded
        upload_scheduler._items = []
        upload_scheduler._loaded = True

    monkeypatch.setattr(upload_scheduler, "start_scheduler", lambda: None)

    with TestClient(app) as client:
        yield client, job_id, video_path

    with job_store._lock:
        job_store._jobs = original_jobs
    with upload_scheduler._lock:
        upload_scheduler._items = original_items
        upload_scheduler._loaded = original_loaded


def _seed_pending_youtube(job_id: str, channel_id: str = "chupchaap") -> None:
    with upload_scheduler._lock:
        upload_scheduler._items.append(
            {
                "id": "sch_test0001",
                "job_id": job_id,
                "channel_id": channel_id,
                "platform": "youtube",
                "account_id": "",
                "account_name": "",
                "status": "scheduled",
                "mode": "youtube_native",
            }
        )


def _seed_pending_instagram(job_id: str, video_path: Path) -> str:
    scheduled_at = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    post = instagram_scheduler.create_post(job_id, "Reassign me", scheduled_at=scheduled_at)
    assert post["status"] == "SCHEDULED"
    return post["id"]


def _pending_youtube_channel(job_id: str) -> str:
    with upload_scheduler._lock:
        item = next(x for x in upload_scheduler._items if x["job_id"] == job_id)
        return str(item["channel_id"])


def test_reassigns_job_and_pending_schedules(isolated_job):
    client, job_id, video_path = isolated_job
    _seed_pending_youtube(job_id)
    post_id = _seed_pending_instagram(job_id, video_path)

    res = client.patch(f"/api/jobs/{job_id}/channel", json={"channel_id": "deadlock", "update_schedule": True})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["channel_id"] == "deadlock"
    assert body["job"]["channel_id"] == "deadlock"
    assert body["upload_schedule_updated"] == 1
    assert body["instagram_schedule_updated"] == 1

    stored = job_store.get(job_id)
    assert stored is not None
    assert stored["channel_id"] == "deadlock"
    assert stored["options"]["channel_id"] == "deadlock"
    assert _pending_youtube_channel(job_id) == "deadlock"
    ig = next(p for p in instagram_scheduler.list_posts() if p["id"] == post_id)
    assert ig["channel_id"] == "deadlock"
    # Media files stay where they are; only metadata is re-pointed.
    assert video_path.is_file()


def test_update_schedule_false_only_moves_the_job(isolated_job):
    client, job_id, video_path = isolated_job
    _seed_pending_youtube(job_id)
    post_id = _seed_pending_instagram(job_id, video_path)

    res = client.patch(f"/api/jobs/{job_id}/channel", json={"channel_id": "clipper", "update_schedule": False})
    assert res.status_code == 200, res.text
    assert res.json()["upload_schedule_updated"] == 0
    assert res.json()["instagram_schedule_updated"] == 0
    assert _pending_youtube_channel(job_id) == "chupchaap"
    ig = next(p for p in instagram_scheduler.list_posts() if p["id"] == post_id)
    assert ig["channel_id"] == "chupchaap"
    assert job_store.get(job_id)["channel_id"] == "clipper"


def test_unschedulable_rows_fail_instead_of_publishing_to_old_channel(isolated_job, monkeypatch: pytest.MonkeyPatch):
    for var in (
        "IG_TOKEN_DEADLOCK",
        "IG_ACCESS_TOKEN_DEADLOCK",
        "IG_USER_ID_DEADLOCK",
        "IG_TOKEN",
        "IG_ACCESS_TOKEN",
        "IG_USER_ID",
    ):
        monkeypatch.delenv(var, raising=False)
    client, job_id, _ = isolated_job
    with upload_scheduler._lock:
        upload_scheduler._items.extend(
            [
                {
                    "id": "sch_localq",
                    "job_id": job_id,
                    "channel_id": "chupchaap",
                    "platform": "instagram",
                    "account_id": "acc_old",
                    "account_name": "Old IG",
                    "status": "scheduled",
                    "mode": "local_queue",
                },
                {
                    "id": "sch_native",
                    "job_id": job_id,
                    "channel_id": "chupchaap",
                    "platform": "youtube",
                    "account_id": "acc_old",
                    "account_name": "Old YT",
                    "status": "scheduled",
                    "mode": "youtube_native",
                    "post_id": "yt_already_scheduled",
                },
            ]
        )

    res = client.patch(f"/api/jobs/{job_id}/channel", json={"channel_id": "deadlock"})
    assert res.status_code == 200, res.text
    assert res.json()["upload_schedule_updated"] == 2

    items = {i["id"]: i for i in upload_scheduler.list_schedule()["items"]}
    # No account is bound to `deadlock` in this isolated data dir, so the local row must fail
    # rather than silently upload through the old channel's account.
    assert items["sch_localq"]["status"] == "failed"
    assert "no connected instagram account" in items["sch_localq"]["error"].lower()
    # The native YouTube video already exists on the old channel and cannot be moved.
    assert items["sch_native"]["status"] == "failed"
    assert items["sch_native"]["channel_id"] == "deadlock"
    assert "already scheduled on the old channel" in items["sch_native"]["error"]


def test_rejects_unknown_channel_and_missing_job(isolated_job):
    client, job_id, _ = isolated_job
    bad = client.patch(f"/api/jobs/{job_id}/channel", json={"channel_id": "nope"})
    assert bad.status_code == 400
    missing = client.patch("/api/jobs/does-not-exist/channel", json={"channel_id": "deadlock"})
    assert missing.status_code == 404


def test_rejects_published_job(isolated_job):
    client, job_id, _ = isolated_job
    job = job_store.get(job_id)
    job["publish_history"] = [{"platform": "youtube", "status": "posted", "url": "https://youtu.be/x"}]
    job_store.save(job)

    res = client.patch(f"/api/jobs/{job_id}/channel", json={"channel_id": "deadlock"})
    assert res.status_code == 400
    assert job_store.get(job_id)["channel_id"] == "chupchaap"

    listed = client.get("/api/jobs").json()["jobs"]
    assert next(j for j in listed if j["id"] == job_id)["published"] is True
