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
            comm = edge_tts.Communicate(text, voice=voice, rate="+15%")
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
        edge_text = _normalize_edge_hinglish(text, lang, edge_voice)
        if not ok and _edge_tts(edge_text, edge_voice, out_mp3):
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
    edge_text = _normalize_edge_hinglish(text, lang, edge_voice)
    if _edge_tts(edge_text, edge_voice, mp3):
        return {"ok": True, "engine": "edge-tts", "path": str(mp3)}

    raise RuntimeError("No TTS engine produced audio. Connect the GPU worker or check Edge-TTS access.")


def align_custom_vo(
    master_wav: Path,
    scenes: list[dict[str, Any]],
    total_dur: float,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    """Align a custom uploaded VO WAV against Layer 1 scenes via faster-whisper or proportional timing.

    Returns `(voiceovers, words, engine_label)` with `speaker` tagged on every word.
    """
    master_wav = Path(master_wav)
    total_dur = max(1.0, float(total_dur or 1.0))

    if not scenes:
        words = _estimate_words("Custom voiceover", 0.0, total_dur, speaker="narrator")
        return ([{
            "scene": 1,
            "speaker": "narrator",
            "emotion": "neutral",
            "path": str(master_wav),
            "duration": round(total_dur, 3),
        }], words, "custom-vo")

    # 1. Partition total_dur across scenes by word/character weight so every scene has a span.
    weights = [
        max(1, len(re.findall(r"[^\s]+", str(sc.get("voiceover") or ""))))
        for sc in scenes
    ]
    w_sum = max(1, sum(weights))
    scene_spans: list[tuple[float, float]] = []
    cursor = 0.0
    for idx, w in enumerate(weights):
        sc_dur = total_dur - cursor if idx == len(weights) - 1 else round(total_dur * (w / w_sum), 3)
        sc_dur = max(0.25, sc_dur)
        end_s = total_dur if idx == len(weights) - 1 else min(total_dur, round(cursor + sc_dur, 3))
        scene_spans.append((round(cursor, 3), round(end_s, 3)))
        cursor = end_s

    def _build_vo_entries(spans: list[tuple[float, float]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for idx, sc in enumerate(scenes):
            s_a, s_b = spans[idx]
            spk = str(sc.get("speaker") or "narrator").strip().lower()
            emo = str(sc.get("expr") or sc.get("emotion") or "neutral").strip().lower()
            out.append({
                "scene": idx + 1,
                "speaker": spk,
                "emotion": emo,
                "path": str(master_wav),
                "duration": round(max(0.25, s_b - s_a), 3),
            })
        return out

    # 2. Try faster-whisper word-level alignment first, tagging each word with its matching scene speaker.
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
            # Map aligned words proportionally to each scene's script token count to preserve speaker boundaries.
            tagged_words: list[dict[str, Any]] = []
            n_words = len(raw_words)
            tok_cursor = 0
            refined_spans: list[tuple[float, float]] = []
            for idx, sc in enumerate(scenes):
                spk = str(sc.get("speaker") or "narrator").strip().lower()
                if idx == len(scenes) - 1:
                    end_tok = n_words
                else:
                    end_tok = min(n_words, tok_cursor + max(1, round(n_words * (weights[idx] / w_sum))))
                slice_words = raw_words[tok_cursor:end_tok]
                tok_cursor = end_tok
                if slice_words:
                    s_a = slice_words[0]["s"] if idx > 0 else 0.0
                    s_b = slice_words[-1]["e"] if idx < len(scenes) - 1 else total_dur
                    refined_spans.append((round(s_a, 3), round(max(s_a + 0.25, s_b), 3)))
                    for item in slice_words:
                        tagged_words.append({**item, "speaker": spk})
                else:
                    refined_spans.append(scene_spans[idx])

            # Ensure contiguous scene spans covering [0 .. total_dur]
            for idx in range(len(refined_spans)):
                prev_end = 0.0 if idx == 0 else refined_spans[idx - 1][1]
                cur_end = total_dur if idx == len(refined_spans) - 1 else max(prev_end + 0.25, refined_spans[idx][1])
                refined_spans[idx] = (round(prev_end, 3), round(min(total_dur, cur_end), 3))

            return _build_vo_entries(refined_spans), tagged_words, "custom-vo+whisper"
    except Exception:
        pass

    # 3. Clean proportional scene-word fallback when faster-whisper isn't installed.
    words: list[dict[str, Any]] = []
    for idx, sc in enumerate(scenes):
        s_a, s_b = scene_spans[idx]
        spk = str(sc.get("speaker") or "narrator").strip().lower()
        words.extend(_estimate_words(str(sc.get("voiceover") or ""), s_a, max(0.25, s_b - s_a), speaker=spk))
    return _build_vo_entries(scene_spans), words, "custom-vo+proportional"
