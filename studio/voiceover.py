"""Turns the script's voiceover lines into spoken audio.

Supports free built-in Edge TTS (neural voices + exact word timestamps, no key),
local open-source servers (Voice Studio / Voicebox / Kokoro via OpenAI-compatible
or REST endpoints), as well as ElevenLabs, OpenAI TTS, Azure Speech, or custom.
When a TTS call fails, each line falls back to a silent placeholder of the right
length so the video still assembles cleanly.
"""
import asyncio
import threading
from pathlib import Path

import httpx

from . import ai

DEFAULT_EDGE_VOICES = {
    "en": "en-US-AndrewNeural",
    "ar": "ar-SA-HamedNeural",
    "hi": "hi-IN-MadhurNeural",
    "ur": "ur-PK-AsadNeural",
    "es": "es-ES-AlvaroNeural",
    "fr": "fr-FR-HenriNeural",
    "de": "de-DE-ConradNeural",
    "pt": "pt-BR-AntonioNeural",
    "ja": "ja-JP-KeitaNeural",
    "ko": "ko-KR-InJoonNeural",
    "zh": "zh-CN-YunxiNeural",
}

VOICE_PRESETS = [
    {"id": "en-US-AndrewNeural", "label": "Andrew (US Male · Natural)"},
    {"id": "en-US-AriaNeural", "label": "Aria (US Female · Expressive)"},
    {"id": "en-US-GuyNeural", "label": "Guy (US Male · Narration)"},
    {"id": "en-US-JennyNeural", "label": "Jenny (US Female · Friendly)"},
    {"id": "en-GB-RyanNeural", "label": "Ryan (UK Male)"},
    {"id": "en-GB-SoniaNeural", "label": "Sonia (UK Female)"},
    {"id": "ar-SA-HamedNeural", "label": "Hamed (Arabic Male)"},
    {"id": "hi-IN-MadhurNeural", "label": "Madhur (Hindi Male)"},
    {"id": "ur-PK-AsadNeural", "label": "Asad (Urdu Male)"},
    {"id": "es-ES-AlvaroNeural", "label": "Alvaro (Spanish Male)"},
]


def _headers(key):
    return {"Authorization": f"Bearer {key}"} if key else {}


def tts_ready() -> bool:
    """True when a TTS provider is configured (Edge TTS is always ready)."""
    m = ai.media_current()
    tp = m["tts_provider"]
    if tp in ("edge", "voicestudio", "custom"):
        return bool(tp == "edge" or m["tts_base_url"] or ai.TTS_PROVIDERS[tp][1])
    return bool(tp and m["tts_key"])


def _pick_edge_voice(voice: str, lang: str) -> str:
    if voice and "-" in voice:
        return voice
    short = str(lang or "en").split("-")[0].lower()
    return DEFAULT_EDGE_VOICES.get(short, DEFAULT_EDGE_VOICES["en"])


def generate_voiceover(text, idx, out_dir: Path, lang: str = "en", voice_override: str = "") -> dict:
    """Make one scene's voiceover. Returns {"path": <mp3>, "duration": seconds,
    "words": [{"w","s","e"}, ...]}."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"voice-{idx:02d}.mp3"
    if not text or not text.strip():
        _silent(path, 1.5)
        return {"path": str(path), "duration": 1.5, "words": []}

    m = ai.media_current()
    provider = m["tts_provider"]
    key = m["tts_key"]
    base = m["tts_base_url"] or ai.TTS_PROVIDERS.get(provider, ("", ""))[1]
    voice = voice_override or m["tts_voice"]
    model = m["tts_model"]

    try:
        if provider == "edge":
            return _edge_tts(text, _pick_edge_voice(voice, lang), path)
        if provider in ("voicestudio", "openai", "custom"):
            return _openai_like_tts(text, key, voice, model, base, path, provider)
        if provider == "elevenlabs":
            return _elevenlabs(text, key, voice, model, path)
        if provider == "azure":
            return _azure(text, key, voice, model, base, path)
    except Exception as e:  # noqa: BLE001 - fall back cleanly, never drop a whole video
        print(f"[voiceover] scene {idx} ({provider}) failed ({e}), trying Edge TTS fallback", flush=True)
        if provider != "edge":
            try:
                return _edge_tts(text, _pick_edge_voice("", lang), path)
            except Exception as e2:  # noqa: BLE001
                print(f"[voiceover] scene {idx} Edge TTS fallback failed ({e2})", flush=True)

    dur = max(1.5, len(text.split()) * 0.42)
    _silent(path, dur)
    return {"path": str(path), "duration": dur, "words": []}


def _edge_tts(text: str, voice: str, path: Path) -> dict:
    import edge_tts

    async def _run():
        comm = edge_tts.Communicate(text, voice=voice, boundary="WordBoundary")
        words = []
        audio = bytearray()
        async for ch in comm.stream():
            kind = ch.get("type")
            if kind == "audio":
                audio.extend(ch["data"])
            elif kind == "WordBoundary":
                s = float(ch.get("offset", 0)) / 1e7
                d = float(ch.get("duration", 0)) / 1e7
                w = str(ch.get("text") or "").strip()
                if w:
                    words.append({"w": w, "s": round(s, 3), "e": round(max(s + 0.05, s + d), 3)})
        if not audio:
            raise RuntimeError("Edge TTS returned empty audio")
        path.write_bytes(bytes(audio))
        return words

    words = asyncio.run(_run())
    dur = _mp3_duration(path)
    if dur <= 0.1 and words:
        dur = words[-1]["e"] + 0.25
    return {"path": str(path), "duration": max(1.0, dur), "words": words}


def _elevenlabs(text, key, voice, model, path: Path) -> dict:
    if not key:
        raise RuntimeError("ElevenLabs API key missing")
    vs = voice or "21m00Tcm4TlvDQ83t6gA"
    ms = model or "eleven_multilingual_v2"
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{vs}"
    r = httpx.post(url, headers={**_headers(key), "Content-Type": "application/json"},
                   json={"text": text, "model_id": ms, "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}},
                   timeout=httpx.Timeout(120, connect=10))
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:200]}")
    path.write_bytes(r.content)
    return {"path": str(path), "duration": _mp3_duration(path), "words": []}


def _openai_like_tts(text, key, voice, model, base, path: Path, provider: str) -> dict:
    b = (base or ("http://127.0.0.1:8880/v1" if provider == "voicestudio" else "https://api.openai.com/v1")).rstrip("/")
    vs = voice or ("af_heart" if provider == "voicestudio" else "alloy")
    ms = model or ("kokoro" if provider == "voicestudio" else "tts-1")
    hdrs = {**_headers(key), "Content-Type": "application/json"}
    r = httpx.post(f"{b}/audio/speech", headers=hdrs,
                   json={"input": text, "model": ms, "voice": vs, "response_format": "mp3"},
                   timeout=httpx.Timeout(120, connect=10))
    if r.status_code == 404 and provider == "voicestudio":
        # Some local voice servers (e.g. Voice Studio / Voicebox REST bridges) expose /tts instead of /audio/speech
        root = b[:-3] if b.endswith("/v1") else b
        r = httpx.post(f"{root}/tts", headers=hdrs,
                       json={"text": text, "voice": vs, "model": ms},
                       timeout=httpx.Timeout(120, connect=10))
    if r.status_code != 200 or not r.content:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:200]}")
    path.write_bytes(r.content)
    return {"path": str(path), "duration": _mp3_duration(path), "words": []}


def _azure(text, key, voice, model, base, path: Path) -> dict:
    b = (base or "https://api.azure.com").rstrip("/")
    r = httpx.post(f"{b}/audio/speech", headers={**_headers(key), "Content-Type": "application/json"},
                   json={"input": text, "voice": voice or "alloy", "model": model or "tts-1"},
                   timeout=httpx.Timeout(120, connect=10))
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:200]}")
    path.write_bytes(r.content)
    return {"path": str(path), "duration": _mp3_duration(path), "words": []}


def _silent(path: Path, seconds: float):
    """A silent MP3 of the given length, so a missing voiceover still has a slot."""
    from .media import run
    path.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
         "-t", f"{seconds:.2f}", "-c:a", "libmp3lame", "-q:a", "4", str(path)])


def _mp3_duration(path: Path) -> float:
    from .media import probe
    try:
        return float(probe(path).get("duration") or 0)
    except Exception:
        return max(1.0, len(path.read_bytes()) * 0.00006)


def generate_all(voice_lines, job_dir: Path, on_progress=None, lang: str = "en", voice: str = "") -> list:
    """Make one voiceover per scene line. Returns a list in the same order.

    `on_progress(frac)` is called after each scene.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed
    outs = [None] * len(voice_lines)
    done = [0]
    lock = threading.Lock()

    def one(i, text):
        d = Path(job_dir) / "assets"
        o = generate_voiceover(text, i, d, lang=lang, voice_override=voice)
        with lock:
            done[0] += 1
            if on_progress:
                on_progress(done[0] / max(1, len(voice_lines)))
        return i, o

    workers = max(1, min(4, len(voice_lines)))
    with ThreadPoolExecutor(workers, thread_name_prefix="voiceover") as ex:
        futs = [ex.submit(one, i, t) for i, t in enumerate(voice_lines)]
        for f in as_completed(futs):
            i, o = f.result()
            outs[i] = o
    return outs
