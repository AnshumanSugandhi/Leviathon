"""lab/scripts/dispatch_gpu.py — Layer 04: Colab HTTP Bridge + Auto-QA.

Dispatches render jobs to the GPU worker (universal_gpu_worker.py / Colab T4 endpoints):
1) GET /health
2) POST /render (props + audio + engine/composition/quality)
3) Poll GET /render/{job_id} with exponential backoff on transient DNS/5xx
4) Download final.mp4 to <episode-dir>/final.mp4

Mandatory post-download QA:
- ffprobe validation (1080x1920, valid audio stream, duration > 0)
- 5-band vertical tile-flicker detection via detect_tiled_flicker_in_frame()
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import numpy as np
from PIL import Image


# --------------------------------------------------------------------------------------------
# 5-band vertical tile-flicker detector (pure helper for unit testing)
# --------------------------------------------------------------------------------------------
def detect_tiled_flicker_in_frame(rgb_array: np.ndarray) -> bool:
    """Return True if frame shows 5-band vertical tile flicker.

    Splits frame height into 5 equal bands (h // 5). Flags frame if
    mean(abs(band0 - band1)) < 3.0 while std(band0) > 5.0.
    """
    if not isinstance(rgb_array, np.ndarray) or rgb_array.ndim != 3:
        return False
    h, w, _ = rgb_array.shape
    band_h = h // 5
    if band_h == 0:
        return False
    b0 = rgb_array[0:band_h, :, :].astype(float)
    b1 = rgb_array[band_h : 2 * band_h, :, :].astype(float)
    std_b0 = float(np.std(b0))
    diff_b0_b1 = float(np.mean(np.abs(b0 - b1)))
    return (diff_b0_b1 < 3.0) and (std_b0 > 5.0)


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


def sample_frames_for_flicker(video_path: Path, max_frames: int = 30) -> list[np.ndarray]:
    """Extract up to max_frames evenly spaced frames as RGB numpy arrays."""
    # Get duration first
    info = ffprobe_validate(video_path)
    duration = info.get("duration", 0)
    if duration <= 0:
        return []

    frames: list[np.ndarray] = []
    timestamps = [duration * (i + 0.5) / max_frames for i in range(max_frames)]

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir_path = Path(tmpdir)
        for i, ts in enumerate(timestamps):
            out_frame = tmpdir_path / f"frame_{i:03d}.png"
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
                    frames.append(np.array(img))
            except Exception:
                pass
    return frames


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

    with httpx.Client(timeout=httpx.Timeout(30.0, connect=10.0)) as client:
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

    # Tile-flicker QA
    frames = sample_frames_for_flicker(out_mp4, max_frames=30)
    flicker_frames = 0
    for frame in frames:
        if detect_tiled_flicker_in_frame(frame):
            flicker_frames += 1

    if flicker_frames > 0:
        raise RuntimeError(f"Tile-flicker detected in {flicker_frames}/{len(frames)} sampled frames")

    return {
        "ok": True,
        "episode_dir": str(ep_dir),
        "final_mp4": str(out_mp4),
        "validation": validation,
        "flicker_check": {"frames_sampled": len(frames), "flicker_frames": flicker_frames},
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
    import tempfile
    main()
