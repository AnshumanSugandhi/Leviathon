"""Skills API routes: list, upload, delete, and replicate drop-in .md production skills from reference videos."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from PIL import Image

from ...core.llm import call_json_llm, call_vision_direct
from ...core.media import extract_frame, probe, run_ffmpeg
from ...engines.remotion_3d.schema import ASSET_CATALOG, normalize_director_score
from ...skills import registry

router = APIRouter(prefix="/api/skills", tags=["skills"])
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _extract_palette(images: list[Image.Image], k: int = 5) -> list[dict[str, Any]]:
    if not images:
        return []
    tile = Image.new("RGB", (96 * len(images), 96))
    for i, im in enumerate(images):
        tile.paste(im.convert("RGB").resize((96, 96)), (96 * i, 0))
    q = tile.quantize(k, method=0)
    pal = (q.getpalette() or [])[: k * 3]
    counts = sorted(q.getcolors() or [], reverse=True)
    total = sum(c for c, _ in counts) or 1
    out: list[dict[str, Any]] = []
    for cnt, idx in counts:
        if idx * 3 + 2 < len(pal):
            hex_c = "#{:02x}{:02x}{:02x}".format(pal[idx * 3], pal[idx * 3 + 1], pal[idx * 3 + 2])
            out.append({"hex": hex_c, "share": round(cnt / total, 3)})
    return out


def _study_reference_video(vid_path: Path, frame_paths: list[Path], duration_s: float) -> dict[str, Any]:
    """Lightweight quantitative visual style & pacing metrics adapted from study_reference.py."""
    pil_frames: list[Image.Image] = []
    looks: list[dict[str, Any]] = []
    for p in frame_paths:
        try:
            with Image.open(p) as im:
                rgb = im.convert("RGB")
                pil_frames.append(rgb)
                a = np.asarray(rgb, dtype=np.float32)
                luma = a @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
                p2, p98 = np.percentile(luma, [2, 98])
                mx, mn = a.max(2), a.min(2)
                h, w = luma.shape
                left = float(luma[:, : max(1, w // 2)].mean())
                right = float(luma[:, max(1, w // 2) :].mean())
                centre = float(luma[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4].mean())
                edge_sum = luma.sum() - luma[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4].sum()
                edge_area = max(1, h * w - (h // 2) * (w // 2))
                edge = float(edge_sum / edge_area)
                side = "left" if left > right * 1.08 else ("right" if right > left * 1.08 else "even")
                looks.append(
                    {
                        "brightness": float(luma.mean()),
                        "tonal_range": float(p98 - p2),
                        "contrast_ratio": float(p98 / max(4.0, p2)),
                        "saturation": float(((mx - mn) / (mx + 1e-6)).mean()),
                        "warmth": float((a[..., 0] - a[..., 2]).mean()),
                        "vignette": float(centre - edge),
                        "side": side,
                    }
                )
        except Exception:
            continue

    palette = _extract_palette(pil_frames, k=5)

    # Estimate cut pacing by sampling small gray frames via ffmpeg.
    cuts_count = 0
    avg_shot_s = round(max(1.2, duration_s / 4.0), 2)
    try:
        sample_fps = min(4.0, max(1.0, 120.0 / max(1.0, duration_s)))
        proc = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(vid_path),
                "-an",
                "-vf",
                f"fps={sample_fps:.2f},scale=96:96:flags=area,format=gray",
                "-frames:v",
                "160",
                "-f",
                "rawvideo",
                "-",
            ],
            capture_output=True,
            timeout=35,
            creationflags=NO_WINDOW,
        )
        raw = proc.stdout or b""
        n = len(raw) // (96 * 96)
        if n >= 6:
            g = np.frombuffer(raw[: n * 96 * 96], dtype=np.uint8).reshape(n, 96, 96).astype(np.float32)
            diff = np.abs(g[1:] - g[:-1]).mean((1, 2))
            floor = max(9.0, 6.0 * float(np.median(diff)))
            cuts: list[int] = []
            for idx_d, dv in enumerate(diff):
                if dv >= floor and (not cuts or idx_d - cuts[-1] > 2):
                    cuts.append(idx_d)
            cuts_count = len(cuts)
            avg_shot_s = round(max(0.8, duration_s / max(1, cuts_count + 1)), 2)
    except Exception:
        pass

    med = lambda key, default=0.0: round(float(np.median([x[key] for x in looks])), 2) if looks else default
    sides = [x["side"] for x in looks if x["side"] != "even"]
    dominant_side = max(set(sides), key=sides.count) if sides else "even"
    tr = med("tonal_range", 140.0)
    warm = med("warmth", 0.0)
    sat = med("saturation", 0.35)
    vig = med("vignette", 8.0)

    pace_label = "fast edit" if avg_shot_s < 1.8 else ("normal pace" if avg_shot_s < 4.0 else "calm pace")
    contrast_label = "strong contrast" if tr > 170 else ("medium contrast" if tr > 110 else "soft low-contrast")
    temp_label = "warm" if warm > 12 else ("cool" if warm < -12 else "neutral")

    return {
        "palette": [c["hex"] for c in palette],
        "palette_shares": palette,
        "tonal_range": tr,
        "contrast_ratio": med("contrast_ratio", 3.5),
        "saturation": med("saturation", 0.35),
        "warmth": warm,
        "vignette_delta": vig,
        "brighter_side": dominant_side,
        "estimated_cuts": cuts_count,
        "average_shot_s": avg_shot_s,
        "summary": (
            f"{contrast_label} (tonal range {tr}, ratio {med('contrast_ratio', 3.5)}x), "
            f"{temp_label} temperature (warmth {warm:+.1f}), sat {sat:.2f}, "
            f"brighter {dominant_side}, {cuts_count} cuts (~{avg_shot_s}s/shot, {pace_label}), "
            f"palette {', '.join(c['hex'] for c in palette) or 'N/A'}"
        ),
    }


@router.get("")
def get_skills():
    items = registry.list_skills()
    return {"skills": items, "count": len(items)}


@router.post("/upload")
async def upload_skill(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".md"):
        raise HTTPException(400, "Upload a Markdown (.md) skill file.")
    raw = (await file.read()).decode("utf-8", errors="ignore")
    skill = registry.save_uploaded_skill(file.filename, raw)
    return {"ok": True, "skill": skill}


def _build_reference_skill_markdown(
    spec: dict[str, Any],
    fallback_name: str,
    metrics: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any], dict[str, str]]:
    raw_name = str(spec.get("name") or fallback_name or "Reference Style").strip()[:60]
    skill_id = registry.sanitize_skill_id(raw_name)
    visual_style = str(spec.get("visual_style") or "roundfolk_3d").strip()[:40]
    set_id = str(spec.get("set_id") or "office_interior").strip()
    if set_id not in ASSET_CATALOG["sets"]:
        set_id = "office_interior"
    light = str(spec.get("light") or "day").strip().lower()
    if light not in ("day", "golden"):
        light = "day"

    raw_cams = spec.get("camera_presets") or ["medium_two_shot", "closeup_eyes", "low_hero"]
    if isinstance(raw_cams, str):
        raw_cams = [c.strip() for c in raw_cams.split(",") if c.strip()]
    valid_cams = set(ASSET_CATALOG["camera_presets"])
    cams = [str(c).strip() for c in raw_cams if str(c).strip() in valid_cams] or ["medium_two_shot", "closeup_eyes", "low_hero"]

    cap_style = str(spec.get("caption_style") or "pill").strip().lower()
    if cap_style not in ("pill", "bold", "karaoke", "minimal"):
        cap_style = "pill"
    font_family = str(spec.get("font_family") or "Poppins ExtraBold").strip()[:40] or "Poppins ExtraBold"
    highlight_color = str(spec.get("highlight_color") or "#FACC15").strip()[:16] or "#FACC15"

    m = metrics or {}
    palette = [str(x) for x in (m.get("palette") or spec.get("palette") or []) if str(x).strip()][:5]
    raw_score = spec.get("director_score") if isinstance(spec.get("director_score"), dict) else {}
    score_seed = {
        "light": raw_score.get("light")
        or f"{light} key ({'warm' if m.get('warmth', 0) > 10 else 'cool' if m.get('warmth', 0) < -10 else 'balanced'}), tonal range {m.get('tonal_range', 150)}, contrast {m.get('contrast_ratio', 3.5)}x",
        "texture": raw_score.get("texture") or "Crisp matte surfaces, ink edge definition, fine organic paper grain",
        "depth": raw_score.get("depth") or f"Layered {set_id} planes, atmospheric haze, vignette {m.get('vignette_delta', 10)} luma drop",
        "motion": raw_score.get("motion") or f"Eased anticipation cuts every ~{m.get('average_shot_s', 2.4)}s ({', '.join(cams[:2])})",
        "effects": raw_score.get("effects") or f"Palette accents {', '.join(palette[:3]) or highlight_color}, subtle cut punch & edge vignette",
        "sound": raw_score.get("sound") or "Ambient room tone + beat-locked transition whoosh & pop SFX",
    }
    director_score = normalize_director_score(score_seed)

    def _to_bullets(val: Any, default_line: str) -> str:
        if isinstance(val, list):
            lines = [f"- {str(x).strip().lstrip('- ')}" for x in val if str(x).strip()]
            return "\n".join(lines) if lines else f"- {default_line}"
        txt = str(val or "").strip()
        if not txt:
            return f"- {default_line}"
        lines = [line.strip() for line in txt.splitlines() if line.strip()]
        return "\n".join(line if line.startswith("-") else f"- {line}" for line in lines)

    story_rules = _to_bullets(
        spec.get("story_rules"),
        "Open mid-action in the first 3 seconds with high tension and a sharp closing reversal.",
    )
    director_rules = _to_bullets(
        spec.get("director_rules"),
        f"Stage primary scenes in `{set_id}` with `{light}` lighting and {', '.join(cams)}.",
    )

    caption_preset = {
        "enabled": True,
        "style": cap_style,
        "fontFamily": font_family,
        "highlightColor": highlight_color,
    }
    desc = (
        f"Replicated style preset ({set_id} · {light} · {cap_style} captions in {font_family} {highlight_color})."
    )
    palette_line = ", ".join(palette) if palette else highlight_color
    md = f"""---
id: {skill_id}
name: {raw_name}
category: animation
badge: Replicated Style · {set_id}
desc: {desc}
layers: [story, director, publish]
visual_engine: remotion_3d
visual_style: {visual_style}
voice_style: storyteller
captions: true
hook_banner: true
---

## Story
{story_rules}

## Director
- Default 3D Preset: `set_id="{set_id}"`, `light="{light}"`, preferred cameras: `{", ".join(cams)}`.
- Extracted Palette: `{palette_line}`
- Caption Preset (`captionConfig`): `{json.dumps(caption_preset)}`
{director_rules}

## 6-Cue Director's Score
- LIGHT: {director_score['light']}
- TEXTURE: {director_score['texture']}
- DEPTH: {director_score['depth']}
- MOTION: {director_score['motion']}
- EFFECTS: {director_score['effects']}
- SOUND: {director_score['sound']}

## Publish
- Match `{raw_name}` visual hook framing on frame `0:00` and pair with a curiosity-driven Short/Reel title.
"""
    return (
        md,
        {"set_id": set_id, "light": light, "visual_style": visual_style, "camera_presets": cams, "captionConfig": caption_preset},
        director_score,
    )


@router.post("/from-reference")
async def create_skill_from_reference(
    file: UploadFile | None = File(None),
    description: str = Form(""),
    name: str = Form(""),
):
    """Extract a reusable .md skill + caption/set preset from an uploaded reference .mp4 or description."""
    has_file = file is not None and bool(file.filename)
    desc_text = str(description or "").strip()
    if not has_file and not desc_text:
        raise HTTPException(400, "Upload a reference video (.mp4) or provide a style description.")

    valid_sets = list(ASSET_CATALOG["sets"].keys())
    valid_cams = list(ASSET_CATALOG["camera_presets"])
    base_prompt = f"""Analyze this reference Short/Reel and extract a clean production style JSON for Leviathon Studio.
Available 3D sets: {valid_sets}
Available lighting: ["day", "golden"]
Available visual_style: ["roundfolk_3d", "deadlock_2d", "chat_story", "versus_split", "evidence_board", "creator_motion"]
Available camera_presets: {valid_cams}
Available caption_style: ["pill", "bold", "karaoke", "minimal"]
{f'User style note / name hint: {name} | {desc_text}' if (name or desc_text) else ''}

Return ONLY ONE valid JSON object with keys:
{{
  "name": "Short descriptive style name (2-5 words)",
  "visual_style": "roundfolk_3d | deadlock_2d | chat_story | versus_split | evidence_board | creator_motion",
  "set_id": "best matching 3D set from list",
  "light": "day or golden",
  "camera_presets": ["3-4 matching camera presets from list"],
  "caption_style": "pill | bold | karaoke | minimal",
  "font_family": "closest bold sans/display font name (e.g. Poppins ExtraBold, Anton, Bebas Neue)",
  "highlight_color": "#HEX accent highlight color observed in captions/graphics",
  "director_score": {{
    "light": "1 line key/fill/shadow direction cue",
    "texture": "1 line surface grain & ink edge cue",
    "depth": "1 line foreground/midground/haze depth cue",
    "motion": "1 line camera ease, anticipation & cut tempo cue",
    "effects": "1 line vignette, grain & highlight accent cue",
    "sound": "1 line room tone & SFX lock cue"
  }},
  "story_rules": ["3 concise bullet rules capturing hook style, pacing, tone, and payoff"],
  "director_rules": ["3 concise bullet rules capturing palette, framing, cut tempo, and visual energy"]
}}"""

    fallback_name = Path(file.filename).stem if (file and file.filename) else (name or "Reference Style")
    study_metrics: dict[str, Any] = {}
    if has_file and file is not None:
        suffix = Path(file.filename or "ref.mp4").suffix.lower() or ".mp4"
        if suffix not in (".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"):
            raise HTTPException(400, f"Unsupported video format '{suffix}'. Upload an .mp4/.mov/.webm video.")
        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(400, "Uploaded reference video is empty.")

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            vid_path = tdir / f"ref{suffix}"
            vid_path.write_bytes(raw_bytes)
            dur = float(probe(vid_path).get("duration") or 0.0)
            if dur <= 0.1:
                dur = 10.0

            frames: list[Path] = []
            for idx, frac in enumerate((0.15, 0.40, 0.65, 0.85)):
                out_png = tdir / f"kf_{idx + 1}.png"
                if extract_frame(vid_path, out_png, at_sec=round(dur * frac, 2), width=420):
                    frames.append(out_png)
            if not frames:
                raise HTTPException(400, "Could not extract keyframes from the uploaded video via FFmpeg.")

            study_metrics = _study_reference_video(vid_path, frames, dur)

            sheet_png = tdir / "contact_sheet.png"
            if len(frames) >= 4:
                r = run_ffmpeg([
                    "-i", str(frames[0]), "-i", str(frames[1]),
                    "-i", str(frames[2]), "-i", str(frames[3]),
                    "-filter_complex", "[0:v][1:v]hstack=inputs=2[top];[2:v][3:v]hstack=inputs=2[bot];[top][bot]vstack=inputs=2[v]",
                    "-map", "[v]", "-frames:v", "1", str(sheet_png),
                ])
                if r.returncode != 0 or not sheet_png.is_file():
                    sheet_png = frames[0]
            else:
                sheet_png = frames[0]

            measured_ctx = (
                f"Quantitative study metrics (from study_reference analysis): {study_metrics['summary']}\n"
                if study_metrics.get("summary")
                else ""
            )
            try:
                spec = call_vision_direct(
                    f"This 2x2 contact sheet shows frames at 15%, 40%, 65%, and 85% of the reference video.\n"
                    f"{measured_ctx}\n{base_prompt}",
                    sheet_png,
                )
            except Exception as exc:
                raise HTTPException(502, f"Vision breakdown failed: {exc}") from exc
    else:
        try:
            spec, _, _, _ = call_json_llm(layer="story", prompt=base_prompt, temperature=0.3, max_tokens=2048)
        except Exception as exc:
            raise HTTPException(502, f"Style extraction failed: {exc}") from exc

    if not isinstance(spec, dict):
        spec = {}
    if name.strip():
        spec["name"] = name.strip()

    md_content, preset, director_score = _build_reference_skill_markdown(
        spec, fallback_name=fallback_name, metrics=study_metrics,
    )
    skill = registry.save_uploaded_skill(f"{registry.sanitize_skill_id(spec.get('name') or fallback_name)}.md", md_content)
    return {
        "ok": True,
        "skill": skill,
        "preset": preset,
        "palette": study_metrics.get("palette") or ([preset["captionConfig"]["highlightColor"]] if preset.get("captionConfig") else []),
        "director_score": director_score,
        "metrics": study_metrics,
    }


@router.delete("/{skill_id}")
def remove_skill(skill_id: str):
    if not registry.delete_uploaded_skill(skill_id):
        raise HTTPException(404, "Uploaded skill not found (built-in repo skills cannot be deleted via API).")
    return {"ok": True, "deleted": skill_id}
