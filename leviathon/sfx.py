"""Procedural Sound Effects (SFX) & Punchy Broadcast Voice Mastering for Leviathon.

Synthesizes copyright-free studio transition SFX (`whoosh`, `thud`, `ui_pop`, subtle `ambient` bed)
using NumPy + FFmpeg filters and mixes them onto scene transitions underneath normalized narration.
"""
import math
import subprocess
from pathlib import Path

import numpy as np

from studio.media import NO_WINDOW

SFX_PRESETS = [
    {"id": "cinematic_sfx", "label": "Cinematic Whoosh + Sub-Bass & Bed", "desc": "Sub-bass hook impact, smooth transition whooshes & soft atmospheric pad (like StudyWith Waiz)"},
    {"id": "ui_pops", "label": "Tech UI Pops & Crisp Swish", "desc": "Clean melodic UI clicks, crisp swishes & tight vocal punch (like AI Seekho)"},
    {"id": "cartoon_fx", "label": "Cartoon Pops & Playful Swish", "desc": "Bouncy tonal pops on scene cuts + light ambient warmth"},
    {"id": "none", "label": "Voice Only (Dry Mastered)", "desc": "Clean compressed narration with zero added sound effects"},
]

_PRESET_IDS = {p["id"] for p in SFX_PRESETS}


def normalize_sfx_preset(preset: str) -> str:
    s = str(preset or "cinematic_sfx").strip().lower()
    return s if s in _PRESET_IDS else "cinematic_sfx"


def _synth_whoosh(sr: int = 44100, dur: float = 0.42) -> np.ndarray:
    rng = np.random.default_rng(42)
    n = int(sr * dur)
    noise = rng.normal(0.0, 1.0, n).astype(np.float32)
    # Moving simple smoothing kernel + bell envelope creates airy whoosh swish
    t = np.linspace(0.0, 1.0, n, dtype=np.float32)
    env = np.maximum(0.0, np.sin(math.pi * t)) ** 1.6
    # Low-pass blend via cumulative moving window
    kern = np.ones(18, dtype=np.float32) / 18.0
    smooth = np.convolve(noise, kern, mode="same")
    # Add subtle rising pitch shimmer
    tone = np.sin(2.0 * math.pi * (180.0 + 420.0 * t) * (t * dur)) * 0.14
    return np.clip((smooth * 0.72 + tone) * env * 0.42, -0.9, 0.9)


def _synth_thud(sr: int = 44100, dur: float = 0.55) -> np.ndarray:
    t = np.linspace(0.0, dur, int(sr * dur), dtype=np.float32)
    # Exponential pitch drop 82Hz -> 30Hz (cinematic boom)
    freq = 30.0 + 52.0 * np.exp(-t * 9.0)
    phase = 2.0 * math.pi * np.cumsum(freq) / sr
    env = np.minimum(1.0, t / 0.012) * np.exp(-t * 6.2)
    return np.clip(np.sin(phase) * env * 0.52, -0.9, 0.9)


def _synth_pop(sr: int = 44100, dur: float = 0.16, playful: bool = False) -> np.ndarray:
    t = np.linspace(0.0, dur, int(sr * dur), dtype=np.float32)
    f0 = 520.0 if playful else 760.0
    f1 = 980.0 if playful else 1140.0
    freq = f0 + (f1 - f0) * np.minimum(1.0, t / 0.06)
    phase = 2.0 * math.pi * np.cumsum(freq) / sr
    env = np.minimum(1.0, t / 0.008) * np.exp(-t * 22.0)
    return np.clip(np.sin(phase) * env * 0.34, -0.9, 0.9)


def _write_wav(path: Path, samples: np.ndarray, sr: int = 44100):
    import wave
    clean = np.nan_to_num(samples, nan=0.0, posinf=0.98, neginf=-0.98)
    pcm = np.clip(clean * 32767.0, -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def render_sfx_and_master(voice_audio: Path, scene_durations: list[float], out_m4a: Path,
                          preset: str = "cinematic_sfx") -> Path:
    """Layer studio SFX at scene transitions & apply crisp broadcast vocal punch -> out_m4a."""
    out_m4a = Path(out_m4a)
    out_m4a.parent.mkdir(parents=True, exist_ok=True)
    mode = normalize_sfx_preset(preset)
    sr = 44100

    # Decode voice track to raw 44.1kHz mono float PCM cleanly
    raw_res = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(voice_audio), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
        capture_output=True, creationflags=NO_WINDOW,
    )
    if raw_res.returncode != 0 or not raw_res.stdout:
        raise RuntimeError("Could not decode voiceover for mastering")
    vo = np.frombuffer(raw_res.stdout, dtype=np.float32).copy()
    total_n = len(vo)

    if mode != "none" and total_n > sr // 2:
        mix_sfx = np.zeros(total_n, dtype=np.float32)
        # Subtle warm low ambient drone bed (-31 dB) so pauses feel lush rather than silent dead-air
        if mode in ("cinematic_sfx", "cartoon_fx"):
            t_all = np.linspace(0.0, total_n / float(sr), total_n, dtype=np.float32)
            bed_f = 65.4 if mode == "cinematic_sfx" else 110.0
            bed = (np.sin(2.0 * math.pi * bed_f * t_all) * 0.6 + np.sin(2.0 * math.pi * (bed_f * 1.5) * t_all) * 0.4) * 0.024
            # Fade in/out gently at edges
            fade_n = min(sr // 2, total_n // 4)
            bed[:fade_n] *= np.linspace(0.0, 1.0, fade_n, dtype=np.float32)
            bed[-fade_n:] *= np.linspace(1.0, 0.0, fade_n, dtype=np.float32)
            mix_sfx += bed

        whoosh = _synth_whoosh(sr)
        thud = _synth_thud(sr)
        pop = _synth_pop(sr, playful=(mode == "cartoon_fx"))

        def _place(clip: np.ndarray, t_sec: float, gain: float = 1.0):
            i0 = max(0, int(round(t_sec * sr)))
            if i0 >= total_n:
                return
            i1 = min(total_n, i0 + len(clip))
            mix_sfx[i0:i1] += clip[: (i1 - i0)] * gain

        # Opening hook impact at t=0.05s
        if mode == "cinematic_sfx":
            _place(thud, 0.04, 0.85)
        elif mode == "ui_pops":
            _place(pop, 0.04, 0.9)
        elif mode == "cartoon_fx":
            _place(pop, 0.04, 0.95)

        # Transition SFX slightly ahead of each subsequent scene boundary
        cur_t = 0.0
        for si, sd in enumerate(scene_durations[:-1]):
            cur_t += max(1.0, float(sd or 5.0))
            if cur_t * sr >= total_n:
                break
            t_hit = max(0.0, cur_t - 0.14)
            if mode == "cinematic_sfx":
                _place(whoosh, t_hit, 0.68 if si % 2 == 0 else 0.55)
                if si == len(scene_durations) - 2:
                    _place(thud, cur_t, 0.65)
            elif mode == "ui_pops":
                _place(whoosh, t_hit, 0.45)
                _place(pop, cur_t, 0.85)
            elif mode == "cartoon_fx":
                _place(pop, cur_t, 0.92)
                if si % 2 == 0:
                    _place(whoosh, t_hit, 0.40)

        # Gentle ducking where voice amplitude is high, keeping transitions crisp
        combined = vo + mix_sfx * 0.72
    else:
        combined = vo

    # Write temp wav & encode + broadcast vocal polish via FFmpeg compressor + limiter
    tmp_wav = out_m4a.with_suffix(".mix.wav")
    try:
        _write_wav(tmp_wav, np.clip(combined, -0.98, 0.98), sr=sr)
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", str(tmp_wav),
                "-af", "acompressor=threshold=-18dB:ratio=2.8:attack=5:release=60:makeup=3dB,alimiter=limit=0.92",
                "-c:a", "aac", "-b:a", "160k", str(out_m4a),
            ],
            check=True, capture_output=True, creationflags=NO_WINDOW,
        )
    finally:
        tmp_wav.unlink(missing_ok=True)
    return out_m4a
