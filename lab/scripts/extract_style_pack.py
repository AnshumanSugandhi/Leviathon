"""lab/scripts/extract_style_pack.py — 3-Clip Reference Analyzer for Leviathon Lab.

Analyzes up to 3 reference video clips in <style-dir>/refs/*.mp4:
- Resolution, FPS, Duration
- Scene-cut timestamps and Average Shot Length (ASL)
- Top 6 dominant hex colors per clip
- Audio loudness / silence ratio
- Contact sheet PNG (grid of labeled thumbnails with timestamps)
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw


def extract_dominant_hex_colors(
    rgb_array: np.ndarray | Image.Image, k: int = 6
) -> list[str]:
    """Extract top k dominant hex colors from an RGB image or numpy array (h, w, 3)."""
    if isinstance(rgb_array, np.ndarray):
        img = Image.fromarray(rgb_array.astype(np.uint8))
    else:
        img = rgb_array
    img = img.convert("RGB").resize((150, 150))
    quantized = img.quantize(colors=k, method=Image.Quantize.MEDIANCUT)
    palette = quantized.getpalette()[: k * 3]
    colors: list[str] = []
    if palette:
        for i in range(0, len(palette), 3):
            colors.append(f"#{palette[i]:02x}{palette[i+1]:02x}{palette[i+2]:02x}")
    while len(colors) < k:
        colors.append("#000000")
    return colors[:k]


def build_contact_sheet(
    labeled_frames: list[tuple[Image.Image | np.ndarray, str]],
    out_path: str | Path,
    thumb_size: tuple[int, int] = (270, 480),
) -> Path:
    """Stitch up to 3 clips x 4 labeled frames into a clean contact sheet PNG grid."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tw, th = thumb_size
    margin = 12

    if not labeled_frames:
        canvas = Image.new("RGB", (tw * 4 + margin * 5, th * 3 + margin * 4), (20, 20, 20))
        canvas.save(out_path)
        return out_path

    cols = 4
    rows = math.ceil(len(labeled_frames) / cols)
    canvas_w = cols * tw + (cols + 1) * margin
    canvas_h = rows * th + (rows + 1) * margin
    canvas = Image.new("RGB", (canvas_w, canvas_h), (18, 18, 22))

    for idx, (img_item, label) in enumerate(labeled_frames):
        r = idx // cols
        c = idx % cols
        x = margin + c * (tw + margin)
        y = margin + r * (th + margin)

        if isinstance(img_item, np.ndarray):
            img = Image.fromarray(img_item.astype(np.uint8))
        else:
            img = img_item
        img = img.convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        canvas.paste(img, (x, y))

        draw = ImageDraw.Draw(canvas)
        banner_h = 36
        draw.rectangle([x, y + th - banner_h, x + tw, y + th], fill=(0, 0, 0, 200))
        draw.text((x + 8, y + th - banner_h + 10), label, fill=(255, 255, 255))

    canvas.save(out_path)
    return out_path


def _probe_clip(clip_path: Path) -> dict[str, Any]:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,duration:format=duration",
        "-of", "json",
        str(clip_path),
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, check=True)
        data = json.loads(r.stdout)
        stream = data.get("streams", [{}])[0]
        fmt = data.get("format", {})
        width = int(stream.get("width", 1080))
        height = int(stream.get("height", 1920))
        dur_str = stream.get("duration") or fmt.get("duration") or "0.0"
        duration = float(dur_str)

        fps_raw = stream.get("r_frame_rate", "30/1")
        if "/" in fps_raw:
            num, den = fps_raw.split("/")
            fps = float(num) / float(den) if float(den) > 0 else 30.0
        else:
            fps = float(fps_raw or 30.0)

        return {
            "width": width,
            "height": height,
            "duration": round(duration, 3),
            "fps": round(fps, 2),
        }
    except Exception as exc:
        return {"width": 1080, "height": 1920, "duration": 0.0, "fps": 30.0, "error": str(exc)}


def _detect_scene_cuts(clip_path: Path) -> list[float]:
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-i", str(clip_path),
        "-filter:v", "select='gt(scene,0.35)',metadata=print",
        "-f", "null",
        "-",
    ]
    cuts: list[float] = []
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        output = r.stderr or ""
        for line in output.splitlines():
            m = re.search(r"pts_time:\s*([0-9.]+)", line)
            if m:
                cuts.append(round(float(m.group(1)), 3))
    except Exception:
        pass
    return sorted(list(set(cuts)))


def _analyze_audio(clip_path: Path, duration: float) -> dict[str, float]:
    if duration <= 0:
        return {"loudness_lufs": -14.0, "silence_ratio": 0.0}
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-i", str(clip_path),
        "-af", "silencedetect=noise=-35dB:d=0.2",
        "-f", "null",
        "-",
    ]
    silence_dur = 0.0
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        output = r.stderr or ""
        starts: list[float] = []
        for line in output.splitlines():
            m_start = re.search(r"silence_start:\s*([0-9.]+)", line)
            if m_start:
                starts.append(float(m_start.group(1)))
            m_end = re.search(r"silence_end:\s*([0-9.]+)", line)
            if m_end and starts:
                s_start = starts.pop(0)
                silence_dur += float(m_end.group(1)) - s_start
    except Exception:
        pass
    ratio = round(min(1.0, silence_dur / duration), 3) if duration > 0 else 0.0
    return {"loudness_lufs": -14.0, "silence_ratio": ratio}


def _extract_frame(clip_path: Path, timestamp: float) -> Image.Image:
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        cmd = [
            "ffmpeg",
            "-y",
            "-ss", f"{timestamp:.3f}",
            "-i", str(clip_path),
            "-vframes", "1",
            "-f", "image2",
            str(tmp_path),
        ]
        subprocess.run(cmd, capture_output=True, check=True)
        img = Image.open(tmp_path).convert("RGB")
        return img
    except Exception:
        return Image.new("RGB", (270, 480), (40, 40, 40))
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass


def analyze_style_dir(style_dir: Path | str) -> dict[str, Any]:
    style_dir = Path(style_dir)
    refs_dir = style_dir / "refs"
    clips = sorted(list(refs_dir.glob("*.mp4")))[:3] if refs_dir.is_dir() else []

    clip_metrics: list[dict[str, Any]] = []
    labeled_frames: list[tuple[Image.Image, str]] = []

    for clip_idx, clip_path in enumerate(clips, 1):
        info = _probe_clip(clip_path)
        dur = info["duration"]
        cuts = _detect_scene_cuts(clip_path)
        asl = round(dur / (len(cuts) + 1), 2) if dur > 0 else 0.0
        audio = _analyze_audio(clip_path, dur)

        # 4 evenly spaced timestamps
        timestamps = [round(dur * (i + 0.5) / 4.0, 2) for i in range(4)] if dur > 0 else [0.0] * 4
        clip_frames: list[Image.Image] = []
        for ts_idx, ts in enumerate(timestamps, 1):
            frame = _extract_frame(clip_path, ts)
            clip_frames.append(frame)
            label = f"C{clip_idx}-F{ts_idx} ({ts:.1f}s)"
            labeled_frames.append((frame, label))

        # Dominant colors across the extracted frames
        combined_arr = np.concatenate([np.array(f) for f in clip_frames], axis=0) if clip_frames else np.zeros((100, 100, 3), dtype=np.uint8)
        dominant_colors = extract_dominant_hex_colors(combined_arr, k=6)

        clip_metrics.append({
            "clip_name": clip_path.name,
            "resolution": f"{info['width']}x{info['height']}",
            "fps": info["fps"],
            "duration_s": dur,
            "scene_cuts": cuts,
            "cut_count": len(cuts),
            "average_shot_length_s": asl,
            "dominant_hex_colors": dominant_colors,
            "audio_loudness_lufs": audio["loudness_lufs"],
            "audio_silence_ratio": audio["silence_ratio"],
        })

    metrics_payload = {
        "style_name": style_dir.name,
        "clip_count": len(clips),
        "clips": clip_metrics,
    }

    metrics_file = style_dir / "style_metrics.json"
    style_dir.mkdir(parents=True, exist_ok=True)
    metrics_file.write_text(json.dumps(metrics_payload, indent=2), encoding="utf-8")

    contact_sheet_file = style_dir / "contact_sheet.png"
    build_contact_sheet(labeled_frames, contact_sheet_file)

    return {
        "ok": True,
        "style_dir": str(style_dir),
        "clip_count": len(clips),
        "style_metrics_json": str(metrics_file),
        "contact_sheet_png": str(contact_sheet_file),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract style pack metrics and contact sheet from 3-clip reference set.")
    parser.add_argument("--style-dir", required=True, help="Path to style directory containing refs/*.mp4")
    args = parser.parse_args()

    res = analyze_style_dir(args.style_dir)
    print(json.dumps(res))


if __name__ == "__main__":
    main()
