"""Persistent upload schedule queue & background daemon (YouTube native publishAt + local queue)."""
from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import social_accounts
from .config import settings
from .jobs import job_store, normalize_channel_id
from ..layers import auto_publish

IST_TZ = timezone(timedelta(hours=5, minutes=30))
_POLL_INTERVAL_S = 30.0

_lock = threading.RLock()
_items: list[dict[str, Any]] = []
_loaded = False
_worker_started = False


def _schedule_file() -> Path:
    p = settings.social_dir / "schedule.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _ensure_loaded() -> None:
    global _loaded, _items
    with _lock:
        if _loaded:
            return
        f = _schedule_file()
        if f.is_file():
            try:
                raw = json.loads(f.read_text(encoding="utf-8"))
                if isinstance(raw, list):
                    _items = [dict(x) for x in raw if isinstance(x, dict) and x.get("id")]
            except Exception:
                _items = []
        _loaded = True


def _save() -> None:
    with _lock:
        f = _schedule_file()
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(_items, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(f)


def _to_iso_utc(unix_ts: float) -> str:
    return datetime.fromtimestamp(unix_ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_scheduled_at(raw_at: str | float | int | None) -> tuple[str, float]:
    """Parse an ISO 8601 timestamp or unix epoch into (UTC RFC3339 Z string, unix_ts)."""
    if raw_at is None or str(raw_at).strip() == "":
        raise ValueError("Scheduled time is required.")
    if isinstance(raw_at, (int, float)):
        ts = float(raw_at)
        return _to_iso_utc(ts), ts
    s = str(raw_at).strip()
    try:
        ts = float(s)
        return _to_iso_utc(ts), ts
    except ValueError:
        pass
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST_TZ)
    dt_utc = dt.astimezone(timezone.utc)
    return dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ"), dt_utc.timestamp()


def _day_ist(unix_ts: float) -> str:
    return datetime.fromtimestamp(unix_ts, tz=IST_TZ).strftime("%Y-%m-%d")


def _next_slot(account_id: str, gap_min: int = 240, cap: int = 3) -> float:
    """Ported from PeakCut studio/posting.py: earliest slot honoring gap_min & daily cap."""
    _ensure_loaded()
    with _lock:
        mine = [
            p
            for p in _items
            if p.get("account_id") == account_id and p.get("status") in ("scheduled", "uploading", "published")
        ]
    now = time.time()
    latest = max(
        (float(p.get("published_at") or p.get("scheduled_unix") or 0) for p in mine),
        default=0.0,
    )
    t = max(now + 120.0, latest + max(1, gap_min) * 60.0) if latest > 0 else now + 120.0
    for _ in range(30):
        day = _day_ist(t)
        count_day = sum(
            1 for p in mine if _day_ist(float(p.get("published_at") or p.get("scheduled_unix") or 0)) == day
        )
        if count_day < max(1, cap):
            break
        dt_next = datetime.fromtimestamp(t + 86400, tz=IST_TZ).replace(hour=9, minute=0, second=0, microsecond=0)
        t = dt_next.timestamp()
    return t


def _build_ig_caption(seo: dict[str, Any], fallback_title: str) -> str:
    ig = seo.get("instagram") if isinstance(seo.get("instagram"), dict) else {}
    first = str(ig.get("first_line") or "").strip()
    body = str(ig.get("caption") or "").strip()
    raw_tags = ig.get("hashtags") if isinstance(ig.get("hashtags"), list) else []
    tags = " ".join(f"#{str(t).lstrip('#').strip()}" for t in raw_tags if str(t).strip())
    parts = [p for p in (first, body, tags) if p]
    return "\n\n".join(parts) if parts else fallback_title


def _public_item(item: dict[str, Any]) -> dict[str, Any]:
    job = job_store.get(str(item.get("job_id") or ""))
    out = dict(item)
    out["has_video"] = bool(job and job.get("has_video"))
    out["thumbnail_url"] = (
        f"/api/jobs/{item['job_id']}/thumbnail.jpg" if job and job.get("has_thumbnail") else None
    )
    out["video_url"] = f"/api/jobs/{item['job_id']}/video.mp4" if job and job.get("has_video") else None
    return out


def list_schedule(channel_id: str = "", status: str = "") -> dict[str, Any]:
    _ensure_loaded()
    with _lock:
        rows = list(_items)

    today_ist = _day_ist(time.time())
    scheduled_count = sum(1 for r in rows if r.get("status") in ("scheduled", "uploading"))
    published_today = sum(
        1
        for r in rows
        if r.get("status") == "published" and r.get("published_at") and _day_ist(float(r["published_at"])) == today_ist
    )
    failed_count = sum(1 for r in rows if r.get("status") == "failed")

    ch_clean = channel_id.strip().lower()
    st_clean = status.strip().lower()
    filtered: list[dict[str, Any]] = []
    for r in rows:
        if ch_clean and ch_clean != "all" and r.get("channel_id") != ch_clean:
            continue
        if st_clean and st_clean != "all":
            if st_clean == "upcoming":
                if r.get("status") not in ("scheduled", "uploading"):
                    continue
            elif r.get("status") != st_clean:
                continue
        filtered.append(_public_item(r))

    filtered.sort(key=lambda r: float(r.get("scheduled_unix") or 0))
    return {
        "items": filtered,
        "counts": {
            "scheduled": scheduled_count,
            "published_today": published_today,
            "failed": failed_count,
            "total": len(rows),
        },
    }


def enqueue_schedule(
    job_id: str,
    platforms: list[str] | None = None,
    account_ids: list[str] | None = None,
    youtube_title: str | None = None,
    youtube_description: str | None = None,
    youtube_tags: list[str] | None = None,
    youtube_privacy: str = "public",
    instagram_caption: str | None = None,
    scheduled_at: str | None = None,
    auto_space: bool = False,
    gap_minutes: int = 240,
    use_native_schedule: bool = True,
    request_origin: str = "",
) -> dict[str, Any]:
    _ensure_loaded()
    job = job_store.get(job_id)
    if not job:
        raise KeyError("Job not found.")
    jdir = Path(job["dir"])
    mp4 = jdir / "clips" / "final.mp4"
    if not mp4.is_file():
        raise RuntimeError("No rendered MP4 found for this job yet. Render Layer 3 first.")

    channel_id = normalize_channel_id(job.get("channel_id"))
    wanted_platforms = [p.strip().lower() for p in (platforms or []) if p.strip().lower() in ("youtube", "instagram")]
    if not wanted_platforms and not account_ids:
        wanted_platforms = ["youtube", "instagram"]

    targets: list[dict[str, Any]] = []
    if account_ids:
        for aid in account_ids:
            acc = social_accounts.get(aid)
            if acc and (not wanted_platforms or acc["platform"] in wanted_platforms):
                targets.append(acc)
        if not targets:
            for plat in wanted_platforms or ["youtube", "instagram"]:
                acc = social_accounts.account_for_channel(channel_id, plat)
                if acc and acc["id"] not in {t["id"] for t in targets}:
                    targets.append(acc)
    else:
        for plat in wanted_platforms:
            acc = social_accounts.account_for_channel(channel_id, plat)
            if acc:
                targets.append(acc)

    if not targets:
        raise RuntimeError(
            f"No connected social accounts bound to channel '{channel_id}'. Connect & bind an account in Settings first."
        )

    seo = job.get("seo") if isinstance(job.get("seo"), dict) else {}
    yt_seo = seo.get("youtube") if isinstance(seo.get("youtube"), dict) else {}
    title = (youtube_title if youtube_title is not None else str(yt_seo.get("title") or job.get("title") or "Leviathon Short")).strip()
    desc = (youtube_description if youtube_description is not None else str(yt_seo.get("description") or "")).strip()
    tags = youtube_tags if youtube_tags is not None else [str(t) for t in (yt_seo.get("tags") or [])]
    privacy = youtube_privacy if youtube_privacy in ("public", "unlisted", "private") else "public"
    ig_cap = (instagram_caption if instagram_caption is not None else _build_ig_caption(seo, str(job.get("title") or ""))).strip()

    explicit_unix: float | None = None
    explicit_iso: str | None = None
    if not auto_space and scheduled_at and str(scheduled_at).strip().lower() not in ("auto", "auto_space"):
        explicit_iso, explicit_unix = parse_scheduled_at(scheduled_at)

    created_items: list[dict[str, Any]] = []
    now = time.time()

    for acc in targets:
        plat = acc["platform"]
        if explicit_unix is not None and explicit_iso is not None:
            sched_unix = max(explicit_unix, now + 90.0) if (plat == "youtube" and use_native_schedule) else explicit_unix
            sched_iso = _to_iso_utc(sched_unix)
        else:
            sched_unix = _next_slot(acc["id"], gap_min=gap_minutes, cap=3)
            sched_iso = _to_iso_utc(sched_unix)

        mode = "youtube_native" if (plat == "youtube" and use_native_schedule) else "local_queue"
        item_id = f"sch_{uuid.uuid4().hex[:10]}"
        item: dict[str, Any] = {
            "id": item_id,
            "job_id": job_id,
            "channel_id": channel_id,
            "platform": plat,
            "account_id": acc["id"],
            "account_name": acc.get("name") or acc["id"],
            "title": title if plat == "youtube" else (job.get("title") or title),
            "description": desc if plat == "youtube" else "",
            "caption": ig_cap if plat == "instagram" else "",
            "tags": tags if plat == "youtube" else [],
            "privacy": "private" if mode == "youtube_native" else privacy,
            "scheduled_at": sched_iso,
            "scheduled_unix": sched_unix,
            "mode": mode,
            "status": "scheduled",
            "post_id": "",
            "post_url": "",
            "studio_url": "",
            "error": "",
            "created_at": now,
            "published_at": None,
            "request_origin": request_origin,
        }

        if mode == "youtube_native":
            pub = auto_publish.publish_job(
                job_id=job_id,
                platforms=["youtube"],
                account_ids=[acc["id"]],
                youtube_title=title,
                youtube_description=desc,
                youtube_tags=tags,
                youtube_privacy="private",
                request_origin=request_origin,
                publish_at_iso=sched_iso,
            )
            res0 = (pub.get("results") or [{}])[0]
            if res0.get("status") == "posted":
                item["status"] = "scheduled"
                item["post_id"] = str(res0.get("post_id") or "")
                item["post_url"] = str(res0.get("url") or "")
                item["studio_url"] = str(res0.get("studio_url") or "")
            else:
                item["status"] = "failed"
                item["error"] = str(res0.get("error") or "YouTube native schedule upload failed.")

        with _lock:
            _items.append(item)
            _save()
        created_items.append(_public_item(item))

    return {"ok": any(x["status"] != "failed" for x in created_items), "items": created_items}


def update_schedule_item(item_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    _ensure_loaded()
    with _lock:
        item = next((x for x in _items if x.get("id") == item_id), None)
        if not item:
            raise KeyError("Scheduled upload item not found.")
        if item.get("status") == "uploading":
            raise RuntimeError("Cannot edit while item is uploading.")
        if patch.get("scheduled_at"):
            iso_s, unix_ts = parse_scheduled_at(patch["scheduled_at"])
            item["scheduled_at"] = iso_s
            item["scheduled_unix"] = unix_ts
            if item.get("status") in ("failed", "cancelled"):
                item["status"] = "scheduled"
                item["error"] = ""
        for field in ("title", "description", "caption", "privacy"):
            if patch.get(field) is not None:
                item[field] = str(patch[field])
        if isinstance(patch.get("tags"), list):
            item["tags"] = [str(t).strip() for t in patch["tags"] if str(t).strip()]
        _save()
        return _public_item(item)


def delete_schedule_item(item_id: str) -> bool:
    _ensure_loaded()
    with _lock:
        item = next((x for x in _items if x.get("id") == item_id), None)
        if not item:
            return False
        if item.get("status") == "uploading":
            raise RuntimeError("Cannot remove an upload currently in progress.")
        _items[:] = [x for x in _items if x.get("id") != item_id]
        _save()
        return True


def reassign_channel(job_id: str, channel_id: str) -> dict[str, Any]:
    """Re-point every still-pending schedule row for `job_id` at a new channel.

    Local-queue rows are also rebound to that channel's connected social account so the
    daemon routes the upload to the new destination. Rows already uploading/published are
    never touched. A pending row that cannot follow the new channel (no bound account, or a
    YouTube video that already exists on the old channel) is marked failed instead of being
    silently published through the old channel's account.
    """
    _ensure_loaded()
    new_channel = normalize_channel_id(channel_id)
    updated = 0
    with _lock:
        for item in _items:
            if item.get("job_id") != job_id or item.get("status") != "scheduled":
                continue
            item["channel_id"] = new_channel
            platform = str(item.get("platform") or "")
            if item.get("mode") == "local_queue":
                acc = social_accounts.account_for_channel(new_channel, platform)
                if acc:
                    item["account_id"] = acc["id"]
                    item["account_name"] = acc.get("name") or acc["id"]
                else:
                    item["status"] = "failed"
                    item["error"] = (
                        f"Reassigned to '{new_channel}', but no connected {platform} account is bound "
                        "to that channel. Connect one, then schedule this upload again."
                    )
            elif item.get("post_id"):
                # A native YouTube schedule already created the video on the old channel's account;
                # it cannot be moved, so never let it publish silently under the old channel.
                item["status"] = "failed"
                item["error"] = (
                    f"Reassigned to '{new_channel}', but this video is already scheduled on the old "
                    "channel in YouTube Studio. Delete it there and schedule again."
                )
            updated += 1
        if updated:
            _save()
    return {"updated": updated, "channel_id": new_channel}


def _execute_item(item_id: str, request_origin: str = "") -> dict[str, Any]:
    _ensure_loaded()
    with _lock:
        item = next((x for x in _items if x.get("id") == item_id), None)
        if not item:
            raise KeyError("Scheduled upload item not found.")
        if item.get("status") == "uploading":
            raise RuntimeError("Upload already in progress.")

        # If YouTube native upload was already pushed as scheduled private video, try publishing it immediately.
        if item.get("mode") == "youtube_native" and item.get("post_id") and item.get("status") == "scheduled":
            acc = social_accounts.get(str(item.get("account_id") or ""))
            if not acc:
                raise RuntimeError("Connected YouTube account was removed.")
            ok_pub, err_msg = social_accounts.youtube_publish_now(acc, str(item["post_id"]), privacy="public")
            if ok_pub:
                item["status"] = "published"
                item["privacy"] = "public"
                item["published_at"] = time.time()
                item["error"] = ""
                _save()
                return _public_item(item)
            raise RuntimeError(
                f"YouTube video is already scheduled on YouTube Studio ({item.get('studio_url') or item.get('post_url')}). {err_msg}"
            )

        item["status"] = "uploading"
        item["error"] = ""
        _save()
        snap = dict(item)

    try:
        origin = request_origin or str(snap.get("request_origin") or "")
        pub = auto_publish.publish_job(
            job_id=str(snap["job_id"]),
            platforms=[str(snap["platform"])],
            account_ids=[str(snap["account_id"])],
            youtube_title=str(snap.get("title") or ""),
            youtube_description=str(snap.get("description") or ""),
            youtube_tags=list(snap.get("tags") or []),
            youtube_privacy=str(snap.get("privacy") or "public"),
            instagram_caption=str(snap.get("caption") or ""),
            request_origin=origin,
        )
        res0 = (pub.get("results") or [{}])[0]
        with _lock:
            target = next((x for x in _items if x.get("id") == item_id), None)
            if target is None:
                return _public_item(snap)
            if res0.get("status") == "posted":
                target["status"] = "published"
                target["post_id"] = str(res0.get("post_id") or "")
                target["post_url"] = str(res0.get("url") or "")
                target["published_at"] = time.time()
                target["error"] = ""
            else:
                target["status"] = "failed"
                target["error"] = str(res0.get("error") or "Upload failed.")
            _save()
            return _public_item(target)
    except Exception as e:
        with _lock:
            target = next((x for x in _items if x.get("id") == item_id), None)
            if target is not None:
                target["status"] = "failed"
                target["error"] = str(e)[:300]
                _save()
                return _public_item(target)
            raise


def publish_now(item_id: str, request_origin: str = "") -> dict[str, Any]:
    return _execute_item(item_id, request_origin=request_origin)


def _scheduler_loop() -> None:
    while True:
        try:
            _ensure_loaded()
            now = time.time()
            due_ids: list[str] = []
            with _lock:
                for it in _items:
                    if it.get("mode") == "youtube_native" and it.get("status") == "scheduled":
                        # Mark YouTube native scheduled items as published once their publishAt passes.
                        if float(it.get("scheduled_unix") or 0) <= now:
                            it["status"] = "published"
                            it["published_at"] = float(it.get("scheduled_unix") or now)
                            _save()
                    elif it.get("mode") == "local_queue" and it.get("status") == "scheduled":
                        if float(it.get("scheduled_unix") or 0) <= now:
                            due_ids.append(str(it["id"]))

            for item_id in due_ids:
                try:
                    _execute_item(item_id)
                except Exception:
                    pass
        except Exception:
            pass
        time.sleep(_POLL_INTERVAL_S)


def start_scheduler() -> None:
    global _worker_started
    _ensure_loaded()
    with _lock:
        changed = False
        for it in _items:
            if it.get("status") == "uploading":
                it["status"] = "failed"
                it["error"] = "Studio restarted during upload. Click Publish Now to retry."
                changed = True
        if changed:
            _save()
        if _worker_started:
            return
        _worker_started = True
    t = threading.Thread(target=_scheduler_loop, name="leviathon-upload-scheduler", daemon=True)
    t.start()
