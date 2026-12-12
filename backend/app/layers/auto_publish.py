"""Layer 5b: Auto-Publish rendered Shorts/Reels to channel-bound YouTube & Instagram accounts."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from ..core import social_accounts
from ..core.jobs import job_store, normalize_channel_id


def _build_ig_caption(seo: dict[str, Any], fallback_title: str) -> str:
    ig = seo.get("instagram") if isinstance(seo.get("instagram"), dict) else {}
    first = str(ig.get("first_line") or "").strip()
    body = str(ig.get("caption") or "").strip()
    raw_tags = ig.get("hashtags") if isinstance(ig.get("hashtags"), list) else []
    tags = " ".join(f"#{str(t).lstrip('#').strip()}" for t in raw_tags if str(t).strip())
    parts = [p for p in (first, body, tags) if p]
    return "\n\n".join(parts) if parts else fallback_title


def _find_thumbnail(jdir: Path) -> Path | None:
    for cand in (jdir / "clips" / "thumbnail.jpg", jdir / "clips" / "final.jpg", jdir / "thumbnail.jpg"):
        if cand.is_file():
            return cand
    return None


def publish_job(
    job_id: str,
    platforms: list[str] | None = None,
    account_ids: list[str] | None = None,
    youtube_title: str | None = None,
    youtube_description: str | None = None,
    youtube_tags: list[str] | None = None,
    youtube_privacy: str = "unlisted",
    instagram_caption: str | None = None,
    request_origin: str = "",
    publish_at_iso: str | None = None,
) -> dict[str, Any]:
    """Upload a rendered job to selected YouTube and/or Instagram accounts and persist results."""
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
    privacy = youtube_privacy if youtube_privacy in ("public", "unlisted", "private") else "unlisted"
    ig_cap = (instagram_caption if instagram_caption is not None else _build_ig_caption(seo, str(job.get("title") or ""))).strip()
    thumb = _find_thumbnail(jdir)

    results: list[dict[str, Any]] = []
    history = list(job.get("publish_history") or [])
    metrics = dict(
        job.get("metrics")
        or {"views": 0, "likes": 0, "comments": 0, "shares": 0, "youtube_url": "", "instagram_url": ""}
    )

    clean_publish_at = str(publish_at_iso or "").strip() or None

    for acc in targets:
        plat = acc["platform"]
        entry: dict[str, Any] = {
            "platform": plat,
            "account_id": acc["id"],
            "account_name": acc.get("name") or acc["id"],
            "channel_id": channel_id,
            "published_at": time.time(),
            "status": "posted",
            "post_id": "",
            "url": "",
            "error": "",
        }
        try:
            if plat == "youtube":
                eff_privacy = "private" if clean_publish_at else privacy
                post_id, url = social_accounts.youtube_upload(
                    acc=acc,
                    path=mp4,
                    title=title,
                    description=desc,
                    tags=tags,
                    privacy=eff_privacy,
                    is_short=True,
                    publish_at_iso=clean_publish_at,
                )
                entry["privacy"] = eff_privacy
                if clean_publish_at:
                    entry["publish_at"] = clean_publish_at
                    entry["scheduled_native"] = True
                    entry["studio_url"] = f"https://studio.youtube.com/video/{post_id}/edit"
                if thumb is not None:
                    ok_thumb, thumb_err = social_accounts.youtube_set_thumbnail(acc, post_id, thumb)
                    entry["thumbnail_attached"] = ok_thumb
                    if not ok_thumb and thumb_err:
                        entry["thumbnail_note"] = thumb_err
                entry["post_id"] = post_id
                entry["url"] = url
                if url:
                    metrics["youtube_url"] = url
            elif plat == "instagram":
                post_id, url = social_accounts.instagram_upload(
                    acc=acc,
                    path=mp4,
                    caption=ig_cap,
                    job_id=job_id,
                    request_origin=request_origin,
                )
                entry["post_id"] = post_id
                entry["url"] = url
                if url:
                    metrics["instagram_url"] = url
        except Exception as e:
            entry["status"] = "failed"
            entry["error"] = str(e)[:300]

        results.append(entry)
        history.insert(0, entry)

    job["publish_history"] = history[:40]
    job["metrics"] = metrics
    job_store.save(job)

    any_ok = any(r["status"] == "posted" for r in results)
    return {
        "ok": any_ok,
        "job_id": job_id,
        "channel_id": channel_id,
        "results": results,
        "metrics": metrics,
        "publish_history": job["publish_history"],
    }
