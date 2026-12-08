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
            sc_start = max(prev_end_s, float(slice_w[0]["s"])) if idx > 0 else max(0.0, float(slice_w[0]["s"]))
            sc_end = max(sc_start + 0.12, float(slice_w[-1]["e"]))
            if idx == len(scenes) - 1:
                sc_end = max(sc_end, total_dur)
            prev_end_s = sc_end

            k_toks = len(toks)
            m_wh = len(slice_w)
            if k_toks > 0:
                if k_toks == m_wh:
                    for j, tok in enumerate(toks):
                        ws = round(float(slice_w[j]["s"]), 3)
                        we = round(max(ws + 0.04, float(slice_w[j]["e"])), 3)
                        tagged_words.append({"w": tok, "s": ws, "e": we, "speaker": spk})
                else:
                    # Distribute Roman script words cleanly across real Whisper word timestamps in this scene.
                    for j, tok in enumerate(toks):
                        u0 = (j / k_toks) * m_wh
                        u1 = ((j + 1) / k_toks) * m_wh
                        i0 = min(m_wh - 1, int(u0))
                        i1 = min(m_wh - 1, max(i0, int(u1 - 1e-6)))
                        seg_a = float(slice_w[i0]["s"])
                        seg_b = float(slice_w[i1]["e"])
                        frac0 = u0 - i0 if i0 == i1 else 0.0
                        frac1 = min(1.0, u1 - i1) if i0 == i1 else 1.0
                        span = max(0.06, seg_b - seg_a)
                        ws = round(seg_a + frac0 * span, 3)
                        we = round(max(ws + 0.04, seg_a + frac1 * span), 3)
                        tagged_words.append({"w": tok, "s": ws, "e": we, "speaker": spk})
        else:
            sc_start = prev_end_s
            sc_end = total_dur if idx == len(scenes) - 1 else min(total_dur, round(sc_start + 1.0, 3))
            prev_end_s = sc_end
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


def align_audio_groq_whisper(
    audio_path: Path,
    scenes: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Run Groq whisper-large-v3-turbo word-level forced alignment against Layer 1 scenes.

    Returns `(voiceovers, words)` where every word carries exact `s`/`e` timestamps from the
    audio and clean Roman Hinglish text + `speaker` from `scenes`, and every scene carries real
    `start_s`, `end_s`, and `duration`.
    """
    if not settings.groq_api_key:
        raise RuntimeError("GROQ_API_KEY is not configured.")

    audio_path = Path(audio_path)
    total_dur = max(1.0, float(probe(audio_path).get("duration") or 1.0))

    upload_path = audio_path
    tmp_mp3: Path | None = None
    try:
        if audio_path.stat().st_size > 20_000_000:
            tmp_mp3 = audio_path.with_name(f"{audio_path.stem}_groq.mp3")
            conv = run_ffmpeg(["-i", str(audio_path), "-ar", "16000", "-ac", "1", "-b:a", "64k", str(tmp_mp3)])
            if conv.returncode == 0 and tmp_mp3.is_file():
                upload_path = tmp_mp3

        mime = "audio/wav" if upload_path.suffix.lower() == ".wav" else "audio/mpeg"
        with upload_path.open("rb") as fh:
            resp = httpx.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                files={"file": (upload_path.name, fh, mime)},
                data=[
                    ("model", "whisper-large-v3-turbo"),
                    ("response_format", "verbose_json"),
                    ("timestamp_granularities[]", "word"),
                ],
                timeout=120.0,
            )
        if resp.status_code != 200:
            raise RuntimeError(f"Groq Whisper HTTP {resp.status_code}: {resp.text[:200]}")

        payload = resp.json() or {}
        groq_words = payload.get("words") or []
        raw_words: list[dict[str, Any]] = []
        for item in groq_words:
            tok = str(item.get("word") or "").strip()
            if not tok:
                continue
            ws = max(0.0, float(item.get("start") or 0.0))
            we = max(ws + 0.04, float(item.get("end") or (ws + 0.08)))
            raw_words.append({"w": tok, "s": round(ws, 3), "e": round(we, 3)})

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
        if tmp_mp3 is not None:
            tmp_mp3.unlink(missing_ok=True)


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
    if settings.groq_api_key:
        try:
            vo_entries, tagged_words = align_audio_groq_whisper(master_wav, scenes)
            return vo_entries, tagged_words, "groq:whisper-large-v3-turbo"
        except Exception:
            pass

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
