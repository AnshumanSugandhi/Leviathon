"""Layer 0: Stateless cross-provider AI caller, capability discovery & smart per-layer model router."""
import json
import os
import re
import threading

import httpx

from studio import ai as studio_ai, config as studio_config, usage

LAYER_DEFS = [
    ("hooks", "01A · 10 Viral Hooks", "text", "Creative retention hooks, psychological angles & viral scoring"),
    ("story", "01B · Full Script & Storyboard", "text", "Structured JSON scene breakdown, voiceover & thumbnail prompts"),
    ("voice", "02 · Voiceover Synthesis", "tts", "Expressive narration + word-level timing for synced captions"),
    ("director", "03A · 3D Shot Director (JSON)", "text", "Converts script + words.json into a validated Remotion 3D episode blueprint"),
    ("visuals", "03 · Visuals & 3D/AI Animation", "visual", "3D animation, AI video clips, or stylized motion scenes"),
    ("thumbnail", "04 · Thumbnail Art Studio", "image", "Bold high-contrast key art & hook typography for clicks"),
    ("seo", "05 · YT Titles & SEO Optimizer", "text", "Fast, quota-friendly titles, YouTube chapters, descriptions & tags"),
]

_cfg_lock = threading.Lock()
_cfg_cache = {"at": None, "data": {}}


def _cfg_file():
    return studio_config.DATA_DIR / "leviathon_layers.json"


def get_layers_config() -> dict:
    """Load persisted per-layer overrides (story, voice, visuals, thumbnail, seo)."""
    f = _cfg_file()
    try:
        at = f.stat().st_mtime_ns
    except OSError:
        at = 0
    if _cfg_cache["at"] != at:
        try:
            raw = json.loads(f.read_text(encoding="utf-8")) if at else {}
        except (OSError, ValueError):
            raw = {}
        _cfg_cache.update(at=at, data=raw if isinstance(raw, dict) else {})
    return dict(_cfg_cache["data"])


def save_layers_config(body: dict) -> dict:
    """Validate and save per-layer routing mode / manual overrides."""
    cur = get_layers_config()
    valid_layers = {k for k, *_ in LAYER_DEFS}
    # Accept either {"layers": {...}} or direct {"story": {...}, ...}
    incoming = body.get("layers") if isinstance(body.get("layers"), dict) else body
    for lid, val in (incoming or {}).items():
        if lid not in valid_layers or not isinstance(val, dict):
            continue
        prev = cur.get(lid) if isinstance(cur.get(lid), dict) else {}
        mode = str(val.get("mode", prev.get("mode", "auto"))).strip().lower()
        if mode not in ("auto", "manual"):
            mode = "auto"
        entry = {
            "mode": mode,
            "provider_id": str(val.get("provider_id", prev.get("provider_id", ""))).strip()[:60],
            "provider": str(val.get("provider", prev.get("provider", ""))).strip()[:40],
            "model": str(val.get("model", prev.get("model", ""))).strip()[:140],
            "engine": str(val.get("engine", prev.get("engine", ""))).strip()[:40],
            "voice": str(val.get("voice", prev.get("voice", ""))).strip()[:120],
            "voice_style": str(val.get("voice_style", prev.get("voice_style", "conversational"))).strip()[:40],
            "style_preset": str(val.get("style_preset", prev.get("style_preset", "3d_animation"))).strip()[:40],
            "overlay_text": bool(val.get("overlay_text", prev.get("overlay_text", True))),
            "fallback": bool(val.get("fallback", prev.get("fallback", True))),
        }
        cur[lid] = entry
    with _cfg_lock:
        f = _cfg_file()
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(cur, indent=1), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(f)
        _cfg_cache["at"] = None
    return get_layers_config()


def _normalize_gemini_base(base: str) -> str:
    b = (base or studio_ai.PROVIDERS["gemini"][1]).strip().rstrip("/")
    if b.endswith("/v1beta") or b.endswith("/v1"):
        b = b + "/models"
    elif "generativelanguage.googleapis.com" in b and "/models" not in b:
        b = b + "/v1beta/models"
    return b


def call_provider_direct(entry: dict, model: str, prompt: str, schema: dict,
                         timeout: float | None = None, temperature: float = 0.4,
                         max_tokens: int = 2600) -> tuple[dict, int, int]:
    """Stateless direct AI request to the exact provider entry (never mutates studio.ai._saved)."""
    raw_p = str(entry.get("provider") or "").strip().lower()
    p = studio_ai.ALIASES.get(raw_p, raw_p)
    if p not in studio_ai.PROVIDERS:
        raise ValueError(f"Unknown AI provider: {raw_p}")
    _, default_base, how, _, default_model = studio_ai.PROVIDERS[p]
    key = str(entry.get("key") or "").strip()
    if not key and p not in studio_ai.NO_KEY:
        raise studio_ai.AIError(f"API key missing for {studio_ai.PROVIDERS[p][0]}.")
    model = str(model or (entry.get("models") or [default_model])[0] or "").strip()
    if not model:
        raise studio_ai.AIError(f"No model selected for {studio_ai.PROVIDERS[p][0]}.")
    base = str(entry.get("base_url") or default_base or "").strip().rstrip("/")
    if not base:
        raise studio_ai.AIError(f"Base URL missing for {studio_ai.PROVIDERS[p][0]}.")

    if how == "gemini":
        gbase = _normalize_gemini_base(base)
        url = f"{gbase}/{studio_ai._gem(model)}:generateContent"
        headers = {"x-goog-api-key": key}
        gen = {"temperature": temperature, "responseMimeType": "application/json", "responseSchema": schema}
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": gen}
        r = httpx.post(url, json=body, headers=headers, timeout=timeout or 120)
        used_plain = False
        if r.status_code in (400, 422) and "api key" not in r.text.lower() and "api_key" not in r.text.lower():
            plain = {"contents": [{"role": "user", "parts": [{"text": studio_ai._wrapped(prompt, schema)}]}]}
            r = httpx.post(url, json=plain, headers=headers, timeout=timeout or 120)
            used_plain = True
        if r.status_code != 200:
            studio_ai._fail(r, model)
        data = r.json()
        u = data.get("usageMetadata", {})
        sent = int(u.get("promptTokenCount") or 0)
        wrote = max(0, int(u.get("totalTokenCount") or 0) - sent)
        try:
            text = "".join(part.get("text", "") for part in data["candidates"][0]["content"]["parts"])
            parsed = studio_ai._parse(text) if used_plain else json.loads(text)
        except (KeyError, IndexError, TypeError, ValueError, studio_ai.AIError) as e:
            raise studio_ai.Unreadable("The AI's answer could not be read.", sent, wrote) from e
        return parsed, sent, wrote

    if how == "anthropic":
        content = [{"type": "text", "text": studio_ai._wrapped(prompt, schema)}]
        body = {"model": model, "max_tokens": 8192, "temperature": temperature, "messages": [{"role": "user", "content": content}]}
        r = httpx.post(f"{base}/messages", json=body, timeout=timeout or 180,
                       headers={"x-api-key": key, "anthropic-version": "2023-06-01"})
        if r.status_code != 200:
            studio_ai._fail(r, model)
        data = r.json()
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        u = data.get("usage") or {}
        return studio_ai._parse(text), int(u.get("input_tokens") or 0), int(u.get("output_tokens") or 0)

    # OpenAI-compatible (OpenRouter, Groq, OpenAI, DeepSeek, Ollama, LM Studio, Custom, etc.)
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    if p == "openrouter" or "openrouter.ai" in base:
        headers["HTTP-Referer"] = "https://github.com/AnshumanSugandhi/Leviathon"
        headers["X-Title"] = "Leviathon Studio"
    content = studio_ai._wrapped(prompt, schema)
    body = {"model": model, "messages": [{"role": "user", "content": content}], "stream": False}
    mtok = max(512, min(16384, int(max_tokens or 2600)))
    extras = [
        {"temperature": temperature, "max_tokens": mtok, "response_format": {"type": "json_object"}},
        {"max_tokens": mtok, "response_format": {"type": "json_object"}},
        {"max_tokens": mtok},
        {},
    ]
    r = None
    for extra in extras:
        r = httpx.post(f"{base}/chat/completions", json={**body, **extra}, headers=headers, timeout=timeout or 180)
        if r.status_code == 402:
            m_aff = re.search(r"can only afford\s+(\d+)", r.text, re.I)
            cap = 0
            if m_aff:
                cap = max(512, min(int(m_aff.group(1)) - 120, mtok - 120))
            elif mtok > 1600 and any(w in r.text.lower() for w in ("max_tokens", "budget", "credits")):
                cap = 1600
            if cap >= 512 and cap < mtok:
                r = httpx.post(
                    f"{base}/chat/completions",
                    json={**body, **{k: v for k, v in extra.items() if k != "max_tokens"}, "max_tokens": cap},
                    headers=headers, timeout=timeout or 180,
                )
        if r.status_code not in (400, 422):
            break
    if r.status_code != 200:
        studio_ai._fail(r, model)
    data = studio_ai._openai_body(r)
    u = data.get("usage") or {}
    return studio_ai._parse(data["choices"][0]["message"].get("content")), int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)


def discover_entry_models(entry: dict) -> list[str]:
    """Query usable text models for a pool entry cleanly."""
    p = entry.get("provider", "")
    base = entry.get("base_url") or studio_ai.PROVIDERS.get(p, ("", ""))[1]
    key = entry.get("key") or ""
    if p == "gemini":
        base = _normalize_gemini_base(base)
    return studio_ai.list_models(p, base, key)


def score_text_model(provider_id: str, model_id: str, layer_id: str) -> tuple[int, str]:
    """Rank a text model specifically for Viral Hooks, Script/Storyboard, or Fast SEO."""
    low = (model_id or "").lower()
    if not low or low.startswith("~") or not studio_ai._writes_text(low) or ":batch" in low or low.endswith("-batch"):
        return -999, "Non-chat / alias / batch model"
    direct_bonus = 6 if provider_id in ("gemini", "openai", "anthropic", "groq", "deepseek") else 0
    free_penalty = -4 if ":free" in low else 0

    if layer_id == "seo":
        if any(t in low for t in ("claude-haiku-5", "claude-haiku-4", "flash-lite", "3.5-flash-lite", "4-hydrogen", "2.5-flash-lite", "gpt-4o-mini", "gpt-4.1-mini", "8b-instant", "haiku", "nano")):
            return 95 + direct_bonus + free_penalty, "Ultra-fast, low-cost JSON for titles, tags & chapters"
        if any(t in low for t in ("claude-sonnet-5", "flash", "mini", "small", "fast", "deepseek-chat", "70b")):
            return 84 + direct_bonus + free_penalty, "Fast structured output for YouTube metadata"
        if any(t in low for t in ("gemini-4", "gpt-4", "claude", "llama-3.3")):
            return 72 + direct_bonus + free_penalty, "Reliable general model for metadata"
        return 55 + direct_bonus + free_penalty, "Available text model"

    if layer_id == "hooks":
        if any(t in low for t in ("claude-opus-4", "claude-opus-5", "claude-opus-5.5", "claude-sonnet-4", "claude-sonnet-5", "claude-sonnet-5.5", "claude-3.7", "gemini-2.5-pro", "gemini-4-neon", "gpt-5", "gpt-4.1")):
            return 100 + direct_bonus + free_penalty, "Top persuasive copy & viral retention scoring"
        if any(t in low for t in ("claude-haiku-5", "gpt-4o", "gpt-4.1", "grok-4", "gemini-4-carbon", "gemini-4-hydrogen")):
            return 94 + direct_bonus + free_penalty, "Creative punchy hook writer"
        if any(t in low for t in ("deepseek-r1", "o3", "o4", "qwq", ":thinking")):
            return 78 + direct_bonus + free_penalty, "Reasoning model (slower for short hooks)"
        if any(t in low for t in ("2.5-pro", "2.5-flash", "sonnet", "llama-3.3-70b", "deepseek-chat", "deepseek-v4")):
            return 86 + direct_bonus + free_penalty, "Strong balanced hook brainstorming"
        return 68 + direct_bonus + free_penalty, "Connected text model"

    # Layer 01B: Full Script & Scene Breakdown — prioritize structured JSON & narrative coherence
    if any(t in low for t in ("claude-opus-4", "claude-opus-5", "claude-opus-5.5", "claude-sonnet-4", "claude-sonnet-5", "claude-sonnet-5.5", "gemini-2.5-pro", "gemini-4-neon", "gpt-5", "gpt-4.1", "o3")):
        return 100 + direct_bonus + free_penalty, "Frontier narrative craft & structured scene precision"
    if any(t in low for t in ("claude-3.7", "claude-3.5-sonnet", "deepseek-r1", "deepseek-chat-v3", "qwen3-coder", "gemini-2.5-flash")):
        return 97 + direct_bonus + free_penalty, "Top-tier narrative coherence & JSON scenes"
    if any(t in low for t in ("claude-haiku-5", "gemini-4-hydrogen", "gpt-4.1", "gpt-4o", "o3", "o4", "deepseek-r1", "grok-4")):
        return 92 + direct_bonus + free_penalty, "Strong creative scriptwriter & structured JSON"
    if any(t in low for t in ("2.5-pro", "2.5-flash", "sonnet", "llama-3.3-70b", "qwen", "deepseek-chat", "mistral-large", "mistral-small", "gemma-4")):
        return 84 + direct_bonus + free_penalty, "Balanced storytelling & scene breakdown"
    if any(t in low for t in ("flash-lite", "mini", "8b", "haiku", "nano")):
        return 60 + direct_bonus + free_penalty, "Lightweight fallback model"
    return 70 + direct_bonus + free_penalty, "Connected text model"


def _pool_text_candidates(layer_id: str, pool: list) -> list[dict]:
    cands = []
    seen = set()
    for entry in pool:
        if not entry.get("enabled", True):
            continue
        p = entry.get("provider", "")
        models = list(entry.get("discovered") or []) + list(entry.get("models") or [])
        if not models and studio_ai.PROVIDERS.get(p, ("", "", "", "", ""))[4]:
            models = [studio_ai.PROVIDERS[p][4]]
        plabel = studio_ai.PROVIDERS.get(p, (p,))[0]
        for m in models:
            m = str(m or "").strip()
            k = (entry.get("id"), p, m)
            if not m or k in seen:
                continue
            seen.add(k)
            sc, reason = score_text_model(p, m, layer_id)
            if sc < 0:
                continue
            cands.append({
                "provider_id": entry.get("id", ""),
                "provider": p,
                "provider_label": plabel,
                "label": f"{plabel} · {m}",
                "model": m,
                "score": sc,
                "reason": reason,
                "entry": entry,
            })
    cands.sort(key=lambda x: (-x["score"], x["provider_label"], x["model"]))
    return cands


def _has_gemini(pool: list, media: dict) -> bool:
    if any(r.get("provider") == "gemini" and r.get("key") and r.get("enabled", True) for r in pool):
        return True
    return bool(media.get("has_gemini_ai_key") or media.get("video_has_key") or media.get("image_has_key"))


def _voice_candidates(pool: list, media: dict) -> list[dict]:
    from . import providers
    has_g = _has_gemini(pool, media)
    cur_tp = media.get("tts_provider") or "edge"
    cur_voice = media.get("tts_voice") or ""
    cands = []

    def add(eng, model, label, sc, reason, voice=""):
        cands.append({
            "provider_id": eng, "provider": eng, "engine": eng,
            "model": model, "voice": voice, "label": label, "score": sc, "reason": reason,
        })

    # If user configured a local/paid TTS engine explicitly in Media Generators, prioritize it cleanly
    if cur_tp == "voicestudio":
        add("voicestudio", media.get("tts_model") or "tts-1", "VoiceStudio (Local :3900 + Hybrid Whisper)", 97,
            "Local VoiceStudio configured + faster-whisper word timing", cur_voice or "demo0001")
    if cur_tp == "elevenlabs" and media.get("tts_has_key"):
        add("elevenlabs", media.get("tts_model") or "eleven_multilingual_v2", "ElevenLabs (Saved Key)", 95,
            "Connected ElevenLabs voice + faster-whisper word timing", cur_voice)
    if cur_tp == "openai" and media.get("tts_has_key"):
        add("openai", media.get("tts_model") or "tts-1", "OpenAI TTS (Saved Key)", 92,
            "Connected OpenAI TTS + faster-whisper word timing", cur_voice or "alloy")

    add("edge", "edge-neural", "Edge TTS (Free · Instant Word Sync)", 93,
        "Free expressive neural voices with native word timestamps for synced captions",
        cur_voice if cur_tp == "edge" else "en-US-AndrewNeural")
    if has_g:
        add("gemini_tts", "gemini-3.8-flash-tts", "Gemini 3.8 Flash TTS (Expressive AI)", 91 if cur_tp != "gemini_tts" else 97,
            "Expressive Gemini AI speech via connected Gemini key + faster-whisper word timing",
            cur_voice if cur_tp == "gemini_tts" else "Kore")
    if cur_tp != "voicestudio":
        add("voicestudio", "tts-1", "VoiceStudio / OmniVoice (Local :3900)", 88,
            "Local neural + cloned voices on localhost:3900 + Hybrid Whisper timing", "demo0001")
    cands.sort(key=lambda x: -x["score"])
    return cands


def _visual_candidates(pool: list, media: dict) -> list[dict]:
    has_g = _has_gemini(pool, media)
    cur_vp = media.get("video_provider") or "none"
    cur_ip = media.get("image_provider") or "pollinations"
    cands = []

    def add(eng, model, label, sc, reason):
        cands.append({"provider_id": eng, "provider": eng, "engine": eng, "model": model, "label": label, "score": sc, "reason": reason})

    if cur_vp == "openhiggsfield":
        add("openhiggsfield", media.get("video_model") or "wan2.1", "OpenHiggsfield / Fal AI Video", 98,
            "Configured OpenHiggsfield / Fal video server")
    if has_g:
        add("gemini_omni", media.get("video_model") or "gemini-omni-1.2-flash", "Gemini Omni 1.2 Flash (3D / AI Video)",
            97 if cur_vp == "gemini_omni" else 95,
            "Native 3D/AI video clips (auto-falls back to Nano Banana / Flux on error)")
        add("gemini_banana", media.get("image_model") or "gemini-nano-banana-2.1", "Gemini Nano Banana 2.1 (3D Art + Motion)",
            92, "Consistent 3D/cinematic scene frames animated with smooth camera motion")
    add("pollinations", "flux", "Pollinations Flux (Free AI Images + Motion)", 86 if cur_ip == "pollinations" else 80,
        "Free AI image scenes with Ken Burns 3D camera zoom — zero key needed")
    if cur_vp not in ("none", "gemini_omni", "openhiggsfield"):
        add(cur_vp, media.get("video_model") or cur_vp, f"{cur_vp} (Configured Video)", 94, "User-configured video generator")
    add("remotion_3d", "remotion-three-2k", "Cartoon 3D World Engine (Three.js + Remotion · 2K)",
        98 if cur_vp == "remotion_3d" else 93,
        "2D bean-head characters in a painted 3D world with ink pass, DOF, and word-synced cameras")
    add("skill_2d", "skill-2d-cairo", "2D Studio Skill Engine (PyCairo 30fps Lip-Sync)", 96 if cur_ip == "skill_2d" else 90,
        "Full-body 2D animated puppets, unique Cast DNA & 30fps voiceover lip-sync (zero API keys needed)")
    add("hyperframes", "hyperframes-gsap", "HyperFrames HTML/GSAP Engine (24fps MP4)", 88 if cur_ip in ("hyperframes", "motion") else 85,
        "Deterministic HTML/CSS/GSAP 24fps animated MP4 scenes via HyperFrames")
    cands.sort(key=lambda x: -x["score"])
    return cands


def _thumbnail_candidates(pool: list, media: dict) -> list[dict]:
    has_g = _has_gemini(pool, media)
    cur_ip = media.get("image_provider") or "pollinations"
    cands = []

    def add(eng, model, label, sc, reason):
        cands.append({"provider_id": eng, "provider": eng, "engine": eng, "model": model, "label": label, "score": sc, "reason": reason})

    add("pollinations", "flux", "Pollinations Flux (Free High-CTR Art)", 95 if cur_ip == "pollinations" else 89,
        "Free high-contrast thumbnail background (auto-cropped, clean typography overlay)")
    add("skill_2d", "skill-2d-cairo", "2D Studio Skill Key Art (Guaranteed Local)", 90,
        "Custom 2D illustrated character & scene key art — zero API limits")
    if has_g:
        add("gemini_banana", "gemini-3-pro-image", "Gemini 3 Pro Image (High-CTR Key Art)", 93,
            "Sharper typography & expressive faces/3D composition via your Gemini key (paid tier)")
        add("gemini_banana", "gemini-nano-banana-2.1", "Gemini Nano Banana 2.1 (Fast Key Art)", 88,
            "Fast crisp thumbnail art via your Gemini key")
    if media.get("image_provider") == "huggingface" and media.get("image_has_key"):
        add("huggingface", media.get("image_model") or "black-forest-labs/FLUX.1-schnell", "Hugging Face FLUX", 94,
            "Connected Hugging Face token")
    add("hyperframes", "hyperframes-snapshot", "HyperFrames Key-Art Snapshot (Offline)", 45,
        "Guaranteed local HyperFrames HTML/GSAP thumbnail art")
    cands.sort(key=lambda x: -x["score"])
    return cands


def recommend_for_layer(layer_id: str, pool: list | None = None, media: dict | None = None) -> dict:
    """Resolve Auto or Manual selection + backup chain for one of the 5 layers."""
    from . import providers
    pool = providers.ai_pool_raw() if pool is None else pool
    media = providers.public() if media is None else media
    cfg = get_layers_config().get(layer_id) or {}
    mode = cfg.get("mode") if cfg.get("mode") in ("auto", "manual") else "auto"

    if layer_id in ("hooks", "story", "director", "seo"):
        cands = _pool_text_candidates(layer_id, pool)
    elif layer_id == "voice":
        cands = _voice_candidates(pool, media)
    elif layer_id == "visuals":
        cands = _visual_candidates(pool, media)
    elif layer_id == "thumbnail":
        cands = _thumbnail_candidates(pool, media)
    else:
        raise ValueError(f"Unknown layer: {layer_id}")

    selected = cands[0] if cands else None
    if mode == "manual":
        pid = cfg.get("provider_id") or cfg.get("engine") or ""
        mod = cfg.get("model") or ""
        if ":batch" in mod.lower() or mod.lower().endswith("-batch"):
            mod = ""
            pid = ""
        match = next((c for c in cands if (c.get("provider_id") == pid or c.get("engine") == pid) and (not mod or c.get("model") == mod)), None) if (pid or mod) else None
        if not match and (pid or mod):
            match = {"provider_id": pid, "provider": cfg.get("provider") or pid, "engine": pid,
                     "model": mod, "voice": cfg.get("voice") or "", "label": f"{pid} · {mod}".strip(" ·"),
                     "score": 99, "reason": "Selected by you for this task"}
        if match:
            selected = match

    meta = next((d for d in LAYER_DEFS if d[0] == layer_id), (layer_id, layer_id, "text", ""))
    public_cands = [{k: v for k, v in c.items() if k != "entry"} for c in cands]
    sel_pub = ({k: v for k, v in selected.items() if k != "entry"} if selected else None)
    return {
        "id": layer_id,
        "title": meta[1],
        "kind": meta[2],
        "role": meta[3],
        "mode": mode,
        "fallback": bool(cfg.get("fallback", True)),
        "selected": sel_pub,
        "candidates": public_cands,
        "override": cfg,
    }


def layer_matrix(pool: list | None = None, media: dict | None = None) -> list[dict]:
    """Return routing state and auto-recommendations for all Leviathon tasks."""
    from . import providers
    pool = providers.ai_pool_raw() if pool is None else pool
    media = providers.public() if media is None else media
    return [recommend_for_layer(lid, pool=pool, media=media) for lid, *_ in LAYER_DEFS]


def call_layer_text(layer_id: str, prompt: str, schema: dict,
                    usage_label: str = "", temperature: float = 0.4,
                    model_override: str = "", provider_override: str = "",
                    max_tokens: int = 2600, validator=None) -> tuple[dict, str, str, int]:
    """Invoke a text task (`hooks`, `story`, `seo`) using optional per-run override, task selection & fallback."""
    from . import providers
    pool = [r for r in providers.ai_pool_raw() if r.get("enabled", True)]
    if not pool:
        raise RuntimeError("Set up at least one AI provider key first under AI & Connections.")

    rec = recommend_for_layer(layer_id, pool=pool)
    cands = _pool_text_candidates(layer_id, pool)
    ordered = []
    seen = set()

    ov_mod = str(model_override or "").strip()
    ov_pid = str(provider_override or "").strip()
    if "|" in ov_mod and not ov_pid:
        ov_pid, ov_mod = ov_mod.split("|", 1)
        ov_pid, ov_mod = ov_pid.strip(), ov_mod.strip()
    if ov_mod:
        e_ov = None
        if ov_pid:
            e_ov = next((r for r in pool if r.get("id") == ov_pid or r.get("provider") == ov_pid), None)
        if not e_ov:
            e_ov = next((c["entry"] for c in cands if c["model"] == ov_mod), None)
        if not e_ov and ("/" in ov_mod or ov_mod.lower().startswith("claude")):
            e_ov = next((r for r in pool if r.get("provider") in ("openrouter", "anthropic")), None)
        if e_ov:
            ordered.append((e_ov, ov_mod))
            seen.add((e_ov.get("id"), ov_mod))

    sel = rec.get("selected")
    if sel:
        e0 = next((r for r in pool if r.get("id") == sel.get("provider_id") or r.get("provider") == sel.get("provider")), None)
        if e0 and sel.get("model") and (e0.get("id"), sel["model"]) not in seen:
            ordered.append((e0, sel["model"]))
            seen.add((e0.get("id"), sel["model"]))
    if rec.get("fallback", True) or rec.get("mode") != "manual":
        for c in cands:
            key = (c["provider_id"], c["model"])
            if key not in seen:
                ordered.append((c["entry"], c["model"]))
                seen.add(key)

    if not ordered:
        raise RuntimeError("No usable text models configured in AI Providers.")

    label = usage_label or {"hooks": "Layer 1A · Hooks", "story": "Layer 1B · Story", "seo": "Layer 5 · SEO"}.get(layer_id, layer_id)
    last_err = None
    bad_pids = set()
    budget_hits: dict[str, int] = {}
    _CHEAP_TAGS = (":free", "deepseek-chat", "flash-lite", "mistral-small", "llama-3.3", "gemma-4", "haiku", "mini", "nano")
    for i, (entry, model) in enumerate(ordered):
        pid = entry.get("id")
        if pid in bad_pids:
            continue
        if budget_hits.get(pid, 0) >= 2 and not any(t in model.lower() for t in _CHEAP_TAGS):
            continue
        try:
            out, sent, wrote = call_provider_direct(entry, model, prompt, schema, temperature=temperature, max_tokens=max_tokens)
            if validator and not validator(out):
                raise ValueError(f"Model {model} returned incomplete output for {layer_id}.")
            usage.record(sent, wrote, label)
            return out, model, entry.get("provider", ""), sent + wrote
        except Exception as e:  # noqa: BLE001
            last_err = e
            low_e = str(e).lower()
            if any(t in low_e for t in ("401", "api key not valid", "api_key_invalid", "unauthorized")):
                bad_pids.add(pid)
            elif "402" in low_e or "credits" in low_e or "can only afford" in low_e or "budget" in low_e:
                budget_hits[pid] = budget_hits.get(pid, 0) + 1
            print(f"[leviathon:{layer_id}] attempt #{i + 1} ({entry.get('provider')}:{model}) failed ({e}), trying next", flush=True)
    raise RuntimeError(str(last_err or "All configured AI models failed for this task."))


def test_layer(layer_id: str) -> dict:
    """Smoke-test any one of the routed tasks cleanly."""
    import shutil
    import tempfile
    from pathlib import Path
    rec = recommend_for_layer(layer_id)
    sel = rec.get("selected") or {}
    if layer_id in ("hooks", "story", "director", "seo"):
        out, model, prov, tokens = call_layer_text(
            layer_id,
            'Return ONE JSON object {"ok": true}.',
            {"type": "OBJECT", "properties": {"ok": {"type": "BOOLEAN"}}},
            usage_label=f"Test · {layer_id}",
        )
        return {"ok": True, "layer": layer_id, "provider": prov, "model": model, "tokens": tokens, "reply": out}

    tmp = Path(tempfile.mkdtemp(prefix=f"lev-ltest-{layer_id}-"))
    try:
        if layer_id == "voice":
            from . import voiceover
            eng = sel.get("engine") or "edge"
            vo = voiceover.generate_voiceover("Leviathon audio check.", 0, tmp,
                                              voice_override=sel.get("voice") or "",
                                              tts_override=eng)
            return {"ok": Path(vo["path"]).is_file(), "layer": layer_id, "engine": eng, "model": sel.get("model"),
                    "words": len(vo.get("words") or [])}
        if layer_id in ("visuals", "thumbnail"):
            from . import videogen
            eng = sel.get("engine") or "pollinations"
            aspect = "16:9" if layer_id == "thumbnail" else "9:16"
            asset = videogen.generate_scene_asset(
                {"prompt": "vibrant cinematic 3d lighting abstract geometry, high contrast", "duration": 3},
                0, tmp, aspect=aspect, engine=eng, model_override=sel.get("model") or "",
                prefer_image=(layer_id == "thumbnail"),
            )
            return {"ok": Path(asset["path"]).is_file(), "layer": layer_id, "engine": eng,
                    "model": sel.get("model"), "kind": asset.get("kind")}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    raise ValueError(f"Unsupported layer test: {layer_id}")


def call_vision_direct(prompt: str, image_path, model_override: str = "", timeout: float = 90.0) -> dict:
    """Inspect a rendered QA contact sheet PNG using an OpenRouter/OpenAI-compatible vision model."""
    import base64
    from pathlib import Path
    from . import providers

    img_bytes = Path(image_path).read_bytes()
    b64 = base64.b64encode(img_bytes).decode("ascii")
    pool = [r for r in providers.ai_pool_raw() if r.get("enabled", True)]
    entry = next((r for r in pool if r.get("provider") in ("openrouter", "openai")), None)
    if not entry:
        raise RuntimeError("No OpenRouter or OpenAI provider configured for vision QA.")
    p = str(entry.get("provider") or "openrouter").lower()
    _, default_base, _, _, default_model = studio_ai.PROVIDERS[p]
    base = str(entry.get("base_url") or default_base).strip().rstrip("/")
    key = str(entry.get("key") or "").strip()
    model = str(model_override or (entry.get("models") or [default_model])[0] or "anthropic/claude-sonnet-4").strip()
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    if p == "openrouter" or "openrouter.ai" in base:
        headers["HTTP-Referer"] = "https://github.com/AnshumanSugandhi/Leviathon"
        headers["X-Title"] = "Leviathon Studio QA"
    body = {
        "model": model,
        "max_tokens": 1200,
        "temperature": 0.2,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ],
        }],
    }
    r = httpx.post(f"{base}/chat/completions", json=body, headers=headers, timeout=timeout)
    if r.status_code != 200:
        studio_ai._fail(r, model)
    data = studio_ai._openai_body(r)
    return studio_ai._parse(data["choices"][0]["message"].get("content"))
