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
