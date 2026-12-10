"""SQLite-backed local queue for Instagram Reels publishing."""
from __future__ import annotations

import asyncio
import logging
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from ..core.config import ALLOWED_CHANNELS, settings
from ..core.jobs import job_store, normalize_channel_id
from .instagram_publisher import publish_reel

logger = logging.getLogger(__name__)
IST_TZ = timezone(timedelta(hours=5, minutes=30))
POLL_INTERVAL_S = 30
_initialize_lock = threading.Lock()
_initialized_path: Path | None = None


def _database_path() -> Path:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    return settings.data_dir / "instagram.sqlite3"


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(_database_path(), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 10000")
    return connection


@contextmanager
def _connection() -> Iterator[sqlite3.Connection]:
    connection = _connect()
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize(*, recover_interrupted: bool = False) -> None:
    global _initialized_path
    db_path = _database_path()
    with _initialize_lock:
        if _initialized_path == db_path and not recover_interrupted:
            return
        with _connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS ig_scheduled_posts (
                    id TEXT PRIMARY KEY,
                    episode_id TEXT NOT NULL,
                    video_path TEXT NOT NULL,
                    caption TEXT NOT NULL,
                    media_token TEXT NOT NULL UNIQUE,
                    scheduled_at TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('SCHEDULED', 'UPLOADING', 'PUBLISHED', 'FAILED')),
                    ig_media_id TEXT,
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    channel_id TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_ig_scheduled_posts_due
                ON ig_scheduled_posts(status, scheduled_at)
                """
            )
            if recover_interrupted:
                connection.execute(
                    """
                    UPDATE ig_scheduled_posts
                    SET status = 'FAILED', error_message = 'Studio restarted during upload.'
                    WHERE status = 'UPLOADING'
                    """
                )
        _initialized_path = db_path


def parse_scheduled_at(value: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        raise ValueError("Scheduled time is required.")
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Scheduled time must be a valid ISO date/time.") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=IST_TZ)
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _post_video_path(job_id: str) -> tuple[dict[str, Any], Path]:
    job = job_store.get(job_id)
    if not job:
        raise KeyError("Rendered Studio job not found.")
    job_dir = Path(str(job.get("dir") or "")).resolve()
    video_path = (job_dir / "clips" / "final.mp4").resolve()
    if not video_path.is_file() or video_path.parent != (job_dir / "clips").resolve():
        raise RuntimeError("No rendered MP4 found for this job yet. Render Layer 3 first.")
    return job, video_path


def create_post(
    job_id: str,
    caption: str,
    *,
    scheduled_at: str | None = None,
    channel_id: str | None = None,
) -> dict[str, Any]:
    initialize()
    job, video_path = _post_video_path(job_id)
    requested_channel = str(channel_id or "").strip().lower()
    if requested_channel and requested_channel not in ALLOWED_CHANNELS:
        raise ValueError(f"Unknown Instagram channel '{channel_id}'.")
    now = datetime.now(timezone.utc)
    scheduled = parse_scheduled_at(scheduled_at) if scheduled_at else now.strftime("%Y-%m-%dT%H:%M:%SZ")
    if scheduled_at and datetime.fromisoformat(scheduled.replace("Z", "+00:00")) <= now:
        raise ValueError("Scheduled time must be in the future.")

    row = {
        "id": f"ig_{uuid.uuid4().hex[:12]}",
        "episode_id": job_id,
        "video_path": str(video_path),
        "caption": str(caption or "").strip()[:2200],
        "media_token": uuid.uuid4().hex + uuid.uuid4().hex,
        "scheduled_at": scheduled,
        "status": "SCHEDULED" if scheduled_at else "UPLOADING",
        "ig_media_id": None,
        "error_message": None,
        "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "channel_id": requested_channel or normalize_channel_id(job.get("channel_id")),
    }
    with _connection() as connection:
        connection.execute(
            """
            INSERT INTO ig_scheduled_posts
            (id, episode_id, video_path, caption, media_token, scheduled_at, status,
             ig_media_id, error_message, created_at, channel_id)
            VALUES (:id, :episode_id, :video_path, :caption, :media_token, :scheduled_at, :status,
                    :ig_media_id, :error_message, :created_at, :channel_id)
            """,
            row,
        )
    return _public_row(row)


def _public_row(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    return {
        key: row[key]
        for key in (
            "id", "episode_id", "caption", "scheduled_at", "status",
            "ig_media_id", "error_message", "created_at", "channel_id",
        )
    }


def list_posts(channel_id: str = "") -> list[dict[str, Any]]:
    initialize()
    query = "SELECT * FROM ig_scheduled_posts"
    params: tuple[str, ...] = ()
    if channel_id and channel_id != "all":
        query += " WHERE channel_id = ?"
        params = (channel_id,)
    query += " ORDER BY scheduled_at DESC, created_at DESC"
    with _connection() as connection:
        rows = connection.execute(query, params).fetchall()
    return [_public_row(row) for row in rows]


def cancel_post(post_id: str) -> bool:
    initialize()
    with _connection() as connection:
        cursor = connection.execute(
            "DELETE FROM ig_scheduled_posts WHERE id = ? AND status = 'SCHEDULED'",
            (post_id,),
        )
    return cursor.rowcount > 0


def reassign_channel(job_id: str, channel_id: str) -> int:
    """Move pending Reels for a job to another channel (the publisher reads channel credentials)."""
    initialize()
    new_channel = normalize_channel_id(channel_id)
    with _connection() as connection:
        cursor = connection.execute(
            """
            UPDATE ig_scheduled_posts
            SET channel_id = ?
            WHERE episode_id = ? AND status = 'SCHEDULED'
            """,
            (new_channel, job_id),
        )
    return int(cursor.rowcount)


def media_path_for_token(media_token: str) -> Path | None:
    initialize()
    with _connection() as connection:
        row = connection.execute(
            """
            SELECT episode_id, video_path FROM ig_scheduled_posts
            WHERE media_token = ? AND status IN ('SCHEDULED', 'UPLOADING')
            """,
            (media_token,),
        ).fetchone()
    if row is None:
        return None
    try:
        job, video_path = _post_video_path(str(row["episode_id"]))
    except KeyError:
        return None
    expected_path = Path(str(job["dir"])).resolve() / "clips" / "final.mp4"
    stored_path = Path(str(row["video_path"])).resolve()
    if stored_path != expected_path or not stored_path.is_file():
        return None
    return stored_path


def _claim_due_posts() -> list[str]:
    initialize()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    claimed: list[str] = []
    with _connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        due_rows = connection.execute(
            """
            SELECT id FROM ig_scheduled_posts
            WHERE status = 'SCHEDULED' AND scheduled_at <= ?
            ORDER BY scheduled_at
            """,
            (now,),
        ).fetchall()
        for row in due_rows:
            cursor = connection.execute(
                """
                UPDATE ig_scheduled_posts SET status = 'UPLOADING', error_message = NULL
                WHERE id = ? AND status = 'SCHEDULED'
                """,
                (row["id"],),
            )
            if cursor.rowcount:
                claimed.append(str(row["id"]))
    return claimed


def _get_post(post_id: str) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute(
            "SELECT * FROM ig_scheduled_posts WHERE id = ?", (post_id,)
        ).fetchone()
    return dict(row) if row else None


def _set_failed(post_id: str, message: str) -> None:
    with _connection() as connection:
        connection.execute(
            """
            UPDATE ig_scheduled_posts
            SET status = 'FAILED', error_message = ?
            WHERE id = ? AND status = 'UPLOADING'
            """,
            (str(message)[:1000], post_id),
        )


def run_publication(post_id: str) -> None:
    post = _get_post(post_id)
    if not post or post["status"] != "UPLOADING":
        return
    try:
        if not Path(post["video_path"]).is_file():
            raise RuntimeError("Rendered MP4 is no longer available.")
        media_id = publish_reel(
            video_path=Path(post["video_path"]),
            media_token=post["media_token"],
            caption=post["caption"],
            channel_id=post["channel_id"],
        )
        with _connection() as connection:
            connection.execute(
                """
                UPDATE ig_scheduled_posts
                SET status = 'PUBLISHED', ig_media_id = ?, error_message = NULL
                WHERE id = ? AND status = 'UPLOADING'
                """,
                (media_id, post_id),
            )
    except Exception as exc:
        logger.exception("Instagram Reel publication failed for queue item %s", post_id)
        try:
            _set_failed(post_id, str(exc))
        except Exception:
            logger.exception("Could not persist Instagram Reel failure for queue item %s", post_id)


async def scheduler_loop() -> None:
    initialize()
    active_tasks: set[asyncio.Task[None]] = set()
    while True:
        try:
            post_ids = await asyncio.to_thread(_claim_due_posts)
            for post_id in post_ids:
                task = asyncio.create_task(asyncio.to_thread(run_publication, post_id))
                active_tasks.add(task)
                task.add_done_callback(active_tasks.discard)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Instagram scheduler loop failed")
        await asyncio.sleep(POLL_INTERVAL_S)
