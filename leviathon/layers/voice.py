"""Layer 2: Expressive AI Voiceover Synthesis & Accurate Word-Level Caption Timing."""
import re
from pathlib import Path

from .. import router, voiceover


def _asr_words(audio_path: Path, lang: str = "en") -> list[dict]:
    """Use Hybrid Whisper (faster-whisper -> sherpa-onnx -> Whisper API) for non-Edge TTS word timings."""
    try:
        from .. import whisper_align
        return whisper_align.transcribe_words(audio_path, lang=lang)
    except Exception as e:  # noqa: BLE001
        print(f"[leviathon:voice] Hybrid Whisper word alignment skipped ({e})", flush=True)
        return []


def synthesize(script_scenes: list, job_dir: Path, lang: str = "en", voice: str = "",
               tts_provider: str = "", voice_style: str = "", enabled: bool = True, on_progress=None,
               custom_voice: str = "") -> dict:
    """Layer 2 entry point: synthesize voiceovers + compute exact global word timeline.

    If `custom_voice` points to an uploaded audio file, that file is used for every
    scene instead of TTS synthesis (lip-sync words are still estimated from the
    scene's voiceover text so captions stay in sync).
    """
    rec = router.recommend_for_layer("voice")
    sel = rec.get("selected") or {}
    cfg = rec.get("override") or {}
    eng = tts_provider or sel.get("engine") or ""
    chosen_voice = voice or (sel.get("voice") if eng == sel.get("engine") else "") or ""
    chosen_style = voice_style or cfg.get("voice_style") or "conversational"
    tts_model = sel.get("model") if eng == sel.get("engine") else ""
    custom_path = Path(custom_voice) if custom_voice else None
    use_custom = bool(enabled and custom_path and custom_path.is_file())

    if enabled and not use_custom:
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
        )
    elif use_custom:
        job_dir = Path(job_dir)
        (job_dir / "assets").mkdir(parents=True, exist_ok=True)
        voiceovers = []
        for i, s in enumerate(script_scenes):
            p = job_dir / "assets" / f"voice-{i:02d}.mp3"
            import shutil
            shutil.copyfile(custom_path, p)
            dur = max(1.5, voiceover._audio_duration(p))
            voiceovers.append({"path": str(p), "duration": dur, "words": []})
    else:
        voiceovers = []
        for i, s in enumerate(script_scenes):
            sdur = max(1.5, float(s.get("duration") or 5))
            p = Path(job_dir) / "assets" / f"voice-{i:02d}.mp3"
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

    return {
        "voiceovers": voiceovers,
        "words": words,
        "duration": t,
        "engine": eng or "edge",
        "model": tts_model or chosen_voice or eng or "edge",
        "voice_style": chosen_style,
    }
