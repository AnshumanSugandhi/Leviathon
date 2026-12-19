from __future__ import annotations

import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.core import upload_scheduler
from backend.app.core.config import settings
from backend.app.core.jobs import job_store
from backend.app.main import app
from backend.app.services import instagram_publisher, instagram_scheduler


@pytest.fixture()
def isolated_instagram(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    data_dir = tmp_path / "data"
    monkeypatch.setattr(settings, "data_dir", data_dir)
    job_id = "20261209-120000-testjob"
    job_dir = data_dir / "outputs" / "chupchaap" / job_id
    video_path = job_dir / "clips" / "final.mp4"
    video_path.parent.mkdir(parents=True)
    video_path.write_bytes(bytes(range(256)))

    with job_store._lock:
        original_jobs = job_store._jobs
        job_store._jobs = {
            job_id: {
                "id": job_id,
                "dir": str(job_dir),
                "channel_id": "chupchaap",
                "title": "Test Reel",
            }
        }
    monkeypatch.setattr(upload_scheduler, "start_scheduler", lambda: None)

    with TestClient(app) as client:
        yield client, data_dir, job_id, video_path

    with job_store._lock:
        job_store._jobs = original_jobs


def test_scheduled_media_route_supports_ranges_and_expires_on_cancel(isolated_instagram):
    client, data_dir, job_id, video_path = isolated_instagram
    scheduled_at = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    response = client.post(
        "/api/instagram/schedule",
        json={
            "job_id": job_id,
            "caption": "A test Reel",
            "channel_id": "deadlock",
            "scheduled_at": scheduled_at,
        },
    )
    assert response.status_code == 201
    item = response.json()["item"]
    assert item["status"] == "SCHEDULED"
    assert item["channel_id"] == "deadlock"

    with sqlite3.connect(data_dir / "instagram.sqlite3") as connection:
        media_token = connection.execute(
            "SELECT media_token FROM ig_scheduled_posts WHERE id = ?", (item["id"],)
        ).fetchone()[0]

    ranged = client.get(
        f"/api/ig-media/{media_token}",
        headers={"Range": "bytes=0-9"},
    )
    assert ranged.status_code == 206
    assert ranged.headers["content-type"] == "video/mp4"
    assert ranged.headers["content-range"] == f"bytes 0-9/{video_path.stat().st_size}"
    assert ranged.content == bytes(range(10))

    assert client.delete(f"/api/instagram/schedule/{item['id']}").status_code == 200
    assert client.get(f"/api/ig-media/{media_token}").status_code == 404
    assert client.get("/api/ig-media/not-a-valid-token").status_code == 404


def test_publisher_runs_create_poll_publish_with_channel_credentials(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "ig_access_token_chupchaap", "channel-token")
    monkeypatch.setattr(settings, "ig_user_id_chupchaap", "channel-user")
    monkeypatch.setattr(instagram_publisher, "check_public_tunnel", lambda: "https://studio.example")
    monkeypatch.setattr(instagram_publisher.time, "sleep", lambda _seconds: None)
    calls: list[tuple[str, str, dict[str, Any]]] = []
    responses = [
        {"id": "container-1"},
        {"status_code": "FINISHED", "status": "Finished"},
        {"id": "published-1"},
    ]

    class FakeResponse:
        status_code = 200
        is_error = False
        text = ""

        def __init__(self, value: dict[str, Any]):
            self.value = value

        def json(self) -> dict[str, Any]:
            return self.value

    def fake_request(method: str, url: str, **kwargs: Any) -> FakeResponse:
        calls.append((method, url, kwargs))
        return FakeResponse(responses.pop(0))

    monkeypatch.setattr(instagram_publisher.httpx, "request", fake_request)
    media_id = instagram_publisher.publish_reel(
        video_path=Path("test.mp4"),
        media_token="opaque-token",
        caption="x" * 2300,
        channel_id="chupchaap",
    )

    assert media_id == "published-1"
    assert [call[0] for call in calls] == ["POST", "GET", "POST"]
    # Non-EAA token -> Instagram Login host (graph.instagram.com).
    assert calls[0][1].startswith("https://graph.instagram.com/v21.0/")
    assert calls[0][1].endswith("/channel-user/media")
    # The access token must travel ONLY in the Authorization header — never in
    # form data or query params, where httpx exception strings (persisted to the
    # SQLite queue and shown in the UI) could leak it.
    assert calls[0][2]["headers"]["Authorization"] == "Bearer channel-token"
    assert calls[0][2]["data"] == {
        "media_type": "REELS",
        "video_url": "https://studio.example/api/ig-media/opaque-token",
        "caption": "x" * 2200,
        "share_to_feed": "true",
    }
    assert calls[1][2]["params"]["fields"] == "status_code,status"
    assert calls[1][2]["headers"]["Authorization"] == "Bearer channel-token"
    assert calls[2][1].endswith("/channel-user/media_publish")
    assert calls[2][2]["data"]["creation_id"] == "container-1"
    assert "access_token" not in calls[2][2]["data"]


def test_publisher_failure_is_persisted_in_queue(isolated_instagram, monkeypatch: pytest.MonkeyPatch):
    client, _data_dir, job_id, _video_path = isolated_instagram
    item = instagram_scheduler.create_post(job_id, "caption")

    def fail_publish(**_kwargs: Any) -> str:
        raise RuntimeError("Instagram media processing error: Meta rejected this video")

    monkeypatch.setattr(instagram_scheduler, "publish_reel", fail_publish)
    instagram_scheduler.run_publication(item["id"])

    result = next(
        queued for queued in client.get("/api/instagram/queue?channel_id=chupchaap").json()["items"]
        if queued["id"] == item["id"]
    )
    assert result["status"] == "FAILED"
    assert result["error_message"] == "Instagram media processing error: Meta rejected this video"


def test_offline_tunnel_returns_actionable_error(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "public_base_url", "https://studio.example")

    def tunnel_offline(*_args: Any, **_kwargs: Any):
        raise instagram_publisher.httpx.ConnectError("connection refused")

    monkeypatch.setattr(instagram_publisher.httpx, "get", tunnel_offline)
    with pytest.raises(RuntimeError, match="ngrok tunnel is offline"):
        instagram_publisher.check_public_tunnel()

