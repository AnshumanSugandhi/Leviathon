"""Voiceover synthesis for Leviathon (Edge TTS free + word-synced, Gemini 3.8 TTS, VoiceStudio, ElevenLabs, OpenAI)."""
import asyncio
import base64
import re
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
    {"id": "en-US-ChristopherNeural", "label": "Christopher (US Male · Punchy)", "sample": "One tiny twist flipped the entire plan upside down in seconds."},
    {"id": "en-US-SteffanNeural", "label": "Steffan (US Male · Deep Story)", "sample": "Nobody stepped inside that vault for forty years, until tonight."},
    {"id": "en-US-JennyNeural", "label": "Jenny (US Female · Friendly)", "sample": "Welcome back! Here are five surprising facts you didn't know yesterday."},
    {"id": "en-GB-RyanNeural", "label": "Ryan (UK Male)", "sample": "Hello, I'm Ryan. Let's uncover the fascinating truth step by step."},
    {"id": "en-GB-SoniaNeural", "label": "Sonia (UK Female)", "sample": "Hi, I'm Sonia. Here is how this incredible story unfolds from start to finish."},
    {"id": "en-IN-PrabhatNeural", "label": "Prabhat (Indian English Male)", "sample": "Wait till the end—this one clever trick fooled everyone on the street!"},
    {"id": "en-IN-NeerjaNeural", "label": "Neerja (Indian English Female)", "sample": "Here is the untold story behind what happened next."},
    {"id": "hi-IN-MadhurNeural", "label": "Madhur (Hindi Male)", "sample": "नमस्ते दोस्तों! आइए जानते हैं इस दिलचस्प कहानी का पूरा सच।"},
    {"id": "hi-IN-SwaraNeural", "label": "Swara (Hindi Female)", "sample": "नमस्ते! आज की यह कहानी आपको सोचने पर मजबूर कर देगी।"},
    {"id": "ar-SA-HamedNeural", "label": "Hamed (Arabic Male)", "sample": "مرحباً بكم! دعونا نستكشف هذه القصة المذهلة معاً."},
    {"id": "ur-PK-AsadNeural", "label": "Asad (Urdu Male)", "sample": "السلام علیکم! آئیے آج اس حیرت انگیز کہانی کو جانتے ہیں۔"},
    {"id": "es-ES-AlvaroNeural", "label": "Alvaro (Spanish Male)", "sample": "¡Hola! Soy Álvaro y hoy te contaré una historia increíble."},
]

VOICE_STYLES = [
    {"id": "conversational", "label": "Natural & Balanced", "desc": "Clean default pacing and natural intonation", "rate": "+0%", "pitch": "+0Hz", "prompt": "clear, warm conversational narration"},
    {"id": "storyteller", "label": "Storyteller (Dramatic)", "desc": "Gripping narrative cadence like animated story Shorts", "rate": "-4%", "pitch": "-3Hz", "prompt": "gripping, dramatic storyteller voice with clear pauses and emphasis"},
    {"id": "hype_shorts", "label": "Hype & Fast Shorts", "desc": "Snappy +15% pace engineered for high retention", "rate": "+15%", "pitch": "+3Hz", "prompt": "fast-paced, energetic, punchy viral Shorts delivery"},
    {"id": "documentary", "label": "Deep Documentary", "desc": "Calm, slower authoritative voice for deep dives", "rate": "-8%", "pitch": "-7Hz", "prompt": "calm, deep, authoritative documentary narrator"},
    {"id": "suspense", "label": "Mystery & Suspense", "desc": "Slower, low-pitched intriguing midnight tone", "rate": "-10%", "pitch": "-5Hz", "prompt": "low, suspenseful, mysterious intrigue voice"},
    {"id": "comic", "label": "Witty / Animated Cartoon", "desc": "Lively, upbeat expressive character tone", "rate": "+8%", "pitch": "+6Hz", "prompt": "lively, witty, upbeat cartoon storytelling voice"},
]
_STYLE_MAP = {s["id"]: s for s in VOICE_STYLES}

SAMPLES_DIR = Path(__file__).resolve().parent / "assets" / "voice_samples"


def voice_style_spec(style_id: str) -> dict:
    return _STYLE_MAP.get(str(style_id or "").strip().lower(), VOICE_STYLES[0])


def get_voice_sample(voice_id: str, cache_dir: Path | None = None, lang: str = "en",
                     voice_style: str = "", tts_provider: str = "") -> Path:
    """Return path to pre-downloaded (or freshly cached) sample MP3 for voice + delivery style."""
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    tp = str(tts_provider or "").strip().lower()
    st = voice_style_spec(voice_style)
    out_dir = Path(cache_dir) if cache_dir else SAMPLES_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    is_edge = bool(voice_id and "-" in str(voice_id) and str(voice_id).endswith("Neural"))
    if tp == "voicestudio" or (tp == "" and providers.current().get("tts_provider") == "voicestudio" and not is_edge and voice_id not in ("", "auto")):
        vid = "demo0001" if (not voice_id or voice_id == "auto") else str(voice_id).strip()
        suffix = f"--{st['id']}" if st["id"] != "conversational" else ""
        cached = out_dir / f"sample-vs-{vid}{suffix}.mp3"
        if cached.is_file() and cached.stat().st_size > 512:
            return cached
        sample_txt = (
            "नमस्ते! आइए इस कहानी को एक दमदार आवाज़ में सुनते हैं।"
            if str(lang or "").startswith("hi")
            else "Hey there! This is how my VoiceStudio voice sounds on your next story."
        )
        try:
            _openai_like_tts(sample_txt, "", vid, "tts-1", "", cached, "voicestudio", lang=lang, voice_style=voice_style)
            return cached
        except Exception:  # noqa: BLE001 - fall back to Edge sample if VoiceStudio isn't reachable
            pass

    vid = _pick_edge_voice("", lang) if (not voice_id or voice_id == "auto") else str(voice_id).strip()
    if st["id"] == "conversational":
        bundled = SAMPLES_DIR / f"{vid}.mp3"
        if bundled.is_file() and bundled.stat().st_size > 512:
            return bundled
    suffix = f"--{st['id']}" if st["id"] != "conversational" else ""
    cached = out_dir / f"sample-{vid}{suffix}.mp3"
    if cached.is_file() and cached.stat().st_size > 512:
        return cached
    preset = next((v for v in VOICE_PRESETS if v["id"] == vid), None)
    sample_txt = preset["sample"] if preset else "Hi there! This is a quick sample of how my voice sounds in your video."
    _edge_tts(sample_txt, vid, cached, rate=st["rate"], pitch=st["pitch"])
    return cached


def _pick_edge_voice(voice: str, lang: str) -> str:
    if voice and "-" in voice:
        return voice
    short = str(lang or "en").split("-")[0].lower()
    return DEFAULT_EDGE_VOICES.get(short, DEFAULT_EDGE_VOICES["en"])


_vs_eng_cache = {"at": 0.0, "base": "", "active": ""}


def _voicestudio_active_backend(base: str) -> str:
    import time
    b = (base or "http://127.0.0.1:3900/v1").rstrip("/")
    root = b[:-3] if b.endswith("/v1") else b
    now = time.time()
    if _vs_eng_cache["base"] == root and _vs_eng_cache["active"] and now - _vs_eng_cache["at"] < 30:
        return _vs_eng_cache["active"]
    try:
        r = httpx.get(f"{root}/engines/tts", timeout=httpx.Timeout(1.5, connect=0.4))
        if r.status_code == 200:
            act = str(r.json().get("active") or "").strip().lower()
            _vs_eng_cache.update(at=now, base=root, active=act)
            return act
    except Exception:  # noqa: BLE001
        pass
    return ""


def generate_voiceover(text: str, idx: int, out_dir: Path, lang: str = "en",
                       voice_override: str = "", tts_override: str = "", model_override: str = "",
                       voice_style: str = "") -> dict:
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
    st = voice_style_spec(voice_style)

    short_lang = str(lang or "en").split("-")[0].lower()
    if tp == "voicestudio" and short_lang not in ("", "en") and _voicestudio_active_backend(base) == "kittentts":
        tp = "edge"

    try:
        if tp == "edge":
            return _edge_tts(text, _pick_edge_voice(voice, lang), path, rate=st["rate"], pitch=st["pitch"])
        if tp == "gemini_tts":
            return _gemini_tts(text, key, voice, model, path, style_prompt=st["prompt"])
        if tp in ("voicestudio", "openai", "custom"):
            return _openai_like_tts(text, key, voice, model, base, path, tp, lang=lang, voice_style=voice_style)
        if tp == "elevenlabs":
            return _elevenlabs(text, key, voice, model, path)
        if tp == "azure":
            return _azure(text, key, voice, model, base, path)
    except Exception as e:  # noqa: BLE001
        print(f"[leviathon:voiceover] scene {idx} ({tp}) failed ({e}), falling back to Edge TTS", flush=True)
        if tp != "edge":
            try:
                return _edge_tts(text, _pick_edge_voice("", lang), path, rate=st["rate"], pitch=st["pitch"])
            except Exception as e2:  # noqa: BLE001
                print(f"[leviathon:voiceover] scene {idx} Edge TTS fallback failed ({e2})", flush=True)

    dur = max(1.5, len(text.split()) * 0.42)
    silent(path, dur)
    return {"path": str(path), "duration": dur, "words": []}


def _edge_tts(text: str, voice: str, path: Path, rate: str = "+0%", pitch: str = "+0Hz") -> dict:
    import edge_tts

    async def _run():
        comm = edge_tts.Communicate(text, voice=voice, rate=rate or "+0%", pitch=pitch or "+0Hz", boundary="WordBoundary")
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


def _gemini_tts(text: str, key: str, voice: str, model: str, path: Path, style_prompt: str = "") -> dict:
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
                "annotations": [{"type": "speech_metadata", "style": style_prompt or "clear, engaging narration"}],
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


_VS_SPEEDS = {
    "conversational": 1.0,
    "storyteller": 0.96,
    "hype_shorts": 1.12,
    "documentary": 0.92,
    "suspense": 0.90,
    "comic": 1.06,
}


def _openai_like_tts(text: str, key: str, voice: str, model: str, base: str, path: Path, tp: str,
                     lang: str = "en", voice_style: str = "") -> dict:
    b = (base or ("http://127.0.0.1:3900/v1" if tp == "voicestudio" else "https://api.openai.com/v1")).rstrip("/")
    vs = voice or ("demo0001" if tp == "voicestudio" else "alloy")
    ms = model or ("tts-1" if tp == "voicestudio" else "tts-1")
    hdrs = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"} if key else {"Content-Type": "application/json"}
    payload = {"input": text, "model": ms, "voice": vs, "response_format": "mp3"}
    if tp == "voicestudio":
        st = voice_style_spec(voice_style)
        payload["speed"] = _VS_SPEEDS.get(st["id"], 1.0)
        if st.get("prompt"):
            payload["instructions"] = st["prompt"]
        if lang:
            payload["language"] = str(lang).split("-")[0].lower()
    r = httpx.post(f"{b}/audio/speech", headers=hdrs, json=payload, timeout=180)
    if r.status_code == 404 and tp == "voicestudio":
        root = b[:-3] if b.endswith("/v1") else b
        r = httpx.post(f"{root}/tts", headers=hdrs, json={"text": text, "voice": vs, "model": ms}, timeout=180)
    if r.status_code != 200 or not r.content:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:200]}")
    path.write_bytes(r.content)
    return {"path": str(path), "duration": _audio_duration(path), "words": []}


def _elevenlabs(text: str, key: str, voice: str, model: str, path: Path) -> dict:
    if not key:
        raise RuntimeError("ElevenLabs API key missing")
    vs = voice or "21m00Tcm4TlvDQ83t6gA"
    ms = model or "eleven_multilingual_v2"
    # Support comma- or newline-separated backup keys for quota/auth failover.
    keys = [k.strip() for k in re.split(r"[,\n]+", str(key)) if k.strip()]
    if not keys:
        raise RuntimeError("ElevenLabs API key missing")
    last_err = ""
    for k in keys:
        try:
            r = httpx.post(f"https://api.elevenlabs.io/v1/text-to-speech/{vs}",
                           headers={"xi-api-key": k, "Content-Type": "application/json"},
                           json={"text": text, "model_id": ms, "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}},
                           timeout=120)
        except Exception as e:
            last_err = str(e)
            continue
        if r.status_code == 200 and r.content:
            path.write_bytes(r.content)
            return {"path": str(path), "duration": _audio_duration(path), "words": []}
        # Roll over to the next key only on exhausted credits / quota / auth failures.
        body = (r.text or "").lower()
        if r.status_code in (401, 402, 429) or any(w in body for w in ("quota", "credit", "insufficient")):
            last_err = f"HTTP {r.status_code} {r.text[:120]}"
            continue
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:200]}")
    raise RuntimeError(f"All ElevenLabs keys failed ({last_err})")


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
                 voice: str = "", tts_provider: str = "", tts_model: str = "", voice_style: str = "",
                 per_scene_voices: list[str] | None = None,
                 per_scene_providers: list[str] | None = None) -> list:
    from concurrent.futures import ThreadPoolExecutor, as_completed
    outs = [None] * len(voice_lines)
    done = [0]
    lock = threading.Lock()

    def one(i, text):
        o = generate_voiceover(text, i, Path(job_dir) / "assets", lang=lang,
                               voice_override=(per_scene_voices[i] if per_scene_voices and i < len(per_scene_voices) else voice),
                               tts_override=(per_scene_providers[i] if per_scene_providers and i < len(per_scene_providers) else tts_provider),
                               model_override=tts_model, voice_style=voice_style)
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
