"""Layer 2: Multi-Cast Voiceover Synthesis (Colab Free GPU XTTS-v2/Indic-Parler-TTS -> ElevenLabs -> Edge-TTS) + Word Timing."""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any, Callable

import httpx

from ..core.config import get_worker_url, settings
from ..core.media import probe, run_ffmpeg
from ..engines import worker_client

DEFAULT_CAST_VOICES = {
    "narrator": "evQzTzga6HvqLviqWOo6",
    "bunty": "ibbx9zDYGvLgtYzRbqqG",
    "boss": "FmBhnvP58BK0vz65OOj7",
    "female": "m8xuPUrPnV7Qel198nAA",
}


def _elevenlabs_tts(text: str, voice_id: str, out_mp3: Path) -> bool:
    if not settings.elevenlabs_api_key or not voice_id:
        return False
    r = httpx.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
        headers={"xi-api-key": settings.elevenlabs_api_key, "Content-Type": "application/json"},
        json={
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {"stability": 0.45, "similarity_boost": 0.78},
        },
        timeout=60,
    )
    if r.status_code == 200 and len(r.content) > 500:
        out_mp3.write_bytes(r.content)
        return True
    return False


def _edge_tts(text: str, voice: str, out_mp3: Path) -> bool:
    try:
        import edge_tts

        async def _run():
            comm = edge_tts.Communicate(text, voice=voice)
            await comm.save(str(out_mp3))

        asyncio.run(_run())
        return out_mp3.is_file() and out_mp3.stat().st_size > 200
    except Exception:
        return False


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
    "coworker": "hi-IN-SwaraNeural",
    "female": "hi-IN-SwaraNeural",
}

EDGE_CAST_VOICES_EN = {
    "bunty": "en-US-AndrewNeural",
    "viraj": "en-US-AndrewNeural",
    "narrator": "en-US-AndrewNeural",
    "boss": "en-IN-PrabhatNeural",
    "coworker": "en-IN-NeerjaNeural",
    "female": "en-IN-NeerjaNeural",
}


def _engine_voice(lang: str, speaker: str = "", raw_speaker: str = "") -> str:
    table = EDGE_CAST_VOICES_HI if lang in ("hi", "hinglish", "hi-en") else EDGE_CAST_VOICES_EN
    default = "hi-IN-MadhurNeural" if lang in ("hi", "hinglish", "hi-en") else "en-US-AndrewNeural"
    for cand in (speaker, raw_speaker):
        key = str(cand or "").strip().lower()
        if key in table:
            return table[key]
        # Handle emotion-suffixed clone names like "boss_angry" or "coworker_happy"
        prefix = key.split("_", 1)[0]
        if prefix in table:
            return table[prefix]
    return default


def _tts_one(
    scene: dict[str, Any],
    idx: int,
    assets_dir: Path,
    voice_map: dict[str, str],
    speaker_map: dict[str, str] | None,
    lang: str,
    worker_url: str,
    tts_engine: str,
) -> tuple[Path, str, str, str]:
    """Synthesize exactly one scene and normalize it to 48 kHz stereo.

    Priority when `tts_engine == "auto"`:
    1. GPU worker XTTS-v2 / Indic-Parler-TTS (cloned voices).
    2. ElevenLabs multilingual v2 (if an API key is configured).
    3. Free Edge-TTS fallback (distinct neural voice per cast member).

    When `tts_engine == "edge"`, skips GPU XTTS-v2 and ElevenLabs and uses Edge-TTS directly.
    Returns `(norm_wav, speaker, emotion, engine)`.
    """
    text = str(scene.get("voiceover") or "").strip()
    raw_speaker = str(scene.get("speaker") or "narrator").strip().lower()
    # A cast role can be pointed at a cloned reference clip (bunty -> "boss_clone").
    speaker = str((speaker_map or {}).get(raw_speaker) or raw_speaker).strip().lower()
    emotion = str(scene.get("expr") or scene.get("emotion") or "neutral").strip().lower()
    vid = voice_map.get(speaker, voice_map.get(raw_speaker, voice_map["narrator"]))
    edge_voice = _engine_voice(lang, speaker=speaker, raw_speaker=raw_speaker)
    engine_mode = str(tts_engine or "auto").strip().lower()
    if engine_mode == "edge-tts":
        engine_mode = "edge"
    out_wav = assets_dir / f"scene_{idx + 1:02d}.wav"
    out_mp3 = assets_dir / f"scene_{idx + 1:02d}.mp3"

    ok = False
    chosen_path = out_mp3
    used_engine = "edge-tts"
    if text:
        if engine_mode != "edge" and worker_url and engine_mode in ("auto", "xtts_v2", "indic_parler"):
            eng_name = "indic_parler" if engine_mode == "indic_parler" else "xtts_v2"
            if worker_client.tts(
                text=text, out_wav=out_wav, speaker=speaker, emotion=emotion,
                lang=lang, engine=eng_name, url=worker_url,
            ):
                used_engine = f"gpu:{eng_name}"
                chosen_path = out_wav
                ok = True
        if not ok and engine_mode in ("auto", "elevenlabs") and _elevenlabs_tts(text, vid, out_mp3):
            used_engine = "elevenlabs"
            chosen_path = out_mp3
            ok = True
        if not ok and _edge_tts(text, edge_voice, out_mp3):
            used_engine = "edge-tts"
            chosen_path = out_mp3
            ok = True

    if not ok:
        dur_fb = max(2.0, float(scene.get("duration") or 5.0))
        run_ffmpeg(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", f"{dur_fb:.2f}", "-b:a", "192k", str(out_mp3)])
        chosen_path = out_mp3

    # Normalize every scene clip to 48kHz stereo WAV so concat never mismatches codecs.
    norm_wav = assets_dir / f"scene_{idx + 1:02d}_norm.wav"
    run_ffmpeg(["-i", str(chosen_path), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(norm_wav)])
    return norm_wav, speaker, emotion, used_engine


def _rebuild_from_disk(
    scenes: list[dict[str, Any]],
    job_dir: Path,
    speaker_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Re-stitch voice_master.wav + words.json from the normalized per-scene WAVs.

    Untouched scenes keep their exact duration because it is probed from the same file, so a
    single-scene retake shifts only the scenes that come after it.
    """
    assets_dir = Path(job_dir) / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    voiceovers: list[dict[str, Any]] = []
    words: list[dict[str, Any]] = []
    concat_parts: list[Path] = []
    cursor = 0.0

    for i, sc in enumerate(scenes):
        norm_wav = assets_dir / f"scene_{i + 1:02d}_norm.wav"
        if not norm_wav.is_file():
            raise RuntimeError(f"Scene {i + 1} has no synthesized audio yet. Synthesize all scenes first.")
        dur = max(1.0, float(probe(norm_wav).get("duration") or sc.get("duration") or 4.0))
        text = str(sc.get("voiceover") or "")
        raw_speaker = str(sc.get("speaker") or "narrator").strip().lower()
        speaker = str((speaker_map or {}).get(raw_speaker) or raw_speaker).strip().lower()
        emotion = str(sc.get("expr") or sc.get("emotion") or "neutral").strip().lower()
        words.extend(_estimate_words(text, cursor, dur, speaker=raw_speaker))
        voiceovers.append({
            "scene": i + 1,
            "speaker": speaker,
            "emotion": emotion,
            "path": str(norm_wav),
            "duration": dur,
        })
        concat_parts.append(norm_wav)
        cursor += dur

    concat_list = assets_dir / "concat.txt"
    concat_list.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in concat_parts), encoding="utf-8")
    master_wav = assets_dir / "voice_master.wav"
    run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(master_wav)])

    (Path(job_dir) / "words.json").write_text(json.dumps(words, indent=2), encoding="utf-8")
    return {
        "voiceovers": voiceovers,
        "words": words,
        "duration": round(cursor, 2),
        "master_wav": str(master_wav),
    }


def synthesize(
    scenes: list[dict[str, Any]],
    job_dir: Path,
    lang: str = "hinglish",
    cast_voices: dict[str, str] | None = None,
    speaker_map: dict[str, str] | None = None,
    tts_engine: str = "auto",
    on_progress: Callable[[float], None] | None = None,
) -> dict[str, Any]:
    """Synthesize per-scene character audio, then stitch the master + word timeline."""
    assets_dir = Path(job_dir) / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    voice_map = {**DEFAULT_CAST_VOICES, **(cast_voices or {})}
    worker_url = get_worker_url()

    used_engine = "edge-tts"
    total = max(1, len(scenes))
    for i, sc in enumerate(scenes):
        _, _, _, engine = _tts_one(
            sc, i, assets_dir, voice_map, speaker_map, lang, worker_url, tts_engine,
        )
        used_engine = engine or used_engine
        if on_progress:
            on_progress((i + 1) / total)

    result = _rebuild_from_disk(scenes, job_dir, speaker_map=speaker_map)
    result["engine"] = used_engine
    return result


def retake_scene(
    scenes: list[dict[str, Any]],
    scene_idx: int,
    job_dir: Path,
    lang: str = "hinglish",
    cast_voices: dict[str, str] | None = None,
    speaker_map: dict[str, str] | None = None,
    tts_engine: str = "auto",
) -> dict[str, Any]:
    """Re-record just one scene, then re-stitch the master + word timeline in seconds."""
    if scene_idx < 0 or scene_idx >= len(scenes):
        raise ValueError(f"Scene {scene_idx + 1} does not exist (storyboard has {len(scenes)} scenes).")
    assets_dir = Path(job_dir) / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    voice_map = {**DEFAULT_CAST_VOICES, **(cast_voices or {})}
    worker_url = get_worker_url()

    _, _, _, engine = _tts_one(
        scenes[scene_idx], scene_idx, assets_dir, voice_map, speaker_map, lang, worker_url, tts_engine,
    )
    result = _rebuild_from_disk(scenes, job_dir, speaker_map=speaker_map)
    result["engine"] = engine
    result["retake_index"] = scene_idx
    return result


def synthesize_preview(
    text: str,
    out_path: Path,
    speaker: str = "narrator",
    emotion: str = "neutral",
    lang: str = "hinglish",
    engine: str = "auto",
    voice_id: str = "",
) -> dict[str, Any]:
    """One-off audition line for the Voice Clone tab: GPU XTTS -> ElevenLabs -> Edge-TTS."""
    text = (text or "").strip()
    if not text:
        raise ValueError("Nothing to audition: the line is empty.")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    worker_url = get_worker_url()

    engine_mode = str(engine or "auto").strip().lower()
    if engine_mode == "edge-tts":
        engine_mode = "edge"

    if engine_mode != "edge" and worker_url and engine_mode in ("auto", "xtts_v2", "indic_parler"):
        eng_name = "indic_parler" if engine_mode == "indic_parler" else "xtts_v2"
        if worker_client.tts(
            text=text, out_wav=out_path, speaker=speaker, emotion=emotion,
            lang=lang, engine=eng_name, url=worker_url,
        ):
            return {"ok": True, "engine": f"gpu:{eng_name}", "path": str(out_path)}

    vid = voice_id or DEFAULT_CAST_VOICES.get(speaker, DEFAULT_CAST_VOICES["narrator"])
    mp3 = out_path.with_suffix(".mp3")
    if engine_mode in ("auto", "elevenlabs") and _elevenlabs_tts(text, vid, mp3):
        return {"ok": True, "engine": "elevenlabs", "path": str(mp3)}

    edge_voice = _engine_voice(lang, speaker=speaker)
    if _edge_tts(text, edge_voice, mp3):
        return {"ok": True, "engine": "edge-tts", "path": str(mp3)}

    raise RuntimeError("No TTS engine produced audio. Connect the GPU worker or check Edge-TTS access.")
