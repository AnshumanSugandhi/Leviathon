"""Live Channel Insights service (YouTube Analytics API + Instagram Graph Insights API)."""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from dotenv import load_dotenv

from ..core.config import ALLOWED_CHANNELS, settings
from ..core.social_accounts import _ig_host, _ig_token, _yt_token, account_for_channel

load_dotenv()

CACHE_TTL_SEC = 15 * 60
IST_TZ = timezone(timedelta(hours=5, minutes=30))
_cache_lock = threading.RLock()
logger = logging.getLogger(__name__)


def _meta_error(response: httpx.Response) -> tuple[int | None, str]:
    """Extract (Meta error code, message) from an Instagram Graph API error body."""
    try:
        body = response.json() or {}
    except Exception:
        body = {}
    err = body.get("error") if isinstance(body, dict) else {}
    if not isinstance(err, dict):
        err = {}
    code = err.get("code")
    message = str(err.get("message") or response.text or "")[:300]
    return code, message


def _log_ig_failure(where: str, acc: dict[str, Any], response: httpx.Response) -> None:
    code, message = _meta_error(response)
    logger.warning(
        "Instagram Graph API %s failed for %s: HTTP %s, Meta code %s, message: %s",
        where,
        acc.get("name") or acc.get("user_id"),
        response.status_code,
        code,
        message,
    )


def _ig_env_credentials(channel_id: str) -> tuple[str | None, str | None]:
    """(user_id, access_token) from per-channel env vars, then global IG env vars."""
    upper = str(channel_id or "").strip().upper()
    token = (
        os.environ.get(f"IG_TOKEN_{upper}")
        or os.environ.get(f"IG_ACCESS_TOKEN_{upper}")
        or os.environ.get("IG_TOKEN")
        or os.environ.get("IG_ACCESS_TOKEN")
        or None
    )
    uid = os.environ.get(f"IG_USER_ID_{upper}") or os.environ.get("IG_USER_ID") or None
    if not uid or not token:
        return None, None
    return uid, token


def _ig_account_for_channel(channel_id: str) -> dict[str, Any] | None:
    """Instagram account for a channel: per-channel env vars first, then connected-account store."""
    uid, token = _ig_env_credentials(channel_id)
    if uid and token:
        token_s = str(token or "")
        return {
            "id": f"ig_env_{uid}",
            "platform": "instagram",
            "api": "facebook" if token_s.startswith("EAA") else None,
            "name": f"@{uid}",
            "user_id": uid,
            "token": token_s,
            "token_time": time.time(),
        }
    return account_for_channel(channel_id, "instagram")


def _cache_file() -> Path:
    return settings.social_dir / "insights_cache.json"


def _read_cache() -> dict[str, Any]:
    path = _cache_file()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_cache(data: dict[str, Any]) -> None:
    path = _cache_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _extract_ist_hour(ts_str: str) -> int | None:
    raw = str(ts_str or "").strip()
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(IST_TZ).hour
    except Exception:
        return None


def _compute_best_hour_ist(videos: list[dict[str, Any]]) -> str:
    buckets: dict[int, float] = {}
    for v in videos:
        hr = _extract_ist_hour(str(v.get("published_at") or ""))
        if hr is None:
            continue
        score = float(v.get("views") or 0) + float(v.get("likes") or 0) * 5.0 + 1.0
        buckets[hr] = buckets.get(hr, 0.0) + score
    if not buckets:
        return ""
    best_hr = max(buckets.items(), key=lambda kv: kv[1])[0]
    return f"{best_hr:02d}:00 IST"


def _parse_iso_dt(ts_str: str) -> datetime | None:
    raw = str(ts_str or "").strip()
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _is_within_hours(ts_str: str, hours: int = 48) -> bool:
    dt = _parse_iso_dt(ts_str)
    if not dt:
        return False
    return (datetime.now(timezone.utc) - dt).total_seconds() < hours * 3600


def _fetch_youtube_insights(acc: dict[str, Any], days: int) -> dict[str, Any]:
    try:
        token = _yt_token(acc)
    except Exception as exc:
        return {"source": "needs_reauth", "needs_reauth": True, "error": str(exc), "account_name": acc.get("name", ""), "videos": []}

    headers = {"Authorization": f"Bearer {token}"}
    now_utc = datetime.now(timezone.utc)
    end_d = now_utc.date()
    start_d = end_d - timedelta(days=max(1, days))
    window_start_dt = now_utc - timedelta(days=max(1, days))

    # 1. Fetch recent uploads from YouTube Data API v3 first so same-day uploads never lag.
    data_videos_by_id: dict[str, dict[str, Any]] = {}
    r_ch = httpx.get(
        "https://www.googleapis.com/youtube/v3/channels",
        params={"part": "contentDetails", "mine": "true"},
        headers=headers,
        timeout=20,
    )
    if r_ch.status_code in (401, 403):
        return {
            "source": "needs_reauth",
            "needs_reauth": True,
            "error": "YouTube Data/Analytics scope missing. Reconnect YouTube in Settings.",
            "account_name": acc.get("name", ""),
            "videos": [],
        }

    uploads_id = ""
    if r_ch.status_code < 400:
        ch_items = (r_ch.json() or {}).get("items") or []
        if ch_items:
            uploads_id = str(
                ((ch_items[0].get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads") or ""
            ).strip()

    upload_vids: list[str] = []
    if uploads_id:
        r_pl = httpx.get(
            "https://www.googleapis.com/youtube/v3/playlistItems",
            params={"part": "snippet,contentDetails", "playlistId": uploads_id, "maxResults": 25},
            headers=headers,
            timeout=20,
        )
        if r_pl.status_code < 400:
            for item in (r_pl.json() or {}).get("items") or []:
                cd = item.get("contentDetails") or {}
                sn = item.get("snippet") or {}
                vid = str(cd.get("videoId") or (sn.get("resourceId") or {}).get("videoId") or "").strip()
                if vid and vid not in upload_vids:
                    upload_vids.append(vid)

    if upload_vids:
        r_vids = httpx.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={"part": "snippet,statistics,contentDetails", "id": ",".join(upload_vids[:25])},
            headers=headers,
            timeout=20,
        )
        if r_vids.status_code < 400:
            for item in (r_vids.json() or {}).get("items") or []:
                vid = str(item.get("id") or "").strip()
                if not vid:
                    continue
                sn = item.get("snippet") or {}
                stats = item.get("statistics") or {}
                cd = item.get("contentDetails") or {}
                pub_at = str(sn.get("publishedAt") or "")
                pub_dt = _parse_iso_dt(pub_at)
                if pub_dt and pub_dt < window_start_dt:
                    continue
                data_videos_by_id[vid] = {
                    "id": vid,
                    "title": str(sn.get("title") or f"YouTube Video {vid}"),
                    "published_at": pub_at,
                    "views": int(stats.get("viewCount") or 0),
                    "likes": int(stats.get("likeCount") or 0),
                    "comments": int(stats.get("commentCount") or 0),
                    "duration_iso": str(cd.get("duration") or ""),
                }

    # 2. Fetch YouTube Analytics API totals + per-video retention/shares for left-join.
    totals_url = "https://youtubeanalytics.googleapis.com/v2/reports"
    r_tot = httpx.get(
        totals_url,
        params={
            "ids": "channel==MINE",
            "startDate": start_d.isoformat(),
            "endDate": end_d.isoformat(),
            "metrics": "views,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained",
        },
        headers=headers,
        timeout=25,
    )
    if r_tot.status_code in (401, 403):
        return {
            "source": "needs_reauth",
            "needs_reauth": True,
            "error": "YouTube Analytics scope missing. Reconnect YouTube to grant yt-analytics.readonly.",
            "account_name": acc.get("name", ""),
            "videos": [],
        }
    if r_tot.status_code >= 400:
        return {
            "source": "error",
            "needs_reauth": False,
            "error": f"YouTube Analytics HTTP {r_tot.status_code}",
            "account_name": acc.get("name", ""),
            "videos": [],
        }

    tot_json = r_tot.json() or {}
    rows = tot_json.get("rows") or []
    row0 = rows[0] if rows else [0, 0.0, 0.0, 0, 0, 0, 0]

    r_top = httpx.get(
        totals_url,
        params={
            "ids": "channel==MINE",
            "startDate": start_d.isoformat(),
            "endDate": end_d.isoformat(),
            "dimensions": "video",
            "metrics": "views,averageViewDuration,averageViewPercentage,likes,comments,shares",
            "sort": "-views",
            "maxResults": 25,
        },
        headers=headers,
        timeout=25,
    )
    video_rows = (r_top.json() or {}).get("rows") or [] if r_top.status_code < 400 else []
    analytics_by_id: dict[str, dict[str, Any]] = {}
    missing_meta_ids: list[str] = []
    for r in video_rows:
        if not r or not r[0]:
            continue
        vid = str(r[0])
        analytics_by_id[vid] = {
            "views": int(r[1] or 0) if len(r) > 1 else 0,
            "avg_view_duration_sec": round(float(r[2] or 0.0), 1) if len(r) > 2 else 0.0,
            "avg_view_percentage": round(float(r[3] or 0.0), 1) if len(r) > 3 else 0.0,
            "likes": int(r[4] or 0) if len(r) > 4 else 0,
            "comments": int(r[5] or 0) if len(r) > 5 else 0,
            "shares": int(r[6] or 0) if len(r) > 6 else 0,
        }
        if vid not in data_videos_by_id:
            missing_meta_ids.append(vid)

    # Fetch snippet & live stats for any Analytics video not in latest 25 uploads
    if missing_meta_ids:
        r_meta = httpx.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={"part": "snippet,statistics,contentDetails", "id": ",".join(missing_meta_ids[:25])},
            headers=headers,
            timeout=20,
        )
        if r_meta.status_code < 400:
            for item in (r_meta.json() or {}).get("items") or []:
                vid = str(item.get("id") or "").strip()
                if not vid:
                    continue
                sn = item.get("snippet") or {}
                stats = item.get("statistics") or {}
                cd = item.get("contentDetails") or {}
                data_videos_by_id[vid] = {
                    "id": vid,
                    "title": str(sn.get("title") or f"YouTube Video {vid}"),
                    "published_at": str(sn.get("publishedAt") or ""),
                    "views": int(stats.get("viewCount") or 0),
                    "likes": int(stats.get("likeCount") or 0),
                    "comments": int(stats.get("commentCount") or 0),
                    "duration_iso": str(cd.get("duration") or ""),
                }

    # 3. Left-join Data API v3 uploads -> Analytics API metrics by video_id.
    ordered_ids = list(data_videos_by_id.keys())
    for vid in analytics_by_id:
        if vid not in data_videos_by_id:
            ordered_ids.append(vid)

    videos: list[dict[str, Any]] = []
    for vid in ordered_ids:
        dv = data_videos_by_id.get(vid) or {}
        av = analytics_by_id.get(vid)
        pub_at = str(dv.get("published_at") or "")
        views_live = int(dv.get("views") or 0)
        views_ana = int((av or {}).get("views") or 0)
        likes_live = int(dv.get("likes") or 0)
        likes_ana = int((av or {}).get("likes") or 0)
        comments_live = int(dv.get("comments") or 0)
        comments_ana = int((av or {}).get("comments") or 0)

        has_retention = av is not None and av.get("avg_view_percentage") is not None
        ret_pct = av["avg_view_percentage"] if has_retention else None
        ret_dur = av["avg_view_duration_sec"] if has_retention else None

        videos.append({
            "id": vid,
            "platform": "youtube",
            "title": dv.get("title") or f"YouTube Video {vid}",
            "url": f"https://www.youtube.com/shorts/{vid}",
            "published_at": pub_at,
            "views": max(views_live, views_ana),
            "avg_view_duration_sec": ret_dur,
            "avg_view_percentage": ret_pct,
            "retention": ret_pct,
            "likes": max(likes_live, likes_ana),
            "comments": max(comments_live, comments_ana),
            "shares": int((av or {}).get("shares") or 0),
            "saves": 0,
            "is_new": _is_within_hours(pub_at, 48),
        })

    # Sort newest uploads first (publishedAt descending, fallback to views descending).
    videos.sort(
        key=lambda v: (
            (_parse_iso_dt(str(v.get("published_at") or "")) or datetime.fromtimestamp(0, tz=timezone.utc)).timestamp(),
            int(v.get("views") or 0),
        ),
        reverse=True,
    )

    # Recalculate totals to include live Data API deltas from same-day uploads + non-null retention avg.
    pending_extra_views = sum(
        max(0, int(dv.get("views") or 0) - int((analytics_by_id.get(vid) or {}).get("views") or 0))
        for vid, dv in data_videos_by_id.items()
    )
    pending_extra_likes = sum(
        max(0, int(dv.get("likes") or 0) - int((analytics_by_id.get(vid) or {}).get("likes") or 0))
        for vid, dv in data_videos_by_id.items()
    )
    pending_extra_comments = sum(
        max(0, int(dv.get("comments") or 0) - int((analytics_by_id.get(vid) or {}).get("comments") or 0))
        for vid, dv in data_videos_by_id.items()
    )

    merged_views = max(sum(int(v["views"]) for v in videos), int(row0[0] or 0) + pending_extra_views)
    merged_likes = max(sum(int(v["likes"]) for v in videos), int(row0[3] or 0) + pending_extra_likes)
    merged_comments = max(sum(int(v["comments"]) for v in videos), int(row0[4] or 0) + pending_extra_comments)

    non_null_pcts = [float(v["avg_view_percentage"]) for v in videos if v.get("avg_view_percentage") is not None]
    non_null_durs = [float(v["avg_view_duration_sec"]) for v in videos if v.get("avg_view_duration_sec") is not None]
    avg_pct = round(sum(non_null_pcts) / len(non_null_pcts), 1) if non_null_pcts else (
        round(float(row0[2] or 0.0), 1) if len(row0) > 2 else 0.0
    )
    avg_dur = round(sum(non_null_durs) / len(non_null_durs), 1) if non_null_durs else (
        round(float(row0[1] or 0.0), 1) if len(row0) > 1 else 0.0
    )

    return {
        "source": "live",
        "needs_reauth": False,
        "account_name": acc.get("name", ""),
        "views": merged_views,
        "avg_view_duration_sec": avg_dur,
        "avg_view_percentage": avg_pct,
        "likes": merged_likes,
        "comments": merged_comments,
        "shares": int(row0[5] or 0) if len(row0) > 5 else 0,
        "subscribers_gained": int(row0[6] or 0) if len(row0) > 6 else 0,
        "saves": 0,
        "videos": videos,
    }


def _fetch_instagram_insights(acc: dict[str, Any], days: int) -> dict[str, Any]:
    try:
        token = _ig_token(acc)
    except Exception as exc:
        return {"source": "needs_reauth", "needs_reauth": True, "error": str(exc), "account_name": acc.get("name", ""), "videos": []}

    uid = str(acc.get("user_id") or "")
    host = _ig_host(acc)
    headers = {"Authorization": f"Bearer {token}"}

    r_media = httpx.get(
        f"{host}/{uid}/media",
        params={
            "fields": "id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count",
            "limit": 12,
        },
        headers=headers,
        timeout=25,
    )
    if r_media.status_code in (401, 403):
        _log_ig_failure("media", acc, r_media)
        return {
            "source": "needs_reauth",
            "needs_reauth": True,
            "error": "Instagram Insights scope missing. Reconnect Instagram with instagram_manage_insights.",
            "account_name": acc.get("name", ""),
            "videos": [],
        }
    if r_media.status_code == 400:
        try:
            err_msg = str((r_media.json().get("error") or {}).get("message") or "")
        except Exception:
            err_msg = ""
        if "permission" in err_msg.lower() or "oauth" in err_msg.lower() or "scope" in err_msg.lower():
            _log_ig_failure("media", acc, r_media)
            return {
                "source": "needs_reauth",
                "needs_reauth": True,
                "error": err_msg or "Instagram permissions expired. Reconnect Instagram.",
                "account_name": acc.get("name", ""),
                "videos": [],
            }
    if r_media.status_code >= 400:
        _log_ig_failure("media", acc, r_media)
        return {
            "source": "error",
            "needs_reauth": False,
            "error": f"Instagram API HTTP {r_media.status_code}",
            "account_name": acc.get("name", ""),
            "videos": [],
        }

    cutoff = datetime.now(timezone.utc) - timedelta(days=max(1, days))
    media_items = (r_media.json() or {}).get("data") or []

    total_plays = 0
    total_likes = 0
    total_comments = 0
    total_shares = 0
    total_saves = 0
    videos: list[dict[str, Any]] = []
    needs_reauth = False

    for item in media_items[:10]:
        ts = str(item.get("timestamp") or "")
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt < cutoff:
                continue
        except Exception:
            pass

        mid = str(item.get("id") or "")
        likes = int(item.get("like_count") or 0)
        comments = int(item.get("comments_count") or 0)
        plays = 0
        shares = 0
        saves = 0

        r_ins = httpx.get(
            f"{host}/{mid}/insights",
            params={"metric": "plays,reach,likes,comments,shares,saved"},
            headers=headers,
            timeout=20,
        )
        if r_ins.status_code == 400:
            r_ins = httpx.get(
                f"{host}/{mid}/insights",
                params={"metric": "views,reach,likes,comments,shares,saved"},
                headers=headers,
                timeout=20,
            )
        if r_ins.status_code in (401, 403):
            _log_ig_failure("insights", acc, r_ins)
            needs_reauth = True
            break
        if r_ins.status_code >= 400:
            _log_ig_failure("insights", acc, r_ins)
        else:
            for m in (r_ins.json() or {}).get("data") or []:
                mname = str(m.get("name") or "")
                vals = m.get("values") or []
                mval = int((vals[0] or {}).get("value") or 0) if vals else 0
                if mname in ("plays", "views"):
                    plays = max(plays, mval)
                elif mname == "likes":
                    likes = max(likes, mval)
                elif mname == "comments":
                    comments = max(comments, mval)
                elif mname == "shares":
                    shares = mval
                elif mname == "saved":
                    saves = mval

        total_plays += plays
        total_likes += likes
        total_comments += comments
        total_shares += shares
        total_saves += saves
        cap_text = str(item.get("caption") or "").strip().splitlines()[0] if item.get("caption") else ""
        videos.append({
            "id": mid,
            "platform": "instagram",
            "title": (cap_text or f"Instagram Reel {mid}")[:80],
            "url": str(item.get("permalink") or ""),
            "published_at": ts,
            "views": plays,
            "avg_view_duration_sec": None,
            "avg_view_percentage": None,
            "retention": None,
            "likes": likes,
            "comments": comments,
            "shares": shares,
            "saves": saves,
            "is_new": _is_within_hours(ts, 48),
        })

    if needs_reauth:
        return {
            "source": "needs_reauth",
            "needs_reauth": True,
            "error": "Instagram Insights scope missing. Reconnect Instagram to grant instagram_manage_insights.",
            "account_name": acc.get("name", ""),
            "videos": [],
        }

    return {
        "source": "live",
        "needs_reauth": False,
        "account_name": acc.get("name", ""),
        "views": total_plays,
        "avg_view_duration_sec": 0.0,
        "avg_view_percentage": 0.0,
        "likes": total_likes,
        "comments": total_comments,
        "shares": total_shares,
        "saves": total_saves,
        "subscribers_gained": 0,
        "videos": videos,
    }


def get_live_insights(channel_id: str = "chupchaap", days: int = 28, refresh: bool = False) -> dict[str, Any]:
    """Fetch normalized YouTube Analytics + Instagram Insights with 15-min TTL file cache."""
    cid = str(channel_id or "chupchaap").strip().lower() or "chupchaap"
    days_clamped = max(1, min(90, int(days or 28)))
    cache_key = f"{cid}:{days_clamped}"
    now = time.time()

    if not refresh:
        with _cache_lock:
            cache = _read_cache()
            entry = cache.get(cache_key)
            if isinstance(entry, dict) and (now - float(entry.get("cached_at") or 0)) < CACHE_TTL_SEC:
                payload = dict(entry.get("data") or {})
                if payload:
                    if payload.get("source") == "live":
                        payload["source"] = "cached"
                    return payload

    target_channels = list(ALLOWED_CHANNELS) if cid == "all" else [cid]
    yt_results: list[dict[str, Any]] = []
    ig_results: list[dict[str, Any]] = []
    seen_yt_ids: set[str] = set()
    seen_ig_ids: set[str] = set()

    for ch in target_channels:
        yt_acc = account_for_channel(ch, "youtube")
        if yt_acc and str(yt_acc.get("id")) not in seen_yt_ids:
            seen_yt_ids.add(str(yt_acc.get("id")))
            yt_results.append(_fetch_youtube_insights(yt_acc, days_clamped))

        ig_acc = _ig_account_for_channel(ch)
        if ig_acc and str(ig_acc.get("id")) not in seen_ig_ids:
            seen_ig_ids.add(str(ig_acc.get("id")))
            ig_results.append(_fetch_instagram_insights(ig_acc, days_clamped))

    def _merge_platform(items: list[dict[str, Any]]) -> dict[str, Any]:
        if not items:
            return {
                "source": "disconnected",
                "needs_reauth": False,
                "account_name": "",
                "views": 0,
                "avg_view_duration_sec": 0.0,
                "avg_view_percentage": 0.0,
                "likes": 0,
                "comments": 0,
                "shares": 0,
                "saves": 0,
                "subscribers_gained": 0,
                "videos": [],
            }
        if any(x.get("needs_reauth") for x in items):
            first_re = next(x for x in items if x.get("needs_reauth"))
            return first_re
        live_items = [x for x in items if x.get("source") == "live"]
        if not live_items:
            return items[0]
        vids: list[dict[str, Any]] = []
        for x in live_items:
            vids.extend(x.get("videos") or [])
        n = len(live_items)
        return {
            "source": "live",
            "needs_reauth": False,
            "account_name": ", ".join(filter(None, (x.get("account_name") for x in live_items))),
            "views": sum(int(x.get("views") or 0) for x in live_items),
            "avg_view_duration_sec": round(sum(float(x.get("avg_view_duration_sec") or 0) for x in live_items) / n, 1),
            "avg_view_percentage": round(sum(float(x.get("avg_view_percentage") or 0) for x in live_items) / n, 1),
            "likes": sum(int(x.get("likes") or 0) for x in live_items),
            "comments": sum(int(x.get("comments") or 0) for x in live_items),
            "shares": sum(int(x.get("shares") or 0) for x in live_items),
            "saves": sum(int(x.get("saves") or 0) for x in live_items),
            "subscribers_gained": sum(int(x.get("subscribers_gained") or 0) for x in live_items),
            "videos": vids,
        }

    yt = _merge_platform(yt_results)
    ig = _merge_platform(ig_results)

    reauth_platforms: list[str] = []
    if yt.get("needs_reauth"):
        reauth_platforms.append("youtube")
    if ig.get("needs_reauth"):
        reauth_platforms.append("instagram")
    needs_reauth = bool(reauth_platforms)

    all_videos = sorted(
        [*(yt.get("videos") or []), *(ig.get("videos") or [])],
        key=lambda v: (
            (_parse_iso_dt(str(v.get("published_at") or "")) or datetime.fromtimestamp(0, tz=timezone.utc)).timestamp(),
            int(v.get("views") or 0),
        ),
        reverse=True,
    )

    if yt.get("source") == "live" or ig.get("source") == "live":
        overall_source = "live"
    elif needs_reauth:
        overall_source = "needs_reauth"
    elif yt.get("source") == "disconnected" and ig.get("source") == "disconnected":
        overall_source = "disconnected"
    else:
        overall_source = str(yt.get("source") or ig.get("source") or "disconnected")

    # Average retention strictly over videos that have non-null retention (exclude Pending same-day uploads)
    vid_pcts = [float(v["avg_view_percentage"]) for v in all_videos if v.get("avg_view_percentage") is not None]
    vid_durs = [float(v["avg_view_duration_sec"]) for v in all_videos if v.get("avg_view_duration_sec") is not None]
    durs = vid_durs or [float(x) for x in (yt.get("avg_view_duration_sec"), ig.get("avg_view_duration_sec")) if x and float(x) > 0]
    pcts = vid_pcts or [float(x) for x in (yt.get("avg_view_percentage"), ig.get("avg_view_percentage")) if x and float(x) > 0]

    result = {
        "channel_id": cid,
        "days": days_clamped,
        "source": overall_source,
        "needs_reauth": needs_reauth,
        "reauth_platforms": reauth_platforms,
        "cached_at": now,
        "totals": {
            "views": int(yt.get("views") or 0) + int(ig.get("views") or 0),
            "avg_view_duration_sec": round(sum(float(x) for x in durs) / len(durs), 1) if durs else 0.0,
            "avg_view_percentage": round(sum(float(x) for x in pcts) / len(pcts), 1) if pcts else 0.0,
            "likes": int(yt.get("likes") or 0) + int(ig.get("likes") or 0),
            "comments": int(yt.get("comments") or 0) + int(ig.get("comments") or 0),
            "shares": int(yt.get("shares") or 0) + int(ig.get("shares") or 0),
            "saves": int(yt.get("saves") or 0) + int(ig.get("saves") or 0),
            "subscribers_gained": int(yt.get("subscribers_gained") or 0),
            "best_posting_hour_ist": _compute_best_hour_ist(all_videos),
        },
        "platforms": {
            "youtube": {k: v for k, v in yt.items() if k != "videos"},
            "instagram": {k: v for k, v in ig.items() if k != "videos"},
        },
        "top_videos": all_videos[:25],
    }

    with _cache_lock:
        cache = _read_cache()
        cache[cache_key] = {"cached_at": now, "data": result}
        _write_cache(cache)

    return result
