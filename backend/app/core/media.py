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
