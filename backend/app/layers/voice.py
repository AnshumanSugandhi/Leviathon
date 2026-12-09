"""Layer 2: Multi-Cast Voiceover Synthesis (ElevenLabs API -> Edge-TTS) + Custom VO Groq Whisper Alignment."""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any, Callable

import httpx

from ..core.config import get_channel_api_key, get_channel_voices, settings
from ..core.media import probe, run_ffmpeg

DEFAULT_CAST_VOICES = {
    "narrator": "evQzTzga6HvqLviqWOo6",
    "bunty": "ibbx9zDYGvLgtYzRbqqG",
    "boss": "FmBhnvP58BK0vz65OOj7",
    "female": "m8xuPUrPnV7Qel198nAA",
}


def _elevenlabs_tts(text: str, voice_id: str, out_mp3: Path, channel_id: str | None = None) -> bool:
    api_key = get_channel_api_key(channel_id, "elevenlabs")
    if not api_key or not voice_id:
        return False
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


def _tts_one(
    scene: dict[str, Any],
    idx: int,
    assets_dir: Path,
    voice_map: dict[str, str],
    lang: str,
    tts_engine: str,
    channel_id: str | None = None,
) -> tuple[Path, str, str, str]:
    """Synthesize exactly one scene and normalize it to 48 kHz stereo.

    Supported engines:
    1. ElevenLabs multilingual v2 (when `tts_engine` is `"auto"` or `"elevenlabs"` and API key is configured).
    2. Free Edge-TTS fallback (distinct neural voice per cast member).

    When `tts_engine == "edge"`, skips ElevenLabs and uses Edge-TTS directly.
    Returns `(norm_wav, speaker, emotion, engine)`.
    """
    text = str(scene.get("voiceover") or "").strip()
    speaker = str(scene.get("speaker") or "narrator").strip().lower()
    emotion = str(scene.get("expr") or scene.get("emotion") or "neutral").strip().lower()
    vid = voice_map.get(speaker, voice_map["narrator"])
    edge_voice = _engine_voice(lang, speaker=speaker)
    engine_mode = str(tts_engine or "auto").strip().lower()
    if engine_mode == "edge-tts":
        engine_mode = "edge"
    out_mp3 = assets_dir / f"scene_{idx + 1:02d}.mp3"

    ok = False
    used_engine = "edge-tts"
    if text:
        if engine_mode in ("auto", "elevenlabs") and _elevenlabs_tts(text, vid, out_mp3, channel_id=channel_id):
            used_engine = "elevenlabs"
            ok = True
        edge_text = _normalize_edge_hinglish(text, lang, edge_voice)
        if not ok and _edge_tts(edge_text, edge_voice, out_mp3):
            used_engine = "edge-tts"
            ok = True

    if not ok:
        dur_fb = max(2.0, float(scene.get("duration") or 5.0))
        run_ffmpeg(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", f"{dur_fb:.2f}", "-b:a", "192k", str(out_mp3)])

    # Normalize every scene clip to 48kHz stereo WAV so concat never mismatches codecs.
    norm_wav = assets_dir / f"scene_{idx + 1:02d}_norm.wav"
    run_ffmpeg(["-i", str(out_mp3), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(norm_wav)])
    return norm_wav, speaker, emotion, used_engine


def _rebuild_from_disk(
    scenes: list[dict[str, Any]],
    job_dir: Path,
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
        speaker = str(sc.get("speaker") or "narrator").strip().lower()
        emotion = str(sc.get("expr") or sc.get("emotion") or "neutral").strip().lower()
        words.extend(_estimate_words(text, cursor, dur, speaker=speaker))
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
    tts_engine: str = "auto",
    on_progress: Callable[[float], None] | None = None,
    channel_id: str | None = None,
) -> dict[str, Any]:
    """Synthesize per-scene character audio, then stitch the master + word timeline."""
    assets_dir = Path(job_dir) / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    voice_map = {**DEFAULT_CAST_VOICES, **get_channel_voices(channel_id), **(cast_voices or {})}

    used_engine = "edge-tts"
    total = max(1, len(scenes))
    for i, sc in enumerate(scenes):
        _, _, _, engine = _tts_one(
            sc, i, assets_dir, voice_map, lang, tts_engine, channel_id=channel_id,
        )
        used_engine = engine or used_engine
        if on_progress:
            on_progress((i + 1) / total)

    result = _rebuild_from_disk(scenes, job_dir)
    result["engine"] = used_engine
    return result


def retake_scene(
    scenes: list[dict[str, Any]],
    scene_idx: int,
    job_dir: Path,
    lang: str = "hinglish",
    cast_voices: dict[str, str] | None = None,
    tts_engine: str = "auto",
    channel_id: str | None = None,
) -> dict[str, Any]:
    """Re-record just one scene, then re-stitch the master + word timeline in seconds."""
    if scene_idx < 0 or scene_idx >= len(scenes):
        raise ValueError(f"Scene {scene_idx + 1} does not exist (storyboard has {len(scenes)} scenes).")
    assets_dir = Path(job_dir) / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    voice_map = {**DEFAULT_CAST_VOICES, **get_channel_voices(channel_id), **(cast_voices or {})}

    _, _, _, engine = _tts_one(
        scenes[scene_idx], scene_idx, assets_dir, voice_map, lang, tts_engine, channel_id=channel_id,
    )
    result = _rebuild_from_disk(scenes, job_dir)
    result["engine"] = engine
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
