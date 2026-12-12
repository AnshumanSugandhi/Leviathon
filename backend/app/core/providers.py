"""TTS provider registry: ElevenLabs, Edge-TTS, and Google AI Studio (Gemini TTS).

`google_ai_studio` is a first-class TTS provider alongside `elevenlabs` and `edge-tts`.
It supports the Gemini TTS models:

- `gemini-3.8-flash-lite-tts` (default for automation)
- `gemini-3.8-flash-tts` (full)

API keys are read from `GEMINI_API_KEY` / `GOOGLE_API_KEY` (channel override, .env via
Settings, or process environment). Per-character `voice_name` (e.g. Fenrir, Puck,
Charon, Zephyr, Kore) and an optional per-character `style_prompt` are pulled from
Cast Studio records.
"""
from __future__ import annotations

import os
import re
from typing import Any

# ---------------------------------------------------------------------------
# Provider registry
# ---------------------------------------------------------------------------

TTS_PROVIDERS: tuple[str, ...] = ("elevenlabs", "edge-tts", "google_ai_studio")

_PROVIDER_ALIASES: dict[str, str] = {
    "elevenlabs": "elevenlabs",
    "edge-tts": "edge",
    "edge_tts": "edge",
    "google_ai_studio": "google_ai_studio",
    "googleai": "google_ai_studio",
    "google-ai-studio": "google_ai_studio",
    "google_gemini_tts": "google_ai_studio",
    "gemini_tts": "google_ai_studio",
}


def normalize_provider(value: Any) -> str:
    """Normalize a provider string to one of ``elevenlabs`` | ``edge`` | ``google_ai_studio``."""
    prov = str(value or "").strip().lower()
    if not prov:
        return "elevenlabs"
    return _PROVIDER_ALIASES.get(prov, "elevenlabs")


def is_google_ai_studio(value: Any) -> bool:
    return normalize_provider(value) == "google_ai_studio"


def normalize_provider_token(value: Any) -> str:
    """Like `normalize_provider`, but unknown provider tokens pass through unchanged."""
    prov = str(value or "").strip().lower()
    if not prov:
        return "elevenlabs"
    return _PROVIDER_ALIASES.get(prov, prov)


# ---------------------------------------------------------------------------
# Google AI Studio (Gemini TTS) model / voice tables
# ---------------------------------------------------------------------------

GOOGLE_AI_STUDIO_MODELS: dict[str, str] = {
    "default": "gemini-3.8-flash-lite-tts",
    "full": "gemini-3.8-flash-tts",
}

GOOGLE_AI_STUDIO_VOICE_NAMES: tuple[str, ...] = ("Fenrir", "Puck", "Charon", "Zephyr", "Kore")

# Distinct prebuilt Gemini TTS voices per canonical Cast Studio speaker id.
GOOGLE_AI_STUDIO_DEFAULT_VOICES: dict[str, str] = {
    "narrator": "Kore",
    "kabir": "Kore",
    "viraj": "Kore",
    "rahul": "Kore",
    "bunty": "Puck",
    "boss": "Fenrir",
    "coworker": "Charon",
    "rohan": "Charon",
    "female": "Zephyr",
}

DEFAULT_GOOGLE_AI_STUDIO_VOICE = "Kore"

GOOGLE_AI_STUDIO_TTS_URL = "https://generativelanguage.googleapis.com/v1beta/models"


def google_ai_studio_model(model: Any = None) -> str:
    """Resolve the Gemini TTS model: explicit value wins, else the lite default."""
    raw = str(model or "").strip()
    if raw:
        return raw
    return GOOGLE_AI_STUDIO_MODELS["default"]


def default_google_voice(voice_name: Any = None, canonical_id: Any = None) -> str:
    """Resolve a default prebuilt voice name from an explicit name or canonical speaker id."""
    if voice_name and str(voice_name).strip():
        return str(voice_name).strip()
    canon = str(canonical_id or "narrator").strip().lower()
    return GOOGLE_AI_STUDIO_DEFAULT_VOICES.get(canon) or DEFAULT_GOOGLE_AI_STUDIO_VOICE


# ---------------------------------------------------------------------------
# API key collection (GEMINI_API_KEY / GOOGLE_API_KEY)
# ---------------------------------------------------------------------------

def _add_key(keys: list[str], seen: set[str], value: Any) -> None:
    for part in re.split(r"[,\s]+", str(value or "")):
        val = part.strip()
        if val and val not in seen:
            seen.add(val)
            keys.append(val)


def google_ai_studio_keys(channel_id: str | None = None) -> list[str]:
    """Collect every configured Google AI Studio key (channel override, .env, env vars)."""
    from ..core.config import get_channel_api_key, settings

    keys: list[str] = []
    seen: set[str] = set()
    try:
        _add_key(keys, seen, get_channel_api_key(channel_id, "google_ai_studio"))
    except Exception:
        pass
    for attr in ("google_ai_api_key", "google_api_key", "gemini_api_key"):
        try:
            _add_key(keys, seen, str(getattr(settings, attr, "") or ""))
        except Exception:
            pass
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        _add_key(keys, seen, os.environ.get(name))
    for i in range(1, 5):
        _add_key(keys, seen, os.environ.get(f"GEMINI_API_KEY_{i}"))
        _add_key(keys, seen, os.environ.get(f"GOOGLE_API_KEY_{i}"))
    return keys


# ---------------------------------------------------------------------------
# Per-character voice resolution (Cast Studio voice_name / style_prompt)
# ---------------------------------------------------------------------------

def resolve_voice_spec(
    resolved: dict[str, Any],
    cast_roster: Any = None,
) -> dict[str, str]:
    """Resolve `{voice_name, model, style_prompt}` for a resolved speaker.

    Precedence: explicit `resolved` values > Cast Studio record (id match) > prebuilt
    defaults per canonical speaker id.
    """
    canon = str(resolved.get("canonical_id") or resolved.get("speaker") or "narrator").strip().lower()
    record: dict[str, Any] = {}
    if isinstance(cast_roster, dict):
        for key, val in cast_roster.items():
            if not isinstance(val, dict):
                if str(key).strip().lower() == canon:
                    record = {"id": key, "voice_name": val}
                continue
            if str(val.get("id") or key).strip().lower() == canon:
                record = val
                break

    voice_name = str(record.get("voice_name") or resolved.get("voice_name") or default_google_voice(canonical_id=canon)).strip()
    model = str(record.get("model") or resolved.get("model") or google_ai_studio_model()).strip()
    style_prompt = str(record.get("style_prompt") or resolved.get("style_prompt") or "").strip()
    return {"voice_name": voice_name, "model": model, "style_prompt": style_prompt}


# ---------------------------------------------------------------------------
# Request building (Gemini TTS REST)
# ---------------------------------------------------------------------------

def build_google_ai_studio_request(
    text: str,
    voice_name: str,
    model: str | None = None,
    style_prompt: str | None = None,
) -> dict[str, Any]:
    """Build the JSON request body for the Gemini TTS `generateContent` endpoint.

    Matches the Gemini 3.8 TTS wire format: the verbatim transcript goes in
    `contents[0].parts[0].text`, turn-level styling in `parts[0].speech_metadata.style`,
    and the voice in `generationConfig.speechConfig.voiceConfig.voice`.
    The text is passed through verbatim (mixed Devanagari Hindi + English corporate
    terms like "promotion", "deadline" are preserved; no Unicode stripping).
    """
    part: dict[str, Any] = {"text": str(text)}
    style = str(style_prompt or "").strip()
    if style:
        part["speech_metadata"] = {"style": style}
    return {
        "contents": [{"role": "user", "parts": [part]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "voice": str(voice_name or default_google_voice()),
                },
            },
        },
    }


def google_ai_studio_tts_url(model: str | None = None) -> str:
    model_name = google_ai_studio_model(model)
    return f"{GOOGLE_AI_STUDIO_TTS_URL}/{model_name}:generateContent"
