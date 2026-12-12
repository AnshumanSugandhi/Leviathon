"""Layer 3: External Clips Stitcher - normalize and concatenate uploaded clips to 1080x1920 30fps yuv420p 48kHz stereo."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ..core.media import run_ffmpeg, probe

TARGET_WIDTH = 1080
TARGET_HEIGHT = 1920
TARGET_FPS = 30
TARGET_PIX_FMT = "yuv420p"
TARGET_AUDIO_RATE = 48000
TARGET_AUDIO_CHANNELS = 2
TARGET_AUDIO_CODEC = "aac"
TARGET_VIDEO_CODEC = "libx264"

CLIP_DIR_NAME = "external_clips"
NORMALIZED_DIR_NAME = "normalized_clips"
STITCHED_OUTPUT = "stitched_clips.mp4"


def _clip_dir(job_dir: Path) -> Path:
    return job_dir / CLIP_DIR_NAME


def _normalized_dir(job_dir: Path) -> Path:
    return job_dir / NORMALIZED_DIR_NAME


def _list_uploaded_clips(job_dir: Path) -> list[Path]:
    """Return sorted list of uploaded clip files."""
    clip_dir = _clip_dir(job_dir)
    if not clip_dir.is_dir():
        return []
    exts = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
    clips = [
        p for p in sorted(clip_dir.iterdir())
        if p.is_file() and p.suffix.lower() in exts and p.name != STITCHED_OUTPUT
    ]
    return clips


def build_normalize_command(
    src: Path,
    dst: Path,
    watermark_crop: bool = False,
    watermark_crop_pct: float = 8.0,
    clip_audio_volume: float | None = None,
) -> list[str]:
    """FFmpeg command to normalize a single clip to 1080x1920@30fps yuv420p 48kHz stereo."""
    vf_parts: list[str] = []
    if watermark_crop:
        pct = max(0.0, min(50.0, float(watermark_crop_pct or 8.0)))
        if pct > 0:
            vf_parts.append(f"crop=iw:ih*{(100.0 - pct) / 100.0:.4f}:0:0")
    vf_parts.extend([
        f"scale={TARGET_WIDTH}:{TARGET_HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={TARGET_WIDTH}:{TARGET_HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=black,"
        f"fps={TARGET_FPS},format={TARGET_PIX_FMT}",
    ])
    cmd = [
        "-i", str(src),
        "-vf",
        ",".join(vf_parts),
        "-r", str(TARGET_FPS),
    ]
    if clip_audio_volume is not None:
        cmd += ["-af", f"volume={max(0.0, float(clip_audio_volume)):g}"]
    cmd += [
        "-c:v", TARGET_VIDEO_CODEC,
        "-preset", "medium",
        "-crf", "20",
        "-c:a", TARGET_AUDIO_CODEC,
        "-ar", str(TARGET_AUDIO_RATE),
        "-ac", str(TARGET_AUDIO_CHANNELS),
        "-b:a", "128k",
        "-movflags", "+faststart",
        str(dst),
    ]
    return cmd


def build_concat_command(normalized_clips: list[Path], out_path: Path) -> list[str]:
    """FFmpeg concat command for pre-normalized clips (no re-encode)."""
    if not normalized_clips:
        return []

    # Create concat list file
    concat_list = out_path.with_suffix(".txt")
    concat_list.write_text("\n".join(f"file '{p.resolve()}'" for p in normalized_clips), encoding="utf-8")

    return [
        "-f", "concat", "-safe", "0",
        "-i", str(concat_list),
        "-c", "copy",
        "-movflags", "+faststart",
        str(out_path),
    ]


def build_concat_reencode_command(normalized_clips: list[Path], out_path: Path) -> list[str]:
    """FFmpeg concat with re-encode (fallback if copy fails)."""
    if len(normalized_clips) == 1:
        return [
            "-i", str(normalized_clips[0]),
            "-c:v", TARGET_VIDEO_CODEC, "-preset", "medium", "-crf", "20",
            "-c:a", TARGET_AUDIO_CODEC, "-ar", str(TARGET_AUDIO_RATE), "-ac", str(TARGET_AUDIO_CHANNELS),
            "-movflags", "+faststart",
            str(out_path),
        ]

    concat_list = out_path.with_suffix(".txt")
    concat_list.write_text("\n".join(f"file '{p.resolve()}'" for p in normalized_clips), encoding="utf-8")

    return [
        "-f", "concat", "-safe", "0",
        "-i", str(concat_list),
        "-c:v", TARGET_VIDEO_CODEC, "-preset", "medium", "-crf", "20",
        "-c:a", TARGET_AUDIO_CODEC, "-ar", str(TARGET_AUDIO_RATE), "-ac", str(TARGET_AUDIO_CHANNELS),
        "-movflags", "+faststart",
        str(out_path),
    ]


def normalize_clip(
    src: Path,
    job_dir: Path,
    watermark_crop: bool = False,
    watermark_crop_pct: float = 8.0,
    clip_audio_volume: float | None = None,
) -> Path | None:
    """Normalize a single uploaded clip. Returns path to normalized file or None on failure."""
    clip_dir = _clip_dir(job_dir)
    norm_dir = _normalized_dir(job_dir)
    norm_dir.mkdir(parents=True, exist_ok=True)

    # Generate deterministic output name
    stem = src.stem
    suffix = src.suffix.lower()
    dst = norm_dir / f"{stem}_norm.mp4"

    volume = clip_audio_volume
    if volume is not None and not get_clip_info(src).get("has_audio"):
        volume = None

    try:
        r = run_ffmpeg(
            build_normalize_command(
                src,
                dst,
                watermark_crop=watermark_crop,
                watermark_crop_pct=watermark_crop_pct,
                clip_audio_volume=volume,
            ),
            timeout=600,
        )
        if r.returncode == 0 and dst.is_file() and dst.stat().st_size > 1000:
            info = probe(dst)
            if info.get("duration", 0) > 0.1:
                return dst
    except Exception:
        pass
    return None


def stitch_clips(job_dir: Path, out_name: str = STITCHED_OUTPUT, clips: list[Path] | None = None) -> Path | None:
    """Stitch all normalized clips into a single MP4. Returns output path or None."""
    norm_dir = _normalized_dir(job_dir)
    if clips is None:
        clips = sorted([p for p in norm_dir.glob("*_norm.mp4") if p.is_file()])
    else:
        clips = [p for p in clips if p.is_file()]
    if not clips:
        return None

    out_path = _clip_dir(job_dir) / out_name

    # Try stream copy first (fast, no quality loss)
    try:
        r = run_ffmpeg(build_concat_command(clips, out_path), timeout=300)
        if r.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 1000:
            return out_path
    except Exception:
        pass

    # Fallback: re-encode
    try:
        r = run_ffmpeg(build_concat_reencode_command(clips, out_path), timeout=600)
        if r.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 1000:
            return out_path
    except Exception:
        pass

    return None


def get_clip_info(clip_path: Path) -> dict[str, Any]:
    """Get media info for a clip."""
    info = probe(clip_path)
    streams = info.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    return {
        **info,
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "has_audio": bool(audio),
    }


def list_job_clips(job_dir: Path) -> list[dict[str, Any]]:
    """List all clips (uploaded + normalized) for a job."""
    uploaded = _list_uploaded_clips(job_dir)
    norm_dir = _normalized_dir(job_dir)
    normalized = list(norm_dir.glob("*_norm.mp4")) if norm_dir.is_dir() else []

    uploaded_info = []
    for c in uploaded:
        info = get_clip_info(c)
        uploaded_info.append({
            "filename": c.name,
            "size_bytes": c.stat().st_size,
            "duration": info.get("duration", 0),
            "width": info.get("width", 0),
            "height": info.get("height", 0),
            "has_audio": info.get("has_audio", False),
            "normalized": (norm_dir / f"{c.stem}_norm.mp4").is_file(),
        })

    stitched = _clip_dir(job_dir) / STITCHED_OUTPUT
    result = {"uploaded": uploaded_info, "stitched": stitched.is_file()}
    return [result] if uploaded_info else []


def clear_job_clips(job_dir: Path) -> None:
    """Remove all uploaded/normalized/stitched clips for a job."""
    for d in (_clip_dir(job_dir), _normalized_dir(job_dir)):
        if d.is_dir():
            for f in d.iterdir():
                if f.is_file():
                    try:
                        f.unlink()
                    except Exception:
                        pass