"""Provider catalogs and persisted media-generator configuration for Leviathon."""
import json
import os
import re
import secrets
import threading

from studio import ai as studio_ai, config as studio_config

# (label, default_base_url, needs_key, key_url, example_model)
VIDEO_PROVIDERS = {
    "none": ("None (use image / motion visuals)", "", False, "", ""),
    "remotion_3d": ("Cartoon 3D World Engine (Three.js + Remotion · 2K)", "", False, "", "remotion-3d"),
    "gemini_omni": ("Gemini Omni 1.2 Flash (Video + Audio, uses Gemini key)", "https://generativelanguage.googleapis.com", False, "https://aistudio.google.com/apikey", "gemini-omni-1.2-flash"),
    "openhiggsfield": ("OpenHiggsfield / Fal.ai (Local URL or id:secret key)", "http://127.0.0.1:8000", False, "https://www.openhiggsfield.ai/", "wan2.1"),
    "pollinations": ("Pollinations.ai (Video, key from enter.pollinations.ai)", "https://gen.pollinations.ai", True, "https://enter.pollinations.ai", "seedance"),
    "huggingface": ("Hugging Face Inference (Free tier)", "https://router.huggingface.co/hf-inference/models", True, "https://huggingface.co/settings/tokens", "Wan-AI/Wan2.1-T2V-14B"),
    "comfyui": ("ComfyUI (Local GPU server)", "http://127.0.0.1:8188", False, "https://github.com/comfyanonymous/ComfyUI", "wan2.1"),
    "runway": ("Runway Gen-3", "https://api.runwayml.com/v1", True, "https://runwayml.com/api", "gen3alpha-turbo"),
    "luma": ("Luma Dream Machine", "https://api.lumalabs.ai/dream-machine/v1", True, "https://lumalabs.ai/dream-machine", "ray-2"),
    "kling": ("Kling", "https://api.klingai.com/v1", True, "https://klingai.com", "kling-v1.6"),
    "custom": ("Custom Video API", "", False, "", ""),
}

IMAGE_PROVIDERS = {
    "skill_2d": ("2D Studio Skill Engine (PyCairo 30fps Lip-Sync)", "", False, "", "skill-2d-cairo"),
    "pollinations": ("Pollinations.ai (Free Flux, no key needed)", "https://gen.pollinations.ai", False, "https://enter.pollinations.ai", "flux"),
    "gemini_banana": ("Gemini Nano Banana 2.1 (uses Gemini key)", "https://generativelanguage.googleapis.com", False, "https://aistudio.google.com/apikey", "gemini-nano-banana-2.1"),
    "huggingface": ("Hugging Face FLUX (Free tier)", "https://router.huggingface.co/hf-inference/models", True, "https://huggingface.co/settings/tokens", "black-forest-labs/FLUX.1-schnell"),
    "comfyui": ("ComfyUI (Local Flux / SDXL)", "http://127.0.0.1:8188", False, "https://github.com/comfyanonymous/ComfyUI", "flux1-schnell"),
    "hyperframes": ("HyperFrames HTML/GSAP Engine (24fps MP4)", "", False, "", "hyperframes-gsap"),
    "custom": ("Custom OpenAI-compatible (/images/generations)", "", False, "", "dall-e-3"),
}

TTS_PROVIDERS = {
    "edge": ("Edge TTS (Free, no key, word-synced)", "", False, "", "en-US-AndrewNeural"),
    "gemini_tts": ("Gemini 3.8 Flash TTS (uses Gemini key)", "https://generativelanguage.googleapis.com", False, "https://aistudio.google.com/apikey", "Kore"),
    "voicestudio": ("VoiceStudio / OmniVoice (Local :3900)", "http://127.0.0.1:3900/v1", False, "https://github.com/LatentForge/VoiceStudio", "demo0001"),
    "elevenlabs": ("ElevenLabs", "https://api.elevenlabs.io/v1", True, "https://elevenlabs.io", "21m00Tcm4TlvDQ83t6gA"),
    "openai": ("OpenAI TTS", "https://api.openai.com/v1", True, "https://platform.openai.com", "alloy"),
    "azure": ("Azure Speech", "https://api.azure.com", True, "https://azure.microsoft.com", "alloy"),
    "custom": ("Custom OpenAI-compatible TTS", "", False, "", "alloy"),
}

_lock = threading.Lock()
_cache = {"at": None, "data": {}}


def _file():
    return studio_config.DATA_DIR / "leviathon_media.json"


def _load() -> dict:
    f = _file()
    try:
        at = f.stat().st_mtime_ns
    except OSError:
        at = 0
    if _cache["at"] != at:
        try:
            raw = json.loads(f.read_text(encoding="utf-8")) if at else {}
        except (OSError, ValueError):
            raw = {}
        _cache.update(at=at, data=raw if isinstance(raw, dict) else {})
    return _cache["data"]


def current() -> dict:
    """Return active video, image, and TTS settings (dashboard overrides .env)."""
    d = _load()
    # Smart default: if user already configured a Gemini key and hasn't picked a visual engine yet,
    # default image_provider to gemini_banana or pollinations; video_provider defaults to none unless chosen.
    vp = str(d.get("video_provider") or studio_config.VIDEO_PROVIDER or "none").strip().lower()
    if vp not in VIDEO_PROVIDERS:
        vp = "none"
    ip = str(d.get("image_provider") or studio_config.VIDEO_IMAGE_PROVIDER or "pollinations").strip().lower()
    if ip == "motion":
        ip = "hyperframes"
    if ip not in IMAGE_PROVIDERS:
        ip = "pollinations"
    tp = str(d.get("tts_provider") or studio_config.TTS_PROVIDER or "edge").strip().lower()
    if tp not in TTS_PROVIDERS:
        tp = "edge"
    return {
        "video_provider": vp,
        "video_base_url": (str(d.get("video_base_url", "")) if "video_provider" in d else studio_config.VIDEO_PROVIDER_BASE_URL).rstrip("/"),
        "video_key": str(d["video_key"]) if "video_key" in d else studio_config.VIDEO_PROVIDER_KEY,
        "video_model": str(d.get("video_model", "")).strip(),
        "image_provider": ip,
        "image_base_url": (str(d.get("image_base_url", "")) if "image_provider" in d else studio_config.VIDEO_IMAGE_PROVIDER_BASE_URL).rstrip("/"),
        "image_key": str(d["image_key"]) if "image_key" in d else studio_config.VIDEO_IMAGE_PROVIDER_KEY,
        "image_model": str(d.get("image_model", "")).strip(),
        "tts_provider": tp,
        "tts_base_url": (str(d.get("tts_base_url", "")) if "tts_provider" in d else studio_config.TTS_PROVIDER_BASE_URL).rstrip("/"),
        "tts_key": str(d["tts_key"]) if "tts_key" in d else studio_config.TTS_PROVIDER_KEY,
        "tts_voice": str(d.get("tts_voice") if "tts_voice" in d else studio_config.TTS_VOICE or "").strip(),
        "tts_model": str(d.get("tts_model") if "tts_model" in d else studio_config.TTS_MODEL or "").strip(),
    }


def _clean_url(u: str) -> str:
    s = str(u or "").strip().rstrip("/")[:300]
    if s and not re.fullmatch(r"https?://[^\s]+", s):
        raise ValueError("Addresses must start with http:// or https://")
    return s


def save(body: dict) -> dict:
    old = current()
    vp = str(body.get("video_provider", old["video_provider"])).strip().lower()
    if vp not in VIDEO_PROVIDERS:
        raise ValueError("Choose a video generator from the list.")
    ip = str(body.get("image_provider", old["image_provider"])).strip().lower()
    if ip == "motion":
        ip = "hyperframes"
    if ip not in IMAGE_PROVIDERS:
        raise ValueError("Choose an image generator from the list.")
    tp = str(body.get("tts_provider", old["tts_provider"])).strip().lower()
    if tp not in TTS_PROVIDERS:
        raise ValueError("Choose a voiceover provider from the list.")

    def _key(field, cur, same):
        if field not in body or body[field] is None:
            return cur if same else ""
        limit = 2000 if field == "tts_key" else 400
        return str(body[field]).strip()[:limit]

    out = {
        "video_provider": vp,
        "video_base_url": _clean_url(body.get("video_base_url", old["video_base_url"] if vp == old["video_provider"] else "")),
        "video_key": _key("video_key", old["video_key"], vp == old["video_provider"]),
        "video_model": str(body.get("video_model", old["video_model"] if vp == old["video_provider"] else "")).strip()[:120],
        "image_provider": ip,
        "image_base_url": _clean_url(body.get("image_base_url", old["image_base_url"] if ip == old["image_provider"] else "")),
        "image_key": _key("image_key", old["image_key"], ip == old["image_provider"]),
        "image_model": str(body.get("image_model", old["image_model"] if ip == old["image_provider"] else "")).strip()[:120],
        "tts_provider": tp,
        "tts_base_url": _clean_url(body.get("tts_base_url", old["tts_base_url"] if tp == old["tts_provider"] else "")),
        "tts_key": _key("tts_key", old["tts_key"], tp == old["tts_provider"]),
        "tts_voice": str(body.get("tts_voice", old["tts_voice"] if tp == old["tts_provider"] else "")).strip()[:120],
        "tts_model": str(body.get("tts_model", old["tts_model"] if tp == old["tts_provider"] else "")).strip()[:120],
    }
    with _lock:
        f = _file()
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(out, indent=1), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(f)
        _cache["at"] = None
    return public()


_vs_cache = {"at": 0.0, "base": "", "voices": []}


def voicestudio_voices(base_url: str = "") -> list[dict]:
    """Query live VoiceStudio voices & cloned profiles if running locally (fast connect, 3s read, 30s cache)."""
    import time
    import httpx
    base = (base_url or current().get("tts_base_url") or "http://127.0.0.1:3900/v1").rstrip("/")
    root = base[:-3] if base.endswith("/v1") else base
    now = time.time()
    if _vs_cache["base"] == root and _vs_cache["voices"] and now - _vs_cache["at"] < 30:
        return list(_vs_cache["voices"])
    out: list[dict] = []
    seen = set()
    try:
        r = httpx.get(f"{root}/v1/audio/voices", timeout=httpx.Timeout(3.0, connect=0.4))
        if r.status_code == 200:
            for v in (r.json().get("voices") or []):
                vid = str(v.get("voice_id") or v.get("id") or "").strip()
                if not vid or vid in seen:
                    continue
                seen.add(vid)
                vtype = str(v.get("type") or "")
                name = str(v.get("name") or vid).strip()
                tag = "Cloned Profile" if vtype == "profile" else "Preset"
                out.append({"id": vid, "label": f"{name} ({tag} · VoiceStudio)", "type": vtype or "preset"})
    except Exception:  # noqa: BLE001
        return []
    out.sort(key=lambda x: (0 if x.get("type") == "profile" else 1, x["label"]))
    _vs_cache.update(at=now, base=root, voices=list(out))
    return out


def gemini_key(explicit_key: str = "") -> str:
    """Resolve explicit provider key, primary studio.ai key, or any Gemini backup in ai_pool."""
    if explicit_key:
        return explicit_key
    if studio_ai.provider() == "gemini" and studio_ai.key():
        return studio_ai.key()
    for p in ai_pool_raw():
        if p.get("provider") == "gemini" and p.get("key") and p.get("enabled", True):
            return p["key"]
    return ""


# ---------------------------------------------------------------- Multi-provider AI backup pool
_pool_lock = threading.Lock()


def _pool_file():
    return studio_config.DATA_DIR / "leviathon_ai_pool.json"


def ai_pool_raw() -> list:
    f = _pool_file()
    try:
        rows = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else []
    except (OSError, ValueError):
        rows = []
    rows = rows if isinstance(rows, list) else []
    if not rows and studio_ai.ready():
        c = studio_ai.current()
        rows = [{
            "id": "primary",
            "provider": c["provider"],
            "models": c["models"],
            "base_url": c["base_url"],
            "key": c["key"],
            "enabled": True,
        }]
    return rows


def _pool_write(rows: list):
    with _pool_lock:
        f = _pool_file()
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows, indent=1), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(f)
    if rows:
        p0 = rows[0]
        try:
            studio_ai.save(p0["provider"], p0["models"], p0.get("base_url") or "",
                           None if p0["provider"] in studio_ai.NO_KEY else p0.get("key") or None)
        except ValueError:
            pass


def ai_pool_public() -> list:
    out = []
    for i, r in enumerate(ai_pool_raw()):
        p = r.get("provider", "")
        label = studio_ai.PROVIDERS.get(p, (p,))[0]
        k = r.get("key", "")
        out.append({
            "id": r.get("id", f"p{i}"),
            "role": "Primary" if i == 0 else f"Backup #{i}",
            "provider": p,
            "label": label,
            "models": r.get("models") or [],
            "discovered": r.get("discovered") or [],
            "base_url": r.get("base_url") or "",
            "has_key": bool(k),
            "key_hint": k[-4:] if len(k) >= 12 else "",
            "enabled": bool(r.get("enabled", True)),
        })
    return out


def ai_pool_add(body: dict) -> list:
    p = studio_ai.ALIASES.get(str(body.get("provider") or "").strip().lower(),
                              str(body.get("provider") or "").strip().lower())
    if p not in studio_ai.PROVIDERS:
        raise ValueError("Choose an AI provider from the list.")
    base_url = _clean_url(body.get("base_url") or "")
    if p == "custom" and not base_url:
        raise ValueError("Custom provider requires a Base URL.")
    rows = ai_pool_raw()
    pid = str(body.get("id") or "").strip()
    existing = next((r for r in rows if r.get("id") == pid), None) if pid else None
    raw_key = body.get("key")
    key = (existing.get("key", "") if existing and not str(raw_key or "").strip() else str(raw_key or "").strip()[:400])
    if not key and p not in studio_ai.NO_KEY:
        if studio_ai.provider() == p and studio_ai.key():
            key = studio_ai.key()
        else:
            raise ValueError("Paste an API key for this provider.")

    raw_models = body.get("models") or body.get("model") or ""
    ms = [m.strip()[:120] for m in (raw_models.split(",") if isinstance(raw_models, str) else raw_models) if str(m).strip()][:10]

    disc = body.get("discovered")
    if isinstance(disc, list):
        discovered = [str(x).strip()[:120] for x in disc if str(x).strip()][:400]
    else:
        discovered = (existing.get("discovered") if existing else []) or []
        if body.get("auto_discover", True) and not str(key or "").startswith(("Fake", "fake", "AIzaFake", "sk-or-Fake", "gsk_Fake")):
            try:
                from . import router
                found = router.discover_entry_models({"provider": p, "base_url": base_url, "key": key})
                if found:
                    discovered = found[:400]
            except Exception as de:  # noqa: BLE001
                print(f"[leviathon:ai] auto-discover for {p} skipped ({de})", flush=True)

    if not ms:
        if discovered:
            ms = [discovered[0]]
        elif studio_ai.PROVIDERS[p][4]:
            ms = [studio_ai.PROVIDERS[p][4]]

    entry = {
        "id": existing["id"] if existing else secrets.token_hex(6),
        "provider": p,
        "models": ms,
        "discovered": discovered,
        "base_url": base_url,
        "key": key,
        "enabled": True,
    }
    if existing:
        idx = rows.index(existing)
        rows[idx] = entry
    else:
        rows.append(entry)
    _pool_write(rows)
    return ai_pool_public()


def ai_pool_promote(pid: str) -> list:
    rows = ai_pool_raw()
    idx = next((i for i, r in enumerate(rows) if r.get("id") == pid), -1)
    if idx < 0:
        raise ValueError("Provider not found.")
    if idx > 0:
        rows.insert(0, rows.pop(idx))
        _pool_write(rows)
    return ai_pool_public()


def ai_pool_delete(pid: str) -> list:
    rows = [r for r in ai_pool_raw() if r.get("id") != pid]
    _pool_write(rows)
    if not rows:
        studio_ai.remove_key()
    return ai_pool_public()


def ai_pool_discover(pid: str) -> list[str]:
    """Query ALL usable models for one saved pool entry and cache them for per-task selection."""
    from . import router
    rows = ai_pool_raw()
    entry = next((r for r in rows if r.get("id") == pid), None)
    if not entry:
        raise ValueError("Provider not found.")
    found = router.discover_entry_models(entry)
    entry["discovered"] = found[:400]
    if found and not any(m in found for m in (entry.get("models") or [])):
        entry["models"] = [found[0]]
    _pool_write(rows)
    return found


def ai_pool_discover_all() -> dict:
    """Sync model catalogs for every connected AI provider concurrently."""
    from concurrent.futures import ThreadPoolExecutor
    from . import router
    rows = ai_pool_raw()
    errors = {}

    def one(entry):
        try:
            found = router.discover_entry_models(entry)
            return entry["id"], found, None
        except Exception as e:  # noqa: BLE001
            return entry["id"], None, str(e)

    if not rows:
        return {"pool": [], "errors": {}}
    with ThreadPoolExecutor(max_workers=min(6, len(rows))) as ex:
        results = list(ex.map(one, rows))
    for pid, found, err in results:
        entry = next((r for r in rows if r.get("id") == pid), None)
        if not entry:
            continue
        if found is not None:
            entry["discovered"] = found[:400]
            if found and not any(m in found for m in (entry.get("models") or [])):
                entry["models"] = [found[0]]
        elif err:
            errors[pid] = err
    _pool_write(rows)
    return {"pool": ai_pool_public(), "errors": errors}


def _call_one_provider(entry: dict, prompt: str, schema: dict):
    """Statelessly call one specific provider entry without mutating global studio.ai._saved."""
    from . import router
    model = ((entry.get("models") or entry.get("discovered") or [""])[0])
    return router.call_provider_direct(entry, model, prompt, schema)


def call_script_with_fallback(prompt: str, schema: dict):
    """Run Layer 1 text generation using capability-ranked model routing + backup chain."""
    from . import router
    out, model, _prov, spent = router.call_layer_text("story", prompt, schema, usage_label="Script")
    return out, model, spent


def ai_pool_test(pid: str) -> dict:
    from . import router
    rows = ai_pool_raw()
    entry = next((r for r in rows if r.get("id") == pid), None)
    if not entry:
        raise ValueError("Provider not found.")
    p = entry.get("provider", "")
    model = ((entry.get("models") or entry.get("discovered") or [studio_ai.PROVIDERS.get(p, ("", "", "", "", ""))[4]])[0])
    out, sent, wrote = router.call_provider_direct(
        entry,
        model,
        'Return ONE JSON object {"ok": true}.',
        {"type": "OBJECT", "properties": {"ok": {"type": "BOOLEAN"}}},
    )
    from studio import usage
    usage.record(sent, wrote, "Test")
    return {"ok": True, "model": model, "provider": entry["provider"], "reply": out}


def public() -> dict:
    c = current()
    def _list(tbl):
        return [{"id": k, "label": v[0], "address": v[1], "needs_key": v[2], "key_url": v[3], "example": v[4]}
                for k, v in tbl.items()]
    return {
        "video_provider": c["video_provider"],
        "video_base_url": c["video_base_url"],
        "video_has_key": bool(c["video_key"]),
        "video_key_hint": c["video_key"][-4:] if len(c["video_key"]) >= 12 else "",
        "video_model": c["video_model"],
        "image_provider": c["image_provider"],
        "image_base_url": c["image_base_url"],
        "image_has_key": bool(c["image_key"]),
        "image_key_hint": c["image_key"][-4:] if len(c["image_key"]) >= 12 else "",
        "image_model": c["image_model"],
        "tts_provider": c["tts_provider"],
        "tts_base_url": c["tts_base_url"],
        "tts_has_key": bool(c["tts_key"]),
        "tts_key_hint": c["tts_key"][-4:] if len(c["tts_key"]) >= 12 else "",
        "tts_voice": c["tts_voice"],
        "tts_model": c["tts_model"],
        "has_gemini_ai_key": bool(gemini_key()),
        "video_providers": _list(VIDEO_PROVIDERS),
        "image_providers": _list(IMAGE_PROVIDERS),
        "tts_providers": _list(TTS_PROVIDERS),
    }
