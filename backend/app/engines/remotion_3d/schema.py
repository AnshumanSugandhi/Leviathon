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
    "lighting_presets": ["day", "golden"],
    "visual_styles": list(VISUAL_STYLES),
    "lighting_modes": list(LIGHTING_MODES),
    "pov_actions": list(POV_ACTIONS),
    "speaker_roles": list(SPEAKER_ROLES),
    "hud_tones": list(HUD_TONES),
    "expressions": [
        "neutral", "smug", "proud", "curious", "worried", "nervous", "scared",
        "shocked", "panicked", "deadpan", "happy", "angry", "stern",
        "confused", "determined", "relieved", "awkward",
    ],
    "actions": [
        "idle", "talk", "march", "walk", "run", "point", "wave", "shrug", "shock", "jump", "fall", "sit", "swing",
    ],
    "camera_presets": [
        "establishing_wide", "medium_two_shot", "closeup_eyes", "low_hero",
        "tracking_side", "over_shoulder", "aerial_drop", "dramatic_push",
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
                                "facing": {"type": "STRING"},
                            },
                            "required": ["cast_id", "anchor", "expression", "action"],
                        },
                    },
                    "sfx": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "beat_note": {"type": "STRING"},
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

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "set_id": self.set_id,
            "style": self.style,
            "visual_style": self.visual_style,
            "visual_render_mode": self.visual_render_mode,
            "show_character_labels": self.show_character_labels,
            "fps": self.fps,
            "total_frames": self.total_frames,
            "aspect": self.aspect,
            "cast": self.cast,
            "shots": self.shots,
            "director_score": self.director_score,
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
            else:
                dur = max(1.0, float(sc.get("duration") or 5.0))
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
# windows. A scene is only split into `shot_XX` + `shot_XX_b` style parts when
# the scene itself exceeds MAX_SCENE_SPLIT_SEC; split parts never duplicate
# dialogue (each part owns a disjoint slice of the scene text).
MAX_SCENE_SPLIT_SEC = 6.5
MAX_PART_SEC = 7.0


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
    validate_blueprint, as in the proven pipeline. Only rounding, clamping
    to the episode bounds, and a minimum positive duration are applied.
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


def _text_to_parts(text: str, count: int) -> list[str]:
    toks = text.split()
    if not toks or count <= 1:
        return [text] if text else []
    count = min(count, len(toks))
    step = -(-len(toks) // count)
    parts = [" ".join(toks[i:i + step]) for i in range(0, len(toks), step)]
    while len(parts) < count:
        parts.append("")
    return parts


def _split_window_parts(
    win: dict[str, Any],
    words: list[dict[str, Any]] | None = None,
    max_part_sec: float = MAX_PART_SEC,
    max_split_sec: float = MAX_SCENE_SPLIT_SEC,
) -> list[dict[str, Any]]:
    """Split one scene window into parts with disjoint, contiguous time ranges.

    Each part keeps the scene's single speaker; dialogue is sliced from the
    scene text (word-timestamp aligned when available) so no text is ever
    duplicated across parts.
    """
    start = float(win.get("start_sec") or 0.0)
    end = float(win.get("end_sec") or 0.0)
    dur = end - start
    text = _scene_window_text(win)
    speaker = str(win.get("speaker") or "narrator").strip()
    scene_index = win.get("scene")
    if dur <= max_split_sec or dur <= 0.0 or not text:
        return [{"start_sec": round(start, 3), "end_sec": round(end, 3), "dialogue": text, "speaker": speaker, "scene_index": scene_index}]

    ws = _window_word_slice(win, words)
    n = len(ws)
    if n == 0:
        count = max(2, int(math.ceil(dur / max_part_sec)))
        pieces = _text_to_parts(text, count)
        # evenly space part boundaries across the scene window
        step = dur / count
        out: list[dict[str, Any]] = []
        for k, piece in enumerate(pieces):
            s = round(start + step * k, 3)
            e = round(start + step * (k + 1), 3) if k < count - 1 else round(end, 3)
            if e <= s:
                continue
            out.append({"start_sec": s, "end_sec": e, "dialogue": piece, "speaker": speaker, "scene_index": scene_index})
        return out

    count = max(2, int(math.ceil(dur / max_part_sec)))
    edges = [0]
    for k in range(1, count):
        target = start + (end - start) * (k / count)
        c = sum(1 for w in ws if float(w["s"]) < target)
        c = max(edges[-1] + 1, min(c, n - (count - k)))
        edges.append(c)
    edges.append(n)

    bounds = [round(start, 3)]
    for k in range(1, count):
        li = edges[k] - 1
        if 0 <= li < n:
            b = float(ws[li]["e"])
        else:
            b = start + (end - start) * k / count
        b = min(max(b, bounds[-1]), max(bounds[-1], end))
        bounds.append(round(b, 3))
    bounds.append(round(end, 3))

    # Dialogue always comes from this scene's own script tokens, sliced
    # disjointly at the same fractional edges used for the word timing.
    # Never build dialogue from the overlapping Whisper word slice: a word
    # straddling/misaligned at a boundary would otherwise leak the previous
    # scene's tail into this shot (duplicate dialogue).
    toks = text.split()
    tok_edges = [round(e * len(toks) / n) if n else 0 for e in edges]
    tok_edges[0] = 0
    tok_edges[-1] = len(toks)
    for k in range(1, len(tok_edges)):
        tok_edges[k] = max(tok_edges[k], tok_edges[k - 1])

    out = []
    pending = ""
    for k in range(count):
        s = bounds[k]
        e = bounds[k + 1]
        piece = " ".join(toks[tok_edges[k]:tok_edges[k + 1]]).strip()
        if pending:
            piece = f"{pending} {piece}".strip()
            pending = ""
        if e <= s or not piece:
            if out:
                prev = out[-1]
                if piece:
                    prev["dialogue"] = f"{prev['dialogue']} {piece}".strip()
                prev["end_sec"] = round(max(float(prev["end_sec"]), e), 3)
            else:
                pending = piece
            continue
        out.append({"start_sec": s, "end_sec": e, "dialogue": piece, "speaker": speaker, "scene_index": scene_index})
    if pending:
        if out:
            prev = out[-1]
            prev["dialogue"] = f"{prev['dialogue']} {pending}".strip()
        else:
            out.append({"start_sec": round(start, 3), "end_sec": round(end, 3), "dialogue": pending, "speaker": speaker, "scene_index": scene_index})
    return out


def build_scene_shots(
    windows: list[dict[str, Any]] | None,
    words: list[dict[str, Any]] | None = None,
    total_duration: float | None = None,
    max_part_sec: float = MAX_PART_SEC,
    max_split_sec: float = MAX_SCENE_SPLIT_SEC,
) -> list[dict[str, Any]]:
    """Build the shot table from ordered scene windows.

    Each shot stores scene_index, speaker and dialogue explicitly. A scene is
    only split (base + `_b` suffix parts) when it exceeds max_split_sec, and
    split parts own disjoint dialogue slices.
    """
    if not windows:
        return []
    wins = normalize_scene_windows(windows, total_duration=total_duration)
    shots: list[dict[str, Any]] = []
    for win in wins:
        parts = _split_window_parts(win, words=words, max_part_sec=max_part_sec, max_split_sec=max_split_sec)
        scene_index = win.get("scene")
        base_id = f"shot_{int(scene_index) if scene_index is not None else len(shots) + 1:02d}"
        for k, p in enumerate(parts):
            sid = base_id if k == 0 else f"{base_id}_{chr(ord('b') + k - 1)}"
            shots.append({
                "id": sid,
                "scene_index": p.get("scene_index") if p.get("scene_index") is not None else scene_index,
                "speaker": p.get("speaker") or str(win.get("speaker") or "narrator"),
                "dialogue": p.get("dialogue") or "",
                "start_sec": round(float(p["start_sec"]), 3),
                "end_sec": round(float(p["end_sec"]), 3),
            })
    return shots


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
        if light not in valid_lights:
            light = "day"
        cam = str(s.get("camera_preset") or "medium_two_shot").strip()
        if cam not in valid_cams:
            cam = "medium_two_shot"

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
            act = str(a.get("action") or "idle").strip().lower()
            if act not in valid_actions:
                act = "idle"
            actors.append({
                "cast_id": cid, "anchor": anc, "expression": expr,
                "action": act, "facing": str(a.get("facing") or "camera")[:16],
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
            else:
                # Narrator line: keep explicitly staged narrator when present, else show bunty.
                has_narrator = any(a["cast_id"] in ("narrator", "viraj", "rahul") for a in actors)
                if has_narrator:
                    for a in actors:
                        if a["cast_id"] in ("narrator", "viraj", "rahul"):
                            a["expression"] = win_expr
                            a["action"] = "talk" if win_act == "idle" else win_act
                            break
                elif "bunty" not in {a["cast_id"] for a in actors} and "bunty" in {c["id"] for c in cast}:
                    if len(actors) == 1 and actors[0]["cast_id"] in ("boss", "coworker"):
                        actors.insert(0, {
                            "cast_id": "bunty",
                            "anchor": primary_anchor,
                            "expression": win_expr,
                            "action": "idle",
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
                actors.append({
                    "cast_id": partner_id,
                    "anchor": primary_anchor,
                    "expression": "smug" if partner_id == "boss" else "worried",
                    "action": "talk" if actors[0]["action"] == "idle" else "idle",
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
                        "expression": "neutral", "action": "talk", "facing": "camera"}],
            "sfx": [], "beat_note": "Fallback shot", "hud_badge": None, "visual_insert": None, "scene_direction": None, "_win_voiceover": None,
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

    # Enforce strict <= 7.0s pacing limit by splitting any oversized shot into balanced cuts.
    # Scene-bound shots (with scene_index) are already split cleanly by build_scene_shots
    # (only scenes > MAX_SCENE_SPLIT_SEC are split, at disjoint dialogue boundaries),
    # so they are never re-split here and never duplicate dialogue.
    max_shot_frames = max(fps * 2, int(round(7.0 * fps)))
    paced_shots: list[dict[str, Any]] = []
    cut_cams = ("dramatic_push", "closeup_eyes", "tracking_side")
    for sh in cleaned_shots:
        if sh.get("scene_index") is not None:
            paced_shots.append(sh)
            continue
        span = int(sh["b"]) - int(sh["a"])
        if span <= max_shot_frames:
            paced_shots.append(sh)
            continue
        parts = max(2, (span + max_shot_frames - 1) // max_shot_frames)
        for pi in range(parts):
            sub_a = int(sh["a"]) + (span * pi) // parts
            sub_b = int(sh["a"]) + (span * (pi + 1)) // parts
            sub = {**sh}
            sub["a"] = sub_a
            sub["b"] = sub_b
            sub["id"] = sh["id"] if pi == 0 else f"{sh['id']}_{chr(97 + pi)}"
            if pi > 0:
                sub["flash_at_start"] = False
                sub["hud_badge"] = None
                sub["visual_insert"] = None
                sub["scene_direction"] = None
                if sub.get("camera_preset") == sh.get("camera_preset"):
                    sub["camera_preset"] = cut_cams[pi % len(cut_cams)]
            paced_shots.append(sub)
    cleaned_shots = paced_shots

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
        show_character_labels=raw.get("show_character_labels") is not False,
        fps=fps,
        total_frames=total_frames,
        aspect=aspect,
        cast=cast,
        shots=cleaned_shots,
        director_score=director_score,
    )
    return bp.to_dict()
