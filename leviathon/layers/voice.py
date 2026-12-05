"""Layer 2: Expressive AI Voiceover Synthesis & Accurate Word-Level Caption Timing.

Fixes applied vs original Leviathon:
- Custom uploaded voiceovers are transcoded once via FFmpeg (supports wav/m4a/ogg/aac/mp3)
  instead of copying raw bytes into .mp3 filenames.
- Custom voiceover is NO LONGER duplicated into every scene (which turned a 60s track
  into an N*60s repeating loop and ran Whisper N times). Instead, it runs Whisper once
  on the master track and slices per-scene audio cleanly by word/duration proportions.
- Security fix: custom_voice paths are restricted to the current user's voice-uploads/ dir.
"""
import re
import shutil
import subprocess
from pathlib import Path

from studio import config as studio_config, ctx

from .. import router, voiceover


def _asr_words(audio_path: Path, lang: str = "en") -> list[dict]:
    """Use Hybrid Whisper (faster-whisper -> sherpa-onnx -> Whisper API) for word timings."""
    try:
        from .. import whisper_align
        return whisper_align.transcribe_words(audio_path, lang=lang)
    except Exception as e:  # noqa: BLE001
        print(f"[leviathon:voice] Hybrid Whisper word alignment skipped ({e})", flush=True)
        return []


def _validate_custom_voice(custom_voice: str) -> Path | None:
    """Resolve custom_voice only if it lives inside the active user's voice-uploads/ directory."""
    if not custom_voice:
        return None
    try:
        p = Path(custom_voice).resolve()
        allowed_root = (studio_config.user_dir(ctx.uid()) / "voice-uploads").resolve()
        if not p.is_file():
            return None
        if not str(p).startswith(str(allowed_root)):
            print(f"[leviathon:voice] Rejected custom_voice outside voice-uploads/: {p}", flush=True)
            return None
        return p
    except Exception:  # noqa: BLE001
        return None


def _transcode_audio(src: Path, dst_wav: Path, dst_mp3: Path) -> float:
    """Convert any uploaded audio (mp3/wav/m4a/aac/ogg) to clean 48kHz WAV + MP3."""
    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    r1 = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(dst_wav)],
        capture_output=True,
    )
    if r1.returncode != 0:
        raise RuntimeError(f"FFmpeg WAV transcode failed: {r1.stderr.decode('utf-8', 'ignore')[:200]}")
    r2 = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(dst_wav), "-ar", "48000", "-b:a", "192k", str(dst_mp3)],
        capture_output=True,
    )
    if r2.returncode != 0:
        shutil.copyfile(src, dst_mp3)
    return max(1.5, float(voiceover._audio_duration(dst_wav)))


def _slice_audio(src_mp3: Path, dst_mp3: Path, start_s: float, dur_s: float) -> float:
    """Slice a scene window out of the master voiceover without re-repeating the whole track."""
    dur_s = max(0.5, float(dur_s))
    r = subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{max(0.0, start_s):.3f}", "-t", f"{dur_s:.3f}",
            "-i", str(src_mp3), "-ar", "48000", "-b:a", "192k", str(dst_mp3),
        ],
        capture_output=True,
    )
    if r.returncode != 0:
        voiceover.silent(dst_mp3, dur_s)
    return max(0.5, float(voiceover._audio_duration(dst_mp3) or dur_s))


def synthesize(script_scenes: list, job_dir: Path, lang: str = "en", voice: str = "",
               tts_provider: str = "", voice_style: str = "", enabled: bool = True, on_progress=None,
               custom_voice: str = "", cast_voices: dict | None = None) -> dict:
    """Layer 2 entry point: synthesize voiceovers + compute exact global word timeline."""
    rec = router.recommend_for_layer("voice")
    sel = rec.get("selected") or {}
    cfg = rec.get("override") or {}
    eng = tts_provider or sel.get("engine") or ""
    chosen_voice = voice or (sel.get("voice") if eng == sel.get("engine") else "") or ""
    chosen_style = voice_style or cfg.get("voice_style") or "conversational"
    tts_model = sel.get("model") if eng == sel.get("engine") else ""

    job_dir = Path(job_dir)
    assets_dir = job_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    custom_path = _validate_custom_voice(custom_voice) if enabled else None
    master_wav: Path | None = None

    # Build per-scene voice/provider lists from cast_voices mapping (speaker_id -> {voice_id, tts_provider})
    cast_voices = cast_voices or {}
    per_scene_voices: list[str] = []
    per_scene_providers: list[str] = []
    for s in script_scenes:
        spk = str(s.get("speaker") or "").strip()
        cv = cast_voices.get(spk) if isinstance(cast_voices, dict) else None
        if cv and isinstance(cv, dict):
            per_scene_voices.append(str(cv.get("voice_id") or ""))
            per_scene_providers.append(str(cv.get("tts_provider") or eng))
        else:
            per_scene_voices.append(chosen_voice)
            per_scene_providers.append(eng)

    # ── Branch A: Custom Uploaded Master Voiceover (Fixed: 1x transcode, 1x Whisper, clean slices)
    if enabled and custom_path:
        master_wav = assets_dir / "voice_master.wav"
        master_mp3 = assets_dir / "voice_master.mp3"
        total_dur = _transcode_audio(custom_path, master_wav, master_mp3)
        if on_progress:
            on_progress(0.4)
        global_words = _asr_words(master_wav, lang=lang)
        if not global_words:
            # Estimate evenly across all scene narration text if Whisper is unavailable
            all_text = " ".join(str(s.get("voiceover") or "").strip() for s in script_scenes).strip()
            parts = [w for w in re.split(r"\s+", all_text) if w]
            if parts:
                step = total_dur / len(parts)
                global_words = [
                    {"w": w, "s": round(k * step, 2), "e": round((k + 1) * step, 2)}
                    for k, w in enumerate(parts)
                ]
        if on_progress:
            on_progress(0.75)

        # Allocate scene windows proportionally to script word counts (or scene durations)
        weights = []
        for s in script_scenes:
            wc = len(re.findall(r"\S+", str(s.get("voiceover") or "")))
            weights.append(float(wc if wc > 0 else max(1.0, float(s.get("duration") or 5.0))))
        w_sum = sum(weights) or 1.0

        voiceovers = []
        cursor = 0.0
        for i, w_val in enumerate(weights):
            seg_dur = (total_dur - cursor) if i == len(weights) - 1 else round(total_dur * (w_val / w_sum), 3)
            seg_dur = max(0.5, seg_dur)
            seg_mp3 = assets_dir / f"voice-{i:02d}.mp3"
            actual = _slice_audio(master_mp3, seg_mp3, cursor, seg_dur)
            seg_words = [
                {"w": gw["w"], "s": round(gw["s"] - cursor, 2), "e": round(gw["e"] - cursor, 2)}
                for gw in global_words
                if cursor <= float(gw["s"]) < cursor + seg_dur
            ]
            voiceovers.append({"path": str(seg_mp3), "duration": actual, "words": seg_words})
            cursor += seg_dur

        if on_progress:
            on_progress(1.0)
        return {
            "voiceovers": voiceovers,
            "words": global_words,
            "duration": round(total_dur, 2),
            "master_wav": str(master_wav),
            "engine": "custom_voice",
            "model": custom_path.name,
            "voice_style": "custom",
        }

    # ── Branch B: Standard Per-Scene TTS Synthesis
    if enabled:
        voice_lines = [s.get("voiceover", "") for s in script_scenes]
        voiceovers = voiceover.generate_all(
            voice_lines,
            job_dir,
            on_progress=on_progress,
            lang=lang,
            voice=chosen_voice,
            tts_provider=eng,
            tts_model=tts_model,
            voice_style=chosen_style,
            per_scene_voices=per_scene_voices,
            per_scene_providers=per_scene_providers,
        )
    else:
        voiceovers = []
        for i, s in enumerate(script_scenes):
            sdur = max(1.5, float(s.get("duration") or 5))
            p = assets_dir / f"voice-{i:02d}.mp3"
            voiceover.silent(p, sdur)
            voiceovers.append({"path": str(p), "duration": sdur, "words": []})

    words, t = [], 0.0
    for i, s in enumerate(script_scenes):
        v = voiceovers[i] if i < len(voiceovers) else {"duration": float(s.get("duration", 5)), "words": []}
        vdur = max(1.5, float(v.get("duration") or float(s.get("duration", 5))))
        vwords = v.get("words") or []
        if not vwords and enabled and v.get("path") and str(s.get("voiceover") or "").strip():
            vwords = _asr_words(Path(v["path"]), lang=lang)
        if vwords:
            for w in vwords:
                ws = min(vdur - 0.05, max(0.0, float(w["s"])))
                we = min(vdur, max(ws + 0.04, float(w["e"])))
                words.append({"w": w["w"], "s": round(t + ws, 2), "e": round(t + we, 2)})
        else:
            parts = [w for w in re.split(r"\s+", str(s.get("voiceover") or "").strip()) if w]
            if parts:
                step = vdur / len(parts)
                for k, w in enumerate(parts):
                    words.append({"w": w, "s": round(t + k * step, 2), "e": round(t + (k + 1) * step, 2)})
        t += vdur

    # Concatenate per-scene audio into a single master 48kHz WAV for engines like remotion_3d
    valid_paths = [Path(v["path"]) for v in voiceovers if v.get("path") and Path(v["path"]).is_file()]
    if valid_paths:
        concat_txt = assets_dir / "voice_concat.txt"
        concat_txt.write_text(
            "\n".join(f"file '{str(p.resolve()).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'" for p in valid_paths),
            encoding="utf-8",
        )
        master_wav = assets_dir / "voice_master.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
             "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(master_wav)],
            capture_output=True,
        )

    return {
        "voiceovers": voiceovers,
        "words": words,
        "duration": round(t, 2),
        "master_wav": str(master_wav) if master_wav and master_wav.is_file() else "",
        "engine": eng or "edge",
        "model": tts_model or chosen_voice or eng or "edge",
        "voice_style": chosen_style,
    }
