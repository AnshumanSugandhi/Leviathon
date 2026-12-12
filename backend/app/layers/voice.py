"""Layer 2: Per-sentence multi-character voiceover (Cast Studio voices -> ElevenLabs/Sarvam -> Edge-TTS)
with FFmpeg silence-trim/loudness polish, tight speaker gaps, exact per-line timestamps, and BGM ducking.
Custom VO uploads are aligned with Groq Whisper word timestamps."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import os
import re
import shutil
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
        spec_input: dict[str, Any] = {"canonical_id": canon}
        if explicit_vid:
            spec_input["voice_name"] = explicit_vid
        elif roster_vid:
            spec_input["voice_name"] = roster_vid
        elif channel_vid:
            spec_input["voice_name"] = channel_vid
        if isinstance(explicit_entry, dict):
            for pk in ("voice_name", "style_prompt"):
                if str(explicit_entry.get(pk) or "").strip():
                    spec_input[pk] = str(explicit_entry[pk]).strip()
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


def _google_ai_studio_tts(
    text: str,
    voice_name: str,
    out_wav: Path,
    channel_id: str | None = None,
    style_prompt: str = "",
    model: str | None = None,
) -> tuple[bool, str | None]:
    """Synthesize via Google AI Studio (Gemini TTS) with multi-key failover.

    Returns ``(ok, reason)`` where ``reason`` is None on success or a short
    failure reason (``http_<status>``, ``network:<exc>``, ``no_keys``,
    ``empty_input``) otherwise.
    """
    text = prepare_tts_text(text)
    voice_name = str(voice_name or "").strip()
    if not text or not voice_name:
        print(f"[voice] google_ai_studio skipped reason=empty_input text={text[:40]!r} voice={voice_name!r}", flush=True)
        return False, "empty_input"
    keys = tts_providers.google_ai_studio_keys(channel_id)
    if not keys:
        print(f"[voice] google_ai_studio failed reason=no_keys voice={voice_name}", flush=True)
        return False, "no_keys"
    model_name = tts_providers.google_ai_studio_model(model)
    url = tts_providers.google_ai_studio_tts_url(model_name)
    last_reason = "unknown"
    for api_key in keys:
        try:
            r = httpx.post(
                url,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=tts_providers.build_google_ai_studio_request(
                    text, voice_name, model=model_name, style_prompt=style_prompt,
                ),
                timeout=60,
            )
        except Exception as exc:
            last_reason = f"network:{type(exc).__name__}"
            print(
                f"[voice] google_ai_studio failed voice={voice_name} key=***{str(api_key)[-4:]} error={exc}",
                flush=True,
            )
            continue
        if r.status_code != 200:
            last_reason = f"http_{r.status_code}"
            print(
                f"[voice] google_ai_studio failed voice={voice_name} key=***{str(api_key)[-4:]} "
                f"status={r.status_code} body={str(r.text)[:300]!r}",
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
            print(f"[voice] google_ai_studio failed voice={voice_name} reason=no_audio", flush=True)
            continue
        out_wav = Path(out_wav)
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        out_wav.write_bytes(audio)
        return True, None
    return False, last_reason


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
    mode = str(tts_engine or "auto").strip().lower()
    if mode in ("edge", "edge-tts"):
        mode = "edge"
    elif mode in ("google", "googleai", "google_ai_studio", "gemini", "gemini_tts"):
        mode = "google_ai_studio"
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
        voice_name = str(resolved.get("voice_name") or tts_providers.default_google_voice(canonical_id=canon)).strip()
        style_prompt = str(resolved.get("style_prompt") or "").strip()
        succeeded, reason = _google_ai_studio_tts(
            text, voice_name, raw_path, channel_id=channel_id, style_prompt=style_prompt,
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

    metas: list[tuple[str, dict[str, Any]]] = []
    total = max(1, len(scenes or []))
    for i, sc in enumerate(scenes or []):
        _path, _spk, _emo, engine, meta = _tts_one_line(
            sc, i, assets_dir, lang=lang, tts_engine=tts_engine, channel_id=channel_id,
            cast_voices=cast_voices, cast_roster=roster, use_cache=use_cache,
        )
        metas.append((engine, meta))
        if on_progress:
            on_progress((i + 1) / total)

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
    return re.sub(r"[^a-z0-9]+", "", str(tok or "").lower())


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
    """Map Whisper word timestamps onto Layer 1 Roman Hinglish scenes and tag speakers."""
    scene_tokens: list[list[str]] = [
        re.findall(r"[^\s]+", str(sc.get("voiceover") or ""))
        for sc in scenes
    ]
    flat_script: list[str] = []
    scene_token_ranges: list[tuple[int, int]] = []
    for toks in scene_tokens:
        start_i = len(flat_script)
        eff = toks if toks else [""]
        flat_script.extend(_norm_tok(t) for t in eff)
        scene_token_ranges.append((start_i, start_i + len(eff)))

    flat_whisper = [_norm_tok(w["w"]) for w in raw_words]
    n_script = len(flat_script)
    n_wh = len(raw_words)

    anchors = _align_anchor_indices(flat_script, flat_whisper)
    covered_s = raw_words[-1]["e"] if raw_words else 0.0
    print(
        f"[voice] whisper matched {len(anchors)}/{len(flat_script)} anchors across {len(raw_words)} words "
        f"(covered up to {covered_s:.1f}s / {total_dur:.1f}s)",
        flush=True,
    )
    # Build piecewise-linear script_idx -> whisper_idx map pinned at anchors and endpoints.
    knots: list[tuple[int, int]] = [(0, 0)]
    for si, wi in anchors:
        if si > knots[-1][0] and wi > knots[-1][1]:
            knots.append((si, wi))
    if knots[-1] != (n_script, n_wh):
        knots.append((n_script, n_wh))

    def _script_to_whisper_idx(s_pos: int) -> int:
        if s_pos <= 0:
            return 0
        if s_pos >= n_script:
            return n_wh
        for k in range(len(knots) - 1):
            s0, w0 = knots[k]
            s1, w1 = knots[k + 1]
            if s0 <= s_pos <= s1:
                if s1 == s0:
                    return w0
                ratio = (s_pos - s0) / (s1 - s0)
                return max(0, min(n_wh, int(round(w0 + ratio * (w1 - w0)))))
        return n_wh

    voiceovers: list[dict[str, Any]] = []
    tagged_words: list[dict[str, Any]] = []
    prev_end_s = 0.0
    prev_last_word_e = 0.0
    has_prev_words = False

    for idx, sc in enumerate(scenes):
        spk = str(sc.get("speaker") or "narrator").strip().lower()
        emo = str(sc.get("expr") or sc.get("emotion") or "neutral").strip().lower()
        toks = scene_tokens[idx]
        s_start_tok, s_end_tok = scene_token_ranges[idx]

        w_start = _script_to_whisper_idx(s_start_tok)
        w_end = n_wh if idx == len(scenes) - 1 else _script_to_whisper_idx(s_end_tok)
        if w_end <= w_start and w_start < n_wh:
            w_end = min(n_wh, w_start + 1)

        slice_w = raw_words[w_start:w_end]
        if slice_w:
            curr_first_s = float(slice_w[0]["s"])
            curr_last_e = float(slice_w[-1]["e"])

            if idx == 0:
                sc_start = 0.0
            else:
                if has_prev_words and voiceovers:
                    # Midpoint between previous spoken word end and current spoken word start avoids dead gaps.
                    raw_mid = (prev_last_word_e + curr_first_s) / 2.0
                    prev_vo = voiceovers[-1]
                    min_mid = float(prev_vo["start_s"]) + 0.12
                    mid = round(max(min_mid, min(curr_last_e, raw_mid)), 3)
                    prev_vo["end_s"] = mid
                    prev_vo["duration"] = round(max(0.15, mid - float(prev_vo["start_s"])), 3)
                    prev_end_s = mid
                sc_start = prev_end_s

            sc_end = max(sc_start + 0.12, curr_last_e)
            if idx == len(scenes) - 1:
                sc_end = max(sc_end, total_dur)
            prev_end_s = round(sc_end, 3)
            prev_last_word_e = curr_last_e
            has_prev_words = True

            k_toks = len(toks)
            m_wh = len(slice_w)
            slice_lo = curr_first_s
            slice_hi = max(slice_lo + 0.04, curr_last_e)
            if k_toks > 0:
                if k_toks == m_wh:
                    for j, tok in enumerate(toks):
                        ws = round(float(slice_w[j]["s"]), 3)
                        we = round(max(ws + 0.04, float(slice_w[j]["e"])), 3)
                        tagged_words.append({"w": tok, "s": ws, "e": we, "speaker": spk})
                else:
                    # Distribute Roman script words cleanly clamped strictly within [slice_lo .. slice_hi].
                    for j, tok in enumerate(toks):
                        u0 = (j / k_toks) * m_wh
                        u1 = ((j + 1) / k_toks) * m_wh
                        i0 = min(m_wh - 1, int(u0))
                        i1 = min(m_wh - 1, max(i0, int(u1 - 1e-6)))
                        seg_a = float(slice_w[i0]["s"])
                        seg_b = float(slice_w[i1]["e"])
                        frac0 = u0 - i0 if i0 == i1 else 0.0
                        frac1 = min(1.0, u1 - i1) if i0 == i1 else 1.0
                        span = max(0.02, seg_b - seg_a)
                        ws = max(slice_lo, min(slice_hi - 0.02, seg_a + frac0 * span))
                        we = max(ws + 0.02, min(slice_hi, seg_a + frac1 * span))
                        tagged_words.append({"w": tok, "s": round(ws, 3), "e": round(we, 3), "speaker": spk})
        else:
            sc_start = 0.0 if idx == 0 else prev_end_s
            sc_end = total_dur if idx == len(scenes) - 1 else min(total_dur, round(sc_start + 1.0, 3))
            prev_end_s = round(sc_end, 3)
            has_prev_words = False
            tagged_words.extend(
                _estimate_words(str(sc.get("voiceover") or ""), sc_start, max(0.25, sc_end - sc_start), speaker=spk)
            )

        voiceovers.append({
            "scene": idx + 1,
            "speaker": spk,
            "emotion": emo,
            "path": str(audio_path),
            "start_s": round(sc_start, 3),
            "end_s": round(sc_end, 3),
            "duration": round(max(0.15, sc_end - sc_start), 3),
        })

    return voiceovers, tagged_words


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
            if raw_words and raw_words[-1]["e"] < total_dur - 3.0:
                last_end = raw_words[-1]["e"]
                cur_s = max(0.0, last_end - 0.35)
                c_idx = 0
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
