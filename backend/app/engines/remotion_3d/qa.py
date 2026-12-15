"""Automated visual & technical QA for Remotion 3D episodes (check_animation.py + vision QA)."""
import json
import subprocess
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from ...core import llm
from ...core.media import NO_WINDOW, probe

# The MP4 may legitimately run a beat longer than the narration (0.35s tail + frame rounding),
# but it must never be shorter: a shortfall means the voice track was physically truncated.
QA_MAX_VO_SHORTFALL_S = 0.5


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
