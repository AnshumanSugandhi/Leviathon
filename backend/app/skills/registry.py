"""Unified Multi-Layer Skill Registry for Leviathon Studio v2.

Fixes the v1 bug where uploaded or selected skills were ignored by Layer 3 and Layer 5:
- Loads drop-in `.md` skills from both `skills/` (repo) and `data/skills/` (user uploads).
- Each skill declares which pipeline layers it governs (`story`, `director`, `visuals`, `publish`).
- Supports composing multiple skills per job (e.g., `cartoon_3d_short` + `ig_reel` + `stop_slop` + `youtube_publishing`).
"""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from ..core.config import settings


def sanitize_skill_id(raw: str) -> str:
    sid = re.sub(r"[^a-z0-9_]+", "_", str(raw or "").strip().lower()).strip("_")[:48]
    return sid or f"custom_{int(time.time())}"


def parse_skill_markdown(content: str, filename: str, source: str = "repo") -> dict[str, Any]:
    stem = Path(filename or "skill.md").stem
    skill: dict[str, Any] = {
        "id": sanitize_skill_id(stem),
        "name": stem.replace("-", " ").replace("_", " ").title(),
        "category": "production",
        "badge": "Custom Skill",
        "desc": "Markdown production skill.",
        "layers": ["story", "director"],
        "visual_engine": "remotion_3d",
        "visual_style": "cartoon_3d",
        "voice_style": "storyteller",
        "captions": False,
        "hook_banner": False,
        "story_prompt": "",
        "director_prompt": "",
        "publish_prompt": "",
        "source": source,
    }

    body = content.strip()
    m = re.match(r"---\s*\n(.*?)\n---\s*\n", content, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            k = k.strip().lower()
            v = v.strip().strip('"').strip("'")
            if k == "id":
                skill["id"] = sanitize_skill_id(v)
            elif k in ("name", "category", "badge", "desc", "description", "visual_engine", "visual_style", "voice_style"):
                target = "desc" if k == "description" else k
                skill[target] = v
            elif k == "layers":
                skill["layers"] = [x.strip().lower() for x in re.split(r"[,\s]+", v.strip("[]")) if x.strip()]
            elif k in ("captions", "hook_banner"):
                skill[k] = v.lower() == "true"
        body = content[m.end():].strip()

    # Extract optional layer-specific sections (## Story, ## Director, ## Publish)
    sections = re.split(r"(?m)^##\s+", body)
    if len(sections) > 1:
        for sec in sections[1:]:
            head, _, rest = sec.partition("\n")
            hl = head.strip().lower()
            text = rest.strip()[:4500]
            if any(w in hl for w in ("story", "script", "hook", "writing")):
                skill["story_prompt"] = (skill["story_prompt"] + "\n" + text).strip()
            elif any(w in hl for w in ("director", "visual", "3d", "camera", "shot", "render")):
                skill["director_prompt"] = (skill["director_prompt"] + "\n" + text).strip()
            elif any(w in hl for w in ("publish", "seo", "caption", "hashtag", "instagram", "youtube")):
                skill["publish_prompt"] = (skill["publish_prompt"] + "\n" + text).strip()

    # Fallback: if no explicit sub-headers, route the body to every declared layer
    if not any([skill["story_prompt"], skill["director_prompt"], skill["publish_prompt"]]):
        trimmed = body[:4500]
        if "story" in skill["layers"]:
            skill["story_prompt"] = trimmed
        if "director" in skill["layers"] or "visuals" in skill["layers"]:
            skill["director_prompt"] = trimmed
        if "publish" in skill["layers"]:
            skill["publish_prompt"] = trimmed

    return skill


def list_skills() -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for folder, src in ((settings.repo_skills_dir, "repo"), (settings.custom_skills_dir, "uploaded")):
        if not folder.is_dir():
            continue
        for md in sorted(folder.glob("*.md")):
            try:
                sk = parse_skill_markdown(md.read_text(encoding="utf-8"), md.name, source=src)
                found[sk["id"]] = sk
            except Exception:
                continue
    return list(found.values())


def get_skill(skill_id: str) -> dict[str, Any] | None:
    sid = sanitize_skill_id(skill_id)
    for sk in list_skills():
        if sk["id"] == sid:
            return sk
    return None


def save_uploaded_skill(filename: str, content: str) -> dict[str, Any]:
    sk = parse_skill_markdown(content, filename, source="uploaded")
    out = settings.custom_skills_dir / f"{sk['id']}.md"
    out.write_text(content, encoding="utf-8")
    return sk


def delete_uploaded_skill(skill_id: str) -> bool:
    sid = sanitize_skill_id(skill_id)
    p = settings.custom_skills_dir / f"{sid}.md"
    if p.is_file():
        p.unlink()
        return True
    return False


def compose_layer_instructions(skill_ids: list[str], layer: str) -> str:
    """Merge prompts from all active skills that apply to the given pipeline layer."""
    key = {
        "story": "story_prompt",
        "director": "director_prompt",
        "visuals": "director_prompt",
        "publish": "publish_prompt",
    }.get(layer, "story_prompt")

    blocks: list[str] = []
    for sid in skill_ids:
        sk = get_skill(sid)
        if not sk:
            continue
        txt = str(sk.get(key) or "").strip()
        if txt:
            blocks.append(f"### SKILL: {sk['name']} ({sk['id']})\n{txt}")
    return "\n\n".join(blocks)
