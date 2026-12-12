"""Runtime settings: which provider keys are configured (never the values) + safe .env updates."""
from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ...core.config import REPO_ROOT, settings, worker_slots

router = APIRouter(prefix="/api/settings", tags=["settings"])

ENV_FILE = REPO_ROOT / ".env"

# provider -> (settings attribute, .env key, label)
KEY_FIELDS: dict[str, tuple[str, str, str]] = {
    "groq": ("groq_api_key", "GROQ_API_KEY", "Groq (Story / Director / SEO)"),
    "gemini": ("gemini_api_key", "GEMINI_API_KEY", "Google Gemini (LLM fallback)"),
    "google_ai_studio": ("google_ai_studio_api_key", "GOOGLE_API_KEYS", "Google AI Studio (Gemini TTS)"),
    "openrouter": ("openrouter_api_key", "OPENROUTER_API_KEY", "OpenRouter (LLM fallback)"),
    "elevenlabs": ("elevenlabs_api_key", "ELEVENLABS_API_KEY", "ElevenLabs (voice fallback)"),
    "sarvam": ("sarvam_api_key", "SARVAM_API_KEY", "Sarvam (voice)"),
}


def _write_env_value(env_key: str, value: str) -> None:
    """Upsert `env_key=value` in .env without ever touching other lines or adding a BOM."""
    line = f"{env_key}={value}"
    text = ENV_FILE.read_text(encoding="utf-8-sig") if ENV_FILE.is_file() else ""
    lines = text.splitlines() if text else []
    pattern = re.compile(rf"^\s*{re.escape(env_key)}\s*=")
    replaced = False
    for i, existing in enumerate(lines):
        if pattern.match(existing):
            lines[i] = line
            replaced = True
            break
    if not replaced:
        lines.append(line)
    ENV_FILE.parent.mkdir(parents=True, exist_ok=True)
    ENV_FILE.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8")


@router.get("")
def get_settings_snapshot():
    keys = []
    for provider, (attr, env_key, label) in KEY_FIELDS.items():
        value = str(getattr(settings, attr) or "")
        entry = {
            "provider": provider,
            "env_key": env_key,
            "label": label,
            "configured": bool(value),
            "length": len(value),
        }
        if provider == "google_ai_studio":
            try:
                from ...core.providers import google_ai_studio_keys

                entry["pool_count"] = len(google_ai_studio_keys())
            except Exception:
                entry["pool_count"] = len([p for p in re.split(r"[,\s]+", value) if p])
        keys.append(entry)
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "keys": keys,
        "models": {
            "story": f"{settings.default_story_provider}/{settings.default_story_model}",
            "director": f"{settings.default_director_provider}/{settings.default_director_model}",
            "seo": f"{settings.default_seo_provider}/{settings.default_seo_model}",
        },
        "quality": {"draft_scale": settings.draft_scale, "hd_scale": settings.hd_scale},
        "worker": worker_slots(),
        "env_file": str(ENV_FILE),
    }


class KeyUpdate(BaseModel):
    provider: str
    value: str


@router.post("/keys")
def update_key(req: KeyUpdate):
    field = KEY_FIELDS.get(req.provider.strip().lower())
    if not field:
        raise HTTPException(400, f"Unknown provider '{req.provider}'.")
    attr, env_key, _label = field
    value = req.value.strip()
    if env_key == "GOOGLE_API_KEYS":
        # Pool values may be pasted comma- or newline-separated; .env stores one line.
        value = ",".join(part for part in re.split(r"[,\s]+", value) if part)
    if value and len(value) < 8:
        raise HTTPException(400, "That key looks too short to be valid.")

    setattr(settings, attr, value)
    if req.provider.strip().lower() in ("google_ai_studio", "gemini"):
        try:
            from ...core.providers import reset_gemini_key_pool

            reset_gemini_key_pool()
        except Exception:
            pass
    try:
        _write_env_value(env_key, value)
        persisted = True
    except Exception as e:  # never fail the request because .env was read-only
        persisted = False
        detail = str(e)[:200]
    else:
        detail = ""

    return {
        "ok": True,
        "provider": req.provider.lower(),
        "configured": bool(value),
        "persisted": persisted,
        "persist_error": detail,
        "note": "Value is never echoed back." if value else "Key cleared for this session.",
    }
