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
import threading
import time
from typing import Any, Callable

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

GOOGLE_AI_STUDIO_VOICE_NAMES: tuple[str, ...] = (
    "Fenrir", "Charon", "Puck", "Orus", "Zephyr", "Kore", "Aoede", "Leda",
    "Callirrhoe", "Autonoe", "Enceladus", "Iapetus", "Umbriel", "Algieba",
    "Despina", "Erinome", "Algenib", "Rasalgethi", "Laomedeia", "Alnilam",
    "Schedar", "Gacrux", "Pulcherrima", "Achird", "Achernar",
)

_GOOGLE_VOICE_BY_LOWER: dict[str, str] = {
    name.lower(): name for name in GOOGLE_AI_STUDIO_VOICE_NAMES
}

# Distinct prebuilt Gemini TTS voices per canonical Cast Studio speaker id.
GOOGLE_AI_STUDIO_DEFAULT_VOICES: dict[str, str] = {
    "narrator": "Fenrir",
    "kabir": "Fenrir",
    "viraj": "Fenrir",
    "rahul": "Fenrir",
    "bunty": "Puck",
    "boss": "Orus",
    "coworker": "Charon",
    "rohan": "Charon",
    "female": "Zephyr",
}

DEFAULT_GOOGLE_AI_STUDIO_VOICE = "Fenrir"

_NARRATOR_GROUP = {"narrator", "kabir", "viraj", "rahul"}
_COWORKER_GROUP = {"coworker", "co_worker", "rohan"}


def _google_speaker_group(value: Any) -> str:
    key = re.sub(r"[^a-z0-9]+", "_", str(value or "").strip().lower()).strip("_") or "narrator"
    if key in _NARRATOR_GROUP:
        return "narrator"
    if key in _COWORKER_GROUP:
        return "coworker"
    return key


def canonical_google_voice_name(value: Any) -> str | None:
    """Return the canonical-cased Gemini prebuilt voice for ``value``, else None.

    ElevenLabs voice IDs (e.g. ``P1bg08DkjqiVEzOn76yG``) and any other
    non-Gemini token return None so they can never be sent as the Gemini
    ``voice`` parameter (which Google rejects with HTTP 400 INVALID_ARGUMENT).
    """
    raw = str(value or "").strip()
    if not raw:
        return None
    return _GOOGLE_VOICE_BY_LOWER.get(raw.lower())


def is_valid_google_voice_name(value: Any) -> bool:
    return canonical_google_voice_name(value) is not None


def sanitize_google_voice_name(
    voice_name: Any = None,
    canonical_id: Any = None,
) -> str:
    """Return ``voice_name`` if it is a valid Gemini prebuilt voice, else the
    per-speaker Gemini default (Fenrir narrator/viraj, Puck bunty,
    Charon rohan/coworker, Orus boss). Invalid values are never passed through.
    """
    valid = canonical_google_voice_name(voice_name)
    if valid:
        return valid
    group = _google_speaker_group(canonical_id)
    return GOOGLE_AI_STUDIO_DEFAULT_VOICES.get(group) or DEFAULT_GOOGLE_AI_STUDIO_VOICE


normalize_google_voice_name = sanitize_google_voice_name
validate_google_voice_name = sanitize_google_voice_name

GOOGLE_AI_STUDIO_TTS_URL = "https://generativelanguage.googleapis.com/v1beta/models"


def google_ai_studio_model(model: Any = None) -> str:
    """Resolve the Gemini TTS model: explicit value wins, else the lite default."""
    raw = str(model or "").strip()
    if raw:
        return raw
    return GOOGLE_AI_STUDIO_MODELS["default"]


def default_google_voice(voice_name: Any = None, canonical_id: Any = None) -> str:
    """Resolve a valid prebuilt Gemini voice name.

    A valid explicit ``voice_name`` wins (canonical casing); a missing or
    invalid one (e.g. an ElevenLabs ``voice_id``) falls back to the per-canonical
    speaker default instead of ever passing the invalid value through.
    """
    return sanitize_google_voice_name(voice_name, canonical_id=canonical_id)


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
    """Collect the deduplicated Google AI Studio key pool (channel override, .env, env vars).

    Sources, in order: per-channel override (may itself be comma/newline-separated),
    Settings fields, the plural pool vars ``GOOGLE_API_KEYS`` / ``GEMINI_API_KEYS``
    (comma/newline-separated), the singular vars, and numbered fallbacks
    ``GOOGLE_API_KEY_2`` .. ``GOOGLE_API_KEY_10`` / ``GEMINI_API_KEY_*`` equivalents.
    """
    from ..core.config import get_channel_api_key, settings

    keys: list[str] = []
    seen: set[str] = set()
    try:
        _add_key(keys, seen, get_channel_api_key(channel_id, "google_ai_studio"))
    except Exception:
        pass
    for attr in (
        "google_ai_studio_api_key",
        "google_ai_api_key",
        "google_api_keys",
        "gemini_api_keys",
        "google_api_key",
        "gemini_api_key",
    ):
        try:
            _add_key(keys, seen, str(getattr(settings, attr, "") or ""))
        except Exception:
            pass
    for name in ("GOOGLE_API_KEYS", "GEMINI_API_KEYS", "GOOGLE_API_KEY", "GEMINI_API_KEY"):
        _add_key(keys, seen, os.environ.get(name))
    for i in range(1, 11):
        _add_key(keys, seen, os.environ.get(f"GOOGLE_API_KEY_{i}"))
        _add_key(keys, seen, os.environ.get(f"GEMINI_API_KEY_{i}"))
    return keys


# ---------------------------------------------------------------------------
# Gemini key pool: round-robin across active keys with per-key cooldowns
# ---------------------------------------------------------------------------

def _error_indicates_daily_quota(error_body: Any) -> bool:
    text = str(error_body or "").lower()
    if not text:
        return False
    return any(
        marker in text
        for marker in ("per day", "daily", "/day", "requests per day", "rpd", "per-day")
    )


class GeminiKeyPool:
    """Lightweight in-memory round-robin pool over Google AI Studio keys.

    Tracks a per-key ``cooldown_until`` timestamp (``mark_rate_limited``) and a
    ``rpd_exhausted`` flag when an error body indicates daily-quota exhaustion.
    ``next_key`` walks active (non-cooled-down) keys round-robin so consecutive
    scenes spread load across keys instead of hammering one key's RPM budget.
    Raw keys are never logged by this class; use ``key_index`` (1-based) in logs.
    """

    def __init__(
        self,
        keys: Any = None,
        *,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._clock = clock or time.time
        self._lock = threading.Lock()
        self.keys: list[str] = []
        seen: set[str] = set()
        if isinstance(keys, str):
            _add_key(self.keys, seen, keys)
        elif keys is not None:
            for item in keys:
                _add_key(self.keys, seen, item)
        self.cooldown_until: dict[str, float] = {key: 0.0 for key in self.keys}
        self.rpd_exhausted: dict[str, bool] = {key: False for key in self.keys}
        self._index = 0

    def __len__(self) -> int:
        return len(self.keys)

    def __bool__(self) -> bool:
        return bool(self.keys)

    def __iter__(self):
        return iter(list(self.keys))

    def __contains__(self, key: Any) -> bool:
        return str(key) in self.cooldown_until

    def _now(self, now: float | None = None) -> float:
        return float(self._clock()) if now is None else float(now)

    def key_index(self, key: Any) -> int | None:
        """1-based pool index for ``key`` (for log lines like ``key #2``), or None."""
        try:
            return self.keys.index(str(key)) + 1
        except ValueError:
            return None

    def is_available(self, key: Any, now: float | None = None) -> bool:
        cooldown = self.cooldown_until.get(str(key))
        if cooldown is None:
            return False
        return cooldown <= self._now(now)

    def available_keys(self, now: float | None = None) -> list[str]:
        moment = self._now(now)
        return [key for key in self.keys if self.cooldown_until.get(key, 0.0) <= moment]

    def next_key_with_index(self) -> tuple[str, int] | None:
        """Advance round-robin to the next active key; None when every key is cooled down."""
        with self._lock:
            if not self.keys:
                return None
            moment = self._now()
            for step in range(len(self.keys)):
                idx = (self._index + step) % len(self.keys)
                candidate = self.keys[idx]
                if self.cooldown_until.get(candidate, 0.0) <= moment:
                    self._index = (idx + 1) % len(self.keys)
                    return candidate, idx + 1
            return None

    def next_key(self) -> str | None:
        acquired = self.next_key_with_index()
        return acquired[0] if acquired is not None else None

    # Friendly alias some callers may expect.
    get_next_key = next_key

    def mark_rate_limited(
        self,
        key: Any,
        cooldown_sec: float = 22.0,
        error_body: Any = None,
        *,
        rpd_exhausted: bool | None = None,
    ) -> None:
        """Put ``key`` in cooldown for ``cooldown_sec``; flag daily exhaustion when indicated."""
        key_str = str(key)
        with self._lock:
            if key_str not in self.cooldown_until:
                self.cooldown_until[key_str] = 0.0
                self.rpd_exhausted[key_str] = False
                if key_str not in self.keys:
                    self.keys.append(key_str)
            self.cooldown_until[key_str] = self._now() + max(0.0, float(cooldown_sec))
            if rpd_exhausted is not None:
                self.rpd_exhausted[key_str] = bool(rpd_exhausted)
            elif _error_indicates_daily_quota(error_body):
                self.rpd_exhausted[key_str] = True

    def mark_success(self, key: Any) -> None:
        """Clear a key's cooldown after a successful call."""
        with self._lock:
            if str(key) in self.cooldown_until:
                self.cooldown_until[str(key)] = 0.0

    clear_cooldown = mark_success

    def next_available_wait(self, now: float | None = None) -> float:
        """Seconds until the soonest key exits cooldown (0.0 when any key is active)."""
        moment = self._now(now)
        remaining = [
            self.cooldown_until.get(key, 0.0) - moment
            for key in self.keys
            if self.cooldown_until.get(key, 0.0) > moment
        ]
        if not remaining:
            return 0.0
        return max(0.0, min(remaining))

    def shift_cooldowns(self, seconds: float) -> None:
        """Advance simulated time by ``seconds`` (used when ``time.sleep`` is mocked).

        Keys whose remaining cooldown falls within a 1s grace window of the
        simulated advance are treated as expired, so keys marked microseconds
        apart expire together after a mocked sleep instead of stranding the
        retry loop on a sub-millisecond remainder.
        """
        delta = float(seconds or 0.0)
        if delta <= 0:
            return
        moment = self._now()
        with self._lock:
            for key in list(self.cooldown_until):
                remaining = self.cooldown_until[key] - moment
                if remaining > 0:
                    left = remaining - delta
                    self.cooldown_until[key] = 0.0 if left <= 1.0 else moment + left

    # Alias describing the same simulated-time advance.
    advance_cooldowns = shift_cooldowns

    def describe(self, now: float | None = None) -> list[dict[str, Any]]:
        """Per-key state snapshot by index only — never includes raw key strings."""
        moment = self._now(now)
        return [
            {
                "index": i + 1,
                "available": self.cooldown_until.get(key, 0.0) <= moment,
                "cooldown_remaining_s": round(max(0.0, self.cooldown_until.get(key, 0.0) - moment), 3),
                "rpd_exhausted": bool(self.rpd_exhausted.get(key, False)),
            }
            for i, key in enumerate(self.keys)
        ]

    snapshot = describe


_GEMINI_KEY_POOL: GeminiKeyPool | None = None
_GEMINI_POOL_SIGNATURE: tuple[str, ...] = ()


def get_gemini_key_pool(keys: Any = None, channel_id: str | None = None) -> GeminiKeyPool:
    """Return the shared pool for the currently configured keys (rebuilt when keys change)."""
    global _GEMINI_KEY_POOL, _GEMINI_POOL_SIGNATURE
    if keys is None:
        resolved = google_ai_studio_keys(channel_id)
    elif isinstance(keys, str):
        resolved_list: list[str] = []
        _add_key(resolved_list, set(), keys)
        resolved = resolved_list
    else:
        deduped: list[str] = []
        seen_pool: set[str] = set()
        for item in keys:
            _add_key(deduped, seen_pool, item)
        resolved = deduped
    signature = tuple(resolved)
    if _GEMINI_KEY_POOL is None or _GEMINI_POOL_SIGNATURE != signature:
        _GEMINI_KEY_POOL = GeminiKeyPool(resolved)
        _GEMINI_POOL_SIGNATURE = signature
    return _GEMINI_KEY_POOL


def reset_gemini_key_pool() -> None:
    """Drop the shared pool (tests / after key rotation in Settings)."""
    global _GEMINI_KEY_POOL, _GEMINI_POOL_SIGNATURE
    _GEMINI_KEY_POOL = None
    _GEMINI_POOL_SIGNATURE = ()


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

    Strict Gemini voice-name guard: the returned ``voice_name`` is always a
    known Gemini prebuilt voice. An ElevenLabs ``voice_id`` (from the roster
    record, ``resolved``, or a channel voice map) is never passed through as
    the Gemini voice; missing/invalid names fall back per speaker (Fenrir
    narrator/viraj, Puck bunty, Charon rohan/coworker, Orus boss). The first
    *valid* candidate in precedence order wins, so a valid explicit name is
    honoured even when a higher-precedence field holds an ElevenLabs ID.
    """
    resolved = resolved if isinstance(resolved, dict) else {}
    canon_raw = str(
        resolved.get("canonical_id") or resolved.get("speaker") or "narrator"
    ).strip().lower()
    canon_group = _google_speaker_group(canon_raw)
    record: dict[str, Any] = {}

    def _record_matches(rec_id: Any) -> bool:
        return _google_speaker_group(rec_id) == canon_group

    if isinstance(cast_roster, dict):
        for key, val in cast_roster.items():
            if not isinstance(val, dict):
                if _record_matches(key):
                    record = {"id": key, "voice_name": val}
                continue
            if _record_matches(val.get("id") or key):
                record = val
                break
    elif isinstance(cast_roster, (list, tuple)):
        for val in cast_roster:
            if isinstance(val, dict) and _record_matches(val.get("id") or ""):
                record = val
                break

    candidates = (
        record.get("voice_name"),
        resolved.get("voice_name"),
        record.get("voice"),
        resolved.get("voice_id"),
        record.get("voice_id"),
    )
    voice_name = DEFAULT_GOOGLE_AI_STUDIO_VOICE
    for candidate in candidates:
        valid = canonical_google_voice_name(candidate)
        if valid:
            voice_name = valid
            break
    else:
        voice_name = (
            GOOGLE_AI_STUDIO_DEFAULT_VOICES.get(canon_raw)
            or GOOGLE_AI_STUDIO_DEFAULT_VOICES.get(canon_group)
            or DEFAULT_GOOGLE_AI_STUDIO_VOICE
        )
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
    canonical_id: Any = None,
) -> dict[str, Any]:
    """Build the JSON request body for the Gemini TTS `generateContent` endpoint.

    Matches the Gemini 3.8 TTS wire format: the verbatim transcript goes in
    `contents[0].parts[0].text`, turn-level styling in `parts[0].speech_metadata.style`,
    and the voice in `generationConfig.speechConfig.voiceConfig.voice`.
    The text is passed through verbatim (mixed Devanagari Hindi + English corporate
    terms like "promotion", "deadline" are preserved; no Unicode stripping).

    The ``voice`` value is validated against the Gemini prebuilt allowlist:
    an ElevenLabs ``voice_id`` or any other invalid/missing name is replaced
    with the per-speaker Gemini default, never sent to Google (which would
    reject it with HTTP 400 INVALID_ARGUMENT).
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
                    "voice": sanitize_google_voice_name(voice_name, canonical_id=canonical_id),
                },
            },
        },
    }


def google_ai_studio_tts_url(model: str | None = None) -> str:
    model_name = google_ai_studio_model(model)
    return f"{GOOGLE_AI_STUDIO_TTS_URL}/{model_name}:generateContent"
