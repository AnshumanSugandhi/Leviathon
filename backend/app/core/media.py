"""Lightweight FFmpeg and FFprobe helpers (cross-platform Windows/Linux)."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def run_ffmpeg(args: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["ffmpeg", "-y", "-v", "error", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        creationflags=NO_WINDOW,
    )


def probe(path: Path) -> dict:
    r = subprocess.run(
        [
            "ffprobe", "-v", "error", "-print_format", "json",
            "-show_format", "-show_streams", str(path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        creationflags=NO_WINDOW,
    )
    if r.returncode != 0:
        return {}
    try:
        data = json.loads(r.stdout)
        fmt = data.get("format") or {}
        return {
            "duration": float(fmt.get("duration") or 0.0),
            "size": int(fmt.get("size") or 0),
            "streams": data.get("streams") or [],
        }
    except Exception:
        return {}


def media_info(path: Path) -> dict:
    """Dimensions, duration and stream kinds for a video or still image."""
    info = probe(Path(path))
    video = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    audio = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), {})
    width = int(video.get("width") or 0)
    height = int(video.get("height") or 0)
    # A single still image still carries a one-frame "stream"; distinguish by duration.
    kind = "video" if info.get("duration", 0.0) > 0.05 and Path(path).suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp") else "image"
    return {
        "width": width,
        "height": height,
        "duration": round(float(info.get("duration") or 0.0), 3),
        "kind": kind,
        "has_audio": bool(audio),
        "video_codec": str(video.get("codec_name") or ""),
        "size": int(info.get("size") or 0),
    }


def extract_frame(src: Path, out_png: Path, at_sec: float = 0.0, width: int = 0, quality: int = 3) -> bool:
    """Grab one frame (optionally downscaled to `width`) as PNG."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    args = ["-ss", f"{max(0.0, at_sec):.3f}", "-i", str(src), "-frames:v", "1"]
    if width and width > 0:
        args += ["-vf", f"scale={width}:-2:flags=lanczos"]
    args += ["-compression_level", str(quality), str(out_png)]
    r = run_ffmpeg(args, timeout=120)
    return r.returncode == 0 and out_png.is_file()


def extract_frames(src: Path, out_dir: Path, fps: float = 2.0, width: int = 360, prefix: str = "f") -> list[Path]:
    """Sample `fps` frames per second to JPEG thumbnails. Returns them in timestamp order."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in out_dir.glob(f"{prefix}_*.jpg"):
        try:
            stale.unlink()
        except Exception:
            pass
    r = run_ffmpeg(
        [
            "-i", str(src),
            "-vf", f"fps={max(0.1, fps):.3f},scale={width}:-2:flags=lanczos",
            "-q:v", "3",
            str(out_dir / f"{prefix}_%05d.jpg"),
        ],
        timeout=900,
    )
    if r.returncode != 0:
        return []
    return sorted(out_dir.glob(f"{prefix}_*.jpg"))


# --------------------------------------------------------------------------------------------
# Animation Director Audio Integration (adapted from skills/animation-director/scripts/)
# --------------------------------------------------------------------------------------------


def _decode_audio_mono(audio_path: Path, sr: int = 24000):
    """Decode audio file to float32 mono samples using ffmpeg + numpy (or None if unavailable)."""
    try:
        import numpy as np
    except ImportError:
        return None
    p = Path(audio_path)
    if not p.is_file():
        return np.zeros(0, dtype=np.float32)
    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(p), "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
        capture_output=True,
        timeout=120,
        creationflags=NO_WINDOW,
    )
    if r.returncode != 0 or not r.stdout:
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def detect_music_beats(audio_path: Path, band: str = "low", min_gap: float = 0.25, min_rise: float = 5.5) -> list[float]:
    """Return sorted onset/beat timestamps in seconds (adapts animation-director/scripts/music_hits.py)."""
    sr = 24000
    hop = 0.002
    try:
        import numpy as np

        x = _decode_audio_mono(Path(audio_path), sr=sr)
        if x is None or len(x) < sr // 10:
            return []

        if band == "low":
            X = np.fft.rfft(x)
            f = np.fft.rfftfreq(len(x), 1 / sr)
            g = 1.0 / (1.0 + (f / 150.0) ** 8)
            y = np.fft.irfft(X * g, len(x)).astype(np.float32)
        elif band == "high":
            X = np.fft.rfft(x)
            f = np.fft.rfftfreq(len(x), 1 / sr)
            g = 1.0 - 1.0 / (1.0 + (f / 4000.0) ** 8)
            y = np.fft.irfft(X * g, len(x)).astype(np.float32)
        else:
            y = x

        slow_win = 0.030 if band == "low" else 0.010
        n_win, hop_s = max(1, int(slow_win * sr)), int(hop * sr)
        c = np.concatenate([[0.0], np.cumsum(y.astype(np.float64) ** 2)])
        idx = np.arange(0, len(y) - n_win, hop_s)
        if len(idx) < 8:
            return []
        rms = np.sqrt((c[idx + n_win] - c[idx]) / n_win + 1e-12)
        env = 20.0 * np.log10(rms + 1e-9)

        span = int((0.024 if band == "low" else 0.016) / hop)
        if len(env) <= 2 * span + 1:
            return []
        rise = np.zeros_like(env)
        rise[span:-span] = env[2 * span :] - env[: -2 * span]
        top = float(np.percentile(env, 99.5))
        look = max(1, int(0.06 / hop))
        gap = max(1, int(min_gap / hop))
        taken = np.zeros(len(env), dtype=bool)
        hits: list[float] = []
        for i in np.argsort(rise)[::-1]:
            if rise[i] < min_rise:
                break
            if taken[i]:
                continue
            taken[max(0, i - gap) : i + gap + 1] = True
            after = float(env[i : i + look].max())
            if after >= top - 30.0:
                hits.append(round(float(i * hop + slow_win / 2), 3))
        hits.sort()
        return hits
    except ImportError:
        # Pure-Python FFmpeg RMS fallback if numpy is absent
        p = Path(audio_path)
        if not p.is_file():
            return []
        import math
        import struct

        r = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(p), "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
            capture_output=True,
            timeout=60,
            creationflags=NO_WINDOW,
        )
        raw = r.stdout
        if not raw or len(raw) < 1600:
            return []
        step_samples = 160  # 20ms @ 8kHz
        n_frames = len(raw) // (2 * step_samples)
        energies: list[float] = []
        for k in range(n_frames):
            chunk = struct.unpack_from(f"<{step_samples}h", raw, k * step_samples * 2)
            rms = math.sqrt(sum(s * s for s in chunk) / step_samples)
            energies.append(rms)
        if not energies:
            return []
        thresh = sorted(energies)[int(len(energies) * 0.8)] * 1.15
        beats: list[float] = []
        for k in range(1, len(energies) - 1):
            if energies[k] > thresh and energies[k] >= energies[k - 1] and energies[k] >= energies[k + 1]:
                t_s = round(k * 0.02, 3)
                if not beats or t_s - beats[-1] >= min_gap:
                    beats.append(t_s)
        return beats
    except Exception:
        return []


def snap_blueprint_to_beats(
    blueprint: dict,
    beats: list[float],
    tolerance_s: float = 0.35,
) -> tuple[dict, int]:
    """Snap internal shot boundaries to nearby music beats within +/- tolerance_s. Returns `(blueprint, snapped_count)`."""
    if not beats or not isinstance(blueprint, dict):
        return blueprint, 0
    shots = [dict(s) for s in (blueprint.get("shots") or []) if isinstance(s, dict)]
    if len(shots) < 2:
        return blueprint, 0
    fps = max(1, int(blueprint.get("fps") or 30))
    total_frames = max(fps, int(blueprint.get("total_frames") or shots[-1].get("b") or 900))
    tol_f = max(1, int(round(tolerance_s * fps)))
    beat_frames = [int(round(b * fps)) for b in beats if b > 0]
    if not beat_frames:
        return blueprint, 0

    snapped = 0
    for i in range(1, len(shots)):
        cur_a = int(shots[i].get("a") or 0)
        prev_a = int(shots[i - 1].get("a") or 0)
        next_b = int(shots[i].get("b") or total_frames)
        nearest = min(beat_frames, key=lambda bf: abs(bf - cur_a))
        if abs(nearest - cur_a) <= tol_f and nearest >= prev_a + 12 and nearest <= next_b - 12:
            if nearest != cur_a:
                shots[i]["a"] = nearest
                shots[i - 1]["b"] = nearest
                snapped += 1

    ep = dict(blueprint)
    ep["shots"] = shots
    return ep, snapped


def synthesize_shot_sfx_track(
    shots: list[dict],
    total_sec: float,
    out_wav: Path,
    room_tone: str = "office",
    fps: int = 30,
    seed: int = 7,
) -> Path:
    """Synthesize subtle room tone + frame-accurate action SFX track (adapts sound_kit.py)."""
    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    dur = max(2.0, float(total_sec or 10.0))
    sr = 48000

    # Collect frame-accurate hit events from shots
    hits: list[tuple[int, str, float]] = []  # (frame, sound_kind, gain_db)
    for idx, sh in enumerate(shots or []):
        if not isinstance(sh, dict):
            continue
        f_a = max(0, int(sh.get("a") or 0))
        if idx > 0:
            hits.append((f_a, "whoosh", -8.0))
        if sh.get("impact_kick"):
            hits.append((f_a + 2, "impact", -5.0))
        if sh.get("hud_badge"):
            hits.append((f_a + 3, "shimmer", -9.0))
        for sfx_cue in (sh.get("sfx") or [])[:2]:
            low = str(sfx_cue).lower()
            if any(w in low for w in ("impact", "boom", "slam", "hit")):
                hits.append((f_a + 1, "impact", -6.0))
            elif any(w in low for w in ("splash", "water")):
                hits.append((f_a + 1, "splash", -7.0))
            elif any(w in low for w in ("ding", "idea", "sparkle", "flash")):
                hits.append((f_a + 1, "shimmer", -8.0))
            else:
                hits.append((f_a + 1, "tick", -9.0))
        for act in (sh.get("actors") or [])[:1]:
            if not isinstance(act, dict):
                continue
            action_name = str(act.get("action") or "").lower()
            if action_name in ("walk", "march", "run"):
                f_b = int(sh.get("b") or (f_a + 30))
                step_f = f_a + 6
                while step_f < f_b - 6 and len(hits) < 40:
                    hits.append((step_f, "tick", -14.0))
                    step_f += 14
            elif action_name in ("jump", "fall"):
                hits.append((f_a + 4, "whoosh", -8.0))
            elif action_name in ("shock",):
                hits.append((f_a + 2, "impact", -7.0))

    try:
        import wave
        import numpy as np

        n = int(round(dur * sr))
        rng = np.random.default_rng(seed)

        def _env_exp(m: int, decay: float):
            return np.exp(-np.arange(m) / (decay * sr))

        def _fade(x, a: float = 0.005, b: float = 0.01):
            na, nb = min(len(x) // 2, int(a * sr)), min(len(x) // 2, int(b * sr))
            x = x.copy()
            if na:
                x[:na] *= np.linspace(0.0, 1.0, na)
            if nb:
                x[-nb:] *= np.linspace(1.0, 0.0, nb)
            return x

        def _shaped_noise(r_gen, m: int, lo: float, hi: float, tilt: float = 0.0):
            X = np.fft.rfft(r_gen.standard_normal(m))
            f = np.fft.rfftfreq(m, 1 / sr) + 1e-6
            g = 1.0 / (1.0 + (lo / f) ** 4) / (1.0 + (f / hi) ** 4) * (f / 1000.0) ** tilt
            y = np.fft.irfft(X * g, m)
            return y / (np.abs(y).max() + 1e-9)

        def _swept_noise(r_gen, m: int, f0: float, f1: float, width: float = 0.65):
            blk, hop_n = 2048, 512
            src = r_gen.standard_normal(m + blk)
            out = np.zeros(m + blk)
            win = np.hanning(blk)
            f = np.fft.rfftfreq(blk, 1 / sr) + 1e-6
            for s in range(0, m, hop_n):
                t_rel = s / max(1, m)
                fc = f0 * (f1 / f0) ** t_rel
                g = np.exp(-0.5 * (np.log2(f / fc) / width) ** 2)
                out[s : s + blk] += np.fft.irfft(np.fft.rfft(src[s : s + blk] * win) * g, blk) * win
            out = out[:m]
            return out / (np.abs(out).max() + 1e-9)

        def _sound_impact(r_gen):
            m = int(0.45 * sr)
            t = np.arange(m) / sr
            f = 46.0 + 95.0 * np.exp(-t / 0.035)
            body = np.sin(2 * np.pi * np.cumsum(f) / sr) * _env_exp(m, 0.12)
            knock = _shaped_noise(r_gen, m, 150, 2500, -0.6) * _env_exp(m, 0.018) * 0.5
            return _fade(body * 0.9 + knock, 0.001, 0.04) * 0.7, 0.0

        def _sound_whoosh(r_gen):
            m = int(0.48 * sr)
            t = np.arange(m) / m
            peak = 0.58
            amp = np.where(t < peak, (t / peak) ** 2.2, ((1.0 - t) / (1.0 - peak)) ** 1.6)
            y = _swept_noise(r_gen, m, 350, 3800, 0.7) * amp
            return _fade(y, 0.01, 0.03) * 0.65, peak * m / sr

        def _sound_tick(r_gen):
            m = int(0.08 * sr)
            t = np.arange(m) / sr
            y = (
                np.sin(2 * np.pi * 1850 * t) * _env_exp(m, 0.011) * 0.65
                + _shaped_noise(r_gen, m, 1800, 8000) * _env_exp(m, 0.003) * 0.35
            )
            return _fade(y, 0.0005, 0.01) * 0.55, 0.0

        def _sound_shimmer(r_gen):
            m = int(0.75 * sr)
            t = np.arange(m) / sr
            y = np.zeros(m)
            for k, freq in enumerate([2093, 2637, 3136, 3951]):
                st = int((0.025 * k) * sr)
                rem = m - st
                if rem > 0:
                    y[st:] += np.sin(2 * np.pi * freq * t[:rem]) * _env_exp(rem, 0.18 - 0.02 * k) / (1 + 0.35 * k)
            return _fade(y / (np.abs(y).max() + 1e-9), 0.003, 0.15) * 0.4, 0.0

        def _sound_splash(r_gen):
            m = int(0.48 * sr)
            y = _shaped_noise(r_gen, m, 900, 8500, -0.2) * _env_exp(m, 0.10)
            return _fade(y / (np.abs(y).max() + 1e-9), 0.002, 0.06) * 0.5, 0.0

        synth_map = {
            "impact": _sound_impact,
            "whoosh": _sound_whoosh,
            "tick": _sound_tick,
            "shimmer": _sound_shimmer,
            "splash": _sound_splash,
        }

        tone_key = str(room_tone or "office").strip().lower()
        tone_cfg = {
            "none": None,
            "street": (80, 1400, -0.9, 0.018),
            "wind": (80, 1400, -0.9, 0.018),
            "night": (60, 900, -1.1, 0.015),
            "office": (45, 420, -1.4, 0.014),
            "room": (45, 420, -1.4, 0.014),
        }.get(tone_key, (45, 420, -1.4, 0.014))

        if tone_cfg is None:
            mix = np.zeros((n, 2), dtype=np.float64)
        else:
            lo, hi, tilt, lvl = tone_cfg
            t_arr = np.arange(n) / sr
            chans = []
            for c in range(2):
                y_t = _shaped_noise(rng, n, lo, hi, tilt)
                lfo = 0.7 + 0.3 * np.sin(2 * np.pi * (0.11 + 0.04 * c) * t_arr + c)
                chans.append(y_t * lfo * lvl)
            mix = np.stack(chans, 1)
            fade_n = min(n // 2, int(0.35 * sr))
            if fade_n > 0:
                mix[:fade_n] *= np.linspace(0.0, 1.0, fade_n)[:, None]
                mix[-fade_n:] *= np.linspace(1.0, 0.0, fade_n)[:, None]

        for frame_num, kind, gain_db in hits[:48]:
            fn = synth_map.get(kind, _sound_tick)
            y_fx, lead = fn(np.random.default_rng(seed + frame_num * 31))
            y_fx = y_fx * (10.0 ** (gain_db / 20.0))
            start_s = int(round((frame_num / max(1, fps)) * sr - lead * sr))
            s0, s1 = max(0, start_s), min(n, start_s + len(y_fx))
            if s1 > s0:
                seg = y_fx[s0 - start_s : s1 - start_s]
                mix[s0:s1, 0] += seg * 0.9
                mix[s0:s1, 1] += seg * 0.9

        peak = float(np.abs(mix).max())
        if peak > 0.89:
            mix = mix * (0.89 / peak)
        pcm = (np.clip(mix, -1.0, 1.0) * 32767.0).astype("<i2")
        with wave.open(str(out_wav), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())
        return out_wav
    except Exception:
        run_ffmpeg(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{dur:.3f}", "-c:a", "pcm_s16le", str(out_wav)])
        return out_wav
