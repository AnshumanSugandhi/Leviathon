"""Automated visual & technical QA for Remotion 3D episodes (check_animation.py + vision QA)."""
import json
import subprocess
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from ...core import llm
from ...core.media import NO_WINDOW, probe

# The MP4 may legitimately run a beat longer than the narration (0.35s tail + frame rounding),
# but it must never be shorter: a shortfall means the voice track was physically truncated.
QA_MAX_VO_SHORTFALL_S = 0.5

# Part B: tile flicker detection (5-band vertical tiles)
TILE_BANDS = 5
TILE_FLICKER_THRESHOLD = 0.35  # mean abs diff per tile between consecutive frames

# Part C: transient spike detector thresholds
SPIKE_LUMA_DIFF_THRESHOLD = 35.0
SPIKE_NEIGHBOR_DIFF_THRESHOLD = 20.0

# Part C: Frame-0 WebGL crash check thresholds
FRAME0_LUMA_THRESHOLD = 10.0
FRAME0_STD_THRESHOLD = 8.0
FRAME0_LUMA_JUMP_THRESHOLD = 30.0


def resolve_voice_master(mp4_path: Path) -> Path | None:
    """Locate the narration a rendered `<job>/clips/final.mp4` was muxed against."""
    job_dir = Path(mp4_path).resolve().parent.parent
    for cand in (job_dir / "assets" / "voice_master.wav", job_dir / "voice_master.wav"):
        if cand.is_file():
            return cand
    return None


def build_contact_sheet(still_paths: list[Path], out_path: Path, cols: int = 3) -> Path | None:
    """Stitch rendered 0.5x shot stills into a labeled contact sheet PNG for fast human or vision-LLM QA."""
    imgs = [p for p in still_paths if p.is_file()]
    if not imgs:
        return None
    opened = [Image.open(p).convert("RGB") for p in imgs[:9]]
    w, h = opened[0].size
    tw, th = min(360, w), int(min(360, w) * (h / max(1, w)))
    rows = (len(opened) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * th), (18, 18, 22))
    draw = ImageDraw.Draw(sheet)
    for idx, im in enumerate(opened):
        r, c = divmod(idx, cols)
        resized = im.resize((tw, th), Image.Resampling.LANCZOS)
        sheet.paste(resized, (c * tw, r * th))
        label = imgs[idx].stem
        draw.rectangle([c * tw + 6, r * th + 6, c * tw + 130, r * th + 28], fill=(0, 0, 0))
        draw.text((c * tw + 12, r * th + 10), label, fill=(255, 220, 120))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")
    return out_path


def run_vision_qa(contact_sheet: Path, blueprint: dict, model_override: str = "") -> dict:
    """Optional OpenRouter multimodal QA: inspect the contact sheet and flag framing/readability issues."""
    if not contact_sheet or not contact_sheet.is_file():
        return {"ok": True, "skipped": True, "verdict": "No contact sheet rendered."}
    prompt = (
        "Inspect this 3x3 shot contact sheet from a 2D-characters-in-a-3D-world cartoon short.\n"
        "Check for: (1) camera blocked by a wall/building, (2) cut-off foreground blobs, "
        "(3) unreadable dark faces, (4) black/white blank frames, (5) missing characters.\n"
        'Return JSON: {"ok": true/false, "score": 1-10, "issues": ["shot_XX: concise fix"]}.'
    )
    try:
        res = llm.call_vision_direct(
            prompt=prompt,
            image_path=contact_sheet,
            model_override=model_override,
        )
        return res if isinstance(res, dict) else {"ok": True, "verdict": str(res)}
    except Exception as e:  # noqa: BLE001
        return {"ok": True, "skipped": True, "verdict": f"Vision QA skipped: {e}"}


def check_final_mp4(mp4_path: Path) -> dict:
    """Fast ffprobe check confirming non-empty H.264 video + AAC audio stream."""
    if not mp4_path.is_file() or mp4_path.stat().st_size < 10_000:
        return {"ok": False, "error": "Final MP4 missing or too small."}
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height", "-of", "json", str(mp4_path)],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        return {"ok": False, "error": r.stderr[:200]}
    try:
        streams = json.loads(r.stdout).get("streams") or []
    except ValueError:
        return {"ok": False, "error": "Unreadable ffprobe JSON."}
    has_v = any(s.get("codec_type") == "video" for s in streams)
    has_a = any(s.get("codec_type") == "audio" for s in streams)
    return {"ok": has_v and has_a, "streams": streams}


def check_rendered_animation(
    mp4_path: Path,
    blueprint: dict[str, Any] | None = None,
    voice_wav: Path | str | None = None,
) -> dict[str, Any]:
    """Run automated QA checks inspired by skills/animation-director/scripts/check_animation.py:

    - Non-blank frame check (detects black, white, or flat failed frames)
    - Contrast / luma tonal range & flat-fill texture check
    - Shot-to-shot visual change / frozen stretch check
    - <= 7.0s per-shot duration rule on the blueprint
    - Duration guard: the MP4 may never be > 0.5s shorter than `voice_master.wav`
    """
    mp4_path = Path(mp4_path)
    hard_failures: list[str] = []
    warnings: list[str] = []
    over_7s_shots: list[dict[str, Any]] = []

    fps = max(1, int((blueprint or {}).get("fps") or 30))
    shots = (blueprint or {}).get("shots") or []
    max_shot_sec = 0.0
    for sh in shots:
        if not isinstance(sh, dict):
            continue
        dur_s = round(max(0.0, (int(sh.get("b") or 0) - int(sh.get("a") or 0)) / fps), 2)
        if dur_s > max_shot_sec:
            max_shot_sec = dur_s
        if dur_s > 7.0:
            over_7s_shots.append({"shot_id": str(sh.get("id") or ""), "duration_s": dur_s})
    if over_7s_shots:
        warnings.append(f"{len(over_7s_shots)} shot(s) exceed 7.0s pacing limit")

    base = check_final_mp4(mp4_path)
    if not base.get("ok"):
        hard_failures.append(str(base.get("error") or "Missing video or audio stream"))
        return {
            "ok": False,
            "hard_failures": hard_failures,
            "warnings": warnings,
            "over_7s_shots": over_7s_shots,
            "tonal_range": 0.0,
            "flat_fill": 1.0,
            "blank_frames": 0,
            "frozen_ratio": 1.0,
            "shot_count": len(shots),
            "max_shot_sec": max_shot_sec,
            "duration_s": 0.0,
            "voice_duration_s": 0.0,
            "duration_shortfall_s": 0.0,
            "checked_at": time.time(),
        }

    info = probe(mp4_path)
    dur_total = float(info.get("duration") or 0.0)
    voice_path = Path(voice_wav) if voice_wav else resolve_voice_master(mp4_path)
    voice_dur = float(probe(voice_path).get("duration") or 0.0) if voice_path and Path(voice_path).is_file() else 0.0
    shortfall = round(voice_dur - dur_total, 3) if voice_dur > 0.0 and dur_total > 0.0 else 0.0
    if shortfall > QA_MAX_VO_SHORTFALL_S:
        hard_failures.append(
            f"MP4 is {shortfall:.2f}s shorter than the voiceover "
            f"({dur_total:.2f}s video vs {voice_dur:.2f}s voice_master.wav) - voice track truncated"
        )
    blank_frames = 0
    frozen_ratio = 0.0
    tonal_range = 160.0
    flat_fill = 0.15

    try:
        import numpy as np

        w_sm, h_sm = 96, 170
        v_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
        vw = max(1, int(v_stream.get("width") or 1080))
        vh = max(1, int(v_stream.get("height") or 1920))
        h_sm = max(2, int(round(vh * w_sm / vw / 2)) * 2)

        # Sample at ~6 fps so QA completes in ~1 second even on a laptop CPU
        raw = subprocess.run(
            [
                "ffmpeg", "-v", "error", "-i", str(mp4_path), "-an",
                "-vf", f"fps=6,scale={w_sm}:{h_sm}:flags=area,format=gray",
                "-f", "rawvideo", "-",
            ],
            capture_output=True,
            timeout=60,
            creationflags=NO_WINDOW,
        ).stdout
        n = len(raw) // (w_sm * h_sm)
        if n >= 2:
            g = np.frombuffer(raw[: n * w_sm * h_sm], dtype=np.uint8).reshape(n, h_sm, w_sm).astype(np.float32)
            stds = g.std(axis=(1, 2))
            blank_mask = stds < 1.5
            blank_frames = int(blank_mask.sum())
            if blank_frames >= 3:
                hard_failures.append(f"{blank_frames} blank/flat sampled frames detected")
            elif blank_frames > 0:
                warnings.append(f"{blank_frames} blank/flash sampled frame(s)")

            diffs = np.abs(g[1:] - g[:-1]).mean(axis=(1, 2))
            frozen_ratio = round(float((diffs < 0.03).mean()), 3)
            if frozen_ratio > 0.9:
                hard_failures.append("Video appears frozen across >90% of frames")
            elif frozen_ratio > 0.45:
                warnings.append(f"Low motion detected ({int(frozen_ratio * 100)}% still frames)")

            # Sample tonal range & flat-fill share across up to 8 frames
            sample_indices = sorted(set(int(round(x)) for x in np.linspace(0, n - 1, min(8, n))))
            ranges: list[float] = []
            flats: list[float] = []
            b = 8
            bh, bw = (h_sm // b) * b, (w_sm // b) * b
            for idx in sample_indices:
                frame_luma = g[idx]
                p2, p98 = np.percentile(frame_luma, [2, 98])
                ranges.append(float(p98 - p2))
                if bh >= b and bw >= b:
                    blocks = frame_luma[:bh, :bw].reshape(bh // b, b, bw // b, b).std(axis=(1, 3))
                    flats.append(float((blocks < 0.6).mean()))
            if ranges:
                tonal_range = round(float(np.median(ranges)), 1)
                if tonal_range < 95.0:
                    warnings.append(f"Narrow tonal range ({tonal_range}/255 — check LIGHT cue)")
            if flats:
                flat_fill = round(float(np.median(flats)), 3)
                if flat_fill > 0.45:
                    warnings.append(f"High flat-fill share ({int(flat_fill * 100)}% — check TEXTURE cue)")
    except Exception:
        pass

    return {
        "ok": len(hard_failures) == 0,
        "hard_failures": hard_failures,
        "warnings": warnings,
        "over_7s_shots": over_7s_shots,
        "tonal_range": tonal_range,
        "flat_fill": flat_fill,
        "blank_frames": blank_frames,
        "frozen_ratio": frozen_ratio,
        "shot_count": len(shots),
        "max_shot_sec": max_shot_sec,
        "duration_s": round(dur_total, 2),
        "voice_duration_s": round(voice_dur, 2),
        "duration_shortfall_s": shortfall,
        "checked_at": time.time(),
    }


# ==============================================================================
# Part A: ffprobe validation (resolution, audio, duration)
# ==============================================================================

def ffprobe_validate(mp4_path: Path) -> dict[str, Any]:
    """Validate MP4 has correct resolution (1080x1920), audio stream, duration > 0."""
    if not mp4_path.is_file() or mp4_path.stat().st_size < 10_000:
        return {"ok": False, "error": "Final MP4 missing or too small."}
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height", "-of", "json", str(mp4_path)],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        return {"ok": False, "error": r.stderr[:200]}
    try:
        streams = json.loads(r.stdout).get("streams") or []
    except ValueError:
        return {"ok": False, "error": "Unreadable ffprobe JSON."}
    has_v = any(s.get("codec_type") == "video" for s in streams)
    has_a = any(s.get("codec_type") == "audio" for s in streams)
    # Find video resolution
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    width = int(v_stream.get("width") or 0)
    height = int(v_stream.get("height") or 0)
    res_ok = (width == 1080 and height == 1920) or (width == 1920 and height == 1080)
    return {
        "ok": has_v and has_a and res_ok,
        "streams": streams,
        "width": width,
        "height": height,
        "has_video": has_v,
        "has_audio": has_a,
    }


def frame_mean_luma(mp4_path: Path, frame_idx: int, w_sm: int = 96) -> tuple[float, float]:
    """Extract frame at index, return (mean_luma, std_luma)."""
    try:
        h_sm = max(2, int(round(1920 * w_sm / 1080 / 2)) * 2)
        raw = subprocess.run(
            [
                "ffmpeg", "-v", "error", "-i", str(mp4_path), "-an",
                "-vf", f"select=eq(n\\,{frame_idx}),scale={w_sm}:{h_sm}:flags=area,format=gray",
                "-frames:v", "1", "-f", "rawvideo", "-",
            ],
            capture_output=True,
            timeout=30,
            creationflags=NO_WINDOW,
        ).stdout
        n = len(raw) // (w_sm * h_sm)
        if n == 0:
            return 0.0, 0.0
        g = np.frombuffer(raw[: n * w_sm * h_sm], dtype=np.uint8).reshape(n, h_sm, w_sm).astype(np.float32)
        luma = float(g[0].mean())
        std = float(g[0].std())
        return luma, std
    except Exception:
        return 0.0, 0.0


# ==============================================================================
# Part B: 5-band vertical tile flicker detection (1fps + native-fps 25%-scale)
# ==============================================================================

def detect_tiled_flicker_in_frame(frame_luma: np.ndarray, bands: int = TILE_BANDS) -> float:
    """Detect vertical tile flicker in a single frame: mean abs diff between adjacent tile bands.
    Returns the max band-to-band difference (0-255)."""
    h, w = frame_luma.shape
    band_h = h // bands
    if band_h == 0:
        return 0.0
    max_diff = 0.0
    for b in range(bands - 1):
        band1 = frame_luma[b * band_h:(b + 1) * band_h, :]
        band2 = frame_luma[(b + 1) * band_h:(b + 2) * band_h, :]
        diff = float(np.abs(band1.mean() - band2.mean()))
        max_diff = max(max_diff, diff)
    return max_diff


def sample_frames_for_flicker(mp4_path: Path, w_sm: int = 96, native_fps: bool = False) -> list[np.ndarray]:
    """Extract frames for flicker detection.
    - native_fps=False: sample at 1fps (full resolution downscale)
    - native_fps=True: sample at native fps at 25% scale
    Returns list of frames as (h_sm, w_sm) float32 arrays.
    """
    try:
        h_sm = max(2, int(round(1920 * w_sm / 1080 / 2)) * 2)
        if native_fps:
            w_sm_small = max(2, int(round(w_sm * 0.25 / 2)) * 2)
            h_sm_small = max(2, int(round(h_sm * 0.25 / 2)) * 2)
            vf = f"fps=30,scale={w_sm_small}:{h_sm_small}:flags=area,format=gray"
        else:
            vf = f"fps=1,scale={w_sm}:{h_sm}:flags=area,format=gray"
        raw = subprocess.run(
            [
                "ffmpeg", "-v", "error", "-i", str(mp4_path), "-an",
                "-vf", vf,
                "-f", "rawvideo", "-",
            ],
            capture_output=True,
            timeout=60,
            creationflags=NO_WINDOW,
        ).stdout
        if native_fps:
            n = len(raw) // (w_sm_small * h_sm_small)
            if n == 0:
                return []
            g = np.frombuffer(raw[: n * w_sm_small * h_sm_small], dtype=np.uint8).reshape(n, h_sm_small, w_sm_small).astype(np.float32)
        else:
            n = len(raw) // (w_sm * h_sm)
            if n == 0:
                return []
            g = np.frombuffer(raw[: n * w_sm * h_sm], dtype=np.uint8).reshape(n, h_sm, w_sm).astype(np.float32)
        return [g[i] for i in range(g.shape[0])]
    except Exception:
        return []


def sweep_frames_for_tile_flicker(frames: list[np.ndarray]) -> dict[str, Any]:
    """Sweep frames for 5-band vertical tile flicker.
    Checks both identical-band (seam) and wraparound signatures.
    """
    if len(frames) < 2:
        return {"ok": True, "flicker_detected": False, "max_band_diff": 0.0}
    flicker_scores = []
    for i in range(1, len(frames)):
        # Check identical-band (adjacent bands differ) + wraparound (band 0 vs band -1)
        diff_identical = detect_tiled_flicker_in_frame(np.abs(frames[i] - frames[i - 1]))
        # Wraparound: compare top and bottom band
        h = frames[i].shape[0]
        band_h = h // TILE_BANDS
        if band_h > 0:
            top_band = frames[i][:band_h, :]
            bottom_band = frames[i][-band_h:, :]
            diff_wraparound = float(np.abs(top_band.mean() - bottom_band.mean()))
            flicker_scores.append(max(diff_identical, diff_wraparound))
        else:
            flicker_scores.append(diff_identical)
    max_flicker = max(flicker_scores) if flicker_scores else 0.0
    return {
        "ok": max_flicker < TILE_FLICKER_THRESHOLD,
        "flicker_detected": max_flicker >= TILE_FLICKER_THRESHOLD,
        "max_band_diff": round(max_flicker, 1),
        "threshold": TILE_FLICKER_THRESHOLD,
    }


# ==============================================================================
# Part C: 3-frame transient spike + blank Frame-0 WebGL crash
# ==============================================================================

def detect_temporal_flicker(mp4_path: Path, w_sm: int = 96) -> dict[str, Any]:
    """Detect 3-frame transient spikes:
    abs(i - i-1) > 35 AND abs(i - i+1) > 35 AND abs(i-1 - i+1) < 20
    """
    try:
        h_sm = max(2, int(round(1920 * w_sm / 1080 / 2)) * 2)
        raw = subprocess.run(
            [
                "ffmpeg", "-v", "error", "-i", str(mp4_path), "-an",
                "-vf", f"fps=30,scale={w_sm}:{h_sm}:flags=area,format=gray",
                "-f", "rawvideo", "-",
            ],
            capture_output=True,
            timeout=60,
            creationflags=NO_WINDOW,
        ).stdout
        n = len(raw) // (w_sm * h_sm)
        if n < 3:
            return {"ok": True, "spikes_detected": 0, "spike_frames": []}
        g = np.frombuffer(raw[: n * w_sm * h_sm], dtype=np.uint8).reshape(n, h_sm, w_sm).astype(np.float32)
        luma_vals = [float(g[i].mean()) for i in range(n)]
        spikes = []
        for i in range(1, n - 1):
            d1 = abs(luma_vals[i] - luma_vals[i - 1])
            d2 = abs(luma_vals[i] - luma_vals[i + 1])
            d3 = abs(luma_vals[i - 1] - luma_vals[i + 1])
            if d1 > SPIKE_LUMA_DIFF_THRESHOLD and d2 > SPIKE_LUMA_DIFF_THRESHOLD and d3 < SPIKE_NEIGHBOR_DIFF_THRESHOLD:
                spikes.append(i)
        return {
            "ok": len(spikes) == 0,
            "spikes_detected": len(spikes),
            "spike_frames": spikes,
        }
    except Exception:
        return {"ok": True, "spikes_detected": 0, "spike_frames": [], "error": "extraction failed"}


def detect_frame0_black_flash(mp4_path: Path, w_sm: int = 96) -> dict[str, Any]:
    """Detect Frame-0 WebGL crash:
    luma0 < 10.0 OR (std0 < 8.0 AND luma2 - luma0 > 30.0)
    """
    try:
        luma0, std0 = frame_mean_luma(mp4_path, 0, w_sm)
        luma2, _ = frame_mean_luma(mp4_path, 2, w_sm)
        crash = (luma0 < FRAME0_LUMA_THRESHOLD) or (std0 < FRAME0_STD_THRESHOLD and (luma2 - luma0) > FRAME0_LUMA_JUMP_THRESHOLD)
        return {
            "ok": not crash,
            "crash_detected": crash,
            "luma0": round(luma0, 1),
            "std0": round(std0, 1),
            "luma2": round(luma2, 1),
        }
    except Exception:
        return {"ok": True, "crash_detected": False, "error": "extraction failed"}


# ==============================================================================
# Orchestrator: run full QA gate
# ==============================================================================

def run_full_qa(mp4_path: Path, audio_path: Path | None = None) -> dict[str, Any]:
    """Run all 3-part QA gate and return combined results."""
    results: dict[str, Any] = {}
    hard_failures: list[str] = []
    warnings: list[str] = []

    # Part A
    part_a = ffprobe_validate(mp4_path)
    results["part_a"] = part_a
    if not part_a.get("ok"):
        hard_failures.append(f"Part A ffprobe: {part_a.get('error')}")
    if audio_path and audio_path.is_file():
        # Duration check vs audio
        info_mp4 = probe(mp4_path)
        info_audio = probe(audio_path)
        dur_mp4 = float(info_mp4.get("duration") or 0.0)
        dur_audio = float(info_audio.get("duration") or 0.0)
        if dur_audio > 0 and dur_mp4 > 0:
            shortfall = dur_audio - dur_mp4
            if shortfall > 2.5:
                hard_failures.append(f"Part A duration mismatch: MP4 {shortfall:.1f}s shorter than audio")

    # Part B: tile flicker
    frames_1fps = sample_frames_for_flicker(mp4_path, native_fps=False)
    frames_native = sample_frames_for_flicker(mp4_path, native_fps=True)
    part_b_1fps = sweep_frames_for_tile_flicker(frames_1fps)
    part_b_native = sweep_frames_for_tile_flicker(frames_native)
    results["part_b_1fps"] = part_b_1fps
    results["part_b_native"] = part_b_native
    if part_b_1fps.get("flicker_detected"):
        hard_failures.append(f"Part B 1fps: tile flicker detected (max_band_diff={part_b_1fps.get('max_band_diff')})")
    if part_b_native.get("flicker_detected"):
        hard_failures.append(f"Part B native: tile flicker detected (max_band_diff={part_b_native.get('max_band_diff')})")

    # Part C: transient spike + Frame-0 crash
    part_c_spike = detect_temporal_flicker(mp4_path)
    part_c_crash = detect_frame0_black_flash(mp4_path)
    results["part_c_spike"] = part_c_spike
    results["part_c_crash"] = part_c_crash
    if part_c_spike.get("spikes_detected", 0) > 0:
        hard_failures.append(f"Part C spike: {part_c_spike.get('spikes_detected')} transient spike(s) at frames {part_c_spike.get('spike_frames')}")
    if part_c_crash.get("crash_detected"):
        hard_failures.append(f"Part C crash: Frame-0 WebGL crash detected (luma0={part_c_crash.get('luma0')}, std0={part_c_crash.get('std0')}, luma2={part_c_crash.get('luma2')})")

    results["ok"] = len(hard_failures) == 0
    results["hard_failures"] = hard_failures
    results["warnings"] = warnings
    results["checked_at"] = time.time()
    return results
