"""Strict schema & modular 3D asset catalog for the Cartoon 3D World engine.

Keeping the visual stack (ink pass, two-tone shading, sky/fog, DOF, bean-head character rig,
walk cycles, blinks, camera smootherstep) locked in compiled TypeScript means OpenRouter
models only need to output a validated JSON EpisodeBlueprint.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

from ...core.config import REPO_ROOT

BUILTIN_PROPS: list[str] = [
    "road",
    "car",
    "scooter",
    "auto_rickshaw",
    "laptop",
    "smartphone",
    "chai_cup",
    "coffee_mug",
    "briefcase",
    "stack_of_files",
]

VISUAL_STYLES = (
    "roundfolk_3d", "deadlock_2d", "chat_story", "versus_split", "evidence_board", "creator_motion",
    "card_3d", "pov_toon_3d",
)
VISUAL_INSERT_TYPES = ("whatsapp_chat", "notification", "checklist_card", "law_card")
SCENE_DIRECTION_LIGHTING = ("normal", "spotlight", "dramatic_dim")
SCENE_DIRECTION_BLOCKING = ("two_shot", "solo_focus", "foreground_bg_blur")
LIGHTING_MODES = ("normal", "dim_amber", "blackout_flashlight", "red_alert")
POV_ACTIONS = ("none", "hold_flashlight", "hold_phone", "hold_radio", "grab_handle", "reach_out")
SPEAKER_ROLES = ("partner", "protagonist", "radio", "narrator")
HUD_TONES = ("red", "amber", "cyan")
TEXT_ANIMATIONS = ("typewriter", "bold_bounce", "hype_pop", "glitch", "fade_slide", "none")
TEXT_POSITIONS = ("top", "center")
DEFAULT_TEXT_ANIMATION = "bold_bounce"
DEFAULT_TEXT_POSITION = "top"
MAX_ON_SCREEN_TEXT_LEN = 120

# Sprint 1: camera keyframe rig presets (start->end interpolation across the shot's [a, b]).
CAMERA_MOVES = (
    "static",
    "prop_pullback",
    "ots_sparring",
    "punch_in",
    "parallax_track",
    "iso_sweep",
)
DEFAULT_CAMERA_MOVE = "static"

# Sprint 1: top-half floating proof card variants.
CARD_VARIANTS = ("chat", "email", "law")
MAX_CARD_TITLE_LEN = 96
MAX_CARD_SUBTITLE_LEN = 96
MAX_CARD_BODY_LEN = 220
MAX_CARD_BADGE_LEN = 40
MAX_CARD_ACCENT_LEN = 16

# Sprint 2: parametric 3D hero prop types.
HERO_PROP_TYPES = ("smartphone", "document_slab", "impact_blocks", "clock_pie", "cash_tube")
MAX_HERO_PROP_TITLE_LEN = 48
MAX_HERO_PROP_VALUE_LEN = 48
MAX_HERO_PROP_SUBTITLE_LEN = 48
MAX_HERO_PROP_ACCENT_LEN = 16
HERO_PROP_PROGRESS_MIN = 0.0
HERO_PROP_PROGRESS_MAX = 1.0
HERO_PROP_COUNT_MIN = 1
HERO_PROP_COUNT_MAX = 8
HERO_PROP_SCALE_MIN = 0.4
HERO_PROP_SCALE_MAX = 2.5
DEFAULT_HERO_PROP_COUNT = 4
DEFAULT_HERO_PROP_SCALE = 1.0

# Sprint 3: modular stage archetypes driven by `stage_config` on a shot.
STAGE_ARCHETYPES = (
    "reskinnable_room",
    "transit_strip",
    "iso_minimap",
    "metaphor_void",
)
STAGE_PALETTES = ("office", "courtroom", "cafe", "home", "dark_thriller", "golden")
DEFAULT_STAGE_PALETTE = "office"
# MP3: the office palette carries a Day / Evening dressing mood. "office_evening" is accepted
# as an alias and folded onto palette="office" + mood="evening", so the locked 6-palette
# STAGE_PALETTES catalog contract (and its exact-tuple tests) stays untouched.
OFFICE_MOODS = ("day", "evening")
DEFAULT_OFFICE_MOOD = "evening"  # ChupChaap's lamp-lit 48 Laws look
STAGE_PALETTES_ACCEPTED = STAGE_PALETTES + ("office_evening",)
MAX_STAGE_WALL_TEXT_LEN = 64
STAGE_SPEED_MIN = 0.0
STAGE_SPEED_MAX = 3.0
DEFAULT_STAGE_SPEED = 1.0
MAX_STAGE_ACCENT_LEN = 16


def get_available_props() -> list[str]:
    """Return built-in procedural keys plus custom GLBs and 2D sprites in public/props/."""
    seen: list[str] = list(BUILTIN_PROPS)
    seen_set = set(seen)
    props_dir = REPO_ROOT / "engines" / "remotion-3d" / "public" / "props"
    if props_dir.is_dir():
        for p in sorted(props_dir.glob("*.glb")):
            stem = p.stem.strip().lower()
            if stem and stem not in seen_set:
                seen.append(stem)
                seen_set.add(stem)
        sprites_dir = props_dir / "sprites"
        if sprites_dir.is_dir():
            for pattern in ("*.png", "*.svg"):
                for p in sorted(sprites_dir.glob(pattern)):
                    key = p.name.strip().lower()
                    if key and key not in seen_set:
                        seen.append(key)
                        seen_set.add(key)
    return seen


def normalize_shot_props(raw_props: Any, max_props: int = 3) -> list[str]:
    """Validate and clamp per-shot prop list against known procedural + .glb props (max 3)."""
    if not isinstance(raw_props, list):
        return []
    valid = set(get_available_props())
    out: list[str] = []
    for item in raw_props:
        key = str(item or "").strip().lower()
        if key in valid and key not in out:
            out.append(key)
            if len(out) >= max_props:
                break
    return out


def normalize_shot_text_fields(shot: Any = None) -> dict[str, str]:
    """Normalize per-shot on-screen kinetic text fields (silent shots may carry text with 0 words)."""
    raw = shot if isinstance(shot, dict) else {}
    text = str(raw.get("on_screen_text") or "").strip()[:MAX_ON_SCREEN_TEXT_LEN]
    animation = str(raw.get("text_animation") or "").strip().lower()
    if animation not in TEXT_ANIMATIONS:
        animation = DEFAULT_TEXT_ANIMATION
    position = str(raw.get("text_position") or "").strip().lower()
    if position not in TEXT_POSITIONS:
        position = DEFAULT_TEXT_POSITION
    return {
        "on_screen_text": text,
        "text_animation": animation,
        "text_position": position,
    }


def normalize_char_expressions(raw: Any) -> dict[str, str]:
    """Validate an optional per-character expression map (additive, backward compatible).

    Keys are cast ids / character names, values must be catalog expression presets. Invalid
    entries are dropped so a corrupt map can never paint an unknown face. An absent/empty map
    normalizes to ``{}`` and is omitted from the shot, preserving the pre-existing shot shape.
    """
    if not isinstance(raw, dict):
        return {}
    valid = set(ASSET_CATALOG["expressions"])
    out: dict[str, str] = {}
    for key, value in raw.items():
        cid = str(key or "").strip().lower()[:40]
        expr = str(value or "").strip().lower()
        if cid and expr in valid:
            out[cid] = expr
    return out


def resolve_office_mood_from_light(
    default_light: Any = None,
    persisted_mood: Any = None,
    requested_mood: Any = None,
) -> str:
    """Resolve office dressing mood with explicit LIGHT precedence (ChupChaap day fix).

    An explicit ``day``/``golden`` light always resolves to a sunlit ``day`` office, even when the
    job's persisted mood is the lamp-lit ``evening`` default. Only an explicit ``night`` light
    resolves to ``evening``; a directly chosen ``office_mood`` wins over both. With no explicit
    light the persisted mood is kept unchanged (100% backward compatible).
    """
    if requested_mood is not None:
        return normalize_office_mood(requested_mood) or DEFAULT_OFFICE_MOOD
    light = str(default_light or "").strip().lower()
    if light in ("day", "golden", "night"):
        return "evening" if light == "night" else "day"
    return normalize_office_mood(persisted_mood) or DEFAULT_OFFICE_MOOD


def normalize_camera_move(raw: Any) -> str:
    """Validate a Sprint-1 camera move preset; fall back to ``static`` for anything unknown."""
    mv = str(raw or "").strip().lower()
    return mv if mv in CAMERA_MOVES else DEFAULT_CAMERA_MOVE


def normalize_ui_card(raw: Any) -> dict[str, Any] | None:
    """Validate a Sprint-1 top-half proof card (chat / email / law).

    Returns None when absent or invalid so shots without a card stay fully
    backward compatible.
    """
    if not isinstance(raw, dict):
        return None
    variant = str(raw.get("variant") or "").strip().lower()
    if variant not in CARD_VARIANTS:
        return None
    title = str(raw.get("title") or "").strip()[:MAX_CARD_TITLE_LEN]
    if not title:
        return None
    subtitle = str(raw.get("subtitle") or "").strip()[:MAX_CARD_SUBTITLE_LEN]
    body = str(raw.get("body") or title).strip()[:MAX_CARD_BODY_LEN] or title
    badge = str(raw.get("badge") or "").strip()[:MAX_CARD_BADGE_LEN]
    accent = str(raw.get("accent") or "").strip()[:MAX_CARD_ACCENT_LEN]
    card: dict[str, Any] = {"variant": variant, "title": title, "body": body}
    if subtitle:
        card["subtitle"] = subtitle
    if badge:
        card["badge"] = badge
    if accent:
        card["accent"] = accent
    return card


def normalize_hero_prop(raw: Any) -> dict[str, Any] | None:
    """Validate and clamp a Sprint-2 hero prop spec.

    Returns None when absent or invalid so shots without a hero prop stay fully
    backward compatible. Clamps ``progress`` to [0, 1], ``count`` to [1, 8] and
    ``scale`` to [0.4, 2.5], and truncates text fields.
    """
    if not isinstance(raw, dict):
        return None
    prop_type = str(raw.get("type") or "").strip().lower()
    if prop_type not in HERO_PROP_TYPES:
        return None
    title = str(raw.get("title") or "").strip()[:MAX_HERO_PROP_TITLE_LEN]
    value = str(raw.get("value") or "").strip()[:MAX_HERO_PROP_VALUE_LEN]
    subtitle = str(raw.get("subtitle") or "").strip()[:MAX_HERO_PROP_SUBTITLE_LEN]
    accent = str(raw.get("accent") or "").strip()[:MAX_HERO_PROP_ACCENT_LEN]
    # Concise prop label cap: clock_pie lines must stay <= 7 chars to prevent edge clipping
    # on the 3D pie dial. Other hero prop types keep the standard 48-char caps above.
    if prop_type == "clock_pie":
        title = title[:7]
        value = value[:7]
        subtitle = subtitle[:7]
        accent = accent[:7]
    try:
        progress = float(raw.get("progress", 0.0))
    except (TypeError, ValueError):
        progress = 0.0
    progress = max(HERO_PROP_PROGRESS_MIN, min(HERO_PROP_PROGRESS_MAX, progress))
    try:
        count = int(raw.get("count", DEFAULT_HERO_PROP_COUNT))
    except (TypeError, ValueError):
        count = DEFAULT_HERO_PROP_COUNT
    count = max(HERO_PROP_COUNT_MIN, min(HERO_PROP_COUNT_MAX, count))
    try:
        scale = float(raw.get("scale", DEFAULT_HERO_PROP_SCALE))
    except (TypeError, ValueError):
        scale = DEFAULT_HERO_PROP_SCALE
    scale = max(HERO_PROP_SCALE_MIN, min(HERO_PROP_SCALE_MAX, scale))
    position = raw.get("position")
    pos: list[float] | None = None
    if isinstance(position, (list, tuple)) and len(position) == 3:
        try:
            pos = [float(position[0]), float(position[1]), float(position[2])]
        except (TypeError, ValueError):
            pos = None
    out: dict[str, Any] = {
        "type": prop_type,
        "progress": progress,
        "count": count,
        "scale": scale,
    }
    if title:
        out["title"] = title
    if value:
        out["value"] = value
    if subtitle:
        out["subtitle"] = subtitle
    if accent:
        out["accent"] = accent
    if pos is not None:
        out["position"] = pos
    return out


def _closest_camera_preset(requested: str, valid_cams: set[str]) -> str | None:
    """Longest-substring match to prevent silent 'medium_two_shot' collapse.
    Returns the valid camera with the longest common substring with `requested`,
    or None if no reasonable match found (fallback to default applies)."""
    if not requested:
        return None
    best: str | None = None
    best_len = 0
    for cam in valid_cams:
        # Find longest common substring
        for i in range(len(requested)):
            for j in range(i + 1, len(requested) + 1):
                sub = requested[i:j]
                if sub in cam and len(sub) > best_len:
                    best_len = len(sub)
                    best = cam
    # Require at least 4 chars overlap to avoid random matches
    return best if best_len >= 4 else None


def normalize_office_mood(raw: Any, fallback: str | None = DEFAULT_OFFICE_MOOD) -> str | None:
    """MP3: clamp an office Day/Evening mood. Palette aliases are accepted so a job option,
    a blueprint field and a stage palette all resolve to the same dressing."""
    v = str(raw or "").strip().lower()
    if v in OFFICE_MOODS:
        return v
    if v == "office_evening":
        return "evening"
    if v == "office":
        return "day"
    return fallback


def normalize_stage_config(raw: Any) -> dict[str, Any] | None:
    """Validate and clamp a Sprint-3 stage config.

    Returns None when absent or invalid so shots without a stage config stay fully
    backward compatible. Validates the archetype/palette against the catalog,
    clamps ``speed`` to [0.0, 3.0], and truncates ``wall_text`` cleanly.
    """
    if not isinstance(raw, dict):
        return None
    archetype = str(raw.get("archetype") or "").strip().lower()
    if archetype not in STAGE_ARCHETYPES:
        return None
    palette = str(raw.get("palette") or DEFAULT_STAGE_PALETTE).strip().lower()
    if palette not in STAGE_PALETTES_ACCEPTED:
        palette = DEFAULT_STAGE_PALETTE
    # MP3: mood is optional and only emitted when the caller asked for it, so the normalized
    # default config keeps its exact {archetype, palette, speed} shape.
    mood = normalize_office_mood(raw.get("mood"), fallback=None)
    if palette == "office_evening":
        palette = "office"
        mood = mood or "evening"
    accent = str(raw.get("accent") or "").strip()[:MAX_STAGE_ACCENT_LEN]
    wall_text = str(raw.get("wall_text") or "").strip()[:MAX_STAGE_WALL_TEXT_LEN]
    try:
        speed = float(raw.get("speed", DEFAULT_STAGE_SPEED))
    except (TypeError, ValueError):
        speed = DEFAULT_STAGE_SPEED
    speed = max(STAGE_SPEED_MIN, min(STAGE_SPEED_MAX, speed))
    out: dict[str, Any] = {
        "archetype": archetype,
        "palette": palette,
        "speed": speed,
    }
    if accent:
        out["accent"] = accent
    if wall_text:
        out["wall_text"] = wall_text
    if mood:
        out["mood"] = mood
    return out


def normalize_blueprint_shot_text(blueprint: Any) -> dict[str, Any]:
    """Return a blueprint copy with every shot's kinetic text fields normalized."""
    if not isinstance(blueprint, dict):
        return blueprint
    shots = blueprint.get("shots")
    if not isinstance(shots, list):
        return blueprint
    normalized = [
        {**shot, **normalize_shot_text_fields(shot)} if isinstance(shot, dict) else shot
        for shot in shots
    ]
    return {**blueprint, "shots": normalized}


ASSET_CATALOG = {
    "sets": {
        "office_interior": {
            "desc": "Modern corporate/startup office interior with cubicle desks, glowing monitors, glass-walled Boss Cabin, conference table, whiteboard, watercooler, and panoramic city window.",
            "anchors": ["bunty_desk", "boss_cabin", "conference_table", "cubicle_aisle", "watercooler", "whiteboard_front"],
            "default_light": "day",
        },
        "indian_street_view": {
            "desc": "Vibrant multi-layered urban street view with asphalt road, zebra crosswalk, raised tiled sidewalks, striped shop awnings, glowing signboards, chai stall, bus stop, and warm streetlamps.",
            "anchors": ["sidewalk_left", "crosswalk_center", "chai_stall", "bus_stop", "shopfront_right", "alley_entrance"],
            "default_light": "golden",
        },
        "town_river": {
            "desc": "Painted European/Victorian brick & cream town beside a river with stone embankments and a crossing bridge.",
            "anchors": ["bridge_west", "bridge_center", "bridge_east", "riverbank", "town_square", "balcony_lookout"],
            "default_light": "day",
        },
        "city_street": {
            "desc": "Sunlit brick/ochre terraced street with shopfronts, lampposts, cobbles, and side alleys.",
            "anchors": ["street_start", "crosswalk", "shopfront", "alley_corner", "rooftop_view"],
            "default_light": "day",
        },
        "park_hill": {
            "desc": "Green hillside park with oak trees, wooden swing A-frame (2 ropes + wide plank), stone path, and distant town skyline.",
            "anchors": ["swing_set", "hill_crest", "park_bench", "path_bend"],
            "default_light": "day",
        },
        "lab_interior": {
            "desc": "Stylized wooden workbench workshop/laboratory with shelves, glass flasks, chalkboard (unlit), and tall arched windows.",
            "anchors": ["workbench", "chalkboard", "window_side", "doorway"],
            "default_light": "golden",
        },
        "bunker_room": {
            "desc": "Compact survival bunker with a sealed steel door, supply shelves, a radio table, and an illuminated exit sign.",
            "anchors": ["room_center", "steel_door", "supply_shelves", "radio_table", "exit_sign"],
            "default_light": "day",
        },
        "dark_apartment": {
            "desc": "Dark residential apartment with a living room, narrow hallway, front door, window side, and a small side table.",
            "anchors": ["living_room", "hallway", "front_door", "window_side", "side_table"],
            "default_light": "golden",
        },
        "stage_plaza": {
            "desc": "Open cobblestone town plaza with stone steps, flagpole, and crowd gathering space.",
            "anchors": ["plaza_center", "steps_top", "crowd_front", "flagpole"],
            "default_light": "golden",
        },
    },
    "lighting_presets": ["day", "golden", "night"],
    "visual_styles": list(VISUAL_STYLES),
    "lighting_modes": list(LIGHTING_MODES),
    "pov_actions": list(POV_ACTIONS),
    "speaker_roles": list(SPEAKER_ROLES),
    "hud_tones": list(HUD_TONES),
    "text_animations": list(TEXT_ANIMATIONS),
    "text_positions": list(TEXT_POSITIONS),
    "camera_moves": list(CAMERA_MOVES),
    "card_variants": list(CARD_VARIANTS),
    "hero_prop_types": list(HERO_PROP_TYPES),
    "stage_archetypes": list(STAGE_ARCHETYPES),
    "stage_palettes": list(STAGE_PALETTES),
    # MP3: additive office Day/Evening mood catalog (the 6-palette list above is unchanged).
    "office_moods": list(OFFICE_MOODS),
    "default_office_mood": DEFAULT_OFFICE_MOOD,
    "stage_palettes_accepted": list(STAGE_PALETTES_ACCEPTED),
    "expressions": [
        "neutral", "smug", "proud", "curious", "worried", "nervous", "scared",
        "shocked", "panicked", "deadpan", "happy", "angry", "stern",
        "confused", "determined", "relieved", "awkward",
        # Readable reaction presets added by the director + 3D face rig. Additive: every
        # pre-existing expression above keeps its exact meaning and value.
        "confident", "skeptical", "humble", "calm", "smirk",
    ],
    "actions": [
        "idle", "talk", "march", "walk", "run", "point", "wave", "shrug", "shock", "jump", "fall", "sit", "swing",
        "pointing", "waving", "typing", "holding_phone", "crossed_arms", "fist_pump", "nod", "head_shake", "shout",
    ],
    "camera_presets": [
        "establishing_wide", "medium_two_shot", "closeup_eyes", "low_hero",
        "tracking_side", "over_shoulder", "aerial_drop", "dramatic_push",
        "prop_pullback", "ots_sparring", "punch_in", "parallax_track", "iso_sweep",
    ],
    "sfx_cues": [
        "whoosh_cut", "march_drum", "wood_creak", "metal_snap", "splash_big",
        "crowd_gasp", "impact_boom", "swing_creak", "ding_idea", "flash_hit",
    ],
    "props": BUILTIN_PROPS,
}

DEFAULT_DIRECTOR_SCORE: dict[str, str] = {
    "light": "Warm key from left, cool blue shadows, grounded contact shadow",
    "texture": "Matte cel paper grain, crisp ink outlines",
    "depth": "Foreground desk blur, sharp subject, soft background haze",
    "motion": "Ease-out anticipation, subtle squash-and-stretch, eased camera",
    "effects": "Soft rim glow, subtle vignette, fine air dust",
    "sound": "Office room tone + footsteps & pop SFX locked to cuts",
}

DIRECTOR_SCORE_KEYS = ("light", "texture", "depth", "motion", "effects", "sound")


def normalize_director_score(raw_score: Any) -> dict[str, str]:
    out = dict(DEFAULT_DIRECTOR_SCORE)
    if isinstance(raw_score, dict):
        for k in DIRECTOR_SCORE_KEYS:
            val = str(raw_score.get(k) or "").strip()
            if val:
                out[k] = val[:240]
    return out

EPISODE_BLUEPRINT_JSON_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "title": {"type": "STRING"},
        "set_id": {"type": "STRING"},
        "style": {"type": "STRING"},
        "visual_style": {"type": "STRING"},
        "fps": {"type": "INTEGER"},
        "director_score": {
            "type": "OBJECT",
            "nullable": True,
            "properties": {
                "light": {"type": "STRING"},
                "texture": {"type": "STRING"},
                "depth": {"type": "STRING"},
                "motion": {"type": "STRING"},
                "effects": {"type": "STRING"},
                "sound": {"type": "STRING"},
            },
        },
        "cast": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "id": {"type": "STRING"},
                    "name": {"type": "STRING"},
                    "role": {"type": "STRING"},
                    "outfit_style": {"type": "STRING"},
                    "outfit_color": {"type": "STRING"},
                    "accent_color": {"type": "STRING"},
                    "hair_style": {"type": "STRING"},
                    "hair_color": {"type": "STRING"},
                    "hat": {"type": "STRING"},
                    "accessories": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "voice_id": {"type": "STRING"},
                    "scale": {"type": "NUMBER"},
                },
                "required": ["id", "role", "outfit_color"],
            },
        },
        "shots": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "id": {"type": "STRING"},
                    "trigger_word_index": {"type": "INTEGER"},
                    "start_sec": {"type": "NUMBER"},
                    "end_sec": {"type": "NUMBER"},
                    "set_id": {"type": "STRING"},
                    "visual_style": {"type": "STRING"},
                    "light": {"type": "STRING"},
                    "camera_preset": {"type": "STRING"},
                    "camera_roll_deg": {"type": "NUMBER"},
                    "dof_blur_px": {"type": "NUMBER"},
                    "xfade": {"type": "BOOLEAN"},
                    "flash_at_start": {"type": "BOOLEAN"},
                    "impact_kick": {"type": "BOOLEAN"},
                    "foreground_prop": {"type": "STRING"},
                    "props": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "crowd_mode": {"type": "STRING"},
                    "actors": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "cast_id": {"type": "STRING"},
                                "anchor": {"type": "STRING"},
                                "expression": {"type": "STRING"},
                                "action": {"type": "STRING"},
                                "actions": {"type": "ARRAY", "items": {"type": "STRING"}},
                                "facing": {"type": "STRING"},
                            },
                            "required": ["cast_id", "anchor", "expression"],
                        },
                    },
                    "char_expressions": {
                        "type": "OBJECT",
                        "additionalProperties": {"type": "STRING"},
                    },
                    "sfx": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "beat_note": {"type": "STRING"},
                    "on_screen_text": {"type": "STRING"},
                    "text_animation": {"type": "STRING", "enum": ["typewriter", "bold_bounce", "hype_pop", "glitch", "fade_slide", "none"]},
                    "text_position": {"type": "STRING", "enum": ["top", "center"]},
                    "hud_badge": {
                        "type": "OBJECT",
                        "nullable": True,
                        "properties": {
                            "label": {"type": "STRING"},
                            "value_text": {"type": "STRING"},
                            "from": {"type": "NUMBER"},
                            "to": {"type": "NUMBER"},
                            "prefix": {"type": "STRING"},
                            "suffix": {"type": "STRING"},
                            "tone": {"type": "STRING"},
                        },
                    },
                    "visual_insert": {
                        "type": "OBJECT",
                        "nullable": True,
                        "properties": {
                            "type": {"type": "STRING", "enum": ["whatsapp_chat", "notification", "checklist_card", "law_card"]},
                            "title": {"type": "STRING"},
                            "sender": {"type": "STRING"},
                            "lines": {"type": "ARRAY", "items": {"type": "STRING"}},
                            "start_offset_s": {"type": "NUMBER"},
                            "duration_s": {"type": "NUMBER"},
                        },
                    },
                    "scene_direction": {
                        "type": "OBJECT",
                        "nullable": True,
                        "properties": {
                            "set": {"type": "STRING"},
                            "props": {"type": "ARRAY", "items": {"type": "STRING"}},
                            "lighting": {"type": "STRING", "enum": ["normal", "spotlight", "dramatic_dim"]},
                            "blocking": {"type": "STRING", "enum": ["two_shot", "solo_focus", "foreground_bg_blur"]},
                            "character_poses": {
                                "type": "OBJECT",
                                "additionalProperties": {
                                    "type": "OBJECT",
                                    "properties": {
                                        "pose": {"type": "STRING"},
                                        "expression": {"type": "STRING"},
                                    },
                                },
                            },
                        },
                    },
                    "camera_move": {"type": "STRING", "enum": ["static", "prop_pullback", "ots_sparring", "punch_in", "parallax_track", "iso_sweep"]},
                    "ui_card": {
                        "type": "OBJECT",
                        "nullable": True,
                        "properties": {
                            "variant": {"type": "STRING", "enum": ["chat", "email", "law"]},
                            "title": {"type": "STRING"},
                            "subtitle": {"type": "STRING"},
                            "body": {"type": "STRING"},
                            "badge": {"type": "STRING"},
                            "accent": {"type": "STRING"},
                        },
                        "required": ["variant", "title", "body"],
                    },
                    "hero_prop": {
                        "type": "OBJECT",
                        "nullable": True,
                        "properties": {
                            "type": {"type": "STRING", "enum": ["smartphone", "document_slab", "impact_blocks", "clock_pie", "cash_tube"]},
                            "title": {"type": "STRING"},
                            "value": {"type": "STRING"},
                            "subtitle": {"type": "STRING"},
                            "accent": {"type": "STRING"},
                            "progress": {"type": "NUMBER"},
                            "count": {"type": "INTEGER"},
                            "position": {"type": "ARRAY", "items": {"type": "NUMBER"}, "minItems": 3, "maxItems": 3},
                            "scale": {"type": "NUMBER"},
                        },
                        "required": ["type"],
                    },
                    "stage_config": {
                        "type": "OBJECT",
                        "nullable": True,
                        "properties": {
                            "archetype": {"type": "STRING", "enum": ["reskinnable_room", "transit_strip", "iso_minimap", "metaphor_void"]},
                            "palette": {"type": "STRING", "enum": ["office", "courtroom", "cafe", "home", "dark_thriller", "golden"]},
                            "accent": {"type": "STRING"},
                            "wall_text": {"type": "STRING"},
                            "speed": {"type": "NUMBER"},
                        },
                        "required": ["archetype"],
                    },
                },
                "required": ["id", "start_sec", "end_sec", "light", "camera_preset", "actors"],
            },
        },
    },
    "required": ["title", "set_id", "shots"],
}


EPISODE_ASPECT_RATIOS = ("9:16", "16:9", "1:1")
# "16:10" is internal-only (procedural prop previews); episode formats are the three above.
ASPECT_RATIOS = (*EPISODE_ASPECT_RATIOS, "16:10")
DEFAULT_ASPECT_RATIO = "9:16"


def normalize_aspect_ratio(value: Any = None, fallback: Any = DEFAULT_ASPECT_RATIO) -> str:
    """Resolve any incoming aspect value to a supported format, defaulting to 9:16."""
    v = str(value or "").strip()
    if v in ASPECT_RATIOS:
        return v
    fb = str(fallback or "").strip()
    return fb if fb in ASPECT_RATIOS else DEFAULT_ASPECT_RATIO


def normalize_episode_aspect_ratio(value: Any = None, fallback: Any = DEFAULT_ASPECT_RATIO) -> str:
    """Like normalize_aspect_ratio but restricted to public episode formats (no 16:10)."""
    v = str(value or "").strip()
    if v in EPISODE_ASPECT_RATIOS:
        return v
    fb = str(fallback or "").strip()
    return fb if fb in EPISODE_ASPECT_RATIOS else DEFAULT_ASPECT_RATIO


@dataclass
class EpisodeBlueprint:
    title: str
    set_id: str
    style: str = "roundfolk_3d"
    visual_style: str = "roundfolk_3d"
    show_character_labels: bool = True
    fps: int = 30
    total_frames: int = 1800
    aspect: str = "9:16"
    cast: list[dict] = field(default_factory=list)
    shots: list[dict] = field(default_factory=list)
    director_score: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_DIRECTOR_SCORE))
    visual_render_mode: str = "3d_cartoon"
    director_warnings: list[str] = field(default_factory=list)
    # MP3: episode-wide office Day/Evening dressing, persisted with the blueprint so
    # re-directing and re-rendering keep the chosen palette.
    office_mood: str = DEFAULT_OFFICE_MOOD

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "set_id": self.set_id,
            "style": self.style,
            "visual_style": self.visual_style,
            "visual_render_mode": self.visual_render_mode,
            "office_mood": self.office_mood,
            "show_character_labels": self.show_character_labels,
            "fps": self.fps,
            "total_frames": self.total_frames,
            "aspect": self.aspect,
            "cast": self.cast,
            "shots": self.shots,
            "director_score": self.director_score,
            "director_warnings": list(self.director_warnings),
        }


_ALLOWED_OUTFIT_STYLES = {"tshirt", "shirt", "coat", "hoodie"}
_ALLOWED_HAIR_STYLES = {"none", "short", "messy", "slick", "bun", "long", "curly", "bald"}
_ALLOWED_ACCESSORIES = {"glasses", "sunglasses", "tie", "lanyard", "headphones", "cap", "beard"}


def _clean_cast_member(c: dict[str, Any]) -> dict[str, Any]:
    cid = str(c.get("id") or "").strip().lower()
    outfit_style = str(c.get("outfit_style") or "").strip().lower()
    if outfit_style and outfit_style not in _ALLOWED_OUTFIT_STYLES:
        outfit_style = ""
    hair_style = str(c.get("hair_style") or "").strip().lower()
    if hair_style and hair_style not in _ALLOWED_HAIR_STYLES:
        hair_style = ""
    raw_acc = c.get("accessories")
    accs = [
        str(a).strip().lower()
        for a in (raw_acc if isinstance(raw_acc, list) else [])
        if str(a).strip().lower() in _ALLOWED_ACCESSORIES
    ]
    out: dict[str, Any] = {
        "id": cid,
        "name": str(c.get("name") or _DEFAULT_CAST_NAMES.get(cid) or cid.replace("_", " ").title())[:40],
        "role": str(c.get("role") or "narrator")[:40],
        "voice_id": str(c.get("voice_id") or "")[:64],
        "scale": max(0.75, min(1.3, float(c.get("scale") or 1.0))),
    }
    # Never stamp invented wardrobe defaults here. Missing outfit/hair keys are resolved later from
    # the persisted Cast Roster first, then from the role-based Roundfolk fallbacks in the engine.
    if outfit_style:
        out["outfit_style"] = outfit_style
    outfit_color = str(c.get("outfit_color") or "").strip()
    if outfit_color:
        out["outfit_color"] = outfit_color[:16]
    accent_color = str(c.get("accent_color") or "").strip()
    if accent_color:
        out["accent_color"] = accent_color[:16]
    if hair_style:
        out["hair_style"] = hair_style
    hair_color = str(c.get("hair_color") or "").strip()
    if hair_color:
        out["hair_color"] = hair_color[:16]
    hat = str(c.get("hat") or "").strip().lower()
    if hat:
        out["hat"] = hat[:24]
    if isinstance(raw_acc, list):
        out["accessories"] = list(dict.fromkeys(accs))
    return out


# Wardrobe/identity fields that the persisted Cast Roster owns. Engine role stays with the
# director blueprint because roster roles are descriptive labels, not actor roles.
CAST_ROSTER_MERGE_KEYS = (
    "name",
    "outfit_style",
    "outfit_color",
    "accent_color",
    "hair_style",
    "hair_color",
    "hat",
    "accessories",
    "voice_id",
    "scale",
)


def merge_cast_roster(blueprint: dict[str, Any], roster: dict[str, dict[str, Any]] | None) -> dict[str, Any]:
    """Overlay persisted Cast Roster wardrobe onto an episode blueprint's cast without mutating it."""
    if not isinstance(blueprint, dict) or not roster:
        return blueprint
    cast = blueprint.get("cast")
    if not isinstance(cast, list) or not cast:
        return blueprint
    merged_cast: list[Any] = []
    changed = False
    for member in cast:
        if not isinstance(member, dict):
            merged_cast.append(member)
            continue
        cid = str(member.get("id") or "").strip().lower()
        saved = roster.get(cid)
        if not saved:
            merged_cast.append(member)
            continue
        merged = dict(member)
        for key in CAST_ROSTER_MERGE_KEYS:
            value = saved.get(key)
            if value is None or value == "" or value == []:
                continue
            merged[key] = value
            changed = True
        merged_cast.append(merged)
    if not changed:
        return blueprint
    return {**blueprint, "cast": merged_cast}


DEFAULT_CONTRAST_CAST = [
    {"id": "bunty", "name": "Bunty", "role": "protagonist", "outfit_style": "tshirt", "outfit_color": "#E05A36", "accent_color": "#FACC15", "hair_style": "messy", "hair_color": "#2b2229", "hat": "curly", "accessories": [], "scale": 1.0},
    {"id": "boss", "name": "Boss", "role": "authority", "outfit_style": "coat", "outfit_color": "#2B4C7E", "accent_color": "#C83E3B", "hair_style": "short", "hair_color": "#2c303a", "hat": "short", "accessories": ["tie"], "scale": 1.06},
    {"id": "coworker", "name": "Coworker", "role": "coworker", "outfit_style": "shirt", "outfit_color": "#2E8B57", "accent_color": "#F8FAFC", "hair_style": "short", "hair_color": "#4a3228", "hat": "short", "accessories": ["lanyard"], "scale": 0.98},
]

_DEFAULT_CAST_NAMES = {
    "bunty": "Bunty",
    "boss": "Boss",
    "coworker": "Coworker",
    "narrator": "Rahul",
    "viraj": "Rahul",
    "rahul": "Rahul",
}

# 180-degree screen-direction priority for two-shots: bunty (left) -> coworker -> boss (right).
SCREEN_SIDE_PRIORITY = {"bunty": 0, "coworker": 1, "boss": 2}

OPEN_WALK_ANCHORS = {
    "cubicle_aisle",
    "sidewalk_left",
    "crosswalk_center",
    "street_start",
    "path_bend",
    "plaza_center",
}

TIGHT_INDOOR_ANCHORS = {
    "bunty_desk",
    "boss_cabin",
    "conference_table",
    "watercooler",
    "whiteboard_front",
}

# Rotate office two-shots across open/clean anchors so the desk chair never silhouettes between characters.
TWO_SHOT_ROTATION_OFFICE = ("cubicle_aisle", "conference_table", "boss_cabin")

POWER_LAWS: dict[int, str] = {
    1: "NEVER OUTSHINE",
    2: "DON'T TRUST FRIENDS",
    3: "CONCEAL INTENTIONS",
    4: "SAY LESS",
    5: "GUARD REPUTATION",
}


def _normalize_hud_badge(raw_badge: Any) -> dict[str, Any] | None:
    if not isinstance(raw_badge, dict):
        return None
    label = str(raw_badge.get("label") or "").strip()[:48]
    value_text = str(raw_badge.get("value_text") or "").strip()[:48]
    to_raw = raw_badge.get("to")
    from_raw = raw_badge.get("from")
    num_to: float | int | None = None
    num_from: float | int | None = None
    if to_raw is not None and str(to_raw).strip() != "":
        try:
            f_to = float(to_raw)
            num_to = int(f_to) if f_to.is_integer() else round(f_to, 2)
            f_from = float(from_raw) if (from_raw is not None and str(from_raw).strip() != "") else 0.0
            num_from = int(f_from) if f_from.is_integer() else round(f_from, 2)
        except (TypeError, ValueError):
            num_to = None
            num_from = None
    if not label and not value_text and num_to is None:
        return None
    tone = str(raw_badge.get("tone") or "gold").strip().lower()
    if tone not in ("good", "bad", "gold", "info"):
        tone = "gold"
    m_law_lbl = re.match(r"^\s*law\s*#?\s*(\d{1,2})\b", label, flags=re.IGNORECASE)
    if m_law_lbl:
        law_num = int(m_law_lbl.group(1))
        label = f"LAW #{law_num}"
        if law_num in POWER_LAWS:
            value_text = POWER_LAWS[law_num]
        elif not value_text:
            value_text = "POWER RULE"
    out: dict[str, Any] = {"label": label, "tone": tone}
    if value_text:
        out["value_text"] = value_text
    if num_to is not None:
        out["from"] = num_from if num_from is not None else 0
        out["to"] = num_to
    prefix = str(raw_badge.get("prefix") or "")[:8]
    suffix = str(raw_badge.get("suffix") or "")[:8]
    if prefix:
        out["prefix"] = prefix
    if suffix:
        out["suffix"] = suffix
    return out


_HINGLISH_NUMBERS: dict[str, int] = {
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5,
    "chhe": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10, "pandrah": 15,
    "bees": 20, "pachis": 25, "pachees": 25, "tees": 30, "chalis": 40, "chaalis": 40,
    "pachaas": 50, "pachas": 50, "saath": 60, "sattar": 70, "assi": 80, "nabbe": 90,
    "sau": 100, "hazaar": 1000, "hazar": 1000,
}


def _extract_hud_badge_from_text(text: str) -> dict[str, Any] | None:
    """Deterministically extract a high-impact HUD badge when the LLM left hud_badge empty."""
    raw = str(text or "").strip()
    if not raw:
        return None
    low = raw.lower()

    # 1. "law <N>" rule callout
    m_law = re.search(r"\blaw\s*(?:#|number|no\.?)?\s*(\d{1,2})\b", low)
    if m_law:
        law_num = int(m_law.group(1))
        return _normalize_hud_badge({
            "label": f"LAW #{law_num}",
            "value_text": POWER_LAWS.get(law_num, "POWER RULE"),
            "tone": "gold",
        })

    # 2. Percentages (digits or Hinglish number words)
    pct_val: float | None = None
    is_neg = False
    m_pct = re.search(r"([+-]?\d+(?:\.\d+)?)\s*(%|percent\b|pratishat\b)", low)
    if m_pct:
        num_str = m_pct.group(1)
        is_neg = num_str.startswith("-")
        pct_val = abs(float(num_str))
    else:
        m_hi_pct = re.search(
            r"\b(" + "|".join(_HINGLISH_NUMBERS.keys()) + r")\s*(%|percent\b|pratishat\b)",
            low,
        )
        if m_hi_pct:
            pct_val = float(_HINGLISH_NUMBERS[m_hi_pct.group(1)])

    if pct_val is not None:
        drop_words = ("loss", "drop", "down", "kam", "cut", "ghat", "nuksan", "minus")
        bad = is_neg or any(k in low for k in drop_words)
        if "report" in low:
            lbl = "REPORT GROWTH"
        elif any(k in low for k in ("client", "sale", "revenue", "deal")):
            lbl = "CLIENT GROWTH"
        elif any(k in low for k in ("growth", "profit", "target", "up", "badh")):
            lbl = "GROWTH METRIC"
        else:
            lbl = "KEY STAT"
        return _normalize_hud_badge({
            "label": lbl,
            "from": 0,
            "to": pct_val,
            "prefix": "-" if bad else "+",
            "suffix": "%",
            "tone": "bad" if bad else "good",
        })

    # 3. Money / currency (₹, Rs, lakh/crore)
    m_money = re.search(
        r"(?:₹|rs\.?|inr)\s*(\d[\d,]*(?:\.\d+)?)\s*(lakh|lakhs|lac|l|crore|cr|k)?\b",
        low,
    ) or re.search(
        r"\b(\d[\d,]*(?:\.\d+)?)\s*(lakh|lakhs|lac|crore|cr|rupees|rupaye)\b",
        low,
    )
    if m_money:
        amt = float(m_money.group(1).replace(",", ""))
        unit = (m_money.group(2) or "").lower()
        suffix = "L" if unit in ("lakh", "lakhs", "lac", "l") else ("Cr" if unit in ("crore", "cr") else ("K" if unit == "k" else ""))
        is_bad = any(k in low for k in ("loss", "fine", "cut", "risk", "penalty", "nuksan"))
        return _normalize_hud_badge({
            "label": "RISK / LOSS" if is_bad else "REVENUE IMPACT",
            "from": 0,
            "to": amt,
            "prefix": "₹",
            "suffix": suffix,
            "tone": "bad" if is_bad else "gold",
        })

    # 4. Timestamp (e.g. "9:02", "09:02 AM")
    m_time = re.search(r"\b(\d{1,2}:\d{2}(?:\s*(?:am|pm))?)\b", low)
    if m_time:
        return _normalize_hud_badge({
            "label": "TIME STAMP",
            "value_text": m_time.group(1).upper(),
            "tone": "info",
        })

    return None


def _badge_matches_scene(badge: dict[str, Any], scene_text: str) -> bool:
    """Verify an LLM-supplied hud_badge actually belongs to this shot's own voiceover text."""
    low = str(scene_text or "").strip().lower()
    if not low:
        return False
    to_val = badge.get("to")
    if isinstance(to_val, (int, float)):
        num_s = str(int(to_val)) if float(to_val).is_integer() else str(to_val)
        if re.search(rf"(?<!\d){re.escape(num_s)}(?!\d)", low):
            return True
        hi_words = [w for w, v in _HINGLISH_NUMBERS.items() if float(v) == float(to_val)]
        if any(re.search(rf"\b{re.escape(hw)}\b", low) for hw in hi_words):
            return True
        return False

    label = str(badge.get("label") or "").lower()
    m_law = re.search(r"\blaw\s*#?\s*(\d{1,2})\b", label)
    if m_law:
        n = m_law.group(1)
        return bool(re.search(rf"\blaw\b.*\b{re.escape(n)}\b", low))

    val_txt = str(badge.get("value_text") or "").lower()
    nums = re.findall(r"\d+(?::\d+)?", f"{label} {val_txt}")
    if nums:
        return any(n in low for n in nums)
    return True


def build_scene_windows(
    script: dict[str, Any],
    voiceovers: list[dict[str, Any]] | None = None,
    total_duration: float = 60.0,
) -> list[dict[str, Any]]:
    """Compute exact [start_sec, end_sec, speaker, expr, action] windows from Layer 2 voiceovers + Layer 1 script."""
    scenes = script.get("scenes") or []
    vos = voiceovers or []
    windows: list[dict[str, Any]] = []
    cursor = 0.0
    for i, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            continue
        vo = vos[i] if i < len(vos) and isinstance(vos[i], dict) else {}
        if vo.get("start_s") is not None and vo.get("end_s") is not None and float(vo["end_s"]) > float(vo["start_s"]):
            start_s = round(max(cursor if i > 0 else 0.0, float(vo["start_s"])), 3)
            end_s = round(max(start_s + 0.15, float(vo["end_s"])), 3)
            cursor = end_s
        else:
            if vo and float(vo.get("duration") or 0.0) > 0:
                dur = float(vo["duration"])
            elif sc.get("duration"):
                dur = max(1.0, float(sc.get("duration") or 5.0))
            else:
                # Word-based estimate (whitespace tokens, never raw char count:
                # Devanagari matras inflate len(text)) clamped to [1.8s, 10.0s].
                wc = len(str(sc.get("voiceover") or sc.get("dialogue") or sc.get("narration") or "").split())
                dur = round(min(10.0, max(1.8, wc / 2.6)), 2) if wc else 5.0
            start_s = round(cursor, 3)
            end_s = round(cursor + dur, 3)
            cursor += dur
        raw_spk = str(sc.get("speaker") or vo.get("speaker") or vo.get("role") or "narrator").strip().lower()
        windows.append({
            "scene": i + 1,
            "start_sec": start_s,
            "end_sec": end_s,
            "speaker": raw_spk,
            "expr": str(sc.get("expr") or "neutral").strip().lower(),
            "action": str(sc.get("action") or "talk").strip().lower(),
            "voiceover": str(sc.get("voiceover") or "").strip(),
        })
    if windows and total_duration > windows[-1]["end_sec"]:
        windows[-1]["end_sec"] = round(float(total_duration), 3)
    return windows


# Scene-bound shot building: shots are derived 1-to-1 from the ordered scene
# windows. STRICT 1-TO-1 CONTRACT: each scene window produces exactly ONE shot.
# No auto-splitting, no _b parts, no pacing-based subdivision.


def _scene_window_text(win: dict[str, Any]) -> str:
    return str(win.get("voiceover") or "").strip()


def normalize_scene_windows(
    windows: list[dict[str, Any]],
    total_duration: float | None = None,
) -> list[dict[str, Any]]:
    """Clamp scene windows to [0 .. total] without rewriting their timing.

    Start/end seconds are preserved exactly as given (Layer 2 voice windows
    or manual Shot Inspector edits): no gap closing, no cursor push, and no
    last-window extension. Frame-level contiguity is enforced later in
    validate_blueprint. Only rounding, clamping to the episode bounds,
    and a minimum positive duration are applied.
    """
    total = float(total_duration) if total_duration else (float(windows[-1]["end_sec"]) if windows else 0.0)
    fixed: list[dict[str, Any]] = []
    for w in windows:
        if not isinstance(w, dict):
            continue
        start = min(max(0.0, float(w.get("start_sec") or 0.0)), total) if total > 0 else max(0.0, float(w.get("start_sec") or 0.0))
        end = max(start, float(w.get("end_sec") or 0.0))
        if end <= start:
            end = start + max(0.15, min(0.5, max(0.0, total - start))) if total > 0 else start + 0.15
        if total > 0 and end > total:
            end = total
        if end <= start:
            continue
        nw = dict(w)
        nw["start_sec"] = round(start, 3)
        nw["end_sec"] = round(end, 3)
        fixed.append(nw)
    return fixed


def _window_word_slice(win: dict[str, Any], words: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    # Assign each word to exactly one window by its start time, so a word
    # straddling a boundary can never be counted in two scenes/shots.
    start = float(win.get("start_sec") or 0.0)
    end = float(win.get("end_sec") or 0.0)
    return [
        w for w in (words or [])
        if start <= float(w.get("s") or 0.0) < end
    ]


def build_scene_shots(
    windows: list[dict[str, Any]] | None,
    words: list[dict[str, Any]] | None = None,
    total_duration: float | None = None,
) -> list[dict[str, Any]]:
    """Build the shot table from ordered scene windows.

    STRICT 1-TO-1: Each scene window produces exactly ONE shot with id
    `shot_XX` where XX = scene index. No splitting, no _b parts.
    """
    if not windows:
        return []
    wins = normalize_scene_windows(windows, total_duration=total_duration)
    shots: list[dict[str, Any]] = []
    for win in wins:
        scene_index = win.get("scene")
        sid = f"shot_{int(scene_index) if scene_index is not None else len(shots) + 1:02d}"
        shots.append({
            "id": sid,
            "scene_index": scene_index,
            "speaker": str(win.get("speaker") or "narrator"),
            "dialogue": _scene_window_text(win),
            "start_sec": round(float(win.get("start_sec") or 0.0), 3),
            "end_sec": round(float(win.get("end_sec") or 0.0), 3),
            **normalize_shot_text_fields(win),
        })
    return shots


# --------------------------------------------------------------------------------------
# Director lint & deterministic auto-repair (v2)
#
# Runs right after LLM generation (on the raw director output) and again inside
# ``validate_blueprint`` / before saving or rendering, so hand-edited episodes are
# repaired too. Repairs are deterministic; every fix is reported as a human
# readable string in ``director_warnings`` on the payload.
# --------------------------------------------------------------------------------------

_SPEAKER_ALIASES = {
    "manager": "boss",
    "colleague": "coworker",
    "rahul": "narrator",
    "viraj": "narrator",
    "kabir": "narrator",
}
_NARRATOR_ALIASES = frozenset({"narrator", "rahul", "viraj", "kabir"})
_CAMERA_PRESET_CYCLE = ("establishing_wide", "medium_two_shot", "closeup_eyes", "tracking_side", "low_hero", "over_shoulder")
_GENERIC_CAMERA_CYCLE = ("wide", "medium", "closeup", "two_shot", "tracking", "low")
_GENERIC_TO_PRESET = {
    "wide": "establishing_wide",
    "medium": "medium_two_shot",
    "medium_two_shot": "medium_two_shot",
    "two_shot": "medium_two_shot",
    "two-shot": "medium_two_shot",
    "closeup": "closeup_eyes",
    "closeup_eyes": "closeup_eyes",
    "close_up": "closeup_eyes",
    "tracking": "tracking_side",
    "tracking_side": "tracking_side",
    "low": "low_hero",
    "low_hero": "low_hero",
    "hero": "low_hero",
    "aerial": "aerial_drop",
    "over_shoulder": "over_shoulder",
}
_PRESET_TO_GENERIC = {
    "establishing_wide": "wide",
    "medium_two_shot": "medium",
    "closeup_eyes": "closeup",
    "tracking_side": "tracking",
    "low_hero": "low",
    "aerial_drop": "aerial",
    "over_shoulder": "two_shot",
    "dramatic_push": "medium",
}
_CAMERA_KEYS = ("camera_preset", "camera", "camera_angle", "angle")
_MIN_ACTOR_SLOT_SPACING = 0.18


def _lint_actor_id(actor: Any) -> str:
    if not isinstance(actor, dict):
        return ""
    return str(actor.get("cast_id") or actor.get("id") or actor.get("character_id") or actor.get("actor_id") or "").strip().lower()


def _lint_actor_id_key(actor: dict[str, Any]) -> str:
    for key in ("cast_id", "id", "character_id", "actor_id"):
        if actor.get(key):
            return key
    return "cast_id"


def _canonical_speaker(raw_speaker: Any, cast_ids: set[str]) -> str:
    raw = str(raw_speaker or "").strip().lower()
    if not raw:
        return ""
    if raw in cast_ids:
        return raw
    alias = _SPEAKER_ALIASES.get(raw, "")
    if alias and alias in cast_ids:
        return alias
    return raw


def _is_two_d_payload(payload: dict[str, Any], override: Any = None) -> bool:
    mode = override or payload.get("visual_render_mode") or payload.get("visualRenderMode")
    if mode:
        return str(mode).strip().lower() in ("2d_frames", "2d", "deadlock_2d", "deadlock2dshort")
    style = str(payload.get("visual_style") or payload.get("style") or "").strip().lower()
    if style == "deadlock_2d":
        return True
    composition = str(payload.get("composition") or payload.get("composition_id") or "").strip()
    return composition == "Deadlock2DShort"


def _shot_camera_value(shot: dict[str, Any]) -> tuple[str, str]:
    for key in _CAMERA_KEYS:
        val = str(shot.get(key) or "").strip()
        if val:
            return key, val
    return "", ""


def _set_shot_camera(shot: dict[str, Any], *, preset: str | None = None, generic: str | None = None) -> None:
    """Set whichever camera keys the shot already carries, in that key's vocabulary."""
    touched = False
    if "camera_preset" in shot and preset:
        shot["camera_preset"] = preset
        touched = True
    for key in ("camera", "camera_angle", "angle"):
        if key in shot and generic:
            shot[key] = generic
            touched = True
    if not touched:
        if preset:
            shot["camera_preset"] = preset
        elif generic:
            shot["camera_preset"] = _GENERIC_TO_PRESET.get(generic, "medium_two_shot")


def _next_camera(cycle: tuple[str, ...], current: str, forbidden: set[str]) -> str:
    start = cycle.index(current) if current in cycle else -1
    for step in range(1, len(cycle) + 1):
        cand = cycle[(start + step) % len(cycle)]
        if cand != current and cand not in forbidden:
            return cand
    return cycle[(start + 1) % len(cycle)]


def _vary_shot_camera(shot: dict[str, Any], forbidden_raw: set[str]) -> str:
    """Replace a shot's camera with the next value in its own vocabulary (preset/generic)."""
    _, primary = _shot_camera_value(shot)
    preset_forbidden = {v for v in forbidden_raw if v in _GENERIC_TO_PRESET}
    preset_forbidden |= {_GENERIC_TO_PRESET[v] for v in forbidden_raw if v in _GENERIC_TO_PRESET}
    generic_forbidden = {v for v in forbidden_raw if v not in _CAMERA_PRESET_CYCLE}
    generic_forbidden |= {_PRESET_TO_GENERIC[v] for v in forbidden_raw if v in _PRESET_TO_GENERIC}
    cur_preset = _GENERIC_TO_PRESET.get(primary, primary)
    cur_generic = _PRESET_TO_GENERIC.get(primary, primary)
    new_preset = _next_camera(_CAMERA_PRESET_CYCLE, cur_preset, preset_forbidden)
    new_generic = _next_camera(_GENERIC_CAMERA_CYCLE, cur_generic, generic_forbidden)
    _set_shot_camera(shot, preset=new_preset, generic=new_generic)
    return new_preset


def _derive_on_screen_text(shot: dict[str, Any]) -> str:
    """Derive a concise (<= 6 words) on-screen hook/stat from a shot's badge or dialogue."""
    badge = shot.get("hud_badge") if isinstance(shot.get("hud_badge"), dict) else {}
    if badge:
        label = str(badge.get("label") or "").strip()
        value_text = str(badge.get("value_text") or "").strip()
        to_val = badge.get("to")
        if isinstance(to_val, (int, float)) and label:
            num_s = str(int(to_val)) if float(to_val).is_integer() else str(to_val)
            text = f"{label} {badge.get('prefix') or ''}{num_s}{badge.get('suffix') or ''}".strip()
        elif label and value_text:
            text = f"{label} {value_text}".strip()
        else:
            text = label or value_text
        words = text.split()[:6]
        if words:
            return " ".join(words).upper()
    source = ""
    for key in ("dialogue", "voiceover", "text", "beat_note", "chapter"):
        source = str(shot.get(key) or "").strip()
        if source:
            break
    if not source:
        return ""
    sentences = [s.strip() for s in re.split(r"(?<=[।.!?])\s+", source) if s.strip()]
    first = sentences[0] if sentences else source
    words = [w.strip(" ,—–-") for w in first.split() if w.strip(" ,—–-")][:6]
    if not words:
        return ""
    return " ".join(words).strip(" ।.!?,—–-").upper()


def _repair_actor_spacing(
    shot: dict[str, Any],
    actors: list[dict[str, Any]],
    warnings: list[str],
    label: str,
) -> None:
    """Enforce minimum horizontal spacing between actor slots (no stacked nametags)."""
    if len(actors) < 2:
        return
    for field in ("x_pct", "x", "slot_x", "position_x"):
        vals = [a.get(field) for a in actors]
        if not all(isinstance(v, (int, float)) for v in vals):
            continue
        scale_max = 100.0 if any(float(v) > 1.0 for v in vals) else 1.0
        min_gap = _MIN_ACTOR_SLOT_SPACING * scale_max
        order = sorted(range(len(actors)), key=lambda i: float(actors[i][field]))
        changed = False
        for prev_i, cur_i in zip(order, order[1:]):
            lo = float(actors[prev_i][field])
            if float(actors[cur_i][field]) - lo < min_gap:
                new_val = lo + min_gap
                if new_val > scale_max:
                    new_val = scale_max
                    actors[prev_i][field] = round(new_val - min_gap, 4)
                actors[cur_i][field] = round(new_val, 4)
                changed = True
        if changed:
            warnings.append(f"{label}: spaced stacked actor slots on '{field}' (min gap {_MIN_ACTOR_SLOT_SPACING:.2f})")
        return
    if all(isinstance(a.get("slot"), int) for a in actors):
        seen_slots: set[int] = set()
        changed = False
        for a in actors:
            slot = int(a["slot"])
            while slot in seen_slots:
                slot += 1
                changed = True
            if slot != a["slot"]:
                changed = True
            a["slot"] = slot
            seen_slots.add(slot)
        if changed:
            warnings.append(f"{label}: de-stacked duplicate actor slots")
        return
    anchors_seen: dict[str, int] = {}
    for a in actors:
        anchors_seen[str(a.get("anchor") or "")] = anchors_seen.get(str(a.get("anchor") or ""), 0) + 1
    dup_anchors = {anc for anc, n in anchors_seen.items() if anc and n > 1}
    if not dup_anchors:
        return
    _, cam = _shot_camera_value(shot)
    is_two_shot = "two" in cam.lower() or cam in ("medium_two_shot", "over_shoulder", "two_shot", "medium")
    if is_two_shot:
        return
    set_id = str(shot.get("set_id") or "").strip()
    pool = ASSET_CATALOG["sets"].get(set_id, {}).get("anchors") if set_id else None
    if not pool:
        return
    used = {str(a.get("anchor") or "") for a in actors}
    seen: set[str] = set()
    for a in actors:
        anc = str(a.get("anchor") or "")
        if anc in seen and anc in dup_anchors:
            nxt = next((p for p in pool if p not in used), "")
            if nxt:
                a["anchor"] = nxt
                used.add(nxt)
                warnings.append(f"{label}: moved stacked actor off shared anchor '{anc}' to '{nxt}'")
        seen.add(str(a.get("anchor") or ""))


def lint_and_repair_storyboard(
    blueprint: Any,
    scene_windows: Any = None,
    script: Any = None,
    visual_render_mode: Any = None,
    expected_scene_count: int | None = None,
) -> dict[str, Any]:
    """Lint + deterministically repair a storyboard/blueprint payload in place.

    Handles both episode blueprints (``shots``) and Layer-1 storyboard payloads
    (``scenes``). Repairs:

    - Speaker-in-frame (3D): the speaking character must be in ``shot.actors``
      and framed by the camera; otherwise the speaker is auto-assigned to the
      active actor slot and the shot is reframed to a medium/two-shot.
    - No stacked actors/nametags (3D): actors are deduplicated by character ID
      and slot spacing / shared anchors are separated.
    - Camera variety: runs of 3+ identical cameras have their middle shot varied.
    - 2D (``Deadlock2DShort``): the 1-to-1 shot count is preserved and blank
      ``on_screen_text`` is auto-populated with a concise <=6-word hook/stat.

    Returns the repaired payload with ``director_warnings: list[str]`` attached.
    """
    if not isinstance(blueprint, dict):
        return {"director_warnings": ["lint_and_repair_storyboard: payload is not an object; nothing to repair"]}
    payload = blueprint
    if isinstance(scene_windows, dict) and script is None and ("scenes" in scene_windows or "shots" in scene_windows):
        script = scene_windows
        scene_windows = None
    if isinstance(scene_windows, list):
        windows: list[dict[str, Any]] = [w for w in scene_windows if isinstance(w, dict)]
    elif isinstance(script, dict) and isinstance(script.get("scenes"), list):
        windows = [
            {"speaker": str(s.get("speaker") or ""), "voiceover": str(s.get("voiceover") or "")}
            for s in script["scenes"]
            if isinstance(s, dict)
        ]
    else:
        windows = []

    warnings: list[str] = [
        str(w) for w in (payload.get("director_warnings") or []) if str(w).strip()
    ] if isinstance(payload.get("director_warnings"), list) else []

    def _warn(msg: str) -> None:
        if msg not in warnings:
            warnings.append(msg)

    is_scenes_payload = not isinstance(payload.get("shots"), list) and isinstance(payload.get("scenes"), list)
    items: list[dict[str, Any]] = []
    if isinstance(payload.get("shots"), list):
        items = [s for s in payload["shots"] if isinstance(s, dict)]
    elif isinstance(payload.get("scenes"), list):
        items = [s for s in payload["scenes"] if isinstance(s, dict)]

    is_2d = _is_two_d_payload(payload, visual_render_mode)
    cast_list = payload.get("cast") if isinstance(payload.get("cast"), list) else []
    cast_ids = {
        str(c.get("id") or "").strip().lower()
        for c in cast_list
        if isinstance(c, dict) and str(c.get("id") or "").strip()
    }

    expected = expected_scene_count
    if expected is None and windows:
        expected = len(windows)
    if expected is not None and len(items) != int(expected):
        _warn(
            f"storyboard: expected exactly {int(expected)} shot(s) locked 1-to-1 to the user's beats, found {len(items)}"
        )

    for idx, shot in enumerate(items):
        label = str(shot.get("id") or f"shot_{idx + 1:02d}")
        win = windows[idx] if idx < len(windows) else {}
        text_for_scene = str(
            shot.get("dialogue") or shot.get("voiceover") or win.get("voiceover") or ""
        ).strip()

        if is_scenes_payload and text_for_scene:
            wc = len(text_for_scene.split())
            if wc > 28 or wc / 2.6 > 10.0:
                if len(_split_sentence_texts(text_for_scene)) <= 1:
                    _warn(
                        f"{label}: beat exceeds 10.0s/{28} words ({wc} words) but is a single sentence; "
                        "kept whole instead of cutting mid-sentence"
                    )

        raw_speaker = str(shot.get("speaker") or win.get("speaker") or "").strip().lower()
        speaker = _canonical_speaker(raw_speaker, cast_ids) if raw_speaker else ""

        actors_present = "actors" in shot
        actors_raw = shot.get("actors") if isinstance(shot.get("actors"), list) else []
        actors: list[dict[str, Any]] = [a for a in actors_raw if isinstance(a, dict)]

        if not is_2d and actors_present:
            seen_ids: set[str] = set()
            deduped: list[dict[str, Any]] = []
            dropped: list[str] = []
            for a in actors:
                cid = _lint_actor_id(a)
                if cid and cid in seen_ids:
                    dropped.append(cid)
                    continue
                if cid:
                    seen_ids.add(cid)
                deduped.append(a)
            if dropped:
                _warn(f"{label}: removed duplicate/stacked actor(s) {', '.join(sorted(set(dropped)))}")
            actors = deduped

            is_narrator_speaker = raw_speaker in _NARRATOR_ALIASES or speaker in _NARRATOR_ALIASES
            if speaker and not is_narrator_speaker:
                actor_ids = [_lint_actor_id(a) for a in actors]
                spk_idx = next(
                    (i for i, cid in enumerate(actor_ids) if cid == speaker or _SPEAKER_ALIASES.get(cid) == speaker or cid == raw_speaker),
                    None,
                )
                _, cam = _shot_camera_value(shot)
                focus = str(
                    shot.get("camera_target") or shot.get("camera_focus") or shot.get("focus_cast_id") or ""
                ).strip().lower()
                off_camera = False
                reason = ""
                if spk_idx is None:
                    off_camera = True
                    reason = f"speaker '{speaker}' is missing from actors"
                else:
                    facing = str(actors[spk_idx].get("facing") or "").strip().lower()
                    if facing in ("away", "back", "off_camera", "offcamera", "off-screen"):
                        off_camera = True
                        reason = f"speaker '{speaker}' faces away/off-camera"
                    elif focus and _canonical_speaker(focus, cast_ids) != speaker:
                        off_camera = True
                        reason = f"camera targets '{focus}' instead of speaker '{speaker}'"
                    elif shot.get("speaker_in_frame") is False:
                        off_camera = True
                        reason = f"speaker '{speaker}' is flagged off-camera"
                    elif cam == "closeup_eyes" and spk_idx > 0:
                        off_camera = True
                        reason = f"closeup frames actor slot 1, not speaker '{speaker}'"
                if off_camera:
                    if spk_idx is None:
                        if cast_ids and speaker not in cast_ids and isinstance(payload.get("cast"), list):
                            payload["cast"].append(
                                {
                                    "id": speaker,
                                    "name": speaker.replace("_", " ").title(),
                                    "role": "supporting",
                                    "outfit_color": "#3B82F6",
                                }
                            )
                            cast_ids.add(speaker)
                        if not actors:
                            set_id = str(shot.get("set_id") or payload.get("set_id") or "").strip()
                            pool = ASSET_CATALOG["sets"].get(set_id, {}).get("anchors") or []
                            actors = [{
                                "cast_id": speaker,
                                "anchor": pool[0] if pool else "",
                                "expression": str(win.get("expr") or shot.get("expr") or "neutral").strip().lower() or "neutral",
                                "action": "talk",
                                "facing": "camera",
                            }]
                        elif len(actors) == 1:
                            key = _lint_actor_id_key(actors[0])
                            actors[0][key] = speaker
                            if actors[0].get("action") in (None, "", "idle"):
                                actors[0]["action"] = "talk"
                            if isinstance(actors[0].get("actions"), list):
                                actors[0]["actions"] = ["talk"]
                        else:
                            key = _lint_actor_id_key(actors[-1])
                            actors[-1][key] = speaker
                            if actors[-1].get("action") in (None, "", "idle"):
                                actors[-1]["action"] = "talk"
                            if isinstance(actors[-1].get("actions"), list):
                                actors[-1]["actions"] = ["talk"]
                        spk_idx = next((i for i, a in enumerate(actors) if _lint_actor_id(a) == speaker), 0)
                    else:
                        if str(actors[spk_idx].get("facing") or "").strip().lower() in ("away", "back", "off_camera", "offcamera", "off-screen"):
                            actors[spk_idx]["facing"] = "camera"
                    if focus:
                        for fkey in ("camera_target", "camera_focus", "focus_cast_id"):
                            if fkey in shot:
                                shot[fkey] = speaker
                    if len(actors) == 1:
                        actors[spk_idx]["facing"] = "camera"
                    _set_shot_camera(
                        shot,
                        preset="medium_two_shot",
                        generic="two_shot" if len(actors) >= 2 else "medium",
                    )
                    _warn(
                        f"{label}: {reason} — auto-assigned '{speaker}' to the active slot "
                        f"and reframed to {'two_shot' if len(actors) >= 2 else 'medium'}"
                    )
            _repair_actor_spacing(shot, actors, warnings, label)
            shot["actors"] = actors

        if is_2d:
            ost = str(shot.get("on_screen_text") or "").strip()
            if not ost:
                derived = _derive_on_screen_text(shot)
                if derived:
                    shot["on_screen_text"] = derived
                    _warn(f"{label}: auto-populated on_screen_text '{derived}' for 2D shot")
            elif len(ost.split()) > 6:
                trimmed = " ".join(ost.split()[:6])
                shot["on_screen_text"] = trimmed
                _warn(f"{label}: trimmed on_screen_text to 6 words for 2D shot")

    cams: list[tuple[str, str]] = []
    for shot in items:
        key, val = _shot_camera_value(shot)
        cams.append((key, val))
    i = 0
    while i + 2 < len(items):
        trio = [cams[i][1], cams[i + 1][1], cams[i + 2][1]]
        if trio[0] and trio[0] == trio[1] == trio[2]:
            before = trio[1]
            after = _vary_shot_camera(items[i + 1], {before})
            _warn(
                f"{items[i + 1].get('id') or f'shot_{i + 2:02d}'}: camera varied from '{before}' to '{after}' "
                "to break a run of 3+ identical camera angles"
            )
            cams[i + 1] = _shot_camera_value(items[i + 1])
        i += 1

    payload["director_warnings"] = warnings[:100]
    return payload


def _split_sentence_texts(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[।.!?])\s+", str(text or "")) if s.strip()]


def validate_blueprint(raw: dict, total_duration: float, words: list[dict] | None = None,
                       aspect: str = "9:16", fps: int = 30,
                       scene_windows: list[dict[str, Any]] | None = None) -> dict:
    """Validate, clamp, and snap an LLM-generated EpisodeBlueprint to exact frame math.

    Guarantees:
    - All sets, lights, expressions, actions, and camera presets exist in ASSET_CATALOG.
    - Contiguous frame coverage [0 .. total_frames] with zero black gaps or overlaps.
    - Every visual reaction snaps 0-3 frames before its trigger word when words.json exists.
    - Every shot has creeping camera motion (never a flat freeze >= 12 frames).
    """
    valid_sets = set(ASSET_CATALOG["sets"].keys())
    valid_lights = set(ASSET_CATALOG["lighting_presets"])
    valid_exprs = set(ASSET_CATALOG["expressions"])
    valid_actions = set(ASSET_CATALOG["actions"])
    valid_cams = set(ASSET_CATALOG["camera_presets"])
    valid_sfx = set(ASSET_CATALOG["sfx_cues"])
    aspect = normalize_aspect_ratio(aspect or raw.get("aspect"))

    total_dur = max(6.0, float(total_duration or 60.0))
    total_frames = max(fps * 6, int(round(total_dur * fps)))

    default_set = str(raw.get("set_id") or "town_river").strip()
    if default_set not in valid_sets:
        default_set = "town_river"

    cast = []
    seen_cast = set()
    for c in (raw.get("cast") or []):
        if not isinstance(c, dict):
            continue
        cid = str(c.get("id") or "").strip()[:32]
        if not cid or cid in seen_cast:
            continue
        seen_cast.add(cid)
        cast.append(_clean_cast_member(c))
    if len(cast) < 2:
        for member in DEFAULT_CONTRAST_CAST:
            if member["id"] not in seen_cast:
                cast.append(dict(member))
                seen_cast.add(member["id"])

    # Ensure every named scene speaker exists in cast so 1-to-1 locks never fail.
    for w in (scene_windows or []):
        spk = str(w.get("speaker") or "").strip().lower()
        if spk in ("bunty", "boss", "coworker", "narrator") and spk not in seen_cast:
            default_member = next((m for m in DEFAULT_CONTRAST_CAST if m["id"] == spk), None)
            if default_member:
                cast.append(dict(default_member))
                seen_cast.add(spk)

    raw_shots = raw.get("shots") if isinstance(raw.get("shots"), list) else []
    if not raw_shots:
        raw_shots = [{
            "id": "shot_01", "start_sec": 0.0, "end_sec": total_dur,
            "set_id": default_set, "light": "day", "camera_preset": "establishing_wide",
            "actors": [{"cast_id": cast[0]["id"], "anchor": ASSET_CATALOG["sets"][default_set]["anchors"][0], "expression": "curious", "action": "talk"}],
        }]

    words = words or []
    cleaned_shots = []
    windows = [w for w in (scene_windows or []) if isinstance(w, dict)]
    if windows:
        # 1-to-1 lock: shots are built from the ordered scene windows via
        # build_scene_shots; each part of a split scene becomes its own shot
        # (base id + `_b` suffix) with scene_index/speaker/dialogue bound to
        # that scene part. No time-grid shots and no dialogue grabbed by
        # timestamp overlap.
        shot_sources: list[tuple[dict[str, Any], dict[str, Any] | None, dict[str, Any] | None]] = []
        scene_shot_list = build_scene_shots(windows, words=words, total_duration=total_duration) if windows else []
        parts_by_scene: dict[Any, list[dict[str, Any]]] = {}
        for sh in scene_shot_list:
            parts_by_scene.setdefault(sh.get("scene_index"), []).append(sh)
        for i, w in enumerate(windows):
            if i < len(raw_shots) and isinstance(raw_shots[i], dict):
                src = raw_shots[i]
            else:
                mid = (float(w.get("start_sec") or 0.0) + float(w.get("end_sec") or total_dur)) / 2.0
                src = next(
                    (
                        rs for rs in raw_shots
                        if isinstance(rs, dict)
                        and float(rs.get("start_sec") or 0.0) <= mid <= float(rs.get("end_sec") or total_dur)
                    ),
                    raw_shots[-1] if isinstance(raw_shots[-1], dict) else {},
                )
            parts = parts_by_scene.get(w.get("scene"), [])
            for p in parts:
                shot_sources.append((src, w, p))
            if not parts:
                shot_sources.append((src, w, None))
    else:
        shot_sources = [(s, None, None) for s in raw_shots if isinstance(s, dict)]

    n_shots = max(1, len(shot_sources))
    two_shot_idx = 0
    prev_two_shot_anchor = ""
    for i, (s, win, part) in enumerate(shot_sources):
        set_id = str(s.get("set_id") or default_set).strip()
        if set_id not in valid_sets:
            set_id = default_set
        anchors = ASSET_CATALOG["sets"][set_id]["anchors"]
        light = str(s.get("light") or ASSET_CATALOG["sets"][set_id]["default_light"]).strip().lower()
        # Normalize legacy alias dim_amber -> golden (dim_amber is a LightingMode, not a ShotSpec.light).
        if light == "dim_amber":
            light = "golden"
        if light not in valid_lights:
            light = "day"
        cam = str(s.get("camera_preset") or "medium_two_shot").strip()
        if cam not in valid_cams:
            cam = _closest_camera_preset(cam, valid_cams) or "medium_two_shot"

        if win is not None and part is not None:
            # Scene-bound shot: use the part's own [start_sec, end_sec].
            start_s = float(part.get("start_sec") or 0.0)
            end_s = float(part.get("end_sec") or total_dur)
            start_f = max(0, min(total_frames - 12, int(round(start_s * fps))))
            end_f = max(start_f + 12, min(total_frames, int(round(end_s * fps))))
        elif win is not None:
            start_s = float(win.get("start_sec") or 0.0)
            end_s = float(win.get("end_sec") or total_dur)
            start_f = max(0, min(total_frames - 12, int(round(start_s * fps))))
            end_f = max(start_f + 12, min(total_frames, int(round(end_s * fps))))
        else:
            # Snap start frame 2 frames before trigger word if provided and valid
            start_s = float(s.get("start_sec") if s.get("start_sec") is not None else (i * total_dur / n_shots))
            tw = s.get("trigger_word_index")
            if isinstance(tw, int) and 0 <= tw < len(words):
                start_s = max(0.0, float(words[tw].get("s", start_s)) - (2.0 / fps))
            start_f = max(0, min(total_frames - 15, int(round(start_s * fps))))
            end_f = total_frames

        # Enforce DOF rules from style bible: sharp on wides/aerials, 10-16px on CU/MS
        default_dof = 0.0 if cam in ("establishing_wide", "aerial_drop") else (13.0 if cam == "closeup_eyes" else 9.0)
        dof = float(s.get("dof_blur_px") if s.get("dof_blur_px") is not None else default_dof)
        dof = max(0.0, min(16.0, dof))

        actors = []
        for a in (s.get("actors") or []):
            if not isinstance(a, dict):
                continue
            cid = str(a.get("cast_id") or cast[0]["id"]).strip()
            if cid not in {c["id"] for c in cast}:
                cid = cast[0]["id"]
            anc = str(a.get("anchor") or anchors[0]).strip()
            if anc not in anchors:
                anc = anchors[0]
            expr = str(a.get("expression") or ("worried" if cid == "coworker" else "neutral")).strip().lower()
            if expr not in valid_exprs:
                expr = "worried" if cid == "coworker" else "neutral"
            # Backward-compatible action handling: prefer new `actions: list[str]`,
            # fall back to legacy `action: str`. Mirror `actions[0]` into `action`
            # so any legacy code reading `action` still works.
            raw_actions = a.get("actions")
            if isinstance(raw_actions, list) and raw_actions:
                actions = [str(x).strip().lower() for x in raw_actions if str(x).strip()]
                act = actions[0] if actions else "idle"
            else:
                act = str(a.get("action") or "idle").strip().lower()
                actions = [act]
            if act not in valid_actions:
                act = "idle"
                actions = ["idle"]
            # Filter actions to valid catalog
            actions = [ac for ac in actions if ac in valid_actions] or ["idle"]
            actors.append({
                "cast_id": cid, "anchor": anc, "expression": expr,
                "action": act, "actions": actions, "facing": str(a.get("facing") or "camera")[:16],
            })

        # Deduplicate cast within the shot (never show the same character twice),
        # while allowing two-shot actors to share the same primary anchor for side-by-side 9:16 framing.
        used_cast: set[str] = set()
        staged = []
        for a in actors:
            if a["cast_id"] in used_cast:
                continue
            used_cast.add(a["cast_id"])
            staged.append(dict(a))
        actors = staged

        if not actors:
            actors = [{"cast_id": cast[0]["id"], "anchor": anchors[0], "expression": "neutral", "action": "talk", "facing": "camera"}]
            used_cast.add(cast[0]["id"])

        primary_anchor = actors[0]["anchor"]

        # Guarantee speaking character presence when scene_windows locks this shot 1-to-1.
        if win is not None:
            win_spk = str(win.get("speaker") or "narrator").strip().lower()
            win_expr = str(win.get("expr") or "neutral").strip().lower()
            if win_expr not in valid_exprs:
                win_expr = "neutral"
            win_act = str(win.get("action") or "talk").strip().lower()
            if win_act not in valid_actions:
                win_act = "talk"
            win_actions = [win_act]

            if win_spk in ("boss", "coworker", "bunty"):
                existing_idx = next((idx for idx, a in enumerate(actors) if a["cast_id"] == win_spk), None)
                if existing_idx is None:
                    if win_spk in ("boss", "coworker"):
                        if len(actors) == 1 and actors[0]["cast_id"] == "bunty":
                            actors.append({
                                "cast_id": win_spk,
                                "anchor": primary_anchor,
                                "expression": win_expr,
                                "action": "talk" if win_act == "idle" else win_act,
                                "actions": ["talk"] if win_act == "idle" else [win_act],
                                "facing": "left",
                            })
                        elif len(actors) == 1:
                            actors[0]["cast_id"] = win_spk
                            existing_idx = 0
                        else:
                            actors[1]["cast_id"] = win_spk
                            existing_idx = 1
                    else:  # bunty
                        if len(actors) == 1 and actors[0]["cast_id"] in ("boss", "coworker"):
                            actors.insert(0, {
                                "cast_id": "bunty",
                                "anchor": primary_anchor,
                                "expression": win_expr,
                                "action": "talk" if win_act == "idle" else win_act,
                                "actions": ["talk"] if win_act == "idle" else [win_act],
                                "facing": "right",
                            })
                        else:
                            actors[0]["cast_id"] = "bunty"
                            existing_idx = 0
                    used_cast.add(win_spk)
                target_idx = existing_idx if existing_idx is not None else next(
                    (idx for idx, a in enumerate(actors) if a["cast_id"] == win_spk), 0
                )
                actors[target_idx]["expression"] = win_expr
                actors[target_idx]["action"] = "talk" if win_act == "idle" else win_act
                actors[target_idx]["actions"] = ["talk"] if win_act == "idle" else [win_act]
            else:
                # Narrator line: keep explicitly staged narrator when present, else show bunty.
                has_narrator = any(a["cast_id"] in ("narrator", "viraj", "rahul") for a in actors)
                if has_narrator:
                    for a in actors:
                        if a["cast_id"] in ("narrator", "viraj", "rahul"):
                            a["expression"] = win_expr
                            a["action"] = "talk" if win_act == "idle" else win_act
                            a["actions"] = ["talk"] if win_act == "idle" else [win_act]
                            break
                elif "bunty" not in {a["cast_id"] for a in actors} and "bunty" in {c["id"] for c in cast}:
                    if len(actors) == 1 and actors[0]["cast_id"] in ("boss", "coworker"):
                        actors.insert(0, {
                            "cast_id": "bunty",
                            "anchor": primary_anchor,
                            "expression": win_expr,
                            "action": "idle",
                            "actions": ["idle"],
                            "facing": "right",
                        })
                    else:
                        actors[0]["cast_id"] = "bunty"
                        actors[0]["expression"] = win_expr

        # Enforce two-shots on boss_cabin / conference_table and two-shot camera presets,
        # staging the second character on the exact same primary anchor.
        needs_two_shot = cam in ("medium_two_shot", "over_shoulder") or any(
            a["anchor"] in ("boss_cabin", "conference_table") for a in actors
        )
        if needs_two_shot and len(actors) < 2 and len(cast) >= 2:
            lead_id = actors[0]["cast_id"]
            cast_ids = [c["id"] for c in cast]
            if "boss" in cast_ids and "boss" not in used_cast:
                partner_id = "boss"
            elif "bunty" in cast_ids and "bunty" not in used_cast:
                partner_id = "bunty"
            else:
                partner_id = next((cid for cid in cast_ids if cid not in used_cast), "")
            if partner_id and partner_id != lead_id:
                used_cast.add(partner_id)
                partner_action = "talk" if actors[0]["action"] == "idle" else "idle"
                actors.append({
                    "cast_id": partner_id,
                    "anchor": primary_anchor,
                    "expression": "smug" if partner_id == "boss" else "worried",
                    "action": partner_action,
                    "actions": [partner_action],
                    "facing": "left",
                })

        # For two-shots, enforce 180-degree screen-direction continuity:
        # rotate office two-shots across cubicle_aisle / conference_table / boss_cabin (never park at bunty_desk),
        # sort deterministically (bunty -> coworker -> boss), co-locate on primary_anchor,
        # and face left actor right and right actor left.
        if len(actors) == 2:
            if set_id == "office_interior":
                if (
                    primary_anchor == "bunty_desk"
                    or primary_anchor not in TWO_SHOT_ROTATION_OFFICE
                    or primary_anchor == prev_two_shot_anchor
                ):
                    cand = TWO_SHOT_ROTATION_OFFICE[two_shot_idx % len(TWO_SHOT_ROTATION_OFFICE)]
                    if cand == prev_two_shot_anchor:
                        cand = TWO_SHOT_ROTATION_OFFICE[(two_shot_idx + 1) % len(TWO_SHOT_ROTATION_OFFICE)]
                    primary_anchor = cand
                two_shot_idx += 1
                prev_two_shot_anchor = primary_anchor
            actors.sort(key=lambda a: (SCREEN_SIDE_PRIORITY.get(a["cast_id"], 99), a["cast_id"]))
            actors[0]["anchor"] = primary_anchor
            actors[1]["anchor"] = primary_anchor
            actors[0]["facing"] = "right"
            actors[1]["facing"] = "left"
        elif len(actors) == 1:
            actors[0]["facing"] = "camera"

        # Restrict walk/march/run to open-space anchors; remap on tight indoor anchors so actors never walk into desks/glass.
        # Keep coworker default expression as "worried" (upturned brows + sweat drop) unless explicitly marked "angry".
        for a in actors:
            if a["action"] in ("walk", "march", "run"):
                if a["anchor"] in TIGHT_INDOOR_ANCHORS or a["anchor"] not in OPEN_WALK_ANCHORS:
                    a["action"] = "point" if a["action"] == "march" else "talk"
            if a["cast_id"] == "coworker":
                vo_low = str(win.get("voiceover") or "").lower() if win is not None else ""
                has_concern = bool(
                    re.search(
                        r"\b(gaya|gayi|gaye|check|dar|darr|bhai|galat|phas|phans|tension|musibat|bachao|sorry)\b",
                        vo_low,
                    )
                )
                explicit_angry = (not has_concern) and (
                    (win is not None and str(win.get("expr") or "").lower() == "angry")
                    or (win is None and a["expression"] == "angry")
                )
                if (
                    has_concern and a["expression"] in ("angry", "stern", "determined", "neutral")
                ) or a["expression"] == "neutral" or (
                    a["expression"] in ("angry", "stern") and not explicit_angry
                ):
                    a["expression"] = "worried"

        reused_src = bool(win is not None and i >= len(raw_shots))
        raw_badge = None if reused_src else _normalize_hud_badge(s.get("hud_badge"))

        shot_vs = str(s.get("visual_style") or raw.get("visual_style") or raw.get("style") or "roundfolk_3d").strip()
        if shot_vs not in VISUAL_STYLES:
            shot_vs = "roundfolk_3d"
        sfx = [c for c in (s.get("sfx") or []) if str(c).strip() in valid_sfx][:3]
        
        # Validate visual_insert
        visual_insert = s.get("visual_insert")
        if visual_insert and isinstance(visual_insert, dict):
            vi_type = str(visual_insert.get("type") or "").strip()
            if vi_type not in VISUAL_INSERT_TYPES:
                visual_insert = None
            else:
                visual_insert = {
                    "type": vi_type,
                    "title": str(visual_insert.get("title") or "")[:64],
                    "sender": str(visual_insert.get("sender") or "")[:64],
                    "lines": [str(l)[:120] for l in (visual_insert.get("lines") or []) if str(l).strip()][:8],
                    "start_offset_s": max(0.0, float(visual_insert.get("start_offset_s") or 0.0)),
                    "duration_s": max(0.1, float(visual_insert.get("duration_s") or 3.0)),
                }
        else:
            visual_insert = None
        
        # Validate scene_direction
        scene_direction = s.get("scene_direction")
        if scene_direction and isinstance(scene_direction, dict):
            sd = {}
            sd_set = str(scene_direction.get("set") or "").strip()
            if sd_set:
                sd["set"] = sd_set
            sd_props = scene_direction.get("props")
            if isinstance(sd_props, list):
                sd["props"] = [str(p).strip().lower() for p in sd_props if str(p).strip()][:3]
            sd_light = str(scene_direction.get("lighting") or "").strip()
            if sd_light in SCENE_DIRECTION_LIGHTING:
                sd["lighting"] = sd_light
            sd_block = str(scene_direction.get("blocking") or "").strip()
            if sd_block in SCENE_DIRECTION_BLOCKING:
                sd["blocking"] = sd_block
            sd_poses = scene_direction.get("character_poses")
            if isinstance(sd_poses, dict):
                sd["character_poses"] = {}
                for cid, pose_info in sd_poses.items():
                    if isinstance(pose_info, dict):
                        cp = {}
                        if pose_info.get("pose"):
                            cp["pose"] = str(pose_info["pose"])[:32]
                        if pose_info.get("expression"):
                            cp["expression"] = str(pose_info["expression"])[:32]
                        if cp:
                            sd["character_poses"][str(cid)[:32]] = cp
            scene_direction = sd if sd else None
        else:
            scene_direction = None

        # Sprint 1: camera keyframe rig + top-half proof card (both optional, backward compatible).
        camera_move = normalize_camera_move(s.get("camera_move"))
        ui_card = normalize_ui_card(s.get("ui_card"))

        # Sprint 2: parametric 3D hero prop (optional, backward compatible).
        hero_prop = normalize_hero_prop(s.get("hero_prop"))

        # Sprint 3: modular stage archetype config (optional, backward compatible).
        stage_config = normalize_stage_config(s.get("stage_config"))

        # Perspective-aware per-character expressions (optional, backward compatible). Kept only
        # when non-empty so shots without a map retain their exact pre-existing key set.
        char_expressions = normalize_char_expressions(s.get("char_expressions"))

        kinetic_text = (
            normalize_shot_text_fields()
            if reused_src
            else normalize_shot_text_fields({
                **(part or {}),
                **{k: s[k] for k in ("on_screen_text", "text_animation", "text_position") if k in s},
            })
        )

        cleaned_shots.append({
            "id": str((part or s).get("id") or f"shot_{i+1:02d}")[:24],
            "a": start_f,
            "b": end_f,  # patched below for strict contiguity
            "set_id": set_id,
            "visual_style": shot_vs,
            "light": light,
            "camera_preset": cam,
            "camera_roll_deg": max(-5.0, min(5.0, float(s.get("camera_roll_deg") or 0.0))),
            "dof_blur_px": dof,
            "xfade": bool(s.get("xfade", False)) and i > 0,
            "flash_at_start": bool(s.get("flash_at_start", i == 1)),
            "impact_kick": bool(s.get("impact_kick", False)),
            "foreground_prop": str(s.get("foreground_prop") or "")[:32],
            "props": normalize_shot_props(s.get("props"), max_props=3),
            "crowd_mode": str(s.get("crowd_mode") or "none")[:24],
            "actors": actors,
            "sfx": sfx,
            "beat_note": str(s.get("beat_note") or "")[:140],
            "frame_src": str(s.get("frame_src") or "")[:200] or None,
            "hud_badge": raw_badge,
            "visual_insert": visual_insert,
            "scene_direction": scene_direction,
            "camera_move": camera_move,
            "ui_card": ui_card,
            "hero_prop": hero_prop,
            "stage_config": stage_config,
            **({"char_expressions": char_expressions} if char_expressions else {}),
            **kinetic_text,
            "_win_voiceover": (str(part.get("dialogue") or "") if part is not None else (str(win.get("voiceover") or "").strip() if win is not None else None)),
        })
        if part is not None:
            # Explicit scene ownership on every scene-bound shot.
            cleaned_shots[-1]["scene_index"] = part.get("scene_index")
            cleaned_shots[-1]["speaker"] = part.get("speaker") or str(win.get("speaker") or "narrator")
            cleaned_shots[-1]["dialogue"] = part.get("dialogue") or ""

    # Enforce strict monotonic contiguous frame boundaries [0 .. total_frames]
    if not cleaned_shots:
        cleaned_shots = [{
            "id": "shot_01", "a": 0, "b": total_frames,
            "set_id": default_set, "light": "day", "camera_preset": "establishing_wide",
            "camera_roll_deg": 0.0, "dof_blur_px": 0.0, "xfade": False,
            "flash_at_start": False, "impact_kick": False, "foreground_prop": "",
            "props": [],
            "crowd_mode": "none",
            "actors": [{"cast_id": cast[0]["id"], "anchor": ASSET_CATALOG["sets"][default_set]["anchors"][0],
                        "expression": "neutral", "action": "talk", "actions": ["talk"], "facing": "camera"}],
            "sfx": [], "beat_note": "Fallback shot", "hud_badge": None, "visual_insert": None, "scene_direction": None,
            "camera_move": DEFAULT_CAMERA_MOVE, "ui_card": None, "hero_prop": None, "stage_config": None,
            **normalize_shot_text_fields(),
            "_win_voiceover": None,
        }]
    cleaned_shots.sort(key=lambda x: x["a"])
    cleaned_shots[0]["a"] = 0
    # Frame 0 (shot_01) must start immediately in a crisp hook pose with zero white flash or fade cover.
    cleaned_shots[0]["flash_at_start"] = False
    cleaned_shots[0]["xfade"] = False
    for i in range(1, len(cleaned_shots)):
        if cleaned_shots[i]["a"] <= cleaned_shots[i - 1]["a"] + 12:
            cleaned_shots[i]["a"] = min(total_frames - 12, cleaned_shots[i - 1]["a"] + max(15, total_frames // max(1, len(cleaned_shots))))
        cleaned_shots[i - 1]["b"] = cleaned_shots[i]["a"]
    cleaned_shots[-1]["b"] = total_frames

    # Scope hud_badge grounding & auto-extraction strictly to each shot's own voiceover / final [a, b) window.
    seen_hud_keys: set[tuple[Any, ...]] = set()
    for sh in cleaned_shots:
        win_vo = sh.pop("_win_voiceover", None)
        if win_vo is not None:
            scene_text = win_vo
        elif words:
            s_sec = sh["a"] / max(1, fps)
            e_sec = sh["b"] / max(1, fps)
            scene_text = " ".join(
                str(w.get("w") or "")
                for w in words
                if s_sec <= float(w.get("s") or 0.0) < e_sec
            )
        else:
            scene_text = ""

        badge = sh.get("hud_badge")
        if badge is not None and (not scene_text or not _badge_matches_scene(badge, scene_text)):
            badge = None
        if badge is None and scene_text:
            badge = _extract_hud_badge_from_text(scene_text)
        if badge is not None:
            bkey = (badge.get("label"), badge.get("value_text"), badge.get("to"))
            if bkey in seen_hud_keys:
                badge = None
            else:
                seen_hud_keys.add(bkey)
        sh["hud_badge"] = badge

    # Rotate solo-actor shots when the episode collapsed onto one solo character (never when scene_windows locked speakers).
    if not windows and len(cast) >= 2 and len(cleaned_shots) >= 2:
        cast_ids = [c["id"] for c in cast]
        solo_shots = [sh for sh in cleaned_shots if len(sh.get("actors") or []) == 1]
        distinct_across_episode = {
            a["cast_id"] for sh in cleaned_shots for a in (sh.get("actors") or [])
        }
        if solo_shots and len(distinct_across_episode) < 2:
            for idx, sh in enumerate(solo_shots):
                sh["actors"][0]["cast_id"] = cast_ids[idx % len(cast_ids)]
        else:
            streak = 0
            prev_solo = ""
            for idx, sh in enumerate(cleaned_shots):
                sh_actors = sh["actors"]
                if len(sh_actors) == 1:
                    cur = sh_actors[0]["cast_id"]
                    streak = streak + 1 if cur == prev_solo else 1
                    if streak > 2:
                        next_cid = cast_ids[(cast_ids.index(cur) + 1) % len(cast_ids)] if cur in cast_ids else cast_ids[idx % len(cast_ids)]
                        sh_actors[0]["cast_id"] = next_cid
                        prev_solo = next_cid
                        streak = 1
                    else:
                        prev_solo = cur
                else:
                    streak = 0
                    prev_solo = ""

    # STRICT 1-TO-1 CONTRACT: No pacing-based shot splitting.
    # Each scene window produces exactly one shot; manual Shot Inspector
    # start_sec/end_sec edits control timing. The old <=7s split logic
    # (which created _a, _b, _c suffixes) is removed.

    style = str(raw.get("style") or "roundfolk_3d").strip() or "roundfolk_3d"
    visual_style = str(raw.get("visual_style") or style or "roundfolk_3d").strip()
    if visual_style not in VISUAL_STYLES:
        visual_style = "roundfolk_3d"
    director_score = normalize_director_score(raw.get("director_score"))
    bp = EpisodeBlueprint(
        title=str(raw.get("title") or "Cartoon 3D Short")[:100],
        set_id=default_set,
        style=style,
        visual_style=visual_style,
        visual_render_mode=str(raw.get("visual_render_mode") or raw.get("visualRenderMode") or "3d_cartoon").strip().lower(),
        office_mood=normalize_office_mood(raw.get("office_mood")) or DEFAULT_OFFICE_MOOD,
        show_character_labels=raw.get("show_character_labels") is not False,
        fps=fps,
        total_frames=total_frames,
        aspect=aspect,
        cast=cast,
        shots=cleaned_shots,
        director_score=director_score,
        director_warnings=[str(w) for w in (raw.get("director_warnings") or []) if str(w).strip()]
        if isinstance(raw.get("director_warnings"), list) else [],
    )
    return lint_and_repair_storyboard(bp.to_dict())
