"""Visual Asset Catalog & Preview Stills API routes."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ...core.config import get_channel_voices, settings
from ...engines.remotion_3d.schema import ASSET_CATALOG, DEFAULT_DIRECTOR_SCORE
from ...skills import registry

router = APIRouter(prefix="/api/assets", tags=["assets"])


def _preview_url(category: str, item_id: str) -> str | None:
    """Return cached PNG URL if a preview still exists in data/previews/, else None."""
    base = settings.previews_dir
    for rel in (f"{category}/{item_id}.png", f"{item_id}.png"):
        if (base / rel).is_file():
            return f"/api/assets/previews/{rel}"
    return None


SET_META: dict[str, dict[str, Any]] = {
    "office_interior": {
        "label": "Office Interior",
        "palette": ["#1E293B", "#3B82F6", "#F8FAFC", "#E05A36"],
    },
    "indian_street_view": {
        "label": "Indian Street View",
        "palette": ["#451A03", "#F59E0B", "#FEF3C7", "#EA580C"],
    },
    "deserted_classroom": {
        "label": "Deserted Classroom",
        "desc": "Moody abandoned schoolroom with dusty sunbeams, wooden desks, cracked chalkboard, and chalk dust haze.",
        "anchors": ["desk_front", "chalkboard", "aisle_center", "window_sill"],
        "default_light": "golden",
        "palette": ["#1F1A17", "#A16207", "#FDE68A", "#991B1B"],
    },
    "town_river": {
        "label": "Town River Bridge",
        "palette": ["#1E3A8A", "#38BDF8", "#F1F5F9", "#D97706"],
    },
    "city_street": {
        "label": "City Street",
        "palette": ["#334155", "#64748B", "#FEF08A", "#EF4444"],
    },
    "lab_interior": {
        "label": "Lab / Workshop",
        "palette": ["#292524", "#D97706", "#FDE68A", "#10B981"],
    },
    "stage_plaza": {
        "label": "Stage Plaza",
        "palette": ["#312E81", "#F59E0B", "#FEF3C7", "#EC4899"],
    },
}

CAST_PRESETS: list[dict[str, Any]] = [
    {
        "id": "bunty",
        "name": "Bunty",
        "role": "Protagonist · loud orange",
        "outfit_color": "#E05A36",
        "accessory": "curly hair",
        "hat": "curly",
    },
    {
        "id": "viraj",
        "name": "Viraj",
        "role": "Storyteller / lead voice",
        "outfit_color": "#D97706",
        "accessory": "glasses & blazer",
        "hat": "short",
    },
    {
        "id": "boss",
        "name": "Boss",
        "role": "Authority · navy suit",
        "outfit_color": "#2B4C7E",
        "accessory": "bald / tie",
        "hat": "bald",
    },
    {
        "id": "coworker",
        "name": "Coworker",
        "role": "Side character · emerald",
        "outfit_color": "#2E8B57",
        "accessory": "bun / badge",
        "hat": "bun",
    },
]

ACTION_CATALOG: list[dict[str, Any]] = [
    {"id": "walk", "label": "Walking", "desc": "Brisk stride with arm swing & body bob", "engine_action": "walk", "engine_expr": "determined"},
    {"id": "talk", "label": "Talking", "desc": "Animated dialogue gestures & lip bounce", "engine_action": "talk", "engine_expr": "neutral"},
    {"id": "type", "label": "Typing", "desc": "Focused desk typing posture", "engine_action": "sit", "engine_expr": "curious"},
    {"id": "point", "label": "Pointing", "desc": "Sharp directional callout gesture", "engine_action": "point", "engine_expr": "proud"},
    {"id": "panic", "label": "Panicking", "desc": "Sweat drops, wide eyes & frantic shake", "engine_action": "shock", "engine_expr": "panicked"},
    {"id": "celebrate", "label": "Celebrating", "desc": "Victory bounce & cheerful arms up", "engine_action": "jump", "engine_expr": "happy"},
    {"id": "idle", "label": "Idle", "desc": "Relaxed breathing & subtle blink", "engine_action": "idle", "engine_expr": "neutral"},
    {"id": "think", "label": "Thinking", "desc": "Side-glance & puzzled pause", "engine_action": "idle", "engine_expr": "confused"},
]

STYLE_CATALOG: list[dict[str, Any]] = [
    {"id": "roundfolk_3d", "label": "Roundfolk 3D", "desc": "Sculpted 3D characters, ink outlines & two-tone cel shade", "badge": "ChupChaap"},
    {"id": "deadlock_2d", "label": "Deadlock 2D", "desc": "High-contrast 2D suspense frames & bold Anton typography", "badge": "Deadlock.2D"},
    {"id": "chat_story", "label": "Chat Story", "desc": "Stylized message bubbles over atmospheric motion backdrop", "badge": "Social"},
    {"id": "versus_split", "label": "Versus Split", "desc": "Dual-panel comparison with dramatic divider & score HUD", "badge": "Split"},
    {"id": "evidence_board", "label": "Evidence Board", "desc": "Pinned clues, red string highlights & crime-board zoom", "badge": "Mystery"},
    {"id": "stream_clips", "label": "Stream Clips", "desc": "PeakCut facecam-top vertical framing with bold captions", "badge": "Clipper"},
]

CAMERA_META: dict[str, dict[str, str]] = {
    "tracking_side": {"label": "Tracking Side", "desc": "Lateral dolly keeping pace with walking subjects"},
    "dramatic_push": {"label": "Dramatic Push", "desc": "Slow eased push-in locking tension on key beat"},
    "establishing_wide": {"label": "Establishing Wide", "desc": "Full room/street geography in one crisp frame"},
    "low_hero": {"label": "Low Hero", "desc": "Upward angle adding weight and authority"},
    "over_shoulder": {"label": "Over Shoulder", "desc": "Dialogue framing anchored behind listener"},
    "closeup_eyes": {"label": "Closeup Eyes", "desc": "Tight reaction framing for emotional punch"},
    "aerial_drop": {"label": "Aerial Drop", "desc": "High overhead sweep settling down to eye-level"},
    "medium_two_shot": {"label": "Medium Two-Shot", "desc": "Classic balanced left-right two-character banter"},
}


@router.get("/catalog")
def api_asset_catalog():
    voices = get_channel_voices("chupchaap")

    sets_list: list[dict[str, Any]] = []
    for sid, spec in ASSET_CATALOG["sets"].items():
        meta = SET_META.get(sid, {})
        sets_list.append({
            "id": sid,
            "label": meta.get("label") or sid.replace("_", " ").title(),
            "desc": spec.get("desc") or "",
            "anchors": spec.get("anchors") or [],
            "default_light": spec.get("default_light") or "day",
            "palette": meta.get("palette") or ["#1E293B", "#F59E0B", "#F8FAFC", "#E05A36"],
            "source": "builtin",
            "preview_url": _preview_url("sets", sid),
        })

    # Include deserted_classroom and any replicated custom skills from data/skills/
    if "deserted_classroom" not in ASSET_CATALOG["sets"]:
        dc = SET_META["deserted_classroom"]
        sets_list.append({
            "id": "deserted_classroom",
            "label": dc["label"],
            "desc": dc["desc"],
            "anchors": dc["anchors"],
            "default_light": dc["default_light"],
            "palette": dc["palette"],
            "source": "replicated",
            "preview_url": _preview_url("sets", "deserted_classroom"),
        })

    for sk in registry.list_skills():
        if sk.get("source") == "uploaded" and sk.get("id") not in {s["id"] for s in sets_list}:
            sets_list.append({
                "id": sk["id"],
                "label": sk.get("name") or sk["id"],
                "desc": sk.get("desc") or "Replicated custom style set",
                "anchors": ["bunty_desk", "cubicle_aisle", "boss_cabin"],
                "default_light": "golden",
                "palette": ["#1E293B", "#818CF8", "#F8FAFC", "#FACC15"],
                "source": "replicated",
                "preview_url": _preview_url("sets", sk["id"]),
            })

    characters = [
        {
            **c,
            "default_voice_id": voices.get(c["id"], voices.get("narrator", "")),
            "preview_url": _preview_url("characters", c["id"]),
        }
        for c in CAST_PRESETS
    ]

    actions = [
        {**a, "preview_url": _preview_url("actions", a["id"])}
        for a in ACTION_CATALOG
    ]

    styles = [
        {**s, "preview_url": _preview_url("styles", s["id"])}
        for s in STYLE_CATALOG
    ]

    cameras = [
        {
            "id": cid,
            "label": (CAMERA_META.get(cid) or {}).get("label") or cid.replace("_", " ").title(),
            "desc": (CAMERA_META.get(cid) or {}).get("desc") or "",
            "preview_url": _preview_url("cameras", cid),
        }
        for cid in ASSET_CATALOG["camera_presets"]
    ]

    return {
        "sets": sets_list,
        "characters": characters,
        "actions": actions,
        "styles": styles,
        "cameras": cameras,
        "lighting_presets": ASSET_CATALOG["lighting_presets"],
        "expressions": ASSET_CATALOG["expressions"],
        "default_director_score": DEFAULT_DIRECTOR_SCORE,
    }


@router.get("/previews/{filename:path}")
def api_preview_image(filename: str):
    base = settings.previews_dir.resolve()
    target = (base / filename).resolve()
    try:
        target.relative_to(base)
    except ValueError:
        raise HTTPException(400, "Invalid preview path.")
    if not target.is_file():
        raise HTTPException(404, "Preview not found.")
    return FileResponse(target, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})
