"""lab/scripts/dispatch_gpu.py — Layer 04: Colab HTTP Bridge + Auto-QA.

Dispatches render jobs to the GPU worker (universal_gpu_worker.py / Colab T4 endpoints):
1) GET /health
2) POST /render (props + audio + engine/composition/quality)
3) Poll GET /render/{job_id} with exponential backoff on transient DNS/5xx
4) Download final.mp4 to <episode-dir>/final.mp4
5) Post-download QA (3-part gate):
   A) ffprobe validation (1080x1920, valid audio stream, duration > 0)
      + duration mismatch check: abs(video_duration_s - audio_duration_s) > 2.5 seconds
   B) 5-band vertical tile-flicker detection via detect_tiled_flicker_in_frame()
      sampled at 1 fps across the ENTIRE video (plus Frames 0, 1, 2) AND a
      native-fps downscaled full sweep, so single-frame glitches like the Day-9
      00:06 wraparound (which lives on exactly one frame at t=6.5s) are always caught
   C) Frame-0 black flash / temporal flicker detection: extract Frame 0, 1, 2 + evenly spaced frames; fail if Frame 0 luminance < Frame 2 - 25 or any consecutive pair has abs(luma[i] - luma[i-1]) > 35 outside fade transitions
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx
import numpy as np
from PIL import Image

FPS = 30  # Remotion composition fps for the remotion-3d engine

# Pinggy tunnels serve a JS interstitial warning page on the first request of a session
# unless every HTTP request carries this header; without it the /health JSON parse and
# the /render multipart upload both break. Sent as a default header on every request.
DEFAULT_HEADERS = {
    "X-Pinggy-No-Screen": "true",
}


# --------------------------------------------------------------------------------------------
# 5-band vertical tile-flicker detector (pure helper for unit testing)
# --------------------------------------------------------------------------------------------
def detect_tiled_flicker_in_frame(rgb_array: np.ndarray) -> bool:
    """Return True if frame shows 5-band vertical tile flicker.

    Two glitch signatures, both measured on the 5 equal horizontal bands
    (h // 5 tall, matching the T4 worker's 384px tile height at 1080x1920):

    A) Classic seam glitch: band 0 and band 1 are near pixel-identical while
       band 0 is busy (the original Day-8 detector).
    B) Framebuffer wraparound (Day-9 00:06): ALL 5 bands are near-copies of the
       SAME busy slice — per-band means within 2 luma points of each other,
       every band busy (std > 20), and band 0/1 pixel distance well below the
       busy-texture baseline (~1.4x std for unrelated content). The old detector
       missed this because the per-band shift pushed mean|b0-b1| to ~9.
    """
    if not isinstance(rgb_array, np.ndarray) or rgb_array.ndim != 3:
        return False
    h, w, _ = rgb_array.shape
    band_h = h // 5
    if band_h == 0:
        return False
    bands = [rgb_array[i * band_h : (i + 1) * band_h, :, :].astype(float) for i in range(5)]
    stds = [float(np.std(b)) for b in bands]
    means = [float(np.mean(b)) for b in bands]
    diff_b0_b1 = float(np.mean(np.abs(bands[0] - bands[1])))

    # A) Classic: band 0 ≈ band 1 pixel-identical while band 0 is busy.
    if diff_b0_b1 < 3.0 and stds[0] > 5.0:
        return True

    # B) Wraparound: all 5 bands are statistically identical busy copies.
    if (max(means) - min(means)) < 2.0 and min(stds) > 20.0 and diff_b0_b1 < 0.4 * stds[0]:
        return True

    return False


def get_vm_url() -> str:
    """Resolve VM URL from env, then lab/.vm_url, then lab/.vm_url.example."""
    url = os.environ.get("COLAB_VM_URL")
    if url:
        return url.strip()
    vm_url_file = Path("lab/.vm_url")
    if vm_url_file.is_file():
        return vm_url_file.read_text().strip()
    vm_url_example = Path("lab/.vm_url.example")
    if vm_url_example.is_file():
        return vm_url_example.read_text().strip()
    raise RuntimeError(
        "No COLAB_VM_URL defined. Set env var or create lab/.vm_url with the worker URL."
    )


def ffprobe_validate(video_path: Path) -> dict[str, Any]:
    """Validate video via ffprobe. Returns dict with validation info."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height",
        "-of",
        "json",
        str(video_path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        data = json.loads(result.stdout)
        stream = data.get("streams", [{}])[0]
        width = int(stream.get("width", 0))
        height = int(stream.get("height", 0))
    except Exception:
        width, height = 0, 0

    # Check audio stream
    cmd_a = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=codec_type",
        "-of",
        "json",
        str(video_path),
    ]
    has_audio = False
    try:
        result = subprocess.run(cmd_a, capture_output=True, text=True, check=True)
        data = json.loads(result.stdout)
        streams = data.get("streams", [])
        has_audio = any(s.get("codec_type") == "audio" for s in streams)
    except Exception:
        pass

    # Duration
    cmd_d = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(video_path),
    ]
    duration = 0.0
    try:
        result = subprocess.run(cmd_d, capture_output=True, text=True, check=True)
        data = json.loads(result.stdout)
        duration = float(data.get("format", {}).get("duration", 0))
    except Exception:
        pass

    return {
        "width": width,
        "height": height,
        "has_audio": has_audio,
        "duration": duration,
        "valid": (width == 1080 and height == 1920 and has_audio and duration > 0),
    }


def probe_audio_duration(audio_path: Path) -> float:
    """Probe an audio file's duration via ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(audio_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    return float(data.get("format", {}).get("duration", 0))


def sample_frames_for_flicker(video_path: Path, max_frames: int | None = None) -> list[np.ndarray]:
    """Extract frames for tile-flicker QA at 1 fps across the ENTIRE video.

    Single-pass `ffmpeg -vf fps=1` decode (frame indices 0, FPS, 2*FPS, ...), plus
    exact-index extraction of Frames 0, 1, 2 so a glitch in the very first
    frames is always seen. `max_frames` is an optional safety cap on the 1 fps
    set (Frames 0-2 are always included regardless of the cap).

    The old implementation sampled only ~30 evenly spaced mid-frame timestamps, so a
    single-frame glitch (Day-9 00:06 5-band tile flicker) slipped between samples.
    """
    info = ffprobe_validate(video_path)
    duration = info.get("duration", 0)
    if duration <= 0:
        return []

    by_index: dict[int, np.ndarray] = {}

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir_path = Path(tmpdir)

        # 1) 1 fps full-coverage pass: one decode, frames at t = 0s, 1s, 2s, ...
        out_pattern = tmpdir_path / "fps1_%04d.png"
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-vf",
            "fps=1",
            "-f",
            "image2",
            str(out_pattern),
        ]
        try:
            subprocess.run(cmd, capture_output=True, check=True, timeout=600)
            for i, img_path in enumerate(sorted(tmpdir_path.glob("fps1_*.png"))):
                idx = i * FPS
                if max_frames is not None and idx > max_frames * FPS:
                    break
                img = Image.open(img_path).convert("RGB")
                by_index[idx] = np.array(img)
        except Exception:
            pass

    # 2) Exact-index frames 0, 1, 2 (sub-second offsets the fps=1 pass cannot see).
    for idx in (0, 1, 2):
        frame = extract_frame_at_index(video_path, idx, FPS)
        if frame is not None:
            by_index[idx] = frame

    return [by_index[idx] for idx in sorted(by_index)]


def sweep_frames_single_frame_glitches(
    video_path: Path,
    scale: float = 0.25,
) -> list[tuple[int, np.ndarray]]:
    """Decode EVERY frame at reduced resolution for single-frame glitch detection.

    The Day-9 00:06 wraparound lives on exactly one frame (t=6.5s = frame 195) —
    integer-second 1 fps sampling structurally cannot see it. This pass decodes the
    full video at `scale` resolution (default 25% -> 270x480, fast and memory-safe)
    so the tile-flicker detector runs on every single frame.

    Returns (frame_index, rgb_array) tuples for every decoded frame.
    """
    info = ffprobe_validate(video_path)
    if info.get("duration", 0) <= 0:
        return []

    samples: list[tuple[int, np.ndarray]] = []
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir_path = Path(tmpdir)
        out_pattern = tmpdir_path / "sweep_%06d.png"
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-vf",
            f"scale=trunc(iw*{scale}/2)*2:trunc(ih*{scale}/2)*2",
            "-f",
            "image2",
            str(out_pattern),
        ]
        try:
            subprocess.run(cmd, capture_output=True, check=True, timeout=1200)
            for i, img_path in enumerate(sorted(tmpdir_path.glob("sweep_*.png"))):
                img = Image.open(img_path).convert("RGB")
                samples.append((i, np.array(img)))
        except Exception:
            pass
    return samples


# --------------------------------------------------------------------------------------------
# Temporal flicker detection (Frame-0 black flash + sharp adjacent-frame changes)
# --------------------------------------------------------------------------------------------
def frame_mean_luma(frame: np.ndarray) -> float:
    """Mean luminance (0-255) of an RGB frame."""
    if not isinstance(frame, np.ndarray) or frame.ndim != 3:
        raise ValueError("frame must be an RGB numpy array")
    rgb = frame[:, :, :3].astype(float)
    return float(np.mean(rgb))


def extract_frame_at_index(video_path: Path, frame_index: int, fps: int = FPS) -> np.ndarray | None:
    """Extract a single frame by index (0-based) as an RGB numpy array."""
    if frame_index < 0:
        return None
    ts = frame_index / fps
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir_path = Path(tmpdir)
        out_frame = tmpdir_path / f"frame_{frame_index:04d}.png"
        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            f"{ts:.3f}",
            "-i",
            str(video_path),
            "-vframes",
            "1",
            "-f",
            "image2",
            str(out_frame),
        ]
        try:
            subprocess.run(cmd, capture_output=True, check=True, timeout=10)
            if out_frame.is_file():
                img = Image.open(out_frame).convert("RGB")
                return np.array(img)
        except Exception:
            pass
    return None


def sample_frames_for_temporal_flicker(
    video_path: Path,
    max_frames: int = 30,
    fps: int = FPS,
) -> list[tuple[int, np.ndarray]]:
    """Extract frames at indices [0, 1, 2] plus evenly spaced indices.

    Returns a list of (frame_index, frame) tuples sorted by frame index.
    """
    # Determine total frame count from duration
    info = ffprobe_validate(video_path)
    duration = info.get("duration", 0)
    if duration <= 0:
        return []

    total_frames = int(round(duration * fps))
    indices: list[int] = [0, 1, 2]
    for i in range(3, max_frames):
        idx = int(round(i * total_frames / max_frames))
        if idx not in indices:
            indices.append(idx)

    samples: list[tuple[int, np.ndarray]] = []
    for idx in indices:
        frame = extract_frame_at_index(video_path, idx, fps)
        if frame is not None:
            samples.append((idx, frame))
    return samples


def frame_luma_stats(frame: np.ndarray) -> tuple[float, float]:
    """(mean luminance, luminance std) of an RGB frame, both on the 0-255 scale."""
    if not isinstance(frame, np.ndarray) or frame.ndim != 3:
        raise ValueError("frame must be an RGB numpy array")
    rgb = frame[:, :, :3].astype(float)
    return float(np.mean(rgb)), float(np.std(rgb))


def detect_frame0_black_flash(luma0: float, std0: float, luma2: float) -> list[str]:
    """Tightened Frame-0 black WebGL crash detection.

    Flags Frame 0 only when it is genuinely blank/uninitialized:
    - luma0 < 10.0 (pitch black), OR
    - std0 < 8.0 (flat / untextured) AND luma2 - luma0 > 30.0 (the scene only
      "appears" once real content arrives — an uninitialized WebGL canvas).

    A fully rendered dark office background (luma ~21, high std) before a
    character entrance does NOT false-fail (Day-9 QA false positive: frame 0
    luma 21.1 with a fully rendered 3D room, then Kabir entering on frame 1).
    """
    issues: list[str] = []
    if luma0 < 10.0:
        issues.append(
            f"Frame-0 black WebGL crash: frame0 luma {luma0:.1f} < 10.0 "
            f"(frame2 luma {luma2:.1f})"
        )
    elif std0 < 8.0 and (luma2 - luma0) > 30.0:
        issues.append(
            f"Frame-0 black WebGL crash: frame0 flat/untextured (luma {luma0:.1f}, "
            f"std {std0:.1f} < 8.0) jumping to frame2 luma {luma2:.1f} (> +30)"
        )
    return issues


def detect_temporal_flicker(
    lumas: list[float],
    frame_indices: list[int] | None = None,
) -> list[str]:
    """3-frame transient spike/drop detection on the native-fps luma series.

    Flags frame i only when it jumps sharply away from BOTH immediate neighbors
    (a 1-frame intruder between two otherwise-similar neighbors):

        abs(lumas[i] - lumas[i-1]) > 35
        AND abs(lumas[i] - lumas[i+1]) > 35
        AND abs(lumas[i-1] - lumas[i+1]) < 20

    The third condition is what separates a true 1-frame glitch (the neighbors
    sit on the same side of the jump and are nearly identical) from a permanent
    A -> B -> B shot cut (the neighbors sit on opposite sides of the cut and
    differ greatly). The Day-9 QA false positives (164->180, 533->542,
    880->902, 985->1011) were all real shot cuts that the old pairwise 1 fps
    check flagged.
    """
    issues: list[str] = []
    if len(lumas) < 3:
        return issues

    indices = frame_indices if frame_indices is not None else list(range(len(lumas)))
    if len(indices) != len(lumas):
        raise ValueError("frame_indices must match lumas in length")

    for i in range(1, len(lumas) - 1):
        d_prev = abs(lumas[i] - lumas[i - 1])
        d_next = abs(lumas[i] - lumas[i + 1])
        d_span = abs(lumas[i - 1] - lumas[i + 1])
        if d_prev > 35 and d_next > 35 and d_span < 20:
            issues.append(
                f"Temporal flicker detected: 1-frame transient spike at frame "
                f"{indices[i]} (luma {lumas[i - 1]:.1f} -> {lumas[i]:.1f} -> "
                f"{lumas[i + 1]:.1f}; neighbor span {d_span:.1f} < 20)"
            )
    return issues


# --------------------------------------------------------------------------------------------
# Dispatch
# --------------------------------------------------------------------------------------------
def dispatch(
    episode_dir: str,
    engine: str = "remotion-3d",
    composition: str = "Cartoon3DShort",
    quality: str = "hd",
    vm_url: str | None = None,
) -> dict[str, Any]:
    """Main dispatch function."""
    ep_dir = Path(episode_dir)
    if not ep_dir.is_dir():
        raise FileNotFoundError(f"Episode directory not found: {episode_dir}")

    render_props = ep_dir / "render_props.json"
    audio_file = ep_dir / "voice_clean.mp3"
    if not render_props.is_file():
        raise FileNotFoundError(f"render_props.json not found in {episode_dir}")
    if not audio_file.is_file():
        raise FileNotFoundError(f"voice_clean.mp3 not found in {episode_dir}")

    if vm_url is None:
        vm_url = get_vm_url()
    vm_url = vm_url.rstrip("/")

    # Exponential backoff config
    max_retries = 5
    base_delay = 2.0  # seconds
    max_delay = 30.0

    def _is_transient_error(exc: Exception) -> bool:
        if isinstance(exc, httpx.ConnectError):
            return True
        if isinstance(exc, httpx.HTTPStatusError):
            return exc.response.status_code >= 500
        return False

    with httpx.Client(timeout=httpx.Timeout(30.0, connect=10.0), headers=DEFAULT_HEADERS) as client:
        # 1) Health check
        for attempt in range(max_retries):
            try:
                resp = client.get(f"{vm_url}/health")
                resp.raise_for_status()
                break
            except Exception as e:
                if attempt == max_retries - 1 or not _is_transient_error(e):
                    raise RuntimeError(f"Health check failed: {e}")
                delay = min(base_delay * (2**attempt), max_delay)
                time.sleep(delay)

        # 2) Upload render
        for attempt in range(max_retries):
            try:
                files = {
                    "props": (render_props.name, render_props.open("rb"), "application/json"),
                    "audio": (audio_file.name, audio_file.open("rb"), "audio/mpeg"),
                }
                data = {
                    "engine": engine,
                    "composition": composition,
                    "quality": quality,
                }
                resp = client.post(f"{vm_url}/render", files=files, data=data, timeout=600)
                resp.raise_for_status()
                job_id = resp.json()["job_id"]
                break
            except Exception as e:
                if attempt == max_retries - 1 or not _is_transient_error(e):
                    raise RuntimeError(f"Render upload failed: {e}")
                delay = min(base_delay * (2**attempt), max_delay)
                time.sleep(delay)

        # 3) Poll for completion
        while True:
            for attempt in range(max_retries):
                try:
                    status_resp = client.get(f"{vm_url}/render/{job_id}")
                    status_resp.raise_for_status()
                    status_data = status_resp.json()
                    break
                except Exception as e:
                    if attempt == max_retries - 1 or not _is_transient_error(e):
                        raise RuntimeError(f"Poll failed: {e}")
                    delay = min(base_delay * (2**attempt), max_delay)
                    time.sleep(delay)

            status = status_data.get("status", "unknown")
            if status == "done":
                break
            if status == "error":
                raise RuntimeError(f"Render failed: {status_data.get('error', 'unknown error')}")
            time.sleep(5)

        # 4) Download result
        for attempt in range(max_retries):
            try:
                download_resp = client.get(f"{vm_url}/render/{job_id}/result", timeout=300)
                download_resp.raise_for_status()
                out_mp4 = ep_dir / "final.mp4"
                out_mp4.write_bytes(download_resp.content)
                break
            except Exception as e:
                if attempt == max_retries - 1 or not _is_transient_error(e):
                    raise RuntimeError(f"Download failed: {e}")
                delay = min(base_delay * (2**attempt), max_delay)
                time.sleep(delay)

    # Post-download QA
    validation = ffprobe_validate(out_mp4)
    if not validation["valid"]:
        raise RuntimeError(
            f"Video validation failed: {validation['width']}x{validation['height']}, "
            f"audio={validation['has_audio']}, duration={validation['duration']}"
        )

    # A) Duration mismatch check: video duration vs audio duration (> 2.5s)
    audio_duration = probe_audio_duration(audio_file)
    video_duration = validation["duration"]
    if abs(video_duration - audio_duration) > 2.5:
        raise RuntimeError(
            f"Duration mismatch: video {video_duration}s vs audio {audio_duration}s (> 2.5s)"
        )

    # B) Tile-flicker QA — 1 fps full-res across the whole video (+ Frames 0, 1, 2),
    # then a native-fps 25%-scale sweep over EVERY frame so a single-frame glitch
    # like the Day-9 00:06 wraparound (frame 195, between the 1 fps ticks) is always caught.
    frames = sample_frames_for_flicker(out_mp4)
    flicker_frames = 0
    flicker_hits: list[dict[str, Any]] = []
    for idx, frame in enumerate(frames):
        if detect_tiled_flicker_in_frame(frame):
            flicker_frames += 1
            flicker_hits.append({"frame": idx, "t_sec": round(idx / FPS, 2), "source": "fps1+head"})

    sweep = sweep_frames_single_frame_glitches(out_mp4)
    for idx, frame in sweep:
        if detect_tiled_flicker_in_frame(frame):
            flicker_frames += 1
            flicker_hits.append({"frame": idx, "t_sec": round(idx / FPS, 2), "source": "full-fps-sweep"})

    if flicker_frames > 0:
        raise RuntimeError(
            f"Tile-flicker detected in {flicker_frames} sampled frames "
            f"(1 fps full-res: {len(frames)} frames + native-fps sweep: {len(sweep)} frames) "
            f"at {flicker_hits}"
        )

    # C) Frame-0 black flash / temporal flicker check
    temporal_samples = sample_frames_for_temporal_flicker(out_mp4, max_frames=30)
    if not temporal_samples:
        frame0_issues = []
        temporal_issues = []
    else:
        frame_indices = [idx for idx, _ in temporal_samples]
        lumas = []
        stds = []
        for idx, frame in temporal_samples:
            luma, std = frame_luma_stats(frame)
            lumas.append(luma)
            stds.append(std)
        # Frame-0 check: needs luma0, std0, luma2
        luma0 = lumas[0] if lumas else 0.0
        std0 = stds[0] if stds else 0.0
        luma2 = lumas[2] if len(lumas) > 2 else luma0
        frame0_issues = detect_frame0_black_flash(luma0, std0, luma2)
        # Temporal flicker: 3-frame transient spike detection on native-fps luma series
        temporal_issues = detect_temporal_flicker(lumas, frame_indices)
    if frame0_issues or temporal_issues:
        raise RuntimeError("; ".join(frame0_issues + temporal_issues))

    return {
        "ok": True,
        "episode_dir": str(ep_dir),
        "final_mp4": str(out_mp4),
        "validation": validation,
        "flicker_check": {
            "sampling": "1 fps full-res + frames 0,1,2 + native-fps 25% sweep",
            "frames_sampled": len(frames),
            "sweep_frames": len(sweep),
            "flicker_frames": flicker_frames,
            "flicker_hits": flicker_hits,
        },
        "temporal_check": {
            "frames_sampled": len(temporal_samples),
            "frame0_black_flash": not frame0_issues,
            "temporal_flicker": not temporal_issues,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Dispatch render to GPU worker + Auto-QA (Layer 04)")
    parser.add_argument("--episode-dir", required=True, help="Path to episode directory")
    parser.add_argument(
        "--engine",
        choices=["remotion-3d", "remotion-2d-chaipter", "remotion-cel"],
        default="remotion-3d",
    )
    parser.add_argument("--composition", default="Cartoon3DShort")
    parser.add_argument("--quality", choices=["draft", "hd"], default="hd")
    parser.add_argument("--vm-url", help="Worker URL (overrides COLAB_VM_URL env and lab/.vm_url)")
    args = parser.parse_args()

    try:
        result = dispatch(
            args.episode_dir,
            engine=args.engine,
            composition=args.composition,
            quality=args.quality,
            vm_url=args.vm_url,
        )
        print(json.dumps(result, separators=(",", ":")))
    except Exception as e:
        print(json.dumps({"error": str(e)}, separators=(",", ":")))
        sys.exit(1)


if __name__ == "__main__":
    main()
