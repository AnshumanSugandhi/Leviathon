"""Voiceover synthesis for Leviathon (Edge TTS free + word-synced, Gemini 3.8 TTS, VoiceStudio, ElevenLabs, OpenAI)."""
import asyncio
import base64
import threading
from pathlib import Path

import httpx

from studio.media import probe, run

from . import providers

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
}

VOICE_PRESETS = [
    {"id": "en-US-AndrewNeural", "label": "Andrew (US Male · Natural)", "sample": "Hey there! I'm Andrew, ready to narrate your next viral story."},
    {"id": "en-US-AriaNeural", "label": "Aria (US Female · Expressive)", "sample": "Hi, I'm Aria! Wait until you hear what happens in the next sixty seconds."},
    {"id": "en-US-GuyNeural", "label": "Guy (US Male · Narration)", "sample": "Most people never notice this hidden detail until it's too late."},
    {"id": "en-US-JennyNeural", "label": "Jenny (US Female · Friendly)", "sample": "Welcome back! Here are five surprising facts you didn't know yesterday."},
    {"id": "en-GB-RyanNeural", "label": "Ryan (UK Male)", "sample": "Hello, I'm Ryan. Let's uncover the fascinating truth step by step."},
    {"id": "en-GB-SoniaNeural", "label": "Sonia (UK Female)", "sample": "Hi, I'm Sonia. Here is how this incredible story unfolds from start to finish."},
    {"id": "ar-SA-HamedNeural", "label": "Hamed (Arabic Male)", "sample": "مرحباً بكم! دعونا نستكشف هذه القصة المذهلة معاً."},
    {"id": "hi-IN-MadhurNeural", "label": "Madhur (Hindi Male)", "sample": "नमस्ते दोस्तों! आइए जानते हैं इस दिलचस्प कहानी का पूरा सच।"},
    {"id": "ur-PK-AsadNeural", "label": "Asad (Urdu Male)", "sample": "السلام علیکم! آئیے آج اس حیرت انگیز کہانی کو جانتے ہیں۔"},
    {"id": "es-ES-AlvaroNeural", "label": "Alvaro (Spanish Male)", "sample": "¡Hola! Soy Álvaro y hoy te contaré una historia increíble."},
]

SAMPLES_DIR = Path(__file__).resolve().parent / "assets" / "voice_samples"


def get_voice_sample(voice_id: str, cache_dir: Path | None = None, lang: str = "en") -> Path:
    """Return path to pre-downloaded (or freshly cached) sample MP3 for voice selection."""
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    vid = _pick_edge_voice("", lang) if (not voice_id or voice_id == "auto") else str(voice_id).strip()
    bundled = SAMPLES_DIR / f"{vid}.mp3"
    if bundled.is_file() and bundled.stat().st_size > 512:
        return bundled
    out_dir = Path(cache_dir) if cache_dir else SAMPLES_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    cached = out_dir / f"sample-{vid}.mp3"
    if cached.is_file() and cached.stat().st_size > 512:
        return cached
    preset = next((v for v in VOICE_PRESETS if v["id"] == vid), None)
    sample_txt = preset["sample"] if preset else "Hi there! This is a quick sample of how my voice sounds in your video."
    _edge_tts(sample_txt, vid, cached)
    return cached


def _pick_edge_voice(voice: str, lang: str) -> str:
    if voice and "-" in voice:
        return voice
    short = str(lang or "en").split("-")[0].lower()
    return DEFAULT_EDGE_VOICES.get(short, DEFAULT_EDGE_VOICES["en"])


def generate_voiceover(text: str, idx: int, out_dir: Path, lang: str = "en",
                       voice_override: str = "", tts_override: str = "", model_override: str = "") -> dict:
    """Synthesize one scene's voiceover line and return {path, duration, words}."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"voice-{idx:02d}.mp3"
    if not text or not text.strip():
        silent(path, 1.5)
        return {"path": str(path), "duration": 1.5, "words": []}

    m = providers.current()
    tp = tts_override if tts_override and tts_override in providers.TTS_PROVIDERS else m["tts_provider"]
    key = m["tts_key"]
    base = m["tts_base_url"] or providers.TTS_PROVIDERS.get(tp, ("", ""))[1]
    voice = voice_override or m["tts_voice"]
    model = model_override or m["tts_model"]

    try:
        if tp == "edge":
            return _edge_tts(text, _pick_edge_voice(voice, lang), path)
        if tp == "gemini_tts":
            return _gemini_tts(text, key, voice, model, path)
        if tp in ("voicestudio", "openai", "custom"):
            return _openai_like_tts(text, key, voice, model, base, path, tp)
        if tp == "elevenlabs":
            return _elevenlabs(text, key, voice, model, path)
        if tp == "azure":
            return _azure(text, key, voice, model, base, path)
    except Exception as e:  # noqa: BLE001
        print(f"[leviathon:voiceover] scene {idx} ({tp}) failed ({e}), falling back to Edge TTS", flush=True)
        if tp != "edge":
            try:
                return _edge_tts(text, _pick_edge_voice("", lang), path)
            except Exception as e2:  # noqa: BLE001
                print(f"[leviathon:voiceover] scene {idx} Edge TTS fallback failed ({e2})", flush=True)

    dur = max(1.5, len(text.split()) * 0.42)
    silent(path, dur)
    return {"path": str(path), "duration": dur, "words": []}


def _edge_tts(text: str, voice: str, path: Path) -> dict:
    import edge_tts

    async def _run():
        comm = edge_tts.Communicate(text, voice=voice, boundary="WordBoundary")
        words, audio = [], bytearray()
        async for ch in comm.stream():
            if ch.get("type") == "audio":
                audio.extend(ch["data"])
            elif ch.get("type") == "WordBoundary":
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
    dur = _audio_duration(path)
    if dur <= 0.1 and words:
        dur = words[-1]["e"] + 0.25
    return {"path": str(path), "duration": max(1.0, dur), "words": words}


def _gemini_tts(text: str, key: str, voice: str, model: str, path: Path) -> dict:
    """Synthesize spoken audio using Gemini 3.8 Flash TTS via Interactions API (v1beta)."""
    from google import genai
    gkey = providers.gemini_key(key)
    if not gkey:
        raise RuntimeError("Gemini API key missing for Gemini TTS.")
    client = genai.Client(api_key=gkey, http_options={"api_version": "v1beta", "timeout": 30_000, "retry_options": {"attempts": 1}})
    interaction = client.interactions.create(
        model=model or "gemini-3.8-flash-tts",
        input=[{
            "type": "user_input",
            "content": [{
                "type": "text",
                "text": text,
                "annotations": [{"type": "speech_metadata", "style": "clear, engaging narration"}],
            }],
        }],
        response_format={"type": "audio"},
        generation_config={"speech_config": [{"voice": voice or "Kore"}]},
    )
    out_audio = getattr(interaction, "output_audio", None)
    if not out_audio or not getattr(out_audio, "data", None):
        raise RuntimeError("Gemini TTS returned empty audio")
    wav = path.with_suffix(".wav")
    wav.write_bytes(base64.b64decode(out_audio.data))
    run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-c:a", "libmp3lame", "-q:a", "3", str(path)])
    wav.unlink(missing_ok=True)
    return {"path": str(path), "duration": _audio_duration(path), "words": []}


def _openai_like_tts(text: str, key: str, voice: str, model: str, base: str, path: Path, tp: str) -> dict:
    b = (base or ("http://127.0.0.1:8880/v1" if tp == "voicestudio" else "https://api.openai.com/v1")).rstrip("/")
    vs = voice or ("af_heart" if tp == "voicestudio" else "alloy")
    ms = model or ("kokoro" if tp == "voicestudio" else "tts-1")
    hdrs = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"} if key else {"Content-Type": "application/json"}
    r = httpx.post(f"{b}/audio/speech", headers=hdrs,
                   json={"input": text, "model": ms, "voice": vs, "response_format": "mp3"}, timeout=120)
    if r.status_code == 404 and tp == "voicestudio":
        root = b[:-3] if b.endswith("/v1") else b
        r = httpx.post(f"{root}/tts", headers=hdrs, json={"text": text, "voice": vs, "model": ms}, timeout=120)
    if r.status_code != 200 or not r.content:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:200]}")
    path.write_bytes(r.content)
    return {"path": str(path), "duration": _audio_duration(path), "words": []}


def _elevenlabs(text: str, key: str, voice: str, model: str, path: Path) -> dict:
    if not key:
        raise RuntimeError("ElevenLabs API key missing")
    vs = voice or "21m00Tcm4TlvDQ83t6gA"
    ms = model or "eleven_multilingual_v2"
    r = httpx.post(f"https://api.elevenlabs.io/v1/text-to-speech/{vs}",
                   headers={"xi-api-key": key, "Content-Type": "application/json"},
                   json={"text": text, "model_id": ms, "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}},
                   timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:200]}")
    path.write_bytes(r.content)
    return {"path": str(path), "duration": _audio_duration(path), "words": []}


def _azure(text: str, key: str, voice: str, model: str, base: str, path: Path) -> dict:
    b = (base or "https://api.azure.com").rstrip("/")
    r = httpx.post(f"{b}/audio/speech",
                   headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                   json={"input": text, "voice": voice or "alloy", "model": model or "tts-1"}, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:200]}")
    path.write_bytes(r.content)
    return {"path": str(path), "duration": _audio_duration(path), "words": []}


def silent(path: Path, seconds: float):
    path.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
         "-t", f"{seconds:.2f}", "-c:a", "libmp3lame", "-q:a", "4", str(path)])


def _audio_duration(path: Path) -> float:
    try:
        out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                   "-of", "default=noprint_wrappers=1:nokey=1", str(path)])
        dur = float((out or "").strip() or 0)
        if dur > 0:
            return dur
    except Exception:
        pass
    try:
        return float(probe(path).get("duration") or 0)
    except Exception:
        return max(1.0, len(path.read_bytes()) * 0.00006)


def generate_all(voice_lines: list, job_dir: Path, on_progress=None, lang: str = "en",
                 voice: str = "", tts_provider: str = "", tts_model: str = "") -> list:
    from concurrent.futures import ThreadPoolExecutor, as_completed
    outs = [None] * len(voice_lines)
    done = [0]
    lock = threading.Lock()

    def one(i, text):
        o = generate_voiceover(text, i, Path(job_dir) / "assets", lang=lang,
                               voice_override=voice, tts_override=tts_provider, model_override=tts_model)
        with lock:
            done[0] += 1
            if on_progress:
                on_progress(done[0] / max(1, len(voice_lines)))
        return i, o

    workers = max(1, min(4, len(voice_lines)))
    with ThreadPoolExecutor(workers, thread_name_prefix="lev-vo") as ex:
        futs = [ex.submit(one, i, t) for i, t in enumerate(voice_lines)]
        for f in as_completed(futs):
            i, o = f.result()
            outs[i] = o
    return outs
