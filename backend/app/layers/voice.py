"""Layer 2: Per-sentence multi-character voiceover (Cast Studio voices -> ElevenLabs/Sarvam -> Edge-TTS)
with FFmpeg silence-trim/loudness polish, tight speaker gaps, exact per-line timestamps, and BGM ducking.
Custom VO uploads are aligned with Groq Whisper word timestamps."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import inspect
import json
import logging
import os
import re
import shutil
import time
import unicodedata
from pathlib import Path
from typing import Any, Callable

import httpx

from ..core.config import get_channel_api_key, get_channel_voices, settings
from ..core import providers as tts_providers
from ..core.media import probe, run_ffmpeg

try:
    from ..api.routes.assets import get_persisted_cast_map
except Exception:  # pragma: no cover - import-cycle guard at app boot
    def get_persisted_cast_map() -> dict[str, dict[str, Any]]:  # type: ignore[no-redef]
        return {}


VOICE_SAMPLE_RATE = 44100
VOICE_CHANNELS = 2
SILENCE_TRIM_FILTER = (
    "silenceremove=start_periods=1:start_threshold=-45dB:"
    "stop_periods=-1:stop_duration=0.12:stop_threshold=-45dB"
)
LOUDNORM_FILTER = "loudnorm=I=-14:TP=-1.5:LRA=11"
POLISH_FILTER_CHAIN = f"{SILENCE_TRIM_FILTER},{LOUDNORM_FILTER}"
GAP_SPEAKER_SWITCH_S = 0.10
GAP_SAME_SPEAKER_S = 0.05
GAP_QUICK_INTERRUPTION_S = 0.05
LINE_CACHE_FILENAME = "line_cache.json"
BGM_DUCK_RATIO = 12.0
BGM_PRE_DUCK_VOLUME_DB = -10.0

CANONICAL_SPEAKER_ALIASES: dict[str, str] = {
    "kabir": "kabir",
    "narrator": "kabir",
    "viraj": "kabir",
    "rahul": "kabir",
    "bunty": "bunty",
    "boss": "boss",
    "coworker": "coworker",
    "co_worker": "coworker",
    "rohan": "coworker",
    "female": "female",
}

SEEDED_DEFAULT_VOICES: dict[str, str] = {
    "kabir": "P1bg08DkjqiVEzOn76yG",
    "narrator": "P1bg08DkjqiVEzOn76yG",
    "viraj": "P1bg08DkjqiVEzOn76yG",
    "rahul": "P1bg08DkjqiVEzOn76yG",
    "bunty": "FZkK3TvQ0pjyDmT8fzIW",
    "boss": "ypnkIsDASPgHZuanrF0q",
    "coworker": "OiDq2PXwmZTgNDudiUEo",
    "rohan": "OiDq2PXwmZTgNDudiUEo",
    "female": "m8xuPUrPnV7Qel198nAA",
}
DEFAULT_CAST_VOICES = dict(SEEDED_DEFAULT_VOICES)


def _speaker_key(speaker: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(speaker or "").strip().lower()).strip("_")


def canonical_speaker_id(speaker: Any) -> str:
    """Map speaker aliases onto Cast Studio canonical IDs (narrator/viraj/rahul -> kabir, rohan -> coworker)."""
    key = _speaker_key(speaker) or "narrator"
    return CANONICAL_SPEAKER_ALIASES.get(key, key)


canonical_cast_id = canonical_speaker_id


def _normalize_provider(value: Any) -> str:
    prov = str(value or "").strip().lower()
    if prov in ("edge-tts", "edge_tts"):
        return "edge"
    if not prov:
        return "elevenlabs"
    return tts_providers.normalize_provider_token(prov)


def _entry_voice_and_provider(entry: Any) -> tuple[str, str, bool]:
    """Return (voice_id, provider, provider_was_explicit) for a roster/cast_voices entry."""
    if isinstance(entry, dict):
        vid = str(entry.get("voice_id") or entry.get("voice") or "").strip()
        raw_prov = entry.get("provider") or entry.get("voice_provider") or entry.get("tts_provider")
        return vid, _normalize_provider(raw_prov), bool(str(raw_prov or "").strip())
    return str(entry or "").strip(), "elevenlabs", False


def _normalize_roster_map(roster: Any) -> dict[str, dict[str, Any]]:
    """Accept a Cast Studio roster as list[record], {id: record} or {id: voice_id}; key it by canonical ID."""
    out: dict[str, dict[str, Any]] = {}
    items: list[dict[str, Any]] = []
    if isinstance(roster, dict):
        for key, val in roster.items():
            if isinstance(val, dict):
                rec = dict(val)
                rec.setdefault("id", key)
            else:
                rec = {"id": key, "voice_id": val}
            items.append(rec)
    elif isinstance(roster, (list, tuple)):
        for val in roster:
            if isinstance(val, dict):
                items.append(dict(val))
            elif isinstance(val, (list, tuple)) and len(val) >= 2:
                items.append({"id": val[0], "voice_id": val[1]})
    for rec in items:
        raw_id = rec.get("id") or rec.get("char_id") or rec.get("character_id") or ""
        if not str(raw_id).strip():
            continue
        out[canonical_speaker_id(raw_id)] = rec
    return out


def _load_cast_studio_roster() -> Any:
    try:
        roster = get_persisted_cast_map()
        return roster if isinstance(roster, (dict, list)) else {}
    except Exception:
        return {}


def resolve_speaker_voice(
    speaker: Any,
    *,
    channel_id: str | None = None,
    cast_voices: dict[str, Any] | None = None,
    cast_roster: Any = None,
    scene: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Resolve one speaker to {speaker, canonical_id, voice_id, provider}.

    Precedence for voice_id: explicit `cast_voices` override > global Cast Studio roster
    custom voice_id > channel default voices > seeded ElevenLabs defaults.
    Provider precedence: scene provider keys > structured cast_voices entry > Cast Studio
    roster provider > "elevenlabs".
    """
    raw_key = _speaker_key(speaker) or "narrator"
    canon = canonical_speaker_id(raw_key)

    explicit_vid, explicit_prov, explicit_prov_set = "", "", False
    explicit_entry: Any = None
    if isinstance(cast_voices, dict):
        for key, val in cast_voices.items():
            if canonical_speaker_id(key) == canon:
                explicit_vid, explicit_prov, explicit_prov_set = _entry_voice_and_provider(val)
                explicit_entry = val
                break

    roster = _normalize_roster_map(_load_cast_studio_roster() if cast_roster is None else cast_roster)
    roster_rec = roster.get(canon) or {}
    roster_vid, roster_prov, roster_prov_set = _entry_voice_and_provider(roster_rec)

    channel_vid = ""
    try:
        channel_map = get_channel_voices(channel_id) or {}
    except Exception:
        channel_map = {}
    if isinstance(channel_map, dict):
        for key, val in channel_map.items():
            if canonical_speaker_id(key) == canon:
                channel_vid = str(val or "").strip()
                break

    seeded = (
        SEEDED_DEFAULT_VOICES.get(canon)
        or SEEDED_DEFAULT_VOICES.get(raw_key)
        or SEEDED_DEFAULT_VOICES["narrator"]
    )
    voice_id = explicit_vid or roster_vid or channel_vid or seeded

    provider = ""
    if isinstance(scene, dict):
        for pk in ("provider", "voice_provider", "tts_provider"):
            if str(scene.get(pk) or "").strip():
                provider = _normalize_provider(scene[pk])
                break
    if not provider and explicit_prov_set:
        provider = explicit_prov
    if not provider and roster_prov_set:
        provider = roster_prov

    result: dict[str, Any] = {
        "speaker": raw_key,
        "canonical_id": canon,
        "voice_id": voice_id,
        "provider": _normalize_provider(provider),
    }
    if result["provider"] == "google_ai_studio":
        # Per-character Gemini TTS spec: Cast Studio voice_name (e.g. Fenrir, Puck,
        # Charon, Zephyr, Kore) and optional style_prompt, with prebuilt defaults.
        # Strict guard: an ElevenLabs voice_id (explicit_vid / roster_vid / a
        # channel voice_id) must NEVER be used as the Gemini voice_name -- Google
        # rejects it with HTTP 400. Only a true `voice_name` field is passed on;
        # providers.resolve_voice_spec validates it against the Gemini allowlist
        # and falls back per speaker (Fenrir narrator/viraj, Puck bunty, Charon
        # rohan/coworker, Orus boss) when missing/invalid.
        spec_input: dict[str, Any] = {"canonical_id": canon, "speaker": raw_key}
        explicit_voice_name = (
            str(explicit_entry.get("voice_name") or "").strip()
            if isinstance(explicit_entry, dict)
            else ""
        )
        roster_voice_name = str(roster_rec.get("voice_name") or "").strip()
        if explicit_voice_name:
            spec_input["voice_name"] = explicit_voice_name
        elif roster_voice_name:
            spec_input["voice_name"] = roster_voice_name
        elif channel_vid:
            spec_input["voice_name"] = channel_vid
        if isinstance(explicit_entry, dict) and str(explicit_entry.get("style_prompt") or "").strip():
            spec_input["style_prompt"] = str(explicit_entry["style_prompt"]).strip()
        if isinstance(scene, dict) and str(scene.get("style_prompt") or "").strip():
            spec_input["style_prompt"] = str(scene["style_prompt"]).strip()
        if str(roster_rec.get("style_prompt") or "").strip():
            spec_input["style_prompt"] = str(roster_rec["style_prompt"]).strip()
        spec = tts_providers.resolve_voice_spec(spec_input, cast_roster=roster)
        result["voice_name"] = spec["voice_name"]
        result["model"] = spec["model"]
        result["style_prompt"] = spec["style_prompt"]
    return result


resolve_cast_voice = resolve_speaker_voice
get_speaker_voice = resolve_speaker_voice


def _elevenlabs_api_keys(channel_id: str | None = None) -> list[str]:
    """Collect every configured ElevenLabs key (channel override, .env, comma list, numbered fallbacks)."""
    keys: list[str] = []
    seen: set[str] = set()

    def _add(raw: Any) -> None:
        for part in re.split(r"[,\s;]+", str(raw or "")):
            val = part.strip()
            if val and val not in seen:
                seen.add(val)
                keys.append(val)

    try:
        _add(get_channel_api_key(channel_id, "elevenlabs"))
    except Exception:
        pass
    _add(getattr(settings, "elevenlabs_api_key", ""))
    _add(os.environ.get("ELEVENLABS_API_KEYS"))
    _add(os.environ.get("ELEVENLABS_API_KEY"))
    for i in range(1, 6):
        _add(os.environ.get(f"ELEVENLABS_API_KEY_{i}"))
    return keys


def _elevenlabs_tts(
    text: str, voice_id: str, out_mp3: Path, channel_id: str | None = None
) -> tuple[bool, str | None]:
    """Synthesize via ElevenLabs with multi-key failover.

    Returns ``(ok, reason)`` where ``reason`` is None on success or a short
    failure reason (``http_<status>``, ``network:<exc>``, ``no_keys``,
    ``empty_input``) otherwise. Every failure is logged (status code, body,
    voice_id) so fallbacks to Edge-TTS are never silent.
    """
    if not str(voice_id or "").strip() or not text:
        print(f"[voice] elevenlabs skipped voice_id={voice_id!r} reason=empty_input", flush=True)
        return False, "empty_input"
    keys = _elevenlabs_api_keys(channel_id)
    if not keys:
        print(f"[voice] elevenlabs failed voice_id={voice_id} reason=no_keys", flush=True)
        return False, "no_keys"
    out_mp3 = Path(out_mp3)
    last_reason = "unknown"
    for api_key in keys:
        try:
            r = httpx.post(
                f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
                headers={"xi-api-key": api_key, "Content-Type": "application/json"},
                json={
                    "text": text,
                    "model_id": "eleven_multilingual_v2",
                    "voice_settings": {"stability": 0.45, "similarity_boost": 0.78},
                },
                timeout=60,
            )
        except Exception as exc:
            last_reason = f"network:{type(exc).__name__}"
            print(
                f"[voice] elevenlabs failed voice_id={voice_id} key=***{str(api_key)[-4:]} "
                f"error={exc}",
                flush=True,
            )
            continue
        if r.status_code == 200 and len(r.content) > 500:
            out_mp3.parent.mkdir(parents=True, exist_ok=True)
            out_mp3.write_bytes(r.content)
            return True, None
        last_reason = f"http_{r.status_code}"
        try:
            body = r.text
        except AttributeError:
            raw = getattr(r, "content", b"")
            body = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        print(
            f"[voice] elevenlabs failed voice_id={voice_id} key=***{str(api_key)[-4:]} "
            f"status={r.status_code} body={str(body)[:400]!r}",
            flush=True,
        )
    return False, last_reason


SARVAM_TTS_URL = "https://api.sarvam.ai/text-to-speech"
SARVAM_SPEAKERS: dict[str, str] = {
    "kabir": "aditya",
    "narrator": "aditya",
    "viraj": "aditya",
    "rahul": "aditya",
    "bunty": "abhilash",
    "boss": "vijay",
    "coworker": "kiran",
    "rohan": "kiran",
    "female": "anushka",
}
_KNOWN_SARVAM_SPEAKERS = {
    "abhilash", "aditya", "anushka", "ishita", "kavya", "kiran",
    "priya", "ramesh", "ritu", "shubh", "vijay", "vishal",
}


def _sarvam_language_code(lang: str) -> str:
    return "en-IN" if str(lang or "").strip().lower().startswith("en") else "hi-IN"


def _sarvam_tts(
    text: str,
    voice_id: str,
    out_wav: Path,
    channel_id: str | None = None,
    lang: str = "hinglish",
    canonical_id: str = "",
    model: str = "bulbul:v3",
    pace: float = 1.0,
    pitch: float = 0.0,
) -> bool:
    if not str(text or "").strip():
        return False
    api_key = ""
    try:
        api_key = str(get_channel_api_key(channel_id, "sarvam") or "").strip()
    except Exception:
        pass
    if not api_key:
        api_key = str(
            getattr(settings, "sarvam_api_key", "") or os.environ.get("SARVAM_API_KEY") or ""
        ).strip()
    if not api_key:
        return False
    speaker = str(voice_id or "").strip()
    if speaker.lower() not in _KNOWN_SARVAM_SPEAKERS:
        speaker = SARVAM_SPEAKERS.get(canonical_speaker_id(canonical_id or speaker), "aditya")
    try:
        r = httpx.post(
            SARVAM_TTS_URL,
            headers={"api-subscription-key": api_key, "Content-Type": "application/json"},
            json={
                "inputs": [text],
                "target_language_code": "hi-IN",
                "speaker": speaker,
                "model": model or "bulbul:v3",
                "pace": pace,
                "pitch": pitch,
            },
            timeout=60,
        )
        if r.status_code != 200:
            logging.getLogger(__name__).warning("Sarvam TTS HTTP %s: %s", r.status_code, r.text)
            return False
        payload = r.json() or {}
        audios = payload.get("audios") or []
        if not audios:
            logging.getLogger(__name__).warning("Sarvam TTS empty audio response: %s", payload)
            return False
        raw = base64.b64decode(str(audios[0]))
        if len(raw) <= 500:
            return False
        out_wav = Path(out_wav)
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        out_wav.write_bytes(raw)
        return True
    except Exception as exc:
        logging.getLogger(__name__).warning("Sarvam TTS exception: %s", exc)
        return False


def _looks_like_elevenlabs_voice_id(value: Any) -> bool:
    val = str(value or "").strip()
    return bool(
        re.fullmatch(r"[A-Za-z0-9]{15,40}", val)
        and any(c.isdigit() for c in val)
        and any(c.isupper() for c in val)
    )


def _elevenlabs_voice_for(resolved: dict[str, Any]) -> str:
    vid = str(resolved.get("voice_id") or "").strip()
    if _looks_like_elevenlabs_voice_id(vid):
        return vid
    canon = str(resolved.get("canonical_id") or "kabir")
    return SEEDED_DEFAULT_VOICES.get(canon) or SEEDED_DEFAULT_VOICES["narrator"]


def _edge_tts(text: str, voice: str, out_mp3: Path) -> bool:
    try:
        import edge_tts

        async def _run():
            comm = edge_tts.Communicate(text, voice=voice, rate="+15%")
            await comm.save(str(out_mp3))

        asyncio.run(_run())
        return out_mp3.is_file() and out_mp3.stat().st_size > 200
    except Exception:
        return False


# Google AI Studio (Gemini TTS) output: 48kHz stereo PCM .wav.
GOOGLE_TTS_SAMPLE_RATE = 48000
GOOGLE_TTS_CHANNELS = 2


def prepare_tts_text(text: str) -> str:
    """Validate TTS input: trim whitespace only, never strip or transliterate Unicode.

    Mixed Devanagari Hindi + English corporate terms (e.g. "promotion", "deadline")
    must reach the TTS model verbatim so pronunciation is not broken.
    """
    return str(text or "").strip()


def _extract_gemini_tts_audio(payload: Any) -> bytes | None:
    """Extract the first inline audio (base64) from a Gemini TTS generateContent response."""
    if not isinstance(payload, dict):
        return None
    found: list[str] = []

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            inline = node.get("inlineData")
            if isinstance(inline, dict) and inline.get("data"):
                found.append(str(inline["data"]))
            for value in node.values():
                _walk(value)
        elif isinstance(node, list):
            for value in node:
                _walk(value)

    _walk(payload)
    for data in found:
        try:
            raw = base64.b64decode(data)
        except Exception:
            continue
        if raw:
            return raw
    return None


GOOGLE_TTS_RATE_LIMIT_COOLDOWN_S = 22.0
GOOGLE_TTS_MAX_POOL_CYCLES = 3


def _google_response_body(r: Any) -> str:
    text = getattr(r, "text", None)
    if text is not None:
        return str(text)
    raw = getattr(r, "content", b"")
    if isinstance(raw, bytes):
        return raw.decode("utf-8", "replace")
    return str(raw or "")


def _is_gemini_rate_limited(status: Any, body: str) -> bool:
    try:
        if int(status) == 429:
            return True
    except (TypeError, ValueError):
        pass
    lowered = str(body or "").lower()
    return any(
        marker in lowered
        for marker in ("resource_exhausted", "rate limit", "ratelimit", "rate_limit", "quota", "too many requests")
    )


def _is_retryable_google_status(status: Any) -> bool:
    """Only HTTP 429 and 5xx are worth rotating keys / backing off for.

    A 400 INVALID_ARGUMENT (e.g. an unknown Gemini voice name) will fail
    identically on every key, so it must fail fast instead of burning the
    whole pool and sleeping through cooldowns.
    """
    try:
        code = int(status)
    except (TypeError, ValueError):
        return False
    return code == 429 or 500 <= code <= 599


def _invoke_google_tts(fn: Any, *args: Any, pool: Any = None, **kwargs: Any) -> tuple[bool, str | None]:
    """Call the (possibly test-mocked) Google TTS fn, passing ``pool`` only when accepted."""
    if pool is not None:
        try:
            params = inspect.signature(fn).parameters
        except (TypeError, ValueError):
            params = {}
        accepts_pool = "pool" in params or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
        )
        if accepts_pool:
            return fn(*args, pool=pool, **kwargs)
    return fn(*args, **kwargs)


def _google_ai_studio_tts(
    text: str,
    voice_name: str,
    out_wav: Path,
    channel_id: str | None = None,
    style_prompt: str = "",
    model: str | None = None,
    pool: Any = None,
    max_pool_cycles: int = GOOGLE_TTS_MAX_POOL_CYCLES,
    canonical_id: str | None = None,
    speaker: str | None = None,
) -> tuple[bool, str | None]:
    """Synthesize via Google AI Studio (Gemini TTS) through the round-robin key pool.

    Requests are fired strictly sequentially. On HTTP 429 (or a quota/rate-limit
    error body) the key is marked rate-limited for 22s and the next available key
    is tried immediately without sleeping. When every key is in cooldown, sleep
    ``min(next_available_wait(), 22.0)`` and retry, up to 3 full pool cycles.
    Logs carry only the 1-based key index (``key #1`` ...), never raw keys.
    Returns ``(ok, reason)`` like the other providers.

    Strict Gemini voice-name guard: ``voice_name`` is validated against the
    Gemini prebuilt allowlist; an ElevenLabs ``voice_id`` or any missing/invalid
    name is replaced with the per-speaker default (``canonical_id``/``speaker``
    aware, else Fenrir) and is never sent to Google.

    Retry policy: keys are only rotated / backed off on HTTP 429 or 5xx. Any
    other non-200 (e.g. 400 INVALID_ARGUMENT) fails fast immediately -- no key
    rotation, no cooldown marking, no sleep.
    """
    text = prepare_tts_text(text)
    raw_voice_name = str(voice_name or "").strip()
    effective_speaker = canonical_id or speaker or ""
    voice_name = tts_providers.sanitize_google_voice_name(
        raw_voice_name, canonical_id=effective_speaker or None,
    )
    if raw_voice_name != voice_name:
        print(
            f"[voice] google_ai_studio invalid voice {raw_voice_name!r} rejected; "
            f"falling back to Gemini voice {voice_name!r}",
            flush=True,
        )
    if not text:
        print(f"[voice] google_ai_studio skipped reason=empty_input text={text[:40]!r} voice={voice_name!r}", flush=True)
        return False, "empty_input"
    if pool is not None:
        active_pool = pool
        keys = list(getattr(pool, "keys", []) or [])
    else:
        keys = tts_providers.google_ai_studio_keys(channel_id)
        if not keys:
            print(f"[voice] google_ai_studio failed reason=no_keys voice={voice_name}", flush=True)
            return False, "no_keys"
        active_pool = tts_providers.get_gemini_key_pool(keys)
    if not keys:
        print(f"[voice] google_ai_studio failed reason=no_keys voice={voice_name}", flush=True)
        return False, "no_keys"
    model_name = tts_providers.google_ai_studio_model(model)
    url = tts_providers.google_ai_studio_tts_url(model_name)
    cycles = max(1, int(max_pool_cycles or GOOGLE_TTS_MAX_POOL_CYCLES))
    last_reason = "unknown"
    for cycle in range(cycles):
        got_rate_limit = False
        tried: set[str] = set()
        while len(tried) < len(keys):
            acquired = active_pool.next_key_with_index()
            if acquired is None:
                break
            api_key, key_idx = acquired
            if api_key in tried:
                break
            tried.add(api_key)
            try:
                r = httpx.post(
                    url,
                    headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                    json=tts_providers.build_google_ai_studio_request(
                        text, voice_name, model=model_name, style_prompt=style_prompt,
                        canonical_id=effective_speaker or None,
                    ),
                    timeout=60,
                )
            except Exception as exc:
                last_reason = f"network:{type(exc).__name__}"
                print(
                    f"[voice] google_ai_studio failed voice={voice_name} key #{key_idx} error={exc}",
                    flush=True,
                )
                continue
            if r.status_code != 200:
                last_reason = f"http_{r.status_code}"
                body = _google_response_body(r)
                if not _is_retryable_google_status(r.status_code):
                    # Fail fast: 400 INVALID_ARGUMENT etc. will not succeed on
                    # another key -- do not rotate, mark cooldown, or sleep.
                    print(
                        f"[voice] google_ai_studio failed voice={voice_name} key #{key_idx} "
                        f"status={r.status_code} non_retryable_fail_fast body={str(body)[:300]!r}",
                        flush=True,
                    )
                    return False, last_reason
                if _is_gemini_rate_limited(r.status_code, body):
                    got_rate_limit = True
                    active_pool.mark_rate_limited(
                        api_key, cooldown_sec=GOOGLE_TTS_RATE_LIMIT_COOLDOWN_S, error_body=body,
                    )
                    print(
                        f"[voice] google_ai_studio failed voice={voice_name} key #{key_idx} "
                        f"http_429_rate_limited status={r.status_code} body={str(body)[:300]!r}",
                        flush=True,
                    )
                else:
                    print(
                        f"[voice] google_ai_studio failed voice={voice_name} key #{key_idx} "
                        f"status={r.status_code} body={str(body)[:300]!r}",
                        flush=True,
                    )
                continue
            try:
                payload = r.json() or {}
            except Exception:
                last_reason = "bad_payload"
                continue
            audio = _extract_gemini_tts_audio(payload)
            if not audio:
                last_reason = "no_audio"
                print(f"[voice] google_ai_studio failed voice={voice_name} key #{key_idx} reason=no_audio", flush=True)
                continue
            out_wav = Path(out_wav)
            out_wav.parent.mkdir(parents=True, exist_ok=True)
            out_wav.write_bytes(audio)
            active_pool.mark_success(api_key)
            print(f"[voice] google_ai_studio success voice={voice_name} key #{key_idx}", flush=True)
            return True, None
        if cycle >= cycles - 1:
            break
        wait = float(active_pool.next_available_wait())
        if not got_rate_limit and wait <= 0:
            break
        sleep_s = min(wait if wait > 0 else GOOGLE_TTS_RATE_LIMIT_COOLDOWN_S, GOOGLE_TTS_RATE_LIMIT_COOLDOWN_S)
        print(
            f"[voice] google_ai_studio all keys rate-limited; sleeping {sleep_s:.1f}s "
            f"before pool cycle {cycle + 2}/{cycles}",
            flush=True,
        )
        started = time.time()
        time.sleep(sleep_s)
        elapsed = time.time() - started
        deficit = sleep_s - elapsed
        if deficit > 0.05:
            # time.sleep was mocked so the wall clock did not advance enough;
            # bring cooldowns forward by the un-slept remainder so retry can proceed.
            active_pool.shift_cooldowns(deficit)
    return False, last_reason


def _has_alnum(text: Any) -> bool:
    return any(ch.isalnum() for ch in str(text or ""))


def _complete_scene_word_timings(
    tokens: list[str],
    timed: dict[int, tuple[float, float]],
    start: float,
    end: float,
) -> list[tuple[int, str, float, float]]:
    """Give EVERY script token of a scene an in-window, monotonic timing slot.

    Whisper does not transcribe every word it hears. In the "Salary Negotiation" episode it
    returned ``Bilkul sir, company ki`` and then jumped straight to ``bhi extra nahi chahiye``,
    silently dropping ``halat samajhta hoon. Ek rupiya`` (Shot 2) and most of Shot 4's line
    (``zero percent. Bas notice period ki date sign kar dijiye — rival company...``). Because a
    *partially* matched scene used to export only the matched tokens, those phrases never
    existed in the caption track: the leftover silence made the same chunk (``NAHI SIR NOTICE``)
    flash, vanish and flash again while the rest of the line never rendered.

    Tokens Whisper actually produced keep their real timestamps (``timed`` maps token index ->
    ``(s, e)``); every missed token is interpolated between its spoken neighbours inside
    ``[start, end]``, character-weighted so long words hold the screen slightly longer. The
    scene therefore always exports 100% of its Romanized tokens, in strict spoken order, with no
    repeated or dropped phrase.
    """
    if not tokens:
        return []
    win_start = float(start) + 0.01
    win_end = max(win_start + 0.04, float(end) - 0.02)

    def _clamp(sec_s: float, sec_e: float) -> tuple[float, float]:
        s = min(max(float(sec_s), win_start), win_end)
        e = min(max(float(sec_e), s + 0.02), win_end)
        if e <= s:
            s = max(win_start, e - 0.02)
        return s, e

    weights = [max(1, len(str(t))) for t in tokens]
    slots: list[tuple[float, float] | None] = [None] * len(tokens)
    anchors: list[tuple[int, float, float]] = []
    for raw_idx, (sec_s, sec_e) in sorted((timed or {}).items()):
        try:
            ti = int(raw_idx)
        except (TypeError, ValueError):
            continue
        if not (0 <= ti < len(tokens)) or not _has_alnum(tokens[ti]):
            continue
        s, e = _clamp(sec_s, sec_e)
        slots[ti] = (s, e)
        anchors.append((ti, s, e))
    anchors.sort(key=lambda a: a[0])

    def _spread(run: list[int], span_start: float, span_end: float) -> None:
        if not run:
            return
        lo = max(win_start, float(span_start))
        hi = max(lo, float(span_end))
        total = float(sum(weights[i] for i in run)) or 1.0
        cursor = lo
        for ti in run:
            step = (hi - lo) * (weights[ti] / total)
            slots[ti] = (cursor, cursor + step)
            cursor += step

    prev_idx = -1
    prev_end = win_start
    gaps: list[tuple[list[int], float, float]] = []
    for ti, s, e in anchors:
        gaps.append(([i for i in range(prev_idx + 1, ti) if slots[i] is None], prev_end, s))
        prev_idx = ti
        prev_end = max(prev_end, e)
    gaps.append(([i for i in range(prev_idx + 1, len(tokens)) if slots[i] is None], prev_end, win_end))

    # A gap that cannot even give every inserted token a minimal slot means the anchors leave no
    # room for the words Whisper missed (the scene cut landed before the line ended). Snapping to
    # anchors would stack the tail words on a single timestamp, so in that case the whole scene
    # is laid out character-weighted across its window: still every word, still in spoken order.
    min_dur = 0.02
    if all((hi - lo) >= min_dur * len(run) for run, lo, hi in gaps if run):
        for run, lo, hi in gaps:
            _spread(run, lo, hi)
    else:
        _spread(list(range(len(tokens))), win_start, win_end)

    out: list[tuple[int, str, float, float]] = []
    cursor = win_start
    for ti, tok in enumerate(tokens):
        s, e = slots[ti] or (cursor, cursor + 0.02)
        s = min(max(s, cursor), win_end)
        e = min(max(e, s + 0.02), win_end)
        if e <= s:
            # Window is exhausted by earlier words (only possible on a criminally short scene):
            # keep a minimal readable slot instead of emitting a zero-length caption word.
            s = max(win_start, win_end - 0.02)
            e = win_end
        cursor = e
        out.append((ti, str(tok), round(s, 3), round(e, 3)))
    return out


def _estimate_words(text: str, start_s: float, dur_s: float, speaker: str = "narrator") -> list[dict[str, Any]]:
    toks = re.findall(r"[^\s]+", text or "")
    if not toks:
        return []
    pad_start = start_s + min(0.04, dur_s * 0.1)
    pad_end = max(pad_start + 0.05, start_s + dur_s - 0.08)
    step = max(0.05, pad_end - pad_start) / len(toks)
    spk = str(speaker or "narrator").strip().lower()
    return [
        {
            "w": tok,
            "s": round(pad_start + i * step, 3),
            "e": round(min(pad_end, pad_start + (i + 1) * step), 3),
            "speaker": spk,
        }
        for i, tok in enumerate(toks)
    ]


EDGE_CAST_VOICES_HI = {
    "bunty": "hi-IN-MadhurNeural",
    "viraj": "hi-IN-MadhurNeural",
    "narrator": "hi-IN-MadhurNeural",
    "boss": "en-IN-PrabhatNeural",
    "coworker": "en-IN-PrabhatNeural",
    "female": "hi-IN-SwaraNeural",
}

EDGE_CAST_VOICES_EN = {
    "bunty": "en-US-AndrewNeural",
    "viraj": "en-US-AndrewNeural",
    "narrator": "en-US-AndrewNeural",
    "boss": "en-IN-PrabhatNeural",
    "coworker": "en-US-GuyNeural",
    "female": "en-IN-NeerjaNeural",
}


def _engine_voice(lang: str, speaker: str = "") -> str:
    table = EDGE_CAST_VOICES_HI if lang in ("hi", "hinglish", "hi-en") else EDGE_CAST_VOICES_EN
    default = "hi-IN-MadhurNeural" if lang in ("hi", "hinglish", "hi-en") else "en-US-AndrewNeural"
    key = str(speaker or "").strip().lower()
    if key in table:
        return table[key]
    return default


def _normalize_edge_hinglish(text: str, lang: str, edge_voice: str) -> str:
    """Normalize standalone Hinglish 'hi' -> 'hee' before Edge-TTS so it isn't spoken as English 'haye'."""
    if not text:
        return text
    is_hi = edge_voice.startswith("hi-IN-") or str(lang or "").strip().lower() in ("hi", "hinglish", "hi-en")
    if not is_hi:
        return text
    return re.sub(
        r"\bhi\b",
        lambda m: "Hee" if m.group(0)[0].isupper() else "hee",
        text,
        flags=re.IGNORECASE,
    )


def build_polish_command(src: Path | str, dst: Path | str) -> list[str]:
    """FFmpeg polish for one generated clip: strip dead air, loudnorm to -14 LUFS, standardize to 44.1kHz stereo."""
    return [
        "-i", str(src),
        "-af", POLISH_FILTER_CHAIN,
        "-ar", str(VOICE_SAMPLE_RATE), "-ac", str(VOICE_CHANNELS), "-c:a", "pcm_s16le", str(dst),
    ]


def _polish_clip(src: Path, dst: Path) -> bool:
    src, dst = Path(src), Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        r = run_ffmpeg(build_polish_command(src, dst))
    except Exception:
        r = None
    if r is not None and getattr(r, "returncode", 1) == 0 and dst.is_file() and dst.stat().st_size > 0:
        try:
            dur = float(probe(dst).get("duration") or 0.0)
        except Exception:
            dur = 0.0
        if dur >= 0.05:
            return True
    try:
        r2 = run_ffmpeg([
            "-i", str(src),
            "-ar", str(VOICE_SAMPLE_RATE), "-ac", str(VOICE_CHANNELS), "-c:a", "pcm_s16le", str(dst),
        ])
    except Exception:
        return False
    return getattr(r2, "returncode", 1) == 0 and dst.is_file() and dst.stat().st_size > 0


def build_google_wav_command(src: Path | str, dst: Path | str) -> list[str]:
    """FFmpeg command for a Google AI Studio line clip: 48kHz stereo PCM .wav."""
    return [
        "-i", str(src),
        "-af", POLISH_FILTER_CHAIN,
        "-ar", str(GOOGLE_TTS_SAMPLE_RATE), "-ac", str(GOOGLE_TTS_CHANNELS), "-c:a", "pcm_s16le", str(dst),
    ]


def _polish_gemini_clip(src: Path, dst: Path) -> bool:
    """Polish a Google AI Studio clip to 48kHz stereo PCM .wav (same trim/loudnorm chain)."""
    src, dst = Path(src), Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        r = run_ffmpeg(build_google_wav_command(src, dst))
    except Exception:
        r = None
    if r is not None and getattr(r, "returncode", 1) == 0 and dst.is_file() and dst.stat().st_size > 0:
        try:
            dur = float(probe(dst).get("duration") or 0.0)
        except Exception:
            dur = 0.0
        if dur >= 0.05:
            return True
    return False


def _normalize_tts_mode(tts_engine: Any) -> str:
    mode = str(tts_engine or "auto").strip().lower()
    if mode in ("edge", "edge-tts"):
        return "edge"
    if mode in ("google", "googleai", "google_ai_studio", "gemini", "gemini_tts"):
        return "google_ai_studio"
    return mode


def _effective_provider(resolved: dict[str, Any], tts_engine: Any = "auto") -> str:
    mode = _normalize_tts_mode(tts_engine)
    if mode != "auto":
        return mode
    return str(resolved.get("provider") or "elevenlabs")


def _google_voice_key(resolved: dict[str, Any], tts_engine: Any = "auto") -> tuple[str, str, str, str] | None:
    """Resolved-speaker voice identity for Google merging; None when not Google-backed."""
    if _effective_provider(resolved, tts_engine) != "google_ai_studio":
        return None
    canon = str(resolved.get("canonical_id") or "narrator")
    voice_name = tts_providers.sanitize_google_voice_name(
        resolved.get("voice_name"), canonical_id=canon,
    )
    model = str(resolved.get("model") or tts_providers.google_ai_studio_model()).strip()
    style_prompt = str(resolved.get("style_prompt") or "").strip()
    return (canon, voice_name, model, style_prompt)


def group_consecutive_same_speaker_groups(
    scenes: list[dict[str, Any]] | None,
    voice_keys: list[tuple[str, str, str, str] | None] | None,
) -> list[list[int]]:
    """Group adjacent scene indices sharing the exact same resolved Google voice key.

    Scenes with no Google voice key (non-Google providers) and empty-text scenes
    always stay singletons, preserving the existing per-line behaviour for them.
    """
    items = list(scenes or [])
    keys = list(voice_keys or [])
    groups: list[list[int]] = []
    for idx, scene in enumerate(items):
        key = keys[idx] if idx < len(keys) else None
        text = str((scene or {}).get("voiceover") or "").strip() if isinstance(scene, dict) else ""
        if groups and key is not None and text and keys[groups[-1][0]] == key:
            # Previous group is a mergable Google run with the same voice key.
            prev_idx = groups[-1][0]
            prev_text = str((items[prev_idx] or {}).get("voiceover") or "").strip()
            if prev_text:
                groups[-1].append(idx)
                continue
        groups.append([idx])
    return groups


_group_consecutive_same_speaker_scenes = group_consecutive_same_speaker_groups


def _compute_merge_boundaries(
    texts: list[str],
    total_dur: float,
    word_timestamps: list[dict[str, Any]] | None = None,
) -> list[tuple[float, float]]:
    """Per-scene (start_s, end_s) slices covering ``total_dur`` for a merged clip.

    With Whisper word timestamps the boundary between scenes falls at the midpoint
    between the last word of one scene and the first word of the next; otherwise
    boundaries split the duration by character-length weight (min weight 1).
    """
    count = len(texts or [])
    if count <= 1:
        return [(0.0, float(total_dur or 0.0))] if count else []
    total = max(0.0, float(total_dur or 0.0))
    boundaries: list[float] = [0.0]
    if word_timestamps:
        word_counts = [max(1, len(re.findall(r"[^\s]+", str(t or "")))) for t in texts]
        total_words = sum(word_counts)
        ordered = sorted(word_timestamps, key=lambda w: float(w.get("s") or 0.0))
        cumulative = 0
        for wi in range(count - 1):
            cumulative += word_counts[wi]
            if not ordered or total_words <= 0:
                boundaries.append(total * cumulative / max(1, total_words))
                continue
            word_idx = min(len(ordered) - 1, max(0, round(cumulative / total_words * len(ordered))))
            prev_end = float(ordered[word_idx - 1].get("e") or 0.0) if word_idx > 0 else 0.0
            next_start = float(ordered[word_idx].get("s") or prev_end) if word_idx < len(ordered) else total
            boundaries.append((prev_end + next_start) / 2.0 if word_idx > 0 else next_start)
    else:
        weights = [max(1, len(str(t or ""))) for t in texts]
        weight_sum = max(1, sum(weights))
        cumulative_w = 0
        for wi in range(count - 1):
            cumulative_w += weights[wi]
            boundaries.append(total * cumulative_w / weight_sum)
    boundaries.append(total)
    # Enforce monotonicity against jitter.
    for i in range(1, len(boundaries)):
        boundaries[i] = max(boundaries[i], boundaries[i - 1])
    return [(round(boundaries[i], 3), round(boundaries[i + 1], 3)) for i in range(count)]


build_merge_boundaries = _compute_merge_boundaries


def build_slice_command(src: Path | str, start_s: float, end_s: float, dst: Path | str) -> list[str]:
    """FFmpeg slice of one scene's span out of a merged clip (48kHz stereo PCM .wav)."""
    return [
        "-ss", f"{float(start_s):.3f}",
        "-to", f"{float(end_s):.3f}",
        "-i", str(src),
        "-ar", str(GOOGLE_TTS_SAMPLE_RATE), "-ac", str(GOOGLE_TTS_CHANNELS), "-c:a", "pcm_s16le", str(dst),
    ]


def _split_merged_gemini_audio(
    src: Path,
    texts: list[str],
    dsts: list[Path],
    word_timestamps: list[dict[str, Any]] | None = None,
) -> bool:
    src = Path(src)
    try:
        total_dur = float(probe(src).get("duration") or 0.0)
    except Exception:
        total_dur = 0.0
    if total_dur <= 0 or len(dsts) != len(texts) or not dsts:
        return False
    slices = _compute_merge_boundaries(texts, total_dur, word_timestamps=word_timestamps)
    for (start_s, end_s), dst in zip(slices, dsts):
        dst = Path(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            r = run_ffmpeg(build_slice_command(src, start_s, end_s, dst))
        except Exception:
            return False
        if getattr(r, "returncode", 1) != 0 or not dst.is_file():
            return False
    return True


def _scene_is_quick_interruption(scene: Any) -> bool:
    if not isinstance(scene, dict):
        return False
    for key in (
        "interruption", "quick_interruption", "is_interruption", "interrupt",
        "interrupted", "quick", "overlap", "overlapping",
        "continuation", "continued", "same_speaker_continuation",
    ):
        val = scene.get(key)
        if val is True or str(val or "").strip().lower() in ("true", "yes", "1", "quick", "interruption"):
            return True
    if str(scene.get("action") or "").strip().lower() in ("interrupt", "interruption", "overlap"):
        return True
    return False


def _gap_seconds(prev_scene: Any, curr_scene: Any) -> float:
    """Silence before `curr_scene`: speaker switch 100ms, same-speaker/quick-interruption 50ms, explicit overrides win."""
    if prev_scene is None:
        return 0.0
    curr = curr_scene if isinstance(curr_scene, dict) else {}
    prev = prev_scene if isinstance(prev_scene, dict) else {}
    for key in ("gap_s", "gap_seconds", "pause_s"):
        if curr.get(key) is not None:
            try:
                return round(max(0.0, float(curr[key])), 3)
            except (TypeError, ValueError):
                pass
    for key in ("gap_ms", "pause_ms"):
        if curr.get(key) is not None:
            try:
                return round(max(0.0, float(curr[key])) / 1000.0, 3)
            except (TypeError, ValueError):
                pass
    if _scene_is_quick_interruption(curr):
        return GAP_QUICK_INTERRUPTION_S
    if canonical_speaker_id(curr.get("speaker")) == canonical_speaker_id(prev.get("speaker")):
        return GAP_SAME_SPEAKER_S
    return GAP_SPEAKER_SWITCH_S


def build_concat_command(
    clip_paths: list[Path | str],
    gaps: list[float],
    out_path: Path | str,
) -> list[str]:
    """FFmpeg stitch command: clips interleaved with generated silence gaps, concatenated in one filter graph."""
    clips = [Path(p) for p in clip_paths or []]
    gap_list = [float(g) for g in (gaps or [])]
    out = Path(out_path)
    if len(clips) <= 1:
        src = clips[0] if clips else out
        return [
            "-i", str(src),
            "-ar", str(VOICE_SAMPLE_RATE), "-ac", str(VOICE_CHANNELS), "-c:a", "pcm_s16le", str(out),
        ]
    args: list[str] = []
    for clip in clips:
        args += ["-i", str(clip)]
    interleaved = ["[0:a]"]
    next_idx = len(clips)
    for i in range(1, len(clips)):
        gap = gap_list[i - 1] if i - 1 < len(gap_list) else GAP_SPEAKER_SWITCH_S
        if gap > 0:
            args += [
                "-f", "lavfi", "-t", f"{gap:.3f}",
                "-i", f"anullsrc=r={VOICE_SAMPLE_RATE}:cl=stereo",
            ]
            interleaved.append(f"[{next_idx}:a]")
            next_idx += 1
        interleaved.append(f"[{i}:a]")
    filter_chain = "".join(interleaved) + f"concat=n={len(interleaved)}:v=0:a=1[aout]"
    return [
        *args,
        "-filter_complex", filter_chain,
        "-map", "[aout]",
        "-ar", str(VOICE_SAMPLE_RATE), "-ac", str(VOICE_CHANNELS), "-c:a", "pcm_s16le", str(out),
    ]


def build_bgm_duck_command(
    voice_wav: Path | str,
    bgm_path: Path | str,
    out_wav: Path | str,
    duration: float | None = None,
) -> list[str]:
    """FFmpeg command mixing BGM under the voice master with sidechain ducking (~12dB while the voice speaks)."""
    voice_wav, bgm_path, out_wav = Path(voice_wav), Path(bgm_path), Path(out_wav)
    dur = float(duration) if duration else 0.0
    if dur <= 0:
        try:
            dur = float(probe(voice_wav).get("duration") or 0.0)
        except Exception:
            dur = 0.0
    bgm_chain = f"[1:a]volume={BGM_PRE_DUCK_VOLUME_DB:.0f}dB"
    if dur > 0:
        bgm_chain += f",atrim=duration={dur:.3f},afade=t=in:d=0.25,afade=t=out:st={max(0.0, dur - 0.45):.3f}:d=0.45"
    bgm_chain += "[bgmpre]"
    duck_filter = (
        f"sidechaincompress=threshold=0.02:ratio={BGM_DUCK_RATIO:.0f}:attack=20:release=300"
    )
    filter_chain = (
        f"{bgm_chain};[0:a]asplit=2[voice][sc];"
        f"[bgmpre][sc]{duck_filter}[ducked];"
        "[voice][ducked]amix=inputs=2:duration=first:normalize=0[aout]"
    )
    args = ["-i", str(voice_wav)]
    if dur > 0:
        args += ["-stream_loop", "-1", "-t", f"{dur:.3f}"]
    args += [
        "-i", str(bgm_path),
        "-filter_complex", filter_chain,
        "-map", "[aout]",
        "-ar", str(VOICE_SAMPLE_RATE), "-ac", str(VOICE_CHANNELS), "-c:a", "pcm_s16le", str(out_wav),
    ]
    return args


def mix_bgm_under_voice(
    voice_wav: Path | str,
    bgm_path: Path | str | None,
    out_wav: Path | str | None = None,
    duration: float | None = None,
) -> Path | None:
    """Mix `bgm_path` underneath the voice master (ducked). Returns the mix path, or None when unavailable/failed."""
    voice_wav = Path(voice_wav)
    bgm = Path(bgm_path or "")
    if not str(bgm_path or "").strip() or not bgm.is_file() or not voice_wav.is_file():
        return None
    if out_wav:
        out = Path(out_wav)
    elif voice_wav.name == "voice_master.wav":
        out = voice_wav.with_name("voice_master_with_bgm.wav")
    else:
        out = voice_wav.with_name(f"{voice_wav.stem}_with_bgm.wav")
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        r = run_ffmpeg(build_bgm_duck_command(voice_wav, bgm, out, duration=duration))
    except Exception:
        return None
    return out if getattr(r, "returncode", 1) == 0 and out.is_file() else None


def _line_cache_key(
    text: str,
    *,
    canonical_id: str,
    voice_id: str,
    provider: str,
    tts_engine: str,
    lang: str,
) -> str:
    raw = "\x1f".join([
        str(text or ""),
        str(canonical_id or ""),
        str(voice_id or ""),
        str(provider or ""),
        str(tts_engine or "auto").strip().lower(),
        str(lang or ""),
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _load_line_cache(assets_dir: Path) -> dict[str, Any]:
    path = Path(assets_dir) / LINE_CACHE_FILENAME
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}
    return {}


def _save_line_cache(assets_dir: Path, cache: dict[str, Any]) -> None:
    path = Path(assets_dir) / LINE_CACHE_FILENAME
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _silence_wav(dst: Path, scene: dict[str, Any], sample_rate: int = VOICE_SAMPLE_RATE) -> None:
    try:
        dur_fb = max(2.0, float(scene.get("duration") or 5.0))
    except (TypeError, ValueError):
        dur_fb = 5.0
    run_ffmpeg([
        "-f", "lavfi", "-i", f"anullsrc=r={sample_rate}:cl=stereo",
        "-t", f"{dur_fb:.2f}", "-c:a", "pcm_s16le", str(dst),
    ])


def _tts_one_line(
    scene: dict[str, Any],
    idx: int,
    assets_dir: Path,
    *,
    lang: str = "hinglish",
    tts_engine: str = "auto",
    channel_id: str | None = None,
    cast_voices: dict[str, Any] | None = None,
    cast_roster: Any = None,
    use_cache: bool = True,
    force: bool = False,
    gemini_pool: Any = None,
) -> tuple[Path, str, str, str, dict[str, Any]]:
    """Generate (or reuse from the per-line cache) exactly one dialogue line with its speaker's own voice.

    Provider mixing: the resolved Cast Studio provider (elevenlabs default, or sarvam) is tried
    first, then ElevenLabs, then Edge-TTS. An explicit `tts_engine` of edge/elevenlabs/sarvam
    overrides the roster provider. Successful clips are polished to `line_{idx+1:03d}.wav`
    (silence-trimmed, loudnormed, 44.1kHz stereo) and mirrored to the legacy
    `scene_{idx+1:02d}_norm.wav` so older jobs/tooling keep working.
    Returns `(line_wav, speaker, emotion, engine, resolved_meta)`.
    """
    assets_dir = Path(assets_dir)
    assets_dir.mkdir(parents=True, exist_ok=True)
    text = str(scene.get("voiceover") or "").strip()
    raw_speaker = str(scene.get("speaker") or "narrator").strip().lower()
    emotion = str(scene.get("expr") or scene.get("emotion") or "neutral").strip().lower()
    resolved = resolve_speaker_voice(
        raw_speaker, channel_id=channel_id, cast_voices=cast_voices, cast_roster=cast_roster, scene=scene,
    )
    canon = resolved["canonical_id"]
    voice_id = resolved["voice_id"]
    provider = resolved["provider"]
    mode = _normalize_tts_mode(tts_engine)
    effective_provider = provider if mode == "auto" else mode

    line_wav = assets_dir / f"line_{idx + 1:03d}.wav"
    compat_wav = assets_dir / f"scene_{idx + 1:02d}_norm.wav"
    use_google = effective_provider == "google_ai_studio"
    raw_suffix = ".wav" if use_google else ".mp3"
    raw_path = assets_dir / f"line_{idx + 1:03d}_raw{raw_suffix}"

    cache = _load_line_cache(assets_dir)
    cache_key = _line_cache_key(
        text, canonical_id=canon, voice_id=voice_id,
        provider=effective_provider, tts_engine=mode, lang=lang,
    )
    cached = cache.get(line_wav.name)
    if not isinstance(cached, dict):
        cached = {}
    if use_cache and not force and line_wav.is_file() and cached.get("key") == cache_key:
        try:
            shutil.copy2(line_wav, compat_wav)
        except Exception:
            pass
        used = str(cached.get("engine") or effective_provider)
        return line_wav, raw_speaker, emotion, used, {**resolved, "cache_hit": True, "used_engine": used}

    ok = False
    used_engine = "edge-tts"
    edge_voice = _engine_voice(lang, speaker=raw_speaker)
    fallback_reason: str | None = None

    def _try_elevenlabs(vid: str) -> None:
        nonlocal ok, used_engine, fallback_reason
        if ok or not vid:
            return
        succeeded, reason = _elevenlabs_tts(text, vid, raw_path, channel_id=channel_id)
        if succeeded:
            ok, used_engine = True, "elevenlabs"
            return
        fallback_reason = reason

    def _try_sarvam() -> None:
        nonlocal ok, used_engine
        if ok:
            return
        if _sarvam_tts(text, voice_id, raw_path, channel_id=channel_id, lang=lang, canonical_id=canon):
            ok, used_engine = True, "sarvam"

    def _try_edge() -> None:
        nonlocal ok, used_engine
        if ok:
            return
        if _edge_tts(_normalize_edge_hinglish(text, lang, edge_voice), edge_voice, raw_path):
            ok, used_engine = True, "edge-tts"

    def _try_google() -> None:
        nonlocal ok, used_engine, fallback_reason
        if ok:
            return
        voice_name = tts_providers.sanitize_google_voice_name(
            resolved.get("voice_name"), canonical_id=canon,
        )
        style_prompt = str(resolved.get("style_prompt") or "").strip()
        succeeded, reason = _invoke_google_tts(
            _google_ai_studio_tts,
            text, voice_name, raw_path, channel_id=channel_id, style_prompt=style_prompt,
            canonical_id=canon, pool=gemini_pool,
        )
        if succeeded:
            ok, used_engine = True, "google_ai_studio"
            return
        fallback_reason = reason

    if text:
        if mode == "edge":
            _try_edge()
        elif mode == "sarvam":
            _try_sarvam()
            _try_elevenlabs(_elevenlabs_voice_for(resolved))
            _try_edge()
        elif mode == "elevenlabs":
            _try_elevenlabs(_elevenlabs_voice_for(resolved) if provider == "sarvam" else voice_id)
            _try_edge()
        elif mode == "google_ai_studio":
            _try_google()
            _try_elevenlabs(_elevenlabs_voice_for(resolved))
            _try_edge()
        elif provider == "google_ai_studio":
            _try_google()
            _try_elevenlabs(_elevenlabs_voice_for(resolved))
            _try_edge()
        elif provider == "sarvam":
            _try_sarvam()
            _try_elevenlabs(_elevenlabs_voice_for(resolved))
            _try_edge()
        else:
            _try_elevenlabs(voice_id)
            _try_edge()

    if used_engine != "edge-tts":
        fallback_reason = None

    if not ok:
        _silence_wav(raw_path, scene, sample_rate=GOOGLE_TTS_SAMPLE_RATE if use_google else VOICE_SAMPLE_RATE)

    silence_rate = GOOGLE_TTS_SAMPLE_RATE if use_google else VOICE_SAMPLE_RATE
    if used_engine == "google_ai_studio":
        polish_ok = _polish_gemini_clip(raw_path, line_wav)
    else:
        polish_ok = _polish_clip(raw_path, line_wav)
    if not polish_ok or not line_wav.is_file():
        _silence_wav(line_wav, scene, sample_rate=silence_rate)
    try:
        shutil.copy2(line_wav, compat_wav)
    except Exception:
        pass

    if ok:
        cache[line_wav.name] = {
            "key": cache_key,
            "engine": used_engine,
            "provider": used_engine,
            "voice_id": voice_id,
            "canonical_id": canon,
            "speaker": raw_speaker,
            "text": text,
        }
        _save_line_cache(assets_dir, cache)
    try:
        raw_path.unlink(missing_ok=True)
    except Exception:
        pass
    return line_wav, raw_speaker, emotion, used_engine, {**resolved, "cache_hit": False, "used_engine": used_engine, "fallback_reason": fallback_reason}


def _tts_merged_google_group(
    scenes: list[dict[str, Any]],
    indices: list[int],
    resolved_list: list[dict[str, Any]],
    assets_dir: Path,
    *,
    lang: str = "hinglish",
    tts_engine: str = "auto",
    channel_id: str | None = None,
    cast_voices: dict[str, Any] | None = None,
    cast_roster: Any = None,
    use_cache: bool = True,
    force: bool = False,
    gemini_pool: Any = None,
    word_timestamps: list[dict[str, Any]] | None = None,
) -> list[tuple[Path, str, str, str, dict[str, Any]]]:
    """Synthesize a run of consecutive same-voice Google scenes as ONE TTS call.

    Lines are joined with ``\\n\\n``; the combined WAV is then sliced back into
    per-scene clips (Whisper-word boundaries when supplied, otherwise
    character-length weighted) so every scene keeps its own ``line_NNN.wav``,
    compat file, cache entry, and probed duration. Any failure falls back to
    the regular per-line path for the affected scene(s).
    """
    assets_dir = Path(assets_dir)
    assets_dir.mkdir(parents=True, exist_ok=True)
    mode = _normalize_tts_mode(tts_engine)
    group_scenes = [scenes[i] for i in indices]
    group_resolved = [resolved_list[i] for i in indices]
    texts = [str(sc.get("voiceover") or "").strip() for sc in group_scenes]

    def _fallback_scene(pos: int) -> tuple[Path, str, str, str, dict[str, Any]]:
        idx = indices[pos]
        return _tts_one_line(
            scenes[idx], idx, assets_dir, lang=lang, tts_engine=tts_engine,
            channel_id=channel_id, cast_voices=cast_voices, cast_roster=cast_roster,
            use_cache=use_cache, force=force, gemini_pool=gemini_pool,
        )

    # Whole-group cache hit: every member already has a valid polished clip.
    cache = _load_line_cache(assets_dir)
    all_cached = True
    for pos, idx in enumerate(indices):
        resolved = group_resolved[pos]
        line_wav = assets_dir / f"line_{idx + 1:03d}.wav"
        cache_key = _line_cache_key(
            texts[pos], canonical_id=str(resolved.get("canonical_id") or ""),
            voice_id=str(resolved.get("voice_id") or ""),
            provider="google_ai_studio", tts_engine=mode, lang=lang,
        )
        entry = cache.get(line_wav.name) if isinstance(cache.get(line_wav.name), dict) else {}
        if not (use_cache and not force and line_wav.is_file() and entry.get("key") == cache_key):
            all_cached = False
            break
    if all_cached:
        results: list[tuple[Path, str, str, str, dict[str, Any]]] = []
        for pos, idx in enumerate(indices):
            resolved = group_resolved[pos]
            line_wav = assets_dir / f"line_{idx + 1:03d}.wav"
            compat_wav = assets_dir / f"scene_{idx + 1:02d}_norm.wav"
            try:
                shutil.copy2(line_wav, compat_wav)
            except Exception:
                pass
            raw_speaker = str(group_scenes[pos].get("speaker") or "narrator").strip().lower()
            emotion = str(group_scenes[pos].get("expr") or group_scenes[pos].get("emotion") or "neutral").strip().lower()
            entry = cache.get(line_wav.name) or {}
            used = str(entry.get("engine") or "google_ai_studio")
            results.append((line_wav, raw_speaker, emotion, used, {**resolved, "cache_hit": True, "used_engine": used}))
        return results

    first = group_resolved[0]
    canon = str(first.get("canonical_id") or "narrator")
    voice_name = tts_providers.sanitize_google_voice_name(
        first.get("voice_name"), canonical_id=canon,
    )
    model = first.get("model")
    style_prompt = str(first.get("style_prompt") or "").strip()
    merged_text = "\n\n".join(texts)
    merged_raw = assets_dir / f"merged_{indices[0] + 1:03d}_{indices[-1] + 1:03d}_raw.wav"
    succeeded, reason = _invoke_google_tts(
        _google_ai_studio_tts,
        merged_text, voice_name, merged_raw, channel_id=channel_id,
        style_prompt=style_prompt, model=model, canonical_id=canon, pool=gemini_pool,
    )
    if not succeeded:
        print(
            f"[voice] google_ai_studio merged group scenes={[i + 1 for i in indices]} "
            f"failed reason={reason}; falling back to per-line TTS",
            flush=True,
        )
        return [_fallback_scene(pos) for pos in range(len(indices))]

    slice_paths = [assets_dir / f"line_{idx + 1:03d}_merged_raw.wav" for idx in indices]
    split_ok = _split_merged_gemini_audio(
        merged_raw, texts, slice_paths, word_timestamps=word_timestamps,
    )
    results = []
    for pos, idx in enumerate(indices):
        scene = group_scenes[pos]
        resolved = group_resolved[pos]
        raw_speaker = str(scene.get("speaker") or "narrator").strip().lower()
        emotion = str(scene.get("expr") or scene.get("emotion") or "neutral").strip().lower()
        line_wav = assets_dir / f"line_{idx + 1:03d}.wav"
        compat_wav = assets_dir / f"scene_{idx + 1:02d}_norm.wav"
        if not split_ok or not slice_paths[pos].is_file():
            results.append(_fallback_scene(pos))
            continue
        if not _polish_gemini_clip(slice_paths[pos], line_wav) or not line_wav.is_file():
            results.append(_fallback_scene(pos))
            continue
        try:
            shutil.copy2(line_wav, compat_wav)
        except Exception:
            pass
        cache_key = _line_cache_key(
            texts[pos], canonical_id=str(resolved.get("canonical_id") or ""),
            voice_id=str(resolved.get("voice_id") or ""),
            provider="google_ai_studio", tts_engine=mode, lang=lang,
        )
        cache[line_wav.name] = {
            "key": cache_key,
            "engine": "google_ai_studio",
            "provider": "google_ai_studio",
            "voice_id": str(resolved.get("voice_id") or ""),
            "canonical_id": str(resolved.get("canonical_id") or ""),
            "speaker": raw_speaker,
            "text": texts[pos],
        }
        _save_line_cache(assets_dir, cache)
        results.append((
            line_wav, raw_speaker, emotion, "google_ai_studio",
            {**resolved, "cache_hit": False, "used_engine": "google_ai_studio", "fallback_reason": None},
        ))
    for stale in [merged_raw, *slice_paths]:
        try:
            stale.unlink(missing_ok=True)
        except Exception:
            pass
    print(
        f"[voice] google_ai_studio merged group scenes={[i + 1 for i in indices]} -> 1 TTS call",
        flush=True,
    )
    return results


def _tts_one(
    scene: dict[str, Any],
    idx: int,
    assets_dir: Path,
    voice_map: dict[str, str],
    lang: str,
    tts_engine: str,
    channel_id: str | None = None,
) -> tuple[Path, str, str, str]:
    """Legacy wrapper: synthesize one scene and return its (compat) normalized WAV path."""
    line_wav, speaker, emotion, engine, _meta = _tts_one_line(
        scene, idx, assets_dir, lang=lang, tts_engine=tts_engine,
        channel_id=channel_id, cast_voices=voice_map, use_cache=False, force=True,
    )
    compat_wav = Path(assets_dir) / f"scene_{idx + 1:02d}_norm.wav"
    return (compat_wav if compat_wav.is_file() else line_wav), speaker, emotion, engine


def _rebuild_from_disk(
    scenes: list[dict[str, Any]],
    job_dir: Path,
    bgm_path: Path | str | None = None,
) -> dict[str, Any]:
    """Stitch per-line clips into voice_master.wav with tight speaker gaps and exact per-line timestamps.

    Prefers `line_{n:03d}.wav` clips and falls back to legacy `scene_{n:02d}_norm.wav` files so
    older jobs still rebuild. Every voiceover carries `start_s`/`end_s`/`duration` measured from
    the actual trimmed clip durations plus the inter-line gaps, keeping Layer 3 shots and kinetic
    captions in sync. When `bgm_path` is present, a ducked BGM mix is written alongside the master.
    """
    job_dir = Path(job_dir)
    assets_dir = job_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    voiceovers: list[dict[str, Any]] = []
    words: list[dict[str, Any]] = []
    parts: list[Path] = []
    gaps: list[float] = []
    cursor = 0.0
    prev_scene: dict[str, Any] | None = None

    for i, sc in enumerate(scenes or []):
        line_wav = assets_dir / f"line_{i + 1:03d}.wav"
        legacy_wav = assets_dir / f"scene_{i + 1:02d}_norm.wav"
        pick = line_wav if line_wav.is_file() else legacy_wav
        if not pick.is_file():
            raise RuntimeError(f"Scene {i + 1} has no synthesized audio yet. Synthesize all scenes first.")
        try:
            dur = float(probe(pick).get("duration") or 0.0)
        except Exception:
            dur = 0.0
        if dur <= 0.02:
            try:
                dur = max(0.25, float(sc.get("duration") or 4.0))
            except (TypeError, ValueError):
                dur = 4.0
        gap = 0.0 if prev_scene is None else _gap_seconds(prev_scene, sc)
        if i > 0:
            gaps.append(gap)
        start_s = round(cursor + gap, 3)
        end_s = round(start_s + dur, 3)
        speaker = str(sc.get("speaker") or "narrator").strip().lower()
        emotion = str(sc.get("expr") or sc.get("emotion") or "neutral").strip().lower()
        words.extend(_estimate_words(str(sc.get("voiceover") or ""), start_s, max(0.05, dur), speaker=speaker))
        voiceovers.append({
            "scene": i + 1,
            "speaker": speaker,
            "canonical_id": canonical_speaker_id(speaker),
            "emotion": emotion,
            "path": str(pick),
            "filename": pick.name,
            "start_s": start_s,
            "end_s": end_s,
            "duration": round(dur, 3),
            "gap_before_s": round(gap, 3),
        })
        parts.append(pick)
        cursor = end_s
        prev_scene = sc

    master_wav = assets_dir / "voice_master.wav"
    if parts:
        r = run_ffmpeg(build_concat_command(parts, gaps, master_wav))
        if getattr(r, "returncode", 1) != 0 or not master_wav.is_file():
            print(f"[voice] gap stitch failed, retrying without gaps: {str(getattr(r, 'stderr', ''))[:200]}", flush=True)
            run_ffmpeg(build_concat_command(parts, [0.0] * max(0, len(parts) - 1), master_wav))
    else:
        run_ffmpeg([
            "-f", "lavfi", "-i", f"anullsrc=r={VOICE_SAMPLE_RATE}:cl=stereo",
            "-t", "1.000", "-c:a", "pcm_s16le", str(master_wav),
        ])

    (job_dir / "words.json").write_text(json.dumps(words, indent=2), encoding="utf-8")
    result: dict[str, Any] = {
        "voiceovers": voiceovers,
        "words": words,
        "duration": round(cursor, 3),
        "master_wav": str(master_wav),
    }
    bgm_mix = mix_bgm_under_voice(master_wav, bgm_path, duration=cursor) if bgm_path else None
    result["bgm_mix_wav"] = str(bgm_mix) if bgm_mix else ""
    result["bgm_ducked"] = bool(bgm_mix)
    return result


def synthesize(
    scenes: list[dict[str, Any]],
    job_dir: Path,
    lang: str = "hinglish",
    cast_voices: dict[str, Any] | None = None,
    tts_engine: str = "auto",
    on_progress: Callable[[float], None] | None = None,
    channel_id: str | None = None,
    bgm_path: Path | str | None = None,
    cast_roster: Any = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Synthesize per-sentence character audio, then stitch the master + word timeline.

    Each line is generated with its speaker's Cast Studio voice (see `resolve_speaker_voice`),
    polished with FFmpeg, and cached as `line_{n:03d}.wav` so re-running Layer 2 only spends
    TTS credits on lines whose text/speaker/voice actually changed. When `bgm_path` points at
    an existing track, a sidechain-ducked BGM mix is written next to the pure-voice master.
    """
    assets_dir = Path(job_dir) / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    roster = _load_cast_studio_roster() if cast_roster is None else cast_roster

    scene_list = list(scenes or [])
    resolved_list: list[dict[str, Any]] = []
    for sc in scene_list:
        raw_speaker = str(sc.get("speaker") or "narrator").strip().lower() if isinstance(sc, dict) else "narrator"
        resolved_list.append(resolve_speaker_voice(
            raw_speaker, channel_id=channel_id, cast_voices=cast_voices,
            cast_roster=roster, scene=sc if isinstance(sc, dict) else {},
        ))
    voice_keys = [_google_voice_key(resolved, tts_engine) for resolved in resolved_list]
    groups = group_consecutive_same_speaker_groups(scene_list, voice_keys)
    gemini_pool: Any = None
    if any(key is not None for key in voice_keys):
        pool_keys = tts_providers.google_ai_studio_keys(channel_id)
        gemini_pool = tts_providers.get_gemini_key_pool(pool_keys) if pool_keys else None

    metas: list[tuple[str, dict[str, Any]]] = []
    total = max(1, len(scene_list))
    done = 0
    for group in groups:
        if len(group) > 1:
            group_results = _tts_merged_google_group(
                scene_list, group, resolved_list, assets_dir, lang=lang,
                tts_engine=tts_engine, channel_id=channel_id, cast_voices=cast_voices,
                cast_roster=roster, use_cache=use_cache, gemini_pool=gemini_pool,
            )
        else:
            i = group[0]
            group_results = [_tts_one_line(
                scene_list[i], i, assets_dir, lang=lang, tts_engine=tts_engine, channel_id=channel_id,
                cast_voices=cast_voices, cast_roster=roster, use_cache=use_cache,
                gemini_pool=gemini_pool,
            )]
        for _path, _spk, _emo, engine, meta in group_results:
            metas.append((engine, meta))
            done += 1
            if on_progress:
                on_progress(done / total)

    result = _rebuild_from_disk(scenes, job_dir, bgm_path=bgm_path)
    engines: list[str] = []
    fallback: str | None = None
    for vo, (engine, meta) in zip(result["voiceovers"], metas):
        vo["voice_id"] = str(meta.get("voice_id") or "")
        vo["provider"] = engine
        vo["engine"] = engine
        vo["cache_hit"] = bool(meta.get("cache_hit"))
        vo["fallback_reason"] = meta.get("fallback_reason")
        if meta.get("fallback_reason") and fallback is None:
            fallback = meta["fallback_reason"]
        if engine and engine not in engines:
            engines.append(engine)
    result["engine"] = "+".join(engines) if engines else "edge-tts"
    result["provider_used"] = result["engine"]
    result["fallback_reason"] = fallback
    return result


def retake_scene(
    scenes: list[dict[str, Any]],
    scene_idx: int,
    job_dir: Path,
    lang: str = "hinglish",
    cast_voices: dict[str, Any] | None = None,
    tts_engine: str = "auto",
    channel_id: str | None = None,
    bgm_path: Path | str | None = None,
    cast_roster: Any = None,
) -> dict[str, Any]:
    """Re-record just one scene (forced, bypassing its cache entry), then re-stitch master + words in seconds.

    Untouched lines keep their exact durations because they are probed from the same files, so a
    retake shifts only the timestamps of the scenes that come after it.
    """
    if scene_idx < 0 or scene_idx >= len(scenes):
        raise ValueError(f"Scene {scene_idx + 1} does not exist (storyboard has {len(scenes)} scenes).")
    assets_dir = Path(job_dir) / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    roster = _load_cast_studio_roster() if cast_roster is None else cast_roster

    _path, _spk, _emo, engine, meta = _tts_one_line(
        scenes[scene_idx], scene_idx, assets_dir, lang=lang, tts_engine=tts_engine,
        channel_id=channel_id, cast_voices=cast_voices, cast_roster=roster,
        use_cache=False, force=True,
    )
    result = _rebuild_from_disk(scenes, job_dir, bgm_path=bgm_path)
    cache = _load_line_cache(assets_dir)
    fallback: str | None = meta.get("fallback_reason")
    for vo in result["voiceovers"]:
        if vo["scene"] == scene_idx + 1:
            vo["voice_id"] = str(meta.get("voice_id") or "")
            vo["engine"] = engine
            vo["provider"] = engine
            vo["cache_hit"] = False
            vo["fallback_reason"] = meta.get("fallback_reason")
        else:
            entry = cache.get(Path(str(vo.get("path") or "")).name) or {}
            vo["voice_id"] = str(entry.get("voice_id") or "")
            vo["engine"] = str(entry.get("engine") or entry.get("provider") or "")
            vo["provider"] = vo["engine"]
            vo["fallback_reason"] = entry.get("fallback_reason")
            if entry.get("fallback_reason") and fallback is None:
                fallback = entry["fallback_reason"]
    result["engine"] = engine
    result["provider_used"] = result["engine"]
    result["fallback_reason"] = fallback
    result["retake_index"] = scene_idx
    return result


def _norm_tok(tok: str) -> str:
    """Normalize a token for fuzzy script<->Whisper matching, preserving non-Latin scripts.

    The previous ``[^a-z0-9]`` strip deleted every Devanagari character (Hindi words
    normalized to ``""``), so Devanagari+English scripts never produced alignment
    anchors. Keep Unicode letters/digits plus combining marks (matras, accents)
    and drop only punctuation/whitespace.
    """
    text = unicodedata.normalize("NFKC", str(tok or "")).lower()
    return "".join(
        ch for ch in text if ch.isalnum() or unicodedata.category(ch).startswith("M")
    )


def _align_anchor_indices(script_tokens: list[str], whisper_tokens: list[str]) -> list[tuple[int, int]]:
    """Find monotonic anchor matches between Latin script tokens and Whisper words."""
    n, m = len(script_tokens), len(whisper_tokens)
    if n == 0 or m == 0:
        return []
    # DP LCS on distinctive tokens (length >= 3 or digits) to pin real timing anchors across scenes.
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        si = script_tokens[i]
        allow = len(si) >= 3 or si.isdigit()
        row = dp[i]
        nxt = dp[i + 1]
        for j in range(m - 1, -1, -1):
            if allow and si == whisper_tokens[j]:
                row[j] = 1 + nxt[j + 1]
            else:
                row[j] = nxt[j] if nxt[j] >= row[j + 1] else row[j + 1]

    anchors: list[tuple[int, int]] = []
    i = j = 0
    while i < n and j < m:
        si = script_tokens[i]
        if (len(si) >= 3 or si.isdigit()) and si == whisper_tokens[j]:
            anchors.append((i, j))
            i += 1
            j += 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            i += 1
        else:
            j += 1
    return anchors


def _map_whisper_words_to_scenes(
    raw_words: list[dict[str, Any]],
    scenes: list[dict[str, Any]],
    audio_path: Path,
    total_dur: float,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Map Whisper word timestamps onto Layer 1 Roman Hinglish scenes and tag speakers.

    Two deterministic phases instead of one greedy pass:

    1. Token match. Scenes are walked in order and each scene's dialogue tokens are matched
       against the Whisper stream from a monotonic cursor. The cursor never moves backwards,
       so repeated tokens (``40%`` / ``percent`` / ``8``) can never make a later scene jump
       ahead and starve the scenes in between, and Devanagari transcripts simply match
       nothing instead of leaking into a neighbouring scene.

    2. Window allocation. Every scene earns a contiguous, non-overlapping window from the
       real speech anchors: matched scenes are cut at the midpoint between the previous
       scene's last spoken word and their own first spoken word, and a *run* of unmatched
       scenes splits the whole real gap between them (character-weighted) rather than each
       receiving a fixed 1.0s. That fixed slice was the Day 8 bug: Scenes 5-8 fell back to
       1.0s each, so Shots 4-7 crammed their captions into 19s-26s and 27s-40s rendered with
       no words at all (blacked-out captions and a frozen mouth track).

    Unmatched scenes still receive character-weighted estimated words, and
    ``_repair_whisper_scene_timing`` remains a backstop for window/duration outliers.
    Word timestamps are never rescaled: Whisper s/e are ground truth for the audio.
    """
    scene_tokens: list[list[str]] = [
        re.findall(r"[^\s]+", str(sc.get("voiceover") or ""))
        for sc in scenes
    ]
    flat_whisper = [_norm_tok(w["w"]) for w in raw_words]
    n_wh = len(raw_words)
    n_sc = len(scenes)
    covered_s = raw_words[-1]["e"] if raw_words else 0.0
    print(
        f"[voice] mapping {len(raw_words)} whisper words across {len(scenes)} scenes "
        f"(covered up to {covered_s:.1f}s / {total_dur:.1f}s)",
        flush=True,
    )

    # ---- Phase 1: monotonic in-order token match per scene ------------------------------
    matches: list[list[tuple[int, int]]] = []  # (whisper_index, script_token_index)
    wh_pos = 0  # monotonic cursor into raw_words — never moves backwards
    for idx in range(n_sc):
        norm_toks = [_norm_tok(t) for t in scene_tokens[idx]]
        matched: list[tuple[int, int]] = []
        last_hit = wh_pos - 1
        for ti, ntok in enumerate(norm_toks):
            if not ntok:
                continue
            # Scan starts right after the previous hit. A token Whisper never produced
            # (``five`` spoken as ``5%``, an em-dash) must NOT consume the rest of the
            # stream — that used to starve every scene after the first miss.
            scan = last_hit + 1
            found = -1
            while scan < n_wh:
                if flat_whisper[scan] == ntok:
                    found = scan
                    break
                scan += 1
            if found >= 0:
                matched.append((found, ti))
                last_hit = found
        matches.append(matched)
        if matched:
            wh_pos = matched[-1][0] + 1

    anchor_start: list[float | None] = [None] * n_sc
    anchor_end: list[float | None] = [None] * n_sc
    for idx, matched in enumerate(matches):
        if not matched:
            continue
        wh_indices = [mi for mi, _ in matched]
        anchor_start[idx] = float(raw_words[min(wh_indices)]["s"])
        anchor_end[idx] = float(raw_words[max(wh_indices)]["e"])

    # ---- Phase 2: allocate contiguous [start, end) windows -------------------------------
    bounds = _allocate_scene_bounds(anchor_start, anchor_end, scenes, total_dur)

    voiceovers: list[dict[str, Any]] = []
    tagged_words: list[dict[str, Any]] = []
    for idx, sc in enumerate(scenes):
        spk = str(sc.get("speaker") or "narrator").strip().lower()
        emo = str(sc.get("expr") or sc.get("emotion") or "neutral").strip().lower()
        toks = scene_tokens[idx]
        sc_start = bounds[idx]
        sc_end = max(sc_start + 0.12, bounds[idx + 1])

        matched = matches[idx]
        if matched:
            # Real Whisper timestamps for the tokens it heard, interpolated slots for the tokens
            # it missed — the scene ALWAYS exports its full Roman line, in order, with no
            # duplicate chunk (never Devanagari: text comes from Layer 1).
            timed: dict[int, tuple[float, float]] = {}
            for wi, ti in sorted(matched, key=lambda x: x[0]):
                if ti in timed:
                    continue
                w = raw_words[wi]
                timed[ti] = (float(w["s"]), float(w["e"]))
            for _ti, text, ws, we in _complete_scene_word_timings(toks, timed, sc_start, sc_end):
                if not _has_alnum(text):
                    continue
                tagged_words.append({
                    "w": text,
                    "s": ws,
                    "e": we,
                    "speaker": spk,
                    "scene_index": idx + 1,
                })
        else:
            # No whisper-token match (e.g. Devanagari transcript vs Roman script): the scene
            # still owns its share of the real gap, so spread estimated words across it.
            est = _estimate_words(
                str(sc.get("voiceover") or ""), sc_start, max(0.25, sc_end - sc_start), speaker=spk
            )
            for w in est:
                w["scene_index"] = idx + 1
            tagged_words.extend(est)

        voiceovers.append({
            "scene": idx + 1,
            "speaker": spk,
            "emotion": emo,
            "path": str(audio_path),
            "start_s": round(sc_start, 3),
            "end_s": round(sc_end, 3),
            "duration": round(max(0.15, sc_end - sc_start), 3),
            # Layer-1 Roman line for this scene. The renderer re-attaches it to the shot so the
            # caption track can always be rebuilt from the FULL spoken line (Whisper silently
            # drops phrases; the script never does).
            "text": str(sc.get("voiceover") or sc.get("dialogue") or "").strip(),
        })

    starved = [
        i + 1 for i, sc in enumerate(scenes)
        if str(sc.get("voiceover") or "").strip()
        and not any(int(w.get("scene_index") or 0) == i + 1 for w in tagged_words)
    ]
    print(
        f"[voice] scene windows allocated: "
        + ", ".join(f"{i+1}={voiceovers[i]['start_s']:.1f}-{voiceovers[i]['end_s']:.1f}s"
                    for i in range(n_sc))
        + (f" | STARVED scenes: {starved}" if starved else ""),
        flush=True,
    )

    voiceovers, tagged_words = _repair_whisper_scene_timing(voiceovers, tagged_words, scenes, audio_path)
    return voiceovers, tagged_words


def _allocate_scene_bounds(
    anchor_start: list[float | None],
    anchor_end: list[float | None],
    scenes: list[dict[str, Any]],
    total_dur: float,
) -> list[float]:
    """Contiguous scene boundaries from real speech anchors.

    Returns ``n + 1`` boundaries where scene ``i`` owns ``[bounds[i], bounds[i + 1])``.
    Boundaries between two anchored scenes sit at the midpoint of the silence between them;
    a run of unanchored scenes splits the whole real gap between them character-weighted, so
    an unmatched scene can never be reduced to a fixed 1.0s stub.
    """
    n = len(anchor_start)
    if n == 0:
        return [0.0, max(0.2, float(total_dur or 0.2))]
    total = max(0.2, float(total_dur or 0.2))
    min_scene = min(0.12, max(0.01, total / (2.0 * (n + 1))))

    bounds: list[float | None] = [None] * (n + 1)
    bounds[0] = 0.0
    bounds[n] = total
    for i in range(1, n):
        prev_end = anchor_end[i - 1]
        cur_start = anchor_start[i]
        if prev_end is not None and cur_start is not None:
            mid = (float(prev_end) + float(cur_start)) / 2.0
            bounds[i] = max(0.0, min(mid, float(cur_start)))

    weights = [max(1, len(str(sc.get("voiceover") or ""))) for sc in scenes]
    i = 1
    while i < n:
        if bounds[i] is not None:
            i += 1
            continue
        p = i - 1
        q = i
        while q < n and bounds[q] is None:
            q += 1
        lo = float(bounds[p] if bounds[p] is not None else 0.0)
        hi = float(bounds[q] if bounds[q] is not None else total)
        if hi <= lo:
            hi = lo + min_scene * max(1, q - p)
        wsum = max(1, sum(weights[p:q]))
        cum = 0
        for k in range(p, q):
            cum += weights[k]
            bounds[k + 1] = round(lo + (hi - lo) * (cum / wsum), 3)
        i = q

    resolved = [float(b if b is not None else 0.0) for b in bounds]
    resolved[0] = 0.0
    resolved[n] = total

    # Monotonic, inside the episode, and never starting after an anchored scene's first word.
    for i in range(1, n + 1):
        resolved[i] = max(resolved[i], resolved[i - 1] + min_scene)
    if resolved[n] > total:
        # Not enough airtime for the minimum spacing: compress everything into the episode.
        shrink = total / resolved[n] if resolved[n] > 0 else 1.0
        resolved = [min(total, b * shrink) for b in resolved]
        resolved[0] = 0.0
        resolved[n] = total
    for i in range(n - 1, 0, -1):
        start_anchor = anchor_start[i]
        if start_anchor is not None:
            upper = max(resolved[i - 1] + min_scene, float(start_anchor) - 0.02)
            resolved[i] = min(resolved[i], upper)
        resolved[i] = min(resolved[i], resolved[i + 1] - min_scene)
        resolved[i] = max(resolved[i], resolved[i - 1] + min_scene)
    return [round(b, 3) for b in resolved]


def _groq_transcribe_words(audio_file: Path, groq_key: str, prompt_text: str) -> list[dict[str, Any]]:
    """Send one audio file/chunk to Groq whisper-large-v3-turbo and return normalized word dicts."""
    form_data: dict[str, str] = {
        "model": "whisper-large-v3-turbo",
        "response_format": "verbose_json",
        "timestamp_granularities[]": "word",
        "language": "en",
    }
    if prompt_text:
        form_data["prompt"] = prompt_text[:160]
    mime = "audio/wav" if audio_file.suffix.lower() == ".wav" else "audio/mpeg"
    with audio_file.open("rb") as fh:
        resp = httpx.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {groq_key}"},
            files={"file": (audio_file.name, fh, mime)},
            data=form_data,
            timeout=120.0,
        )
    if resp.status_code != 200:
        raise RuntimeError(f"Groq Whisper HTTP {resp.status_code}: {resp.text[:200]}")

    payload = resp.json() or {}
    out: list[dict[str, Any]] = []
    for item in payload.get("words") or []:
        tok = str(item.get("word") or "").strip()
        if not tok:
            continue
        ws = max(0.0, float(item.get("start") or 0.0))
        we = max(ws + 0.04, float(item.get("end") or (ws + 0.08)))
        out.append({"w": tok, "s": round(ws, 3), "e": round(we, 3)})
    return out


def align_audio_groq_whisper(
    audio_path: Path,
    scenes: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Run Groq whisper-large-v3-turbo word-level forced alignment against Layer 1 scenes.

    Returns `(voiceovers, words)` where every word carries exact `s`/`e` timestamps from the
    audio and clean Roman Hinglish text + `speaker` from `scenes`, and every scene carries real
    `start_s`, `end_s`, and `duration`.
    """
    groq_key = get_channel_api_key(None, "groq")
    if not groq_key:
        raise RuntimeError("GROQ_API_KEY is not configured.")

    audio_path = Path(audio_path)
    total_dur = max(1.0, float(probe(audio_path).get("duration") or 1.0))

    snippet = " ".join(str(s.get("voiceover") or "").strip() for s in (scenes or [])).strip()[:130]
    prompt_text = f"Romanized Hinglish dialogue: {snippet}"[:160].strip() if snippet else "Romanized Hinglish dialogue"

    tmp_files: list[Path] = []
    chunk_sec = 25.0
    try:
        def _transcribe_slice(start_sec: float, dur_sec: float, idx: int) -> list[dict[str, Any]]:
            chunk_wav = audio_path.with_name(f"{audio_path.stem}_chunk_{idx:02d}.wav")
            tmp_files.append(chunk_wav)
            conv = run_ffmpeg([
                "-ss", f"{start_sec:.3f}",
                "-t", f"{dur_sec:.3f}",
                "-i", str(audio_path),
                "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le",
                str(chunk_wav),
            ])
            if conv.returncode != 0 or not chunk_wav.is_file():
                raise RuntimeError(f"FFmpeg audio chunk split failed at {start_sec:.1f}s: {conv.stderr[:200]}")
            chunk_words = _groq_transcribe_words(chunk_wav, groq_key, prompt_text)
            shifted: list[dict[str, Any]] = []
            for w in chunk_words:
                shifted.append({
                    "w": w["w"],
                    "s": round(start_sec + w["s"], 3),
                    "e": round(start_sec + w["e"], 3),
                })
            return shifted

        raw_words: list[dict[str, Any]] = []
        if total_dur > 28.0:
            # Split long audio into <=25s WAV chunks so Whisper never truncates past its 30s window.
            cur_s = 0.0
            c_idx = 0
            while cur_s < total_dur - 0.15:
                slice_len = min(chunk_sec, total_dur - cur_s)
                if slice_len < 0.25:
                    break
                raw_words.extend(_transcribe_slice(cur_s, slice_len, c_idx))
                cur_s += slice_len
                c_idx += 1
        else:
            upload_path = audio_path
            if audio_path.stat().st_size > 20_000_000:
                tmp_mp3 = audio_path.with_name(f"{audio_path.stem}_groq.mp3")
                conv = run_ffmpeg(["-i", str(audio_path), "-ar", "16000", "-ac", "1", "-b:a", "64k", str(tmp_mp3)])
                if conv.returncode == 0 and tmp_mp3.is_file():
                    tmp_files.append(tmp_mp3)
                    upload_path = tmp_mp3

            raw_words = _groq_transcribe_words(upload_path, groq_key, prompt_text)

        # Tail continuation if Whisper stopped early before the end of the audio.
        # Applies to both paths: chunked transcription can also drop the final
        # chunk's tail (e.g. Day 7 chunk 25-41.4s stopped at 31.5s), which left
        # the last scenes collapsed onto a single word segment.
        if raw_words and raw_words[-1]["e"] < total_dur - 3.0:
            last_end = raw_words[-1]["e"]
            cur_s = max(0.0, last_end - 0.35)
            c_idx = 100
            while cur_s < total_dur - 0.3:
                slice_len = min(chunk_sec, total_dur - cur_s)
                if slice_len < 0.35:
                    break
                tail_words = _transcribe_slice(cur_s, slice_len, c_idx)
                for tw in tail_words:
                    if tw["s"] > last_end - 0.05:
                        raw_words.append(tw)
                        last_end = max(last_end, tw["e"])
                cur_s += slice_len
                c_idx += 1

        # Collapsed-word retry: a single word spanning >2.5s is a Whisper
        # segment-merge artifact (e.g. one token covering 0-11.7s of three
        # spoken scenes, or "Law" covering 25-28s at a chunk boundary), never
        # real speech. Re-transcribe just that span in
        # a shorter slice and keep the original word unless the retry
        # returns a plausible multi-word segmentation. Existing word times
        # are otherwise untouched -- nothing is rescaled.
        if raw_words:
            fixed_words: list[dict[str, Any]] = []
            retry_idx = 200
            for w in raw_words:
                span_s, span_e = float(w["s"]), float(w["e"])
                if span_e - span_s <= 2.5:
                    fixed_words.append(w)
                    continue
                try:
                    # Extend the retry slice past the collapsed span end:
                    # ending the slice mid-word degrades Whisper segmentation
                    # (a 0-11.7s slice collapsed again, while 0-12.6s was exact).
                    retry_end = min(total_dur, span_e + 1.5)
                    retry = _transcribe_slice(span_s, max(0.35, retry_end - span_s), retry_idx)
                    retry_idx += 1
                except Exception as exc:
                    print(f"[voice] collapsed-word retry failed at {span_s:.1f}s: {exc}", flush=True)
                    fixed_words.append(w)
                    continue
                # Keep only words starting inside the original collapsed span
                # so the following original words are never duplicated.
                retry = [r for r in retry if span_s - 0.05 <= float(r["s"]) < span_e]
                if len(retry) >= 2:
                    print(
                        f"[voice] collapsed word {w['w']!r} {span_s:.1f}-{span_e:.1f}s "
                        f"re-transcribed into {len(retry)} words",
                        flush=True,
                    )
                    fixed_words.extend(retry)
                else:
                    fixed_words.append(w)
            raw_words = sorted(fixed_words, key=lambda r: float(r["s"]))

        if not raw_words:
            raise RuntimeError("Groq Whisper returned zero word timestamps.")

        if not scenes:
            return ([{
                "scene": 1,
                "speaker": "narrator",
                "emotion": "neutral",
                "path": str(audio_path),
                "start_s": round(raw_words[0]["s"], 3),
                "end_s": round(max(total_dur, raw_words[-1]["e"]), 3),
                "duration": round(max(0.25, raw_words[-1]["e"] - raw_words[0]["s"]), 3),
            }], [{**w, "speaker": "narrator"} for w in raw_words])

        return _map_whisper_words_to_scenes(raw_words, scenes, audio_path, total_dur)
    finally:
        for p in tmp_files:
            p.unlink(missing_ok=True)


def align_custom_vo(
    master_wav: Path,
    scenes: list[dict[str, Any]],
    total_dur: float,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    """Align a custom uploaded VO WAV against Layer 1 scenes: Groq Whisper -> faster-whisper -> proportional.

    Returns `(voiceovers, words, engine_label)` with `speaker` tagged on every word.
    """
    master_wav = Path(master_wav)
    total_dur = max(1.0, float(total_dur or 1.0))

    # 1. Try Groq whisper-large-v3-turbo word-level forced alignment first.
    if get_channel_api_key(None, "groq"):
        try:
            vo_entries, tagged_words = align_audio_groq_whisper(master_wav, scenes)
            return vo_entries, tagged_words, "groq:whisper-large-v3-turbo"
        except Exception as exc:
            print(f"[voice] align_audio_groq_whisper failed: {exc}", flush=True)

    if not scenes:
        words = _estimate_words("Custom voiceover", 0.0, total_dur, speaker="narrator")
        return ([{
            "scene": 1,
            "speaker": "narrator",
            "emotion": "neutral",
            "path": str(master_wav),
            "start_s": 0.0,
            "end_s": round(total_dur, 3),
            "duration": round(total_dur, 3),
        }], words, "custom-vo")

    # 2. Try local faster-whisper word-level alignment if installed.
    try:
        from faster_whisper import WhisperModel  # type: ignore[import-not-found]

        model = WhisperModel("base", device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(master_wav), word_timestamps=True)
        raw_words: list[dict[str, Any]] = []
        for seg in segments:
            for wd in (getattr(seg, "words", None) or []):
                tok = str(getattr(wd, "word", "") or "").strip()
                if not tok:
                    continue
                ws = max(0.0, float(getattr(wd, "start", 0.0) or 0.0))
                we = max(ws + 0.04, float(getattr(wd, "end", ws + 0.1) or (ws + 0.1)))
                raw_words.append({"w": tok, "s": round(ws, 3), "e": round(we, 3)})

        if raw_words:
            vo_entries, tagged_words = _map_whisper_words_to_scenes(raw_words, scenes, master_wav, total_dur)
            return vo_entries, tagged_words, "custom-vo+whisper"
    except Exception:
        pass

    # 3. Clean proportional scene-word fallback only if Groq and faster-whisper are unavailable.
    weights = [
        max(1, len(re.findall(r"[^\s]+", str(sc.get("voiceover") or ""))))
        for sc in scenes
    ]
    w_sum = max(1, sum(weights))
    voiceovers: list[dict[str, Any]] = []
    words: list[dict[str, Any]] = []
    cursor = 0.0
    for idx, sc in enumerate(scenes):
        sc_dur = total_dur - cursor if idx == len(scenes) - 1 else round(total_dur * (weights[idx] / w_sum), 3)
        sc_dur = max(0.25, sc_dur)
        s_a = round(cursor, 3)
        s_b = round(total_dur if idx == len(scenes) - 1 else min(total_dur, cursor + sc_dur), 3)
        cursor = s_b
        spk = str(sc.get("speaker") or "narrator").strip().lower()
        emo = str(sc.get("expr") or sc.get("emotion") or "neutral").strip().lower()
        words.extend(_estimate_words(str(sc.get("voiceover") or ""), s_a, max(0.25, s_b - s_a), speaker=spk))
        voiceovers.append({
            "scene": idx + 1,
            "speaker": spk,
            "emotion": emo,
            "path": str(master_wav),
            "start_s": s_a,
            "end_s": s_b,
            "duration": round(max(0.25, s_b - s_a), 3),
        })
    return voiceovers, words, "custom-vo+proportional"


# --------------------------------------------------------------------------------------------
# Scene-wise audio uploads (e.g. .wav/.mp3 exports from Google AI Studio web UI)
# --------------------------------------------------------------------------------------------

SCENE_AUDIO_EXTS = (".wav", ".mp3", ".m4a", ".ogg")
SCENE_AUDIO_PROVIDER = "custom_scene_upload"


def build_scene_audio_normalize_command(src: Path | str, dst: Path | str) -> list[str]:
    """FFmpeg command normalizing an uploaded scene audio file to 48kHz stereo PCM .wav,
    trimming excessive leading/trailing silence down to ~0.05s."""
    return [
        "-i", str(src),
        "-af",
        (
            "silenceremove=start_periods=1:start_duration=0.05:start_silence=0.05:start_threshold=-42dB:"
            "stop_periods=-1:stop_duration=0.05:stop_threshold=-42dB"
        ),
        "-ar", "48000",
        "-ac", "2",
        "-c:a", "pcm_s16le",
        str(dst),
    ]


def _probe_audio_duration(path: Path) -> float:
    try:
        return float(probe(path).get("duration") or 0.0)
    except Exception:
        return 0.0


def _scene_clip_candidates(assets_dir: Path, idx: int) -> list[Path]:
    """Standard per-scene clip slots: line_{idx:03d}.wav, then the legacy scene_{idx:02d}_norm.wav."""
    return [
        assets_dir / f"line_{idx + 1:03d}.wav",
        assets_dir / f"scene_{idx + 1:02d}_norm.wav",
    ]


def rebuild_master_from_scene_clips(
    scenes: list[dict[str, Any]],
    job_dir: Path | str,
    bgm_path: Path | str | None = None,
) -> dict[str, Any]:
    """Rebuild voice_master.wav from the existing per-scene clips in order (standard inter-scene
    gaps), recalculating cumulative per-scene start_s/end_s timings. Scenes without any clip
    audio yet are skipped, so audio can be uploaded scene-by-scene before Layer 2 synthesis.
    """
    job_dir = Path(job_dir)
    assets_dir = job_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    voiceovers: list[dict[str, Any]] = []
    words: list[dict[str, Any]] = []
    parts: list[Path] = []
    gaps: list[float] = []
    cursor = 0.0
    prev_scene: dict[str, Any] | None = None

    for i, sc in enumerate(scenes or []):
        if not isinstance(sc, dict):
            continue
        pick = next((p for p in _scene_clip_candidates(assets_dir, i) if p.is_file()), None)
        if pick is None:
            continue
        dur = _probe_audio_duration(pick)
        if dur <= 0.02:
            continue
        gap = 0.0 if prev_scene is None else _gap_seconds(prev_scene, sc)
        if parts:
            gaps.append(gap)
        start_s = round(cursor + gap, 3)
        end_s = round(start_s + dur, 3)
        speaker = str(sc.get("speaker") or "narrator").strip().lower()
        emotion = str(sc.get("expr") or sc.get("emotion") or "neutral").strip().lower()
        words.extend(_estimate_words(str(sc.get("voiceover") or ""), start_s, max(0.05, dur), speaker=speaker))
        entry: dict[str, Any] = {
            "scene": i + 1,
            "speaker": speaker,
            "canonical_id": canonical_speaker_id(speaker),
            "emotion": emotion,
            "path": str(pick),
            "filename": pick.name,
            "start_s": start_s,
            "end_s": end_s,
            "duration": round(dur, 3),
            "gap_before_s": round(gap, 3),
        }
        if str(sc.get("provider") or "") == SCENE_AUDIO_PROVIDER:
            entry["provider"] = SCENE_AUDIO_PROVIDER
            entry["engine"] = SCENE_AUDIO_PROVIDER
        voiceovers.append(entry)
        parts.append(pick)
        cursor = end_s
        prev_scene = sc

    if not parts:
        raise RuntimeError("No scene audio found yet. Upload audio for at least one scene.")

    master_wav = assets_dir / "voice_master.wav"
    r = run_ffmpeg(build_concat_command(parts, gaps, master_wav))
    if getattr(r, "returncode", 1) != 0 or not master_wav.is_file():
        print(f"[voice] gap stitch failed, retrying without gaps: {str(getattr(r, 'stderr', ''))[:200]}", flush=True)
        run_ffmpeg(build_concat_command(parts, [0.0] * max(0, len(parts) - 1), master_wav))
    if not master_wav.is_file():
        raise RuntimeError("voice_master.wav rebuild failed")

    (job_dir / "words.json").write_text(json.dumps(words, indent=2), encoding="utf-8")
    result: dict[str, Any] = {
        "voiceovers": voiceovers,
        "words": words,
        "duration": round(cursor, 3),
        "master_wav": str(master_wav),
    }
    bgm_mix = mix_bgm_under_voice(master_wav, bgm_path, duration=cursor) if bgm_path else None
    result["bgm_mix_wav"] = str(bgm_mix) if bgm_mix else ""
    result["bgm_ducked"] = bool(bgm_mix)
    return result


def upload_scene_audio(
    scenes: list[dict[str, Any]],
    scene_idx: int,
    job_dir: Path | str,
    raw_path: Path | str,
) -> dict[str, Any]:
    """Normalize one uploaded scene audio file into the scene's standard clip slot
    (line_{n:03d}.wav), update that scene's duration/provider metadata, and rebuild
    voice_master.wav from all available scene clips.

    The scene is marked with provider "custom_scene_upload"; its duration is taken from
    the probed normalized wav.
    """
    scenes = list(scenes or [])
    if scene_idx < 0 or scene_idx >= len(scenes):
        raise ValueError(f"Scene {scene_idx + 1} does not exist (storyboard has {len(scenes)} scenes).")
    job_dir = Path(job_dir)
    assets_dir = job_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    dst = assets_dir / f"line_{scene_idx + 1:03d}.wav"
    r = run_ffmpeg(build_scene_audio_normalize_command(raw_path, dst))
    if getattr(r, "returncode", 1) != 0 or not dst.is_file():
        raise RuntimeError(
            f"FFmpeg scene audio normalization failed: {str(getattr(r, 'stderr', ''))[:250]}"
        )
    dur = _probe_audio_duration(dst)
    if dur <= 0.0:
        raise RuntimeError(f"Normalized scene audio has no duration (probe: {dst}).")
    sc = scenes[scene_idx]
    if not isinstance(sc, dict):
        raise ValueError(f"Scene {scene_idx + 1} is not a storyboard scene.")
    sc["duration"] = round(max(dur, 0.05), 3)
    sc["provider"] = SCENE_AUDIO_PROVIDER
    sc["audio_filename"] = dst.name
    result = rebuild_master_from_scene_clips(scenes, job_dir)
    for vo in result["voiceovers"]:
        if vo.get("scene") == scene_idx + 1:
            vo["provider"] = SCENE_AUDIO_PROVIDER
            vo["engine"] = SCENE_AUDIO_PROVIDER
    return result


def _silence_midpoints(audio_path, span_start, span_end):
    try:
        r = run_ffmpeg([
            "-i", str(audio_path),
            "-af", "silencedetect=noise=-30dB:d=0.12",
            "-f", "null", "-",
        ])
    except Exception:
        return []
    text = (getattr(r, "stderr", "") or "") + (getattr(r, "stdout", "") or "")
    mids = []
    cur_start = None
    for line in text.splitlines():
        ms = re.search(r"silence_start:\s*([0-9.]+)", line)
        if ms:
            cur_start = float(ms.group(1))
            continue
        me = re.search(r"silence_end:\s*([0-9.]+)", line)
        if me and cur_start is not None:
            end = float(me.group(1))
            mid = (cur_start + end) / 2.0
            if span_start - 0.05 <= mid <= span_end + 0.05:
                mids.append(round(mid, 3))
            cur_start = None
    return sorted(set(mids))


def _repair_whisper_scene_timing(voiceovers, tagged_words, scenes, audio_path):
    """Backstop: re-cut a group of scenes whose windows are wildly out of proportion.

    Ownership of words is captured *before* any window is rewritten, the group's cuts are
    kept strictly inside the group span, and a repaired scene that owns no words gets
    estimated captions so a spoken scene can never render blank.
    """
    vos = [dict(v) for v in (voiceovers or [])]
    words = [dict(w) for w in (tagged_words or [])]
    n = len(vos)
    if n < 2:
        return vos, words

    chars = [max(1, len(str((scenes[i] if i < len(scenes) else {}).get("voiceover") or ""))) for i in range(n)]
    total_chars = max(1, sum(chars))
    total_span = max(0.1, float(vos[-1]["end_s"]) - float(vos[0]["start_s"]))
    expected = [total_span * c / total_chars for c in chars]
    actual = [max(0.0, float(v["end_s"]) - float(v["start_s"])) for v in vos]

    flagged = [False] * n
    for i in range(n):
        if actual[i] < max(1.0, 0.50 * expected[i]) or actual[i] > max(5.5, 1.8 * expected[i]):
            flagged[i] = True

    if not any(flagged):
        return vos, words

    # Ownership MUST be captured before any window is rewritten: using post-repair windows
    # reassigned every word to the following scene (Scenes 5-8 lost their words to Scene 4,
    # which is exactly what blacked out 0:19-0:40). Prefer the explicit scene_index tag,
    # fall back to time containment.
    owner: list[int] = []
    for w in words:
        si = w.get("scene_index")
        if si is not None:
            try:
                cand = int(si) - 1
            except (TypeError, ValueError):
                cand = -1
            if 0 <= cand < n:
                owner.append(cand)
                continue
        ws = float(w.get("s", 0.0))
        hit = 0
        for idx in range(n):
            if float(vos[idx]["start_s"]) <= ws < float(vos[idx]["end_s"]):
                hit = idx
                break
            if ws >= float(vos[idx]["start_s"]):
                hit = idx
        owner.append(hit)
    words_by_scene: list[list[dict]] = [[] for _ in range(n)]
    for idx, w in enumerate(words):
        words_by_scene[owner[idx]].append(w)

    groups = []
    i = 0
    while i < n:
        if flagged[i]:
            j = i
            while j + 1 < n and flagged[j + 1]:
                j += 1
            lo = i
            hi = j
            if i > 0 and not flagged[i - 1]:
                lo = i - 1
            if j + 1 < n and not flagged[j + 1]:
                hi = j + 1
            groups.append(list(range(lo, hi + 1)))
            i = j + 1
        else:
            i += 1

    merged = []
    for g in groups:
        if merged and g[0] <= merged[-1][-1] + 1:
            merged[-1] = list(range(min(merged[-1][0], g[0]), max(merged[-1][-1], g[-1]) + 1))
        else:
            merged.append(g)

    repaired_indices: set[int] = set()
    for grp in merged:
        lo, hi = grp[0], grp[-1]
        span_start = float(vos[lo]["start_s"])
        span_end = float(vos[hi]["end_s"])
        if span_end <= span_start:
            span_end = span_start + 0.15 * len(grp)
        mids = _silence_midpoints(audio_path, span_start, span_end)
        grp_total = max(1, sum(chars[k] for k in grp))
        boundaries = [span_start]
        cum = 0
        for k in grp[:-1]:
            cum += chars[k]
            target = span_start + (span_end - span_start) * cum / grp_total
            snap = target
            if mids:
                near = [m for m in mids if abs(m - target) <= 1.5]
                if near:
                    snap = min(near, key=lambda m: abs(m - target))
            boundaries.append(snap)
        boundaries.append(span_end)
        # Keep every boundary strictly inside the group span: the old code pushed each cut
        # +1.0s and then clamped the last one back to span_end, producing zero/negative
        # windows that starved the tail scenes of the group.
        n_bounds = len(boundaries)
        for b in range(1, n_bounds - 1):
            lo_lim = boundaries[b - 1] + 0.10
            hi_lim = span_end - 0.10 * (n_bounds - 1 - b)
            boundaries[b] = min(max(boundaries[b], lo_lim), max(lo_lim, hi_lim))
        boundaries[-1] = span_end
        for pos, k in enumerate(grp):
            vos[k]["start_s"] = round(boundaries[pos], 3)
            vos[k]["end_s"] = round(boundaries[pos + 1], 3)
            vos[k]["duration"] = round(max(0.15, boundaries[pos + 1] - boundaries[pos]), 3)
            repaired_indices.add(k)

    # Rebuild words: redistribute each repaired scene's own words across its new window. A
    # repaired scene that owns no words (unmatched Whisper transcript) still gets estimated
    # captions, so no spoken scene can ever render blank.
    new_words: list[dict] = []
    for idx in range(n):
        owned = words_by_scene[idx]
        scene = scenes[idx] if idx < len(scenes) and isinstance(scenes[idx], dict) else {}
        speaker = str(scene.get("speaker") or "narrator").strip().lower()
        if idx in repaired_indices and owned:
            window_start = float(vos[idx]["start_s"])
            window_end = float(vos[idx]["end_s"])
            span = max(0.1, window_end - window_start)
            wchars = [max(1, len(str(w.get("w") or ""))) for w in owned]
            wtotal = max(1, sum(wchars))
            running = 0
            for w in owned:
                nw = dict(w)
                seg_start = window_start + span * (running / wtotal)
                running += max(1, len(str(nw.get("w") or "")))
                seg_end = window_start + span * (running / wtotal)
                # small inset
                seg_start = min(seg_end - 0.02, seg_start + 0.025)
                seg_end = max(seg_start + 0.02, seg_end - 0.025)
                nw["s"] = round(seg_start, 3)
                nw["e"] = round(seg_end, 3)
                nw["scene_index"] = idx + 1
                nw["speaker"] = speaker
                new_words.append(nw)
        elif idx in repaired_indices and not owned:
            window_start = float(vos[idx]["start_s"])
            window_end = float(vos[idx]["end_s"])
            for w in _estimate_words(
                str(scene.get("voiceover") or ""),
                window_start,
                max(0.2, window_end - window_start),
                speaker=speaker,
            ):
                w["scene_index"] = idx + 1
                new_words.append(w)
        else:
            for w in owned:
                nw = dict(w)
                nw["scene_index"] = idx + 1
                nw["speaker"] = speaker
                new_words.append(nw)

    # preserve original order by scene then time
    new_words.sort(key=lambda w: (w.get("scene_index", 0), float(w.get("s", 0.0))))
    return vos, new_words
