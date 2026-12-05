"""Selectable Video Production Skills pairing Story Blueprint + Voice Style + Visual Engine.

Improvements vs original Leviathon:
- Adds the `cartoon_3d_short` skill routed to the new `remotion_3d` (Three.js + Remotion) engine.
- Persists uploaded `.md` skills to `DATA_DIR/leviathon_skills/` on disk so they survive restarts.
- Sanitizes custom skill IDs strictly so routing and preview endpoints never break.
"""
import json
import re
import time
from pathlib import Path

from studio import config as studio_config

VIDEO_SKILLS = [
    {
        "id": "cartoon_3d_short",
        "name": "Cartoon 3D World Studio (Three.js + Remotion)",
        "badge": "2D-in-3D · 30fps · 2K",
        "desc": "Flat ink-outlined bean-head 2D characters inside a painted 3D town/world with black world ink, day/golden lighting, DOF lens blur, gliding cameras, and synthesized SFX/music.",
        "visual_style": "cartoon_3d",
        "visual_engine": "remotion_3d",
        "voice_style": "storyteller",
        "sfx_preset": "cartoon_3d_synth",
        "caption_style": "none",
        "captions": False,
        "hook_banner": False,
        "story_prompt": (
            "Skill Template — Cartoon 3D Story Short (55–70s, ~3.7 words/sec):\n"
            "- Pick one surprising true physical cause-and-effect story plus one simple everyday analogy.\n"
            "- Beat arc: Hook (1 punchy absurd fact) -> Setting (year, place, pride) -> Action (3-4 escalating beats) -> "
            "Snap/Turning Point -> Deadpan double line ('Luckily... / Unluckily...') -> Simple Analogy -> Consequence -> Callback Twist.\n"
            "- One steady tone. Never describe on screen what the viewer already sees. No captions or on-screen text labels."
        ),
    },
    {
        "id": "horror_cutout_studio",
        "name": "Manish Tech 2D Horror Studio",
        "badge": "Cutout Puppet · 30fps",
        "desc": "Full-body 3/4 ink-outlined cutout puppets with unique Cast DNA, textured Indian rooms, swinging lanterns, diyas, ghost/villain faces & 30fps audio lip-sync.",
        "visual_style": "horror_cutout_studio",
        "visual_engine": "skill_2d",
        "voice_style": "suspense",
        "sfx_preset": "cinematic_sfx",
        "caption_style": "bounce",
        "captions": True,
        "hook_banner": False,
        "story_prompt": (
            "Skill Template — Pure 2D Full-Body Horror Cutout Studio:\n"
            "- Write an atmospheric suspense story with concrete physical actions per scene.\n"
            "- Keep dialogue woven cleanly into single-narrator lines without bracketed audio tags."
        ),
    },
    {
        "id": "lineless_dark_mystery",
        "name": "Lineless Dark Cinema Mystery",
        "badge": "Lineless 2D · 30fps",
        "desc": "Flat-vector lineless characters inside dark spotlight vignettes, night windows with glowing eyes & smooth 30fps lip-sync.",
        "visual_style": "lineless_dark_mystery",
        "visual_engine": "skill_2d",
        "voice_style": "suspense",
        "sfx_preset": "cinematic_sfx",
        "caption_style": "bounce",
        "captions": True,
        "hook_banner": False,
        "story_prompt": (
            "Skill Template — Lineless Dark Mystery Cinema:\n"
            "- Structure as escalating mystery clues (unsettling sound -> eerie observation -> midnight reveal -> twist)."
        ),
    },
    {
        "id": "mythology_cosmos_2d",
        "name": "Mythology, Serpents & Folklore 2D",
        "badge": "Mythic 2D · 30fps",
        "desc": "Sacred moonlit temple colonnades, glowing-eyed coiling serpent silhouettes, drifting golden embers & sage narrator puppets.",
        "visual_style": "mythology_cosmos_2d",
        "visual_engine": "skill_2d",
        "voice_style": "storyteller",
        "sfx_preset": "cinematic_sfx",
        "caption_style": "bounce",
        "captions": True,
        "hook_banner": True,
        "story_prompt": (
            "Skill Template — Mythology & Folklore Illustrated Story:\n"
            "- Open with a gripping ancient legend or forbidden secret, escalate across sacred shrines/creatures, and deliver an awe-inspiring reveal."
        ),
    },
    {
        "id": "explainer_presenter_2d",
        "name": "Tech & AI Studio Explainer",
        "badge": "Explainer Studio · 30fps",
        "desc": "Dark obsidian studio deck with animated waveforms, bar charts, step tracker cards & a 30fps lip-synced 2D host puppet.",
        "visual_style": "explainer_presenter_2d",
        "visual_engine": "skill_2d",
        "voice_style": "hype_shorts",
        "sfx_preset": "ui_pops",
        "caption_style": "bounce",
        "captions": True,
        "hook_banner": False,
        "story_prompt": (
            "Skill Template — High-Retention Tech & Explainer Host:\n"
            "- Structure scenes as progressive steps (01 Hook -> 02 Core Mechanism -> 03 How It Works -> 04 Proof -> 05 Takeaway)."
        ),
    },
    {
        "id": "storytime_cartoon_2d",
        "name": "Daytime 2D Storytime & Comedy",
        "badge": "Daytime 2D · 30fps",
        "desc": "Bright sunlit rooms, lively ink-outlined 2D characters walking, sitting & conversing with comedic expressions.",
        "visual_style": "storytime_cartoon_2d",
        "visual_engine": "skill_2d",
        "voice_style": "comic",
        "sfx_preset": "cartoon_fx",
        "caption_style": "bounce",
        "captions": True,
        "hook_banner": False,
        "story_prompt": (
            "Skill Template — Daytime Animated Storytime:\n"
            "- Open mid-action with a relatable everyday situation, snappy dialogue beats, and a clever twist."
        ),
    },
    {
        "id": "true_crime_dossier",
        "name": "Midnight Noir & Casefile Doc",
        "badge": "Noir Doc · 30fps",
        "desc": "Smoky midnight dossier study, sepia evidence photo frames, ticking pendulum clock & calm authoritative narrator.",
        "visual_style": "true_crime_dossier",
        "visual_engine": "skill_2d",
        "voice_style": "documentary",
        "sfx_preset": "cinematic_sfx",
        "caption_style": "hype",
        "captions": True,
        "hook_banner": True,
        "story_prompt": (
            "Skill Template — Midnight Casefile Documentary:\n"
            "- Present real-feeling clues chronologically with timestamps/locations, suspect tension, and a sharp reveal."
        ),
    },
]

_BUILTIN_MAP = {s["id"]: s for s in VIDEO_SKILLS}
_SKILL_MAP = dict(_BUILTIN_MAP)
_SKILL_ALIASES = {
    "cartoon_3d": "cartoon_3d_short",
    "bridge_3d": "cartoon_3d_short",
    "remotion_3d": "cartoon_3d_short",
    "ai_explainer_hud": "explainer_presenter_2d",
    "cartoon_story": "storytime_cartoon_2d",
    "cosmic_documentary": "mythology_cosmos_2d",
    "viral_fast_cuts": "explainer_presenter_2d",
    "manish_horror": "horror_cutout_studio",
    "cutout_ink": "horror_cutout_studio",
    "lineless_cinema": "lineless_dark_mystery",
    "lineless_vector": "lineless_dark_mystery",
}


def _custom_dir() -> Path:
    d = studio_config.DATA_DIR / "leviathon_skills"
    d.mkdir(parents=True, exist_ok=True)
    return d


def sanitize_skill_id(raw: str) -> str:
    sid = re.sub(r"[^a-z0-9_]+", "_", str(raw or "").strip().lower()).strip("_")[:48]
    return sid or f"custom_{int(time.time())}"


def load_persisted_skills() -> dict[str, dict]:
    """Load all persisted custom skills from DATA_DIR/leviathon_skills/*.json."""
    out: dict[str, dict] = {}
    for f in sorted(_custom_dir().glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("id"):
                sid = sanitize_skill_id(data["id"])
                data["id"] = sid
                data["uploaded"] = True
                out[sid] = data
                _SKILL_MAP[sid] = data
        except Exception:  # noqa: BLE001
            continue
    return out


def parse_and_save_skill_md(content: str, filename: str) -> dict:
    """Parse an uploaded .md skill file, sanitize its ID, and persist it to disk."""
    stem = Path(filename or "custom_skill.md").stem
    skill = {
        "id": sanitize_skill_id(stem),
        "name": stem,
        "badge": "Custom Skill · Uploaded",
        "desc": "Skill uploaded from a .md file.",
        "visual_style": "cartoon_3d",
        "visual_engine": "remotion_3d",
        "voice_style": "storyteller",
        "sfx_preset": "cinematic_sfx",
        "caption_style": "bounce",
        "captions": True,
        "hook_banner": False,
        "story_prompt": content[:6000],
        "uploaded": True,
    }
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
            elif k in ("name", "badge", "desc", "visual_style", "visual_engine", "voice_style", "sfx_preset", "caption_style"):
                skill[k] = v
            elif k in ("hook_banner", "captions"):
                skill[k] = v.lower() == "true"
        body = content[m.end():].strip()
        if body:
            skill["story_prompt"] = body[:6000]
    else:
        for line in content.splitlines():
            if line.startswith("# "):
                skill["name"] = line[2:].strip()
            elif line.startswith("## "):
                skill["desc"] = line[3:].strip()
        skill["story_prompt"] = content[:6000]

    sid = skill["id"]
    if sid in _BUILTIN_MAP:
        sid = f"{sid}_custom"
        skill["id"] = sid
    (_custom_dir() / f"{sid}.json").write_text(json.dumps(skill, indent=2), encoding="utf-8")
    _SKILL_MAP[sid] = skill
    return skill


def delete_custom_skill(skill_id: str) -> bool:
    sid = sanitize_skill_id(skill_id)
    if sid in _BUILTIN_MAP:
        return False
    f = _custom_dir() / f"{sid}.json"
    removed = False
    if f.is_file():
        f.unlink()
        removed = True
    if sid in _SKILL_MAP:
        del _SKILL_MAP[sid]
        removed = True
    return removed


def list_all_skills() -> dict:
    uploaded = load_persisted_skills()
    return {
        "built_in": list(VIDEO_SKILLS),
        "uploaded": list(uploaded.values()),
    }


def normalize_skill_id(skill_id: str) -> str:
    load_persisted_skills()
    s = str(skill_id or "").strip().lower()
    s = _SKILL_ALIASES.get(s, s)
    return s if s in _SKILL_MAP else ""


def get_skill(skill_id: str) -> dict | None:
    sid = normalize_skill_id(skill_id)
    return _SKILL_MAP.get(sid) if sid else None
