"""Autonomous Series Pipeline with Hard Human Review Gate (Leviathon Studio v3.1)."""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ..core import upload_scheduler
from ..core.config import CHANNEL_PRESETS, settings
from ..core.jobs import job_store, normalize_channel_id
from ..core.llm import call_json_llm
from ..layers import story
from ..layers.script_quality import (
    SCRIPT_STYLES,
    format_channel_ban_prompt,
    load_channel_memory,
    normalize_script_style,
    resolve_cta_template,
)
from ..pipeline import run_pipeline

IST_TZ = timezone(timedelta(hours=5, minutes=30))
_series_lock = threading.RLock()

VALID_EPISODE_STATUSES = {
    "todo",
    "scripted",
    "queued",
    "rendering",
    "needs_review",
    "approved",
    "rejected",
    "published",
}


def _series_file(channel_id: str) -> Path:
    cid = normalize_channel_id(channel_id)
    return settings.data_dir / "channels" / cid / "series.json"


def _default_series(channel_id: str) -> dict[str, Any]:
    cid = normalize_channel_id(channel_id)
    preset = CHANNEL_PRESETS.get(cid) or CHANNEL_PRESETS["chupchaap"]
    return {
        "channel_id": cid,
        "series_name": f"{preset.get('label', cid)} Series",
        "theme_prompt": str(preset.get("description") or ""),
        "script_style": normalize_script_style(preset.get("default_script_style"), channel_id=cid),
        "cta_template": resolve_cta_template(preset.get("default_cta_template"), channel_id=cid),
        "default_cast": ["bunty", "boss", "coworker", "narrator"],
        "preferred_time_ist": "13:00",
        "daily_cap": 2,
        "quality": "hd",
        "render_mode": "auto",
        "episodes": [],
        "updated_at": time.time(),
    }


def _load_raw_series(channel_id: str) -> dict[str, Any]:
    path = _series_file(channel_id)
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                base = _default_series(channel_id)
                base.update(data)
                if not isinstance(base.get("episodes"), list):
                    base["episodes"] = []
                return base
        except Exception:
            pass
    return _default_series(channel_id)


def _save_raw_series(channel_id: str, data: dict[str, Any]) -> dict[str, Any]:
    path = _series_file(channel_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    data["updated_at"] = time.time()
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return data


def _sync_jobs_and_schedule(channel_id: str, data: dict[str, Any]) -> bool:
    """Reflect live JobStore & UploadScheduler states onto series episodes. NEVER auto-schedules."""
    changed = False
    schedule_by_id: dict[str, dict[str, Any]] = {}
    try:
        sch = upload_scheduler.list_schedule(channel_id=normalize_channel_id(channel_id))
        for item in sch.get("items") or []:
            schedule_by_id[str(item.get("id") or "")] = item
    except Exception:
        pass

    for ep in data.get("episodes") or []:
        if not isinstance(ep, dict):
            continue
        status = str(ep.get("status") or "todo")
        jid = str(ep.get("job_id") or "").strip()

        if status in ("queued", "rendering") and jid:
            job = job_store.get(jid)
            if job:
                jstatus = str(job.get("status") or "")
                if jstatus == "running" and status != "rendering":
                    ep["status"] = "rendering"
                    ep["updated_at"] = time.time()
                    changed = True
                elif jstatus == "done":
                    # HARD REVIEW GATE: always stop at needs_review!
                    ep["status"] = "needs_review"
                    ep["qa_summary"] = job.get("qa") or {}
                    ep["director_score"] = (job.get("blueprint") or {}).get("director_score")
                    ep["seo"] = job.get("seo") or {}
                    ep["updated_at"] = time.time()
                    changed = True
                elif jstatus == "error":
                    ep["status"] = "rejected"
                    ep["review_note"] = f"Render failed: {job.get('error') or 'Unknown error'}"
                    ep["updated_at"] = time.time()
                    changed = True

        if ep.get("status") == "approved":
            sids = [str(x) for x in (ep.get("schedule_item_ids") or []) if x]
            if sids and all((schedule_by_id.get(sid) or {}).get("status") == "published" for sid in sids):
                ep["status"] = "published"
                ep["updated_at"] = time.time()
                changed = True

    return changed


def _enrich_episode(ep: dict[str, Any]) -> dict[str, Any]:
    out = dict(ep)
    jid = str(ep.get("job_id") or "").strip()
    job = job_store.get(jid) if jid else None
    out["has_video"] = bool(job and job.get("has_video"))
    out["video_url"] = f"/api/jobs/{jid}/video.mp4" if (job and job.get("has_video")) else None
    out["thumbnail_url"] = f"/api/jobs/{jid}/thumbnail.jpg" if (job and job.get("has_thumbnail")) else None
    out["job_stage"] = job.get("stage") if job else None
    out["job_progress"] = job.get("progress") if job else None
    return out


def get_series(channel_id: str) -> dict[str, Any]:
    cid = normalize_channel_id(channel_id)
    with _series_lock:
        data = _load_raw_series(cid)
        if _sync_jobs_and_schedule(cid, data):
            _save_raw_series(cid, data)
    res = dict(data)
    res["episodes"] = [_enrich_episode(ep) for ep in (data.get("episodes") or [])]
    res["needs_review_count"] = sum(1 for ep in res["episodes"] if ep.get("status") == "needs_review")
    res["queued_count"] = sum(1 for ep in res["episodes"] if ep.get("status") in ("queued", "rendering"))
    return res


def count_all_needs_review() -> int:
    total = 0
    for cid in CHANNEL_PRESETS:
        try:
            s = get_series(cid)
            total += int(s.get("needs_review_count") or 0)
        except Exception:
            pass
    return total


def update_series_config(channel_id: str, updates: dict[str, Any]) -> dict[str, Any]:
    cid = normalize_channel_id(channel_id)
    with _series_lock:
        data = _load_raw_series(cid)
        for key in ("series_name", "theme_prompt", "preferred_time_ist", "quality", "render_mode"):
            if key in updates and updates[key] is not None:
                data[key] = str(updates[key]).strip()
        if "daily_cap" in updates and updates["daily_cap"] is not None:
            data["daily_cap"] = max(1, min(10, int(updates["daily_cap"])))
        if "default_cast" in updates and isinstance(updates["default_cast"], list):
            data["default_cast"] = [str(x).strip() for x in updates["default_cast"] if str(x).strip()]
        if "script_style" in updates and updates["script_style"] is not None and str(updates["script_style"]).strip():
            data["script_style"] = normalize_script_style(updates["script_style"], channel_id=cid)
        if "cta_template" in updates and updates["cta_template"] is not None:
            data["cta_template"] = str(updates["cta_template"]).strip() or resolve_cta_template(None, channel_id=cid)
        _save_raw_series(cid, data)
    return get_series(cid)


def _next_episode_number(episodes: list[dict[str, Any]]) -> int:
    nums = [int(ep.get("number") or 0) for ep in episodes if isinstance(ep, dict)]
    return max(nums, default=0) + 1


def generate_next_scripts(
    channel_id: str,
    count: int = 3,
    theme_override: str = "",
    script_style: str | None = None,
    cta_template: str | None = None,
) -> dict[str, Any]:
    """Generate next N non-repeating episode scripts using channel preset + insights + series history."""
    cid = normalize_channel_id(channel_id)
    n = max(1, min(10, int(count or 3)))
    preset = CHANNEL_PRESETS.get(cid) or CHANNEL_PRESETS["chupchaap"]

    with _series_lock:
        data = _load_raw_series(cid)
        existing_eps = data.setdefault("episodes", [])
        channel_memory = load_channel_memory(cid, series_episodes=list(existing_eps))
        used_topics = list(channel_memory.get("ban_list") or [])
        todo_eps = [ep for ep in existing_eps if isinstance(ep, dict) and ep.get("status") == "todo"]
        while len(todo_eps) < n:
            num = _next_episode_number(existing_eps)
            new_ep = {
                "episode_id": f"ep_{uuid.uuid4().hex[:8]}",
                "number": num,
                "title": f"Episode {num}",
                "premise": "",
                "script_text": "",
                "job_id": None,
                "status": "todo",
                "qa_summary": {},
                "director_score": None,
                "seo": None,
                "review_note": "",
                "schedule_item_ids": [],
                "created_at": time.time(),
                "updated_at": time.time(),
            }
            existing_eps.append(new_ep)
            todo_eps.append(new_ep)
        target_eps = todo_eps[:n]
        theme = (theme_override or data.get("theme_prompt") or preset.get("description") or "").strip()
        series_name = str(data.get("series_name") or preset.get("label") or cid)
        eff_style = normalize_script_style(script_style or data.get("script_style"), channel_id=cid)
        eff_cta = resolve_cta_template(cta_template or data.get("cta_template"), channel_id=cid)
        data["script_style"] = eff_style
        data["cta_template"] = eff_cta
        for ep in target_eps:
            ep["script_style"] = eff_style
            ep["cta_template"] = eff_cta
        _save_raw_series(cid, data)

    # Pull cached top hooks/topics from live insights when available without forcing network failure
    top_hooks_hint = ""
    try:
        from .insights import get_live_insights

        ins = get_live_insights(cid, days=28, refresh=False)
        vids = ins.get("top_videos") or []
        if vids:
            top_hooks_hint = "TOP PERFORMING RECENT EPISODES:\n" + "\n".join(
                f"- {v.get('title')} ({v.get('views', 0)} views)" for v in vids[:5]
            )
    except Exception:
        pass

    history_block = format_channel_ban_prompt(channel_memory) if used_topics else "\n".join(used_topics) if used_topics else "(none yet)"
    episode_numbers = [int(ep.get("number") or 0) for ep in target_eps]
    prompt = f"""You are writing {len(target_eps)} consecutive, non-repeating YouTube Shorts / Instagram Reels scripts for series "{series_name}" (channel: {cid}).
Theme & Craft Rules:
{theme}
Language: {preset.get('lang', 'hinglish')}
DEVANAGARI RULE (default ON): spoken Hindi strictly in Devanagari script (नहीं, क्या, हिसाब, में, तो); natural English words stay in Latin script. NEVER Romanized Hindi (nahi, kya, hisaab, mein, toh, hai, aur).
{story.script_style_prompt_block(eff_style, channel_id=cid)}
SERIES CTA: template "{eff_cta}". For each episode number in {episode_numbers}, the final beat MUST explicitly name that episode (Ep/Law/Day N) in its payoff and MUST end with the CTA with {{next_num}} resolved to N + 1.
{top_hooks_hint}

ALREADY PRODUCED EPISODES (NEVER repeat these premises or punchlines):
{history_block}

For each of the {len(target_eps)} new episodes, return JSON matching:
{{
  "episodes": [
    {{
      "title": "Short punchy episode title (4-8 words)",
      "premise": "1 sentence twist/conflict summary",
      "script_text": "[Bunty] ...\\n[Boss] ...\\n[Rohan] ...\\n[Rahul] ..."
    }}
  ]
}}
Rules:
- Each script MUST have 6-8 crisp beats using speaker headers [Bunty], [Boss], [Rohan], [Rahul].
- Zero AI clichés, zero em-dashes, 8-14 words per beat, 40-55s total spoken length.
"""
    raw, model, provider, _tokens = call_json_llm("story", prompt, temperature=0.75, max_tokens=2200)
    gen_items = raw.get("episodes") if isinstance(raw, dict) and isinstance(raw.get("episodes"), list) else []

    with _series_lock:
        data = _load_raw_series(cid)
        ep_map = {str(ep.get("episode_id")): ep for ep in (data.get("episodes") or []) if isinstance(ep, dict)}
        updated_ids: list[str] = []
        for idx, placeholder in enumerate(target_eps):
            ep_ref = ep_map.get(str(placeholder["episode_id"]))
            if not ep_ref:
                continue
            item = gen_items[idx] if idx < len(gen_items) and isinstance(gen_items[idx], dict) else {}
            title = story.strip_ai_slop(str(item.get("title") or ep_ref.get("title") or f"Episode {ep_ref['number']}"))
            premise = story.strip_ai_slop(str(item.get("premise") or f"Twist episode #{ep_ref['number']}"))
            script_text = story.strip_ai_slop(
                str(item.get("script_text") or item.get("script") or f"[Bunty] Scene {ep_ref['number']} start!\n[Rahul] Wait for the twist.")
            )
            ep_ref["title"] = title
            ep_ref["premise"] = premise
            ep_ref["script_text"] = script_text
            ep_ref["status"] = "scripted"
            ep_ref["updated_at"] = time.time()
            updated_ids.append(str(ep_ref["episode_id"]))
        _save_raw_series(cid, data)

    series_view = get_series(cid)
    return {
        "ok": True,
        "generated_episode_ids": updated_ids,
        "model": f"{provider}/{model}",
        "series": series_view,
    }


def parse_bulk_txt_scripts(raw_text: str) -> list[dict[str, str]]:
    """Split a bulk .txt paste containing 1 or more scripts separated by === or --- lines."""
    text = (raw_text or "").strip()
    if not text:
        return []
    blocks = [b.strip() for b in re.split(r"(?m)^\s*(?:===+|---+)\s*$", text) if b.strip()]
    out: list[dict[str, str]] = []
    for idx, blk in enumerate(blocks):
        lines = blk.splitlines()
        title = ""
        premise = ""
        body_lines: list[str] = []
        for ln in lines:
            low = ln.strip().lower()
            if low.startswith("title:") and not title:
                title = ln.split(":", 1)[1].strip()
            elif low.startswith("premise:") and not premise:
                premise = ln.split(":", 1)[1].strip()
            else:
                body_lines.append(ln)
        script_body = "\n".join(body_lines).strip()
        if not script_body:
            continue
        if not title:
            first_clean = re.sub(r"^\[[^\]]+\]\s*", "", body_lines[0].strip()) if body_lines else ""
            title = (first_clean[:48] or f"Uploaded Episode {idx + 1}").strip()
        out.append({"title": title, "premise": premise, "script_text": script_body})
    return out


def upload_scripts_batch(
    channel_id: str,
    scripts: list[dict[str, Any] | str],
    queue_immediately: bool = True,
) -> dict[str, Any]:
    cid = normalize_channel_id(channel_id)
    parsed_items: list[dict[str, str]] = []
    for entry in scripts:
        if isinstance(entry, str):
            parsed_items.extend(parse_bulk_txt_scripts(entry))
        elif isinstance(entry, dict):
            raw_txt = str(entry.get("script_text") or entry.get("script") or "").strip()
            if not raw_txt:
                continue
            parsed_items.append({
                "title": str(entry.get("title") or "").strip(),
                "premise": str(entry.get("premise") or "").strip(),
                "script_text": raw_txt,
            })

    if not parsed_items:
        raise ValueError("No valid scripts found in upload.")

    added_ids: list[str] = []
    target_status = "queued" if queue_immediately else "scripted"
    with _series_lock:
        data = _load_raw_series(cid)
        episodes = data.setdefault("episodes", [])
        for item in parsed_items:
            num = _next_episode_number(episodes)
            title = story.strip_ai_slop(item["title"] or f"Episode {num}")
            ep = {
                "episode_id": f"ep_{uuid.uuid4().hex[:8]}",
                "number": num,
                "title": title,
                "premise": story.strip_ai_slop(item.get("premise") or ""),
                "script_text": story.strip_ai_slop(item["script_text"]),
                "job_id": None,
                "status": target_status,
                "qa_summary": {},
                "director_score": None,
                "seo": None,
                "review_note": "",
                "schedule_item_ids": [],
                "created_at": time.time(),
                "updated_at": time.time(),
            }
            episodes.append(ep)
            added_ids.append(ep["episode_id"])
        _save_raw_series(cid, data)

    return {"ok": True, "added_episode_ids": added_ids, "series": get_series(cid)}


def _update_episode_fields(channel_id: str, episode_id: str, **fields: Any) -> dict[str, Any] | None:
    cid = normalize_channel_id(channel_id)
    with _series_lock:
        data = _load_raw_series(cid)
        for ep in data.get("episodes") or []:
            if isinstance(ep, dict) and ep.get("episode_id") == episode_id:
                ep.update(fields)
                ep["updated_at"] = time.time()
                _save_raw_series(cid, data)
                return dict(ep)
    return None


def _run_series_episode_worker(channel_id: str, episode_id: str, job: dict[str, Any]) -> None:
    _update_episode_fields(channel_id, episode_id, status="rendering", job_id=job["id"])
    run_pipeline(job)
    latest_job = job_store.get(job["id"]) or job
    if str(latest_job.get("status") or "") == "done":
        # HARD REVIEW GATE: MUST stop at needs_review and NEVER touch upload_scheduler!
        _update_episode_fields(
            channel_id,
            episode_id,
            status="needs_review",
            qa_summary=latest_job.get("qa") or {},
            director_score=(latest_job.get("blueprint") or {}).get("director_score"),
            seo=latest_job.get("seo") or {},
        )
    else:
        _update_episode_fields(
            channel_id,
            episode_id,
            status="rejected",
            review_note=f"Render failed: {latest_job.get('error') or 'Unknown error'}",
        )


def run_series_queue(
    channel_id: str,
    episode_ids: list[str] | None = None,
    quality: str = "",
    render_mode: str = "",
) -> dict[str, Any]:
    """Queue scripted/queued series episodes sequentially through JobStore(max_workers=1) -> needs_review."""
    cid = normalize_channel_id(channel_id)
    preset = CHANNEL_PRESETS.get(cid) or CHANNEL_PRESETS["chupchaap"]

    with _series_lock:
        data = _load_raw_series(cid)
        eff_quality = (quality or str(data.get("quality") or "hd")).lower()
        if eff_quality not in ("draft", "hd"):
            eff_quality = "hd"
        eff_mode = (render_mode or str(data.get("render_mode") or "auto")).lower()

        selected_ids = set(episode_ids or [])
        targets: list[dict[str, Any]] = []
        for ep in data.get("episodes") or []:
            if not isinstance(ep, dict):
                continue
            eid = str(ep.get("episode_id") or "")
            st = str(ep.get("status") or "")
            if selected_ids:
                if eid in selected_ids and st in ("scripted", "queued", "rejected") and ep.get("script_text"):
                    ep["status"] = "queued"
                    targets.append(ep)
            elif st == "queued" and not ep.get("job_id") and ep.get("script_text"):
                targets.append(ep)

        if not targets:
            return {"ok": True, "queued_jobs": [], "series": get_series(cid)}

        queued_jobs: list[dict[str, str]] = []
        for ep in targets:
            # Parse raw script deterministically so 100% of scripted words stay intact
            parsed_script, _, _, _ = story.parse_raw_script_to_storyboard(
                raw_script=str(ep.get("script_text") or ""),
                lang=str(preset.get("lang") or "hinglish"),
                aspect="9:16",
            )
            if ep.get("title"):
                parsed_script["title"] = ep["title"]
            options = {
                "channel_id": cid,
                "title": str(ep.get("title") or f"Episode {ep.get('number')}"),
                "engine": str(preset.get("engine") or "remotion_3d"),
                "topic": ep.get("title") or ep.get("premise") or "Series Episode",
                "lang": str(preset.get("lang") or "hinglish"),
                "aspect": "9:16",
                "script_style": ep.get("script_style") or data.get("script_style"),
                "cta_template": ep.get("cta_template") or data.get("cta_template"),
                "quality": eff_quality,
                "render_mode": eff_mode,
                "script": parsed_script,
                "skill_ids": list(preset.get("skills") or ["cartoon_3d_short", "hook_writer", "ig_reel"]),
                "auto_seo": True,
                "procedural_sfx": True,
            }
            job = job_store.create(
                options=options,
                status="queued",
                stage="Queued (Series)",
                channel_id=cid,
            )
            ep["job_id"] = job["id"]
            ep["status"] = "queued"
            ep["review_note"] = ""
            ep["updated_at"] = time.time()
            queued_jobs.append({"episode_id": str(ep["episode_id"]), "job_id": str(job["id"])})
        _save_raw_series(cid, data)

    # Submit each job strictly through JobStore(max_workers=1) outside the file lock
    for pair in queued_jobs:
        j = job_store.get(pair["job_id"])
        if j:
            eid = pair["episode_id"]
            job_store.submit(lambda ch=cid, ep_id=eid, job_obj=j: _run_series_episode_worker(ch, ep_id, job_obj))

    return {"ok": True, "queued_jobs": queued_jobs, "series": get_series(cid)}


def _pick_next_series_slot(channel_id: str, preferred_time_ist: str, daily_cap: int) -> str:
    """Find the earliest future slot honoring the channel's preferred IST time & daily cap."""
    try:
        hh_s, mm_s = (preferred_time_ist or "13:00").strip().split(":", 1)
        pref_h = max(0, min(23, int(hh_s)))
        pref_m = max(0, min(59, int(mm_s)))
    except Exception:
        pref_h, pref_m = 13, 0

    existing_by_day: dict[str, list[float]] = {}
    try:
        sch = upload_scheduler.list_schedule(channel_id=channel_id)
        for item in sch.get("items") or []:
            if item.get("status") in ("scheduled", "uploading", "published"):
                unix_t = float(item.get("scheduled_unix") or item.get("published_at") or 0)
                if unix_t > 0:
                    day_key = datetime.fromtimestamp(unix_t, tz=IST_TZ).strftime("%Y-%m-%d")
                    existing_by_day.setdefault(day_key, []).append(unix_t)
    except Exception:
        pass

    now_ist = datetime.now(IST_TZ)
    cap = max(1, int(daily_cap or 2))
    for offset_days in range(0, 60):
        candidate_ist = (now_ist + timedelta(days=offset_days)).replace(
            hour=pref_h, minute=pref_m, second=0, microsecond=0
        )
        if candidate_ist.timestamp() <= time.time() + 180:
            continue
        day_key = candidate_ist.strftime("%Y-%m-%d")
        day_slots = existing_by_day.get(day_key, [])
        if len(day_slots) >= cap:
            continue
        # Space 4h if preferred slot on that day is already occupied
        ts = candidate_ist.timestamp()
        while any(abs(ts - ex) < 1800 for ex in day_slots):
            ts += 4 * 3600
        return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    return (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")


def approve_episode(
    channel_id: str,
    episode_id: str,
    platforms: list[str] | None = None,
    preferred_time_ist: str | None = None,
    use_native_schedule: bool = True,
) -> dict[str, Any]:
    """Human Review Gate Approval: marks episode approved and enqueues into upload_scheduler.py."""
    cid = normalize_channel_id(channel_id)
    with _series_lock:
        data = _load_raw_series(cid)
        _sync_jobs_and_schedule(cid, data)
        target = next(
            (ep for ep in (data.get("episodes") or []) if isinstance(ep, dict) and ep.get("episode_id") == episode_id),
            None,
        )
        if not target:
            raise KeyError("Series episode not found.")
        if target.get("status") not in ("needs_review", "rejected", "approved"):
            raise RuntimeError(f"Episode '{episode_id}' is '{target.get('status')}' and not ready for approval.")
        jid = str(target.get("job_id") or "").strip()
        if not jid:
            raise RuntimeError("Episode has no rendered job linked yet.")
        pref_time = str(preferred_time_ist or data.get("preferred_time_ist") or "13:00")
        daily_cap = int(data.get("daily_cap") or 2)

    slot_iso = _pick_next_series_slot(cid, pref_time, daily_cap)
    sch_res = upload_scheduler.enqueue_schedule(
        job_id=jid,
        platforms=platforms or ["youtube", "instagram"],
        scheduled_at=slot_iso,
        auto_space=False,
        use_native_schedule=use_native_schedule,
    )
    item_ids = [str(it.get("id")) for it in (sch_res.get("items") or []) if isinstance(it, dict) and it.get("id")]

    _update_episode_fields(
        cid,
        episode_id,
        status="approved",
        schedule_item_ids=item_ids,
        review_note="",
    )
    return {
        "ok": True,
        "episode_id": episode_id,
        "scheduled_at": slot_iso,
        "schedule_items": sch_res.get("items") or [],
        "series": get_series(cid),
    }


def reject_episode(
    channel_id: str,
    episode_id: str,
    note: str = "",
    requeue: bool = False,
) -> dict[str, Any]:
    """Human Review Gate Rejection: records note, marks rejected or requeues cleanly."""
    cid = normalize_channel_id(channel_id)
    clean_note = str(note or "").strip() or "Rejected at human review gate."
    next_status = "queued" if requeue else "rejected"
    updated = _update_episode_fields(
        cid,
        episode_id,
        status=next_status,
        review_note=clean_note,
        **({"job_id": None} if requeue else {}),
    )
    if not updated:
        raise KeyError("Series episode not found.")
    return {"ok": True, "episode_id": episode_id, "status": next_status, "series": get_series(cid)}
