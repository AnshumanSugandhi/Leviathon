"""Layer 2: Multi-Cast Voiceover Synthesis (ElevenLabs / Edge-TTS) + Word-Level Timing."""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any, Callable

import httpx

from ..core.config import settings
from ..core.media import probe, run_ffmpeg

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


def _estimate_words(text: str, start_s: float, dur_s: float) -> list[dict[str, Any]]:
    toks = re.findall(r"[^\s]+", text or "")
    if not toks:
        return []
    step = dur_s / len(toks)
    return [
        {"w": tok, "s": round(start_s + i * step, 3), "e": round(start_s + (i + 1) * step, 3)}
        for i, tok in enumerate(toks)
    ]


def synthesize(
    scenes: list[dict[str, Any]],
    job_dir: Path,
    lang: str = "hinglish",
    cast_voices: dict[str, str] | None = None,
    on_progress: Callable[[float], None] | None = None,
) -> dict[str, Any]:
    assets_dir = Path(job_dir) / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    voice_map = {**DEFAULT_CAST_VOICES, **(cast_voices or {})}
    edge_voice = "hi-IN-MadhurNeural" if lang in ("hi", "hinglish", "hi-en") else "en-US-AndrewNeural"

    voiceovers: list[dict[str, Any]] = []
    words: list[dict[str, Any]] = []
    concat_parts: list[Path] = []
    cursor = 0.0
    used_engine = "edge-tts"

    total = max(1, len(scenes))
    for i, sc in enumerate(scenes):
        text = str(sc.get("voiceover") or "").strip()
        speaker = str(sc.get("speaker") or "narrator").strip().lower()
        vid = voice_map.get(speaker, voice_map["narrator"])
        out_mp3 = assets_dir / f"scene_{i+1:02d}.mp3"

        ok = False
        if text:
            if _elevenlabs_tts(text, vid, out_mp3):
                used_engine = "elevenlabs"
                ok = True
            elif _edge_tts(text, edge_voice, out_mp3):
                ok = True

        if not ok:
            dur_fb = max(2.0, float(sc.get("duration") or 5.0))
            run_ffmpeg(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", f"{dur_fb:.2f}", "-b:a", "192k", str(out_mp3)])

        dur = max(1.0, float(probe(out_mp3).get("duration") or sc.get("duration") or 4.0))
        words.extend(_estimate_words(text, cursor, dur))
        voiceovers.append({"scene": i + 1, "speaker": speaker, "path": str(out_mp3), "duration": dur})
        concat_parts.append(out_mp3)
        cursor += dur
        if on_progress:
            on_progress((i + 1) / total)

    # Concatenate into master 48kHz WAV for Remotion / Colab muxing
    concat_list = assets_dir / "concat.txt"
    concat_list.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in concat_parts), encoding="utf-8")
    master_wav = assets_dir / "voice_master.wav"
    run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(concat_list), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(master_wav)])

    (Path(job_dir) / "words.json").write_text(json.dumps(words, indent=2), encoding="utf-8")
    return {
        "voiceovers": voiceovers,
        "words": words,
        "duration": round(cursor, 2),
        "master_wav": str(master_wav),
        "engine": used_engine,
    }
