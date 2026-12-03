"""Persistent per-user Layer 1 working draft and saved Storyboards store."""
import json
import re
import threading
import time
import uuid
from pathlib import Path

from studio import config as studio_config, ctx

_LOCK = threading.Lock()


def _user_dir() -> Path:
    d = studio_config.user_dir(ctx.uid())
    d.mkdir(parents=True, exist_ok=True)
    return d


def _draft_file() -> Path:
    return _user_dir() / "l1_draft.json"


def _list_file() -> Path:
    return _user_dir() / "storyboards.json"


def _read_json(path: Path, default):
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _clean_script(sc) -> dict | None:
    if not isinstance(sc, dict):
        return None
    raw_scenes = sc.get("scenes") if isinstance(sc.get("scenes"), list) else []
    scenes = []
    for s in raw_scenes[:40]:
        if not isinstance(s, dict):
            continue
        scenes.append({
            "chapter": str(s.get("chapter") or "").strip()[:60],
            "prompt": str(s.get("prompt") or "").strip()[:600],
            "image_prompt": str(s.get("image_prompt") or "").strip()[:600],
            "voiceover": str(s.get("voiceover") or "").strip()[:800],
            "duration": max(2.0, min(60.0, float(s.get("duration") or 5))),
        })
    return {
        "title": str(sc.get("title") or "").strip()[:120],
        "description": str(sc.get("description") or "").strip()[:1200],
        "hashtags": [str(h).strip().lstrip("#")[:40] for h in (sc.get("hashtags") or []) if str(h).strip()][:12],
        "thumbnail_prompt": str(sc.get("thumbnail_prompt") or "").strip()[:500],
        "thumbnail_text": str(sc.get("thumbnail_text") or "").strip()[:60],
        "aspect": str(sc.get("aspect") or "9:16").strip()[:10],
        "lang": str(sc.get("lang") or "en").strip()[:20],
        "scenes": scenes,
    }


def _clean_hooks(hooks) -> list[dict]:
    out = []
    for h in (hooks or [])[:15]:
        if not isinstance(h, dict):
            continue
        ht = str(h.get("hook") or "").strip()[:160]
        if not ht:
            continue
        out.append({
            "hook": ht,
            "angle": str(h.get("angle") or "").strip()[:50],
            "visual_hook": str(h.get("visual_hook") or "").strip()[:160],
            "score": max(0, min(100, int(h.get("score") or 85))),
            "why_it_works": str(h.get("why_it_works") or "").strip()[:240],
        })
    return out


def get_draft() -> dict:
    """Return the user's persisted Layer 1 working draft (or empty dict)."""
    with _LOCK:
        raw = _read_json(_draft_file(), {})
        return raw if isinstance(raw, dict) else {}


def save_draft(body: dict, merge: bool = True) -> dict:
    """Persist the active Layer 1 working draft (topic, hooks, chosen_hook, script) across reloads."""
    with _LOCK:
        cur = _read_json(_draft_file(), {}) if merge else {}
        if not isinstance(cur, dict):
            cur = {}
        if "clear" in body and body["clear"]:
            _write_json(_draft_file(), {})
            ctx.bump()
            return {}
        for k in ("topic", "aspect", "video_skill", "visual_style", "lang", "notes", "chosen_hook", "model", "saved_id"):
            if k in body and body[k] is not None:
                cur[k] = str(body[k]).strip()[:500]
        if "duration" in body and body["duration"] is not None:
            try:
                cur["duration"] = max(10, min(1800, int(body["duration"])))
            except (TypeError, ValueError):
                pass
        if "hooks" in body and isinstance(body["hooks"], list):
            cur["hooks"] = _clean_hooks(body["hooks"])
        if "script" in body:
            cur["script"] = _clean_script(body["script"])
        cur["updated_at"] = round(time.time(), 2)
        _write_json(_draft_file(), cur)
    ctx.bump()
    return cur


def list_storyboards() -> list[dict]:
    """List saved storyboards newest-first."""
    with _LOCK:
        rows = _read_json(_list_file(), [])
        if not isinstance(rows, list):
            return []
        return sorted(rows, key=lambda x: float(x.get("updated_at") or x.get("created_at") or 0), reverse=True)


def save_storyboard(body: dict) -> dict:
    """Save or update a named storyboard in the user's library."""
    sc = _clean_script(body.get("script"))
    if not sc or not sc.get("scenes"):
        raise ValueError("Generate or add at least one scene before saving a storyboard.")
    now = round(time.time(), 2)
    req_id = str(body.get("id") or "").strip()
    if req_id and not re.fullmatch(r"[\w\-]{4,64}", req_id):
        req_id = ""
    topic = str(body.get("topic") or "").strip()[:500]
    title = str(body.get("title") or sc.get("title") or topic or "Untitled Storyboard").strip()[:120]

    with _LOCK:
        rows = _read_json(_list_file(), [])
        if not isinstance(rows, list):
            rows = []
        existing = next((r for r in rows if req_id and r.get("id") == req_id), None)
        entry = {
            "id": existing["id"] if existing else f"sb-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}",
            "title": title,
            "topic": topic,
            "aspect": str(body.get("aspect") or sc.get("aspect") or "9:16").strip()[:10],
            "duration": int(body.get("duration") or round(sum(s["duration"] for s in sc["scenes"]))),
            "video_skill": str(body.get("video_skill") or "").strip()[:40],
            "visual_style": str(body.get("visual_style") or "3d_animation").strip()[:40],
            "lang": str(body.get("lang") or sc.get("lang") or "en").strip()[:20],
            "notes": str(body.get("notes") or "").strip()[:300],
            "chosen_hook": str(body.get("chosen_hook") or "").strip()[:160],
            "hooks": _clean_hooks(body.get("hooks") or []),
            "script": sc,
            "created_at": existing.get("created_at", now) if existing else now,
            "updated_at": now,
        }
        if existing:
            rows[rows.index(existing)] = entry
        else:
            rows.insert(0, entry)
        _write_json(_list_file(), rows[:100])
    ctx.bump()
    return entry


def delete_storyboard(sb_id: str) -> list[dict]:
    """Delete a saved storyboard by ID."""
    if not re.fullmatch(r"[\w\-]{4,64}", str(sb_id or "")):
        raise ValueError("Invalid storyboard ID.")
    with _LOCK:
        rows = _read_json(_list_file(), [])
        if not isinstance(rows, list):
            rows = []
        rows = [r for r in rows if r.get("id") != sb_id]
        _write_json(_list_file(), rows)
    ctx.bump()
    return list_storyboards()
