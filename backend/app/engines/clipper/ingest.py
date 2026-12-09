"""Clipper source ingestion: YouTube/Twitch/VOD download via yt-dlp or local upload + 16kHz audio extract."""
from __future__ import annotations

import re
import shutil
import wave
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import numpy as np

from ...core.media import media_info, probe, run_ffmpeg

SUPPORTED_EXTS = {".mp4", ".mkv", ".mov", ".webm", ".m4v"}
_BOT_RE = re.compile(r"not a bot|confirm you.?re not|sign in to confirm(?! your age)", re.I)
_REFUSED_RE = re.compile(r"HTTP Error 403|403: Forbidden|ffmpeg exited with code 8", re.I)


class _QuietLogger:
    def debug(self, _m: str) -> None:
        pass

    def info(self, _m: str) -> None:
        pass

    def warning(self, _m: str) -> None:
        pass

    def error(self, _m: str) -> None:
        pass


def is_youtube_url(url: str) -> bool:
    host = (urlparse((url or "").strip()).hostname or "").lower()
    return host in ("youtube.com", "youtu.be") or host.endswith((".youtube.com", ".youtu.be"))


def _ydl_routes(url: str) -> list[tuple[str, dict[str, Any]]]:
    if not is_youtube_url(url):
        return [("direct", {})]
    return [
        ("direct", {}),
        ("apps", {"extractor_args": {"youtube": {"player_client": ["web_safari", "mweb", "android_vr"]}}}),
    ]


def _pick_biggest(folder: Path, stem: str) -> Path:
    candidates = sorted(
        (
            p
            for p in folder.glob(f"{stem}.*")
            if p.suffix.lower() not in (".part", ".ytdl", ".temp") and p.is_file()
        ),
        key=lambda p: p.stat().st_size,
        reverse=True,
    )
    if not candidates:
        raise RuntimeError("Download finished but no source video file was saved.")
    return candidates[0]


def download_source_url(
    url: str,
    dest_dir: Path,
    height: int = 1080,
    on_progress: Callable[[float, str], None] | None = None,
) -> tuple[Path, dict[str, Any]]:
    """Download a source VOD/YouTube/Twitch video cleanly into `dest_dir` with PeakCut route fallback."""
    clean_url = (url or "").strip()
    if not clean_url.startswith(("http://", "https://")):
        raise ValueError("URL must start with http:// or https://")

    import yt_dlp

    dest_dir = Path(dest_dir).resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)
    fmt = f"bv*[height<={height}][vcodec^=avc1]+ba[ext=m4a]/bv*[height<={height}]+ba/b[height<={height}]/b"

    def _hook(d: dict[str, Any]) -> None:
        if not on_progress:
            return
        total = float(d.get("total_bytes") or d.get("total_bytes_estimate") or 0.0)
        done = float(d.get("downloaded_bytes") or 0.0)
        if total > 0 and d.get("status") == "downloading":
            frac = min(1.0, max(0.0, done / total))
            on_progress(frac, f"Downloading source video ({int(frac * 100)}%)")

    info: dict[str, Any] = {}
    last_err: Exception | None = None
    for _route_name, extra in _ydl_routes(clean_url):
        opts: dict[str, Any] = {
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "logger": _QuietLogger(),
            "extract_flat": "in_playlist",
            "playlistend": 1,
            "socket_timeout": 25,
            "concurrent_fragment_downloads": 4,
            "format": fmt,
            "merge_output_format": "mp4",
            "outtmpl": str(dest_dir / "source.%(ext)s"),
            "progress_hooks": [_hook],
            **extra,
        }
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                extracted = ydl.extract_info(clean_url, download=True)
                info = extracted if isinstance(extracted, dict) else {}
            break
        except Exception as exc:
            last_err = exc
            if is_youtube_url(clean_url) and (_BOT_RE.search(str(exc)) or _REFUSED_RE.search(str(exc))):
                continue
            raise RuntimeError(f"Video download failed: {exc}") from exc
    else:
        raise RuntimeError(f"YouTube refused download on available routes ({last_err}). Upload an MP4 instead.")

    video_path = _pick_biggest(dest_dir, "source")
    meta = media_info(video_path)
    if float(meta.get("duration") or 0.0) <= 0.5:
        raise RuntimeError("Downloaded source video has invalid duration.")

    return video_path, {
        "title": str(info.get("title") or video_path.stem)[:120],
        "uploader": str(info.get("uploader") or info.get("channel") or "")[:80],
        "source_url": clean_url,
        "source_type": "url",
        "width": int(meta.get("width") or 1920),
        "height": int(meta.get("height") or 1080),
        "duration": round(float(meta.get("duration") or 0.0), 2),
        "path": str(video_path),
    }


def ingest_local_video(src_path: Path, dest_dir: Path, original_name: str = "") -> tuple[Path, dict[str, Any]]:
    """Stage an uploaded local .mp4/.mkv/.mov file in `dest_dir` and probe stream info."""
    src_path = Path(src_path)
    ext = (Path(original_name or src_path.name).suffix or ".mp4").lower()
    if ext not in SUPPORTED_EXTS:
        raise ValueError(f"Unsupported video format '{ext}'. Supported: {', '.join(sorted(SUPPORTED_EXTS))}")

    dest_dir = Path(dest_dir).resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / f"source{ext}"
    if src_path.resolve() != target.resolve():
        shutil.copy2(src_path, target)

    meta = media_info(target)
    if float(meta.get("duration") or 0.0) <= 0.5 or not meta.get("has_audio") or int(meta.get("width") or 0) <= 0:
        raise RuntimeError("Source video must contain valid video and audio tracks.")

    title = Path(original_name or src_path.name).stem.replace("_", " ").replace("-", " ").strip() or "Uploaded Video"
    return target, {
        "title": title[:120],
        "uploader": "",
        "source_url": "",
        "source_type": "upload",
        "width": int(meta.get("width") or 1920),
        "height": int(meta.get("height") or 1080),
        "duration": round(float(meta.get("duration") or 0.0), 2),
        "path": str(target),
    }


def extract_audio_16k(video_path: Path, out_wav: Path, max_hours: float = 4.0) -> Path:
    """Extract 16kHz mono PCM WAV aligned strictly from t=0 for Groq Whisper and loudness analysis."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    res = run_ffmpeg(
        [
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-t",
            str(int(max_hours * 3600) + 60),
            "-af",
            "aresample=async=1:first_pts=0",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ],
        timeout=900,
    )
    if res.returncode != 0 or not out_wav.is_file():
        raise RuntimeError(f"Audio extraction failed: {(res.stderr or '')[:300]}")
    return out_wav


def compute_loudness_per_second(wav_path: Path) -> np.ndarray:
    """Compute RMS dB per second on 16kHz mono PCM WAV in memory-safe 10-minute blocks."""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        n_ch = wf.getnchannels()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)
    if sr <= 0 or not raw:
        return np.zeros(1, dtype=np.float32)

    samples = np.frombuffer(raw, dtype=np.int16)
    if n_ch > 1:
        samples = samples[::n_ch]
    total_sec = len(samples) // sr
    if total_sec <= 0:
        return np.zeros(1, dtype=np.float32)

    out = np.empty(total_sec, dtype=np.float32)
    piece = 600
    for a in range(0, total_sec, piece):
        b = min(total_sec, a + piece)
        blk = samples[a * sr : b * sr].reshape(b - a, sr).astype(np.float32) / 32768.0
        out[a:b] = 20.0 * np.log10(np.sqrt((blk * blk).mean(axis=1) + 1e-10))
    return out
