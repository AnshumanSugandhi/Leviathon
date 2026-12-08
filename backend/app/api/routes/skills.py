"""Skills API routes: list, upload, delete, and replicate drop-in .md production skills from reference videos."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from ...core.llm import call_json_llm, call_vision_direct
from ...core.media import extract_frame, probe, run_ffmpeg
from ...engines.remotion_3d.schema import ASSET_CATALOG
from ...skills import registry

router = APIRouter(prefix="/api/skills", tags=["skills"])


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


def _build_reference_skill_markdown(spec: dict[str, Any], fallback_name: str) -> tuple[str, dict[str, Any]]:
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
    font_family = str(spec.get("font_family") or "Inter").strip()[:40] or "Inter"
    highlight_color = str(spec.get("highlight_color") or "#FACC15").strip()[:16] or "#FACC15"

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
        f"Stage primary scenes in `{set_id}` with `{light}` lighting and { ', '.join(cams) }.",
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
- Caption Preset (`captionConfig`): `{json.dumps(caption_preset)}`
{director_rules}

## Publish
- Match `{raw_name}` visual hook framing on frame `0:00` and pair with a curiosity-driven Short/Reel title.
"""
    return md, {"set_id": set_id, "light": light, "camera_presets": cams, "captionConfig": caption_preset}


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
Available camera_presets: {valid_cams}
Available caption_style: ["pill", "bold", "karaoke", "minimal"]
{f'User style note / name hint: {name} | {desc_text}' if (name or desc_text) else ''}

Return ONLY ONE valid JSON object with keys:
{{
  "name": "Short descriptive style name (2-5 words)",
  "visual_style": "roundfolk_3d",
  "set_id": "best matching 3D set from list",
  "light": "day or golden",
  "camera_presets": ["3-4 matching camera presets from list"],
  "caption_style": "pill | bold | karaoke | minimal",
  "font_family": "closest bold sans/display font name (e.g. Inter, Montserrat, Bebas Neue, Poppins, Oswald)",
  "highlight_color": "#HEX accent highlight color observed in captions/graphics",
  "story_rules": ["3 concise bullet rules capturing hook style, pacing, tone, and payoff"],
  "director_rules": ["3 concise bullet rules capturing palette, framing, cut tempo, and visual energy"]
}}"""

    fallback_name = Path(file.filename).stem if (file and file.filename) else (name or "Reference Style")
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

            try:
                spec = call_vision_direct(
                    f"This 2x2 contact sheet shows frames at 15%, 40%, 65%, and 85% of the reference video.\n\n{base_prompt}",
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

    md_content, preset = _build_reference_skill_markdown(spec, fallback_name=fallback_name)
    skill = registry.save_uploaded_skill(f"{registry.sanitize_skill_id(spec.get('name') or fallback_name)}.md", md_content)
    return {"ok": True, "skill": skill, "preset": preset}


@router.delete("/{skill_id}")
def remove_skill(skill_id: str):
    if not registry.delete_uploaded_skill(skill_id):
        raise HTTPException(404, "Uploaded skill not found (built-in repo skills cannot be deleted via API).")
    return {"ok": True, "deleted": skill_id}
