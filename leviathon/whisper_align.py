"""Hybrid Whisper word-level alignment & transcription for Leviathon.

Priority order:
1. Local `faster-whisper` (CTranslate2, offline, 99 languages, accurate word timestamps)
2. Local `sherpa-onnx` (`studio.transcribe`, when a language model is already installed)
3. Cloud Whisper API (`groq` whisper-large-v3-turbo or `openai` whisper-1 via saved AI Pool keys)
"""
import os
import threading
from pathlib import Path

import httpx

_MODEL_LOCK = threading.Lock()
_MODELS: dict[tuple[str, str, str], object] = {}


def _short_lang(lang: str) -> str:
    s = str(lang or "en").strip().lower().split("-")[0]
    return s if len(s) >= 2 else "en"


def _get_whisper_model():
    from faster_whisper import WhisperModel

    size = os.environ.get("LEVIATHON_WHISPER_MODEL", "base").strip() or "base"
    device = os.environ.get("LEVIATHON_WHISPER_DEVICE", "cpu").strip() or "cpu"
    compute = os.environ.get("LEVIATHON_WHISPER_COMPUTE", "int8").strip() or "int8"
    key = (size, device, compute)
    with _MODEL_LOCK:
        mod = _MODELS.get(key)
        if mod is None:
            threads = max(1, min(4, (os.cpu_count() or 4) // 2))
            mod = WhisperModel(size, device=device, compute_type=compute, cpu_threads=threads)
            _MODELS[key] = mod
        return mod


def _decode_16k_float(audio_path: Path):
    """Decode any audio/video file to mono 16 kHz float32 numpy array via ffmpeg + soundfile."""
    import numpy as np
    from studio import media

    wav = audio_path.with_suffix(".fw16k.wav")
    media.extract_audio(audio_path, wav)
    try:
        samples = media.load_audio(wav)
        return samples.astype(np.float32) / 32768.0
    finally:
        wav.unlink(missing_ok=True)


def _faster_whisper_words(audio_path: Path, lang: str = "en") -> list[dict]:
    """Run local faster-whisper with word-level timestamps."""
    model = _get_whisper_model()
    audio_arr = _decode_16k_float(audio_path)
    segments, _info = model.transcribe(
        audio_arr,
        language=_short_lang(lang),
        word_timestamps=True,
        vad_filter=False,
        condition_on_previous_text=False,
    )
    words: list[dict] = []
    for seg in segments:
        seg_words = getattr(seg, "words", None) or []
        if seg_words:
            for w in seg_words:
                txt = str(getattr(w, "word", "") or "").strip()
                if not txt:
                    continue
                s = max(0.0, float(getattr(w, "start", 0.0) or 0.0))
                e = max(s + 0.04, float(getattr(w, "end", s + 0.08) or (s + 0.08)))
                words.append({"w": txt, "s": round(s, 2), "e": round(e, 2)})
        else:
            parts = str(getattr(seg, "text", "") or "").strip().split()
            if parts:
                ss = max(0.0, float(getattr(seg, "start", 0.0) or 0.0))
                se = max(ss + 0.1, float(getattr(seg, "end", ss + 0.4) or (ss + 0.4)))
                step = (se - ss) / len(parts)
                for idx, part in enumerate(parts):
                    words.append({"w": part, "s": round(ss + idx * step, 2), "e": round(ss + (idx + 1) * step, 2)})
    return words


def _sherpa_words(audio_path: Path, lang: str = "en") -> list[dict]:
    """Fallback to local sherpa-onnx if a speech model for `lang` is already downloaded."""
    from studio import media, transcribe

    short = _short_lang(lang)
    if not transcribe.model_ready(short):
        return []
    wav = audio_path.with_suffix(".16k.wav")
    media.extract_audio(audio_path, wav)
    try:
        samples = media.load_audio(wav)
        return transcribe.transcribe(samples, lang=short)
    finally:
        wav.unlink(missing_ok=True)


def _api_whisper_words(audio_path: Path, lang: str = "en") -> list[dict]:
    """Fallback to Groq or OpenAI Whisper REST API using saved AI Pool keys."""
    from . import providers

    pool = [r for r in providers.ai_pool_raw() if r.get("enabled", True) and r.get("key")]
    candidates = []
    for prov, default_url, model in (
        ("groq", "https://api.groq.com/openai/v1", "whisper-large-v3-turbo"),
        ("openai", "https://api.openai.com/v1", "whisper-1"),
    ):
        for entry in pool:
            if entry.get("provider") == prov:
                key = str(entry.get("key") or "").strip()
                if key.startswith(("Fake", "fake", "gsk_Fake", "sk-Fake")):
                    continue
                base = (entry.get("base_url") or default_url).rstrip("/")
                candidates.append((prov, base, key, model))

    if not candidates:
        return []

    short = _short_lang(lang)
    mime = "audio/wav" if audio_path.suffix.lower() == ".wav" else "audio/mpeg"
    raw = audio_path.read_bytes()
    for prov, base, key, model in candidates:
        try:
            r = httpx.post(
                f"{base}/audio/transcriptions",
                headers={"Authorization": f"Bearer {key}"},
                data={
                    "model": model,
                    "language": short,
                    "response_format": "verbose_json",
                    "timestamp_granularities[]": "word",
                },
                files={"file": (audio_path.name, raw, mime)},
                timeout=45,
            )
            if r.status_code != 200:
                continue
            data = r.json()
            out: list[dict] = []
            for w in data.get("words") or []:
                txt = str(w.get("word") or "").strip()
                if not txt:
                    continue
                s = max(0.0, float(w.get("start") or 0.0))
                e = max(s + 0.04, float(w.get("end") or (s + 0.08)))
                out.append({"w": txt, "s": round(s, 2), "e": round(e, 2)})
            if out:
                return out
            for seg in data.get("segments") or []:
                parts = str(seg.get("text") or "").strip().split()
                if not parts:
                    continue
                ss = max(0.0, float(seg.get("start") or 0.0))
                se = max(ss + 0.1, float(seg.get("end") or (ss + 0.4)))
                step = (se - ss) / len(parts)
                for idx, part in enumerate(parts):
                    out.append({"w": part, "s": round(ss + idx * step, 2), "e": round(ss + (idx + 1) * step, 2)})
            if out:
                return out
        except Exception as e:  # noqa: BLE001
            print(f"[leviathon:whisper] API fallback ({prov}) failed ({e})", flush=True)
    return []


def transcribe_words(audio_path: Path, lang: str = "en") -> list[dict]:
    """Return word-level timestamps [{'w', 's', 'e'}, ...] via Hybrid Whisper -> sherpa-onnx -> Cloud API."""
    p = Path(audio_path)
    if not p.is_file():
        return []

    if os.environ.get("LEVIATHON_DISABLE_LOCAL_WHISPER", "0") != "1":
        try:
            words = _faster_whisper_words(p, lang=lang)
            if words:
                return words
        except Exception as e:  # noqa: BLE001
            print(f"[leviathon:whisper] local faster-whisper skipped ({e})", flush=True)

    try:
        words = _sherpa_words(p, lang=lang)
        if words:
            return words
    except Exception as e:  # noqa: BLE001
        print(f"[leviathon:whisper] sherpa-onnx fallback skipped ({e})", flush=True)

    try:
        words = _api_whisper_words(p, lang=lang)
        if words:
            return words
    except Exception as e:  # noqa: BLE001
        print(f"[leviathon:whisper] API fallback skipped ({e})", flush=True)

    return []
