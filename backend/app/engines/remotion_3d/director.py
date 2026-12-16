"""Layer 3A AI Shot Director: turns Script + words.json + Active Skills into a validated episode.json."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from ...core.llm import LLMError, call_json_llm
from ...layers.story import infer_beat_roles
from ...skills.registry import compose_layer_instructions

log = logging.getLogger(__name__)

# Deterministic fallback used when every cloud LLM provider is offline.
_OFFLINE_DIRECTOR_SCORE = {
    "light": "Key light matched to the scene time of day.",
    "texture": "Clean roundfolk sticker-head 3D look with subtle ink grain.",
    "depth": "Foreground actors separated from the set with mild blur.",
    "motion": "Gentle camera moves that follow the speaker beat to beat.",
    "effects": "Minimal VFX; acting and on-screen receipts carry the story.",
    "sound": "Room tone plus beat-matched SFX cues.",
}
_CAMERA_PRESET_ROTATION = ("establishing_wide", "medium_two_shot", "closeup_eyes", "tracking_side", "low_hero")
from .schema import (
    ASSET_CATALOG,
    DEFAULT_CONTRAST_CAST,
    OPEN_WALK_ANCHORS,
    build_scene_windows,
    get_available_props,
    lint_and_repair_storyboard,
    normalize_camera_move,
    normalize_director_score,
    normalize_hero_prop,
    normalize_shot_props,
    normalize_stage_config,
    normalize_ui_card,
    validate_blueprint,
)


_STREET_CHAI_RE = re.compile(
    r"\b(chai|tapri|tea\s*stall|street|outside|outdoor|bahar|road|sidewalk|crosswalk|bus\s*stop|sunset|evening|break|walk(?:ing)?)\b",
    re.I,
)
_LAW_CTA_RE = re.compile(
    r"\b(law\s*#?\d*|rule\s*#?\d*|golden\s*rule|moral|lesson|secret|outro|cta|subscribe|follow|comment|share|save\s*this|part\s*2)\b",
    re.I,
)
_OFFICE_BEAT_RE = re.compile(
    r"\b(office|desk|cubicle|meeting|appraisal|cabin|boss|salary|bonus|laptop|presentation|conference|report|email|hr|team)\b",
    re.I,
)
_EXPRESSION_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(betray|shock|zero|unreliable|busted|exposed|scam|fired|kya|what!?|unbelievable|wait\s+what)\b", re.I), "shocked"),
    (re.compile(r"\b(worry|worried|tension|nervous|fear|risk|problem|fail|mistake|caught|panic|scared|trouble)\b", re.I), "worried"),
    (re.compile(r"\b(promot|comeback|win|won|success|nailed|smart|clever|raised|salary\s*hike|top|champion|respect|boom)\b", re.I), "proud"),
    (re.compile(r"\b(smug|smirk|joke|laugh|haha|taunt|flex|easy|chuckle|enjoy|chill|chai)\b", re.I), "smug"),
    (re.compile(r"\b(angry|furious|scold|shout|idiot|useless|yell|blast|mad)\b", re.I), "angry"),
    (re.compile(r"\b(confus|kaise|why|huh|mystery|secret|clue|notice|law|rule)\b", re.I), "curious"),
]
_FALLBACK_EXPRESSIONS = ("curious", "determined", "smug", "worried", "proud")


def _infer_beat_expression(text: str, speaker: str, idx: int) -> str:
    for pat, expr in _EXPRESSION_RULES:
        if pat.search(text):
            return expr
    if speaker == "boss":
        return "smug" if idx % 2 == 0 else "stern"
    if speaker == "narrator":
        return "determined" if idx > 0 else "curious"
    return _FALLBACK_EXPRESSIONS[idx % len(_FALLBACK_EXPRESSIONS)]


def _infer_beat_props(text: str, set_id: str) -> list[str]:
    """Select up to 3 contextual 3D props matching beat text and set."""
    picks: list[str] = []
    if re.search(r"\b(chai|tea|tapri|cup|kulhad)\b", text, re.I):
        picks.append("chai_cup")
    if re.search(r"\b(coffee|mug|latte|espresso)\b", text, re.I):
        picks.append("coffee_mug")
    if re.search(r"\b(laptop|excel|email|mail|code|deck|ppt|slack|zoom|report|computer)\b", text, re.I):
        picks.append("laptop")
    if re.search(r"\b(phone|call|whatsapp|msg|message|ping|scroll|reel|mobile)\b", text, re.I):
        picks.append("smartphone")
    if re.search(r"\b(file|paper|document|contract|receipt|appraisal|folder|audit)\b", text, re.I):
        picks.append("stack_of_files")
    if re.search(r"\b(briefcase|boss|client|deal|promotion|bonus|suit)\b", text, re.I):
        picks.append("briefcase")
    if re.search(r"\b(auto|rickshaw)\b", text, re.I):
        picks.append("auto_rickshaw")
    if re.search(r"\b(scooter|activa|bike|two.?wheeler)\b", text, re.I):
        picks.append("scooter")
    if re.search(r"\b(car|cab|uber|ola|sedan|drive|traffic)\b", text, re.I):
        picks.append("car")

    if not picks:
        if set_id == "indian_street_view":
            picks = ["scooter", "chai_cup"]
        elif set_id == "office_interior":
            picks = ["laptop", "coffee_mug"]
        elif set_id in ("city_street", "stage_plaza"):
            picks = ["scooter"]
    return normalize_shot_props(picks, max_props=3)


def _infer_beat_action(text: str, set_id: str, is_law_or_cta: bool) -> str:
    if is_law_or_cta or re.search(r"\b(look|listen|check|dekho|point|rule|law|subscribe|follow|comment|notice)\b", text, re.I):
        return "point"
    if set_id == "indian_street_view" or re.search(r"\b(walk|walking|stroll|stepped\s+out|outside|street|chai|tapri)\b", text, re.I):
        return "walk"
    if re.search(r"\b(win|promot|celebrate|party|yay|bonus)\b", text, re.I):
        return "wave"
    if re.search(r"\b(shock|busted|zero|betray|scared|panic)\b", text, re.I):
        return "shock"
    return "talk"


def _apply_director_variety(
    raw: dict[str, Any],
    scenes: list[dict[str, Any]],
    scene_windows: list[dict[str, Any]],
    chosen_set: str,
    chosen_light: str,
) -> None:
    """Enforce per-shot set/lighting variety, narrator Law/CTA staging, and non-flat emotions/actions."""
    shots = raw.get("shots")
    if not isinstance(shots, list) or not shots:
        return

    # 1. Per-shot set_id & light variety (unless user pinned explicit overrides).
    street_anchors = ASSET_CATALOG["sets"]["indian_street_view"]["anchors"]
    office_anchors = ASSET_CATALOG["sets"]["office_interior"]["anchors"]
    needs_narrator_in_cast = False

    for i, sh in enumerate(shots):
        if not isinstance(sh, dict):
            continue
        sc = scenes[i] if i < len(scenes) and isinstance(scenes[i], dict) else {}
        win = scene_windows[i] if i < len(scene_windows) and isinstance(scene_windows[i], dict) else None
        beat_text = " ".join(
            str(x or "") for x in (sc.get("chapter"), sc.get("voiceover"), sc.get("prompt"), sh.get("beat_note"))
        ).strip()
        speaker = str((win or {}).get("speaker") or sc.get("speaker") or "").strip().lower()
        is_last = i == len(shots) - 1
        is_street = bool(_STREET_CHAI_RE.search(beat_text))
        is_law_cta = bool(_LAW_CTA_RE.search(beat_text)) or (is_last and speaker in ("narrator", "viraj", "rahul"))
        is_office = bool(_OFFICE_BEAT_RE.search(beat_text))

        if chosen_set:
            target_set = chosen_set
        elif is_street or is_law_cta:
            target_set = "indian_street_view"
        elif is_office:
            target_set = "office_interior"
        else:
            cur_s = str(sh.get("set_id") or "").strip()
            target_set = cur_s if cur_s in ASSET_CATALOG["sets"] else str(raw.get("set_id") or "office_interior")

        sh["set_id"] = target_set
        if chosen_light:
            sh["light"] = chosen_light
        elif target_set == "indian_street_view":
            sh["light"] = "golden"
        elif target_set == "office_interior":
            sh["light"] = "day"

        valid_anchors = ASSET_CATALOG["sets"].get(target_set, ASSET_CATALOG["sets"]["office_interior"])["anchors"]
        actors = sh.get("actors") if isinstance(sh.get("actors"), list) else []
        if is_law_cta and target_set == "indian_street_view":
            needs_narrator_in_cast = True
            sh["actors"] = [{
                "cast_id": "narrator",
                "anchor": "chai_stall",
                "expression": "determined",
                "action": "point",
                "facing": "camera",
            }]
            actors = sh["actors"]
            if str(sh.get("camera_preset") or "") in ("", "medium_two_shot", "over_shoulder"):
                sh["camera_preset"] = "low_hero"
            if win is not None and speaker not in ("boss", "coworker", "bunty"):
                win["speaker"] = "narrator"
                win["action"] = "point"

        for ai, act in enumerate(actors):
            if not isinstance(act, dict):
                continue
            if act.get("anchor") not in valid_anchors:
                pool = street_anchors if target_set == "indian_street_view" else (office_anchors if target_set == "office_interior" else valid_anchors)
                act["anchor"] = pool[(i + ai) % len(pool)]

    if needs_narrator_in_cast:
        cast_list = raw.get("cast") if isinstance(raw.get("cast"), list) else []
        if not any(isinstance(c, dict) and str(c.get("id") or "").lower() in ("narrator", "viraj", "rahul") for c in cast_list):
            cast_list.append({
                "id": "narrator",
                "name": "Rahul",
                "role": "storyteller",
                "outfit_style": "coat",
                "outfit_color": "#D97706",
                "accent_color": "#F8FAFC",
                "hair_style": "short",
                "hair_color": "#1c1917",
                "hat": "short",
                "accessories": ["glasses"],
                "scale": 1.0,
            })
            raw["cast"] = cast_list

    # 2. Repair flat all-neutral episodes (>50% neutral) and sync expressive actions/emotions.
    neutral_shots = 0
    for i, sh in enumerate(shots):
        if not isinstance(sh, dict):
            continue
        actors = sh.get("actors") if isinstance(sh.get("actors"), list) else []
        win = scene_windows[i] if i < len(scene_windows) and isinstance(scene_windows[i], dict) else {}
        lead_expr = str((actors[0].get("expression") if actors and isinstance(actors[0], dict) else "") or win.get("expr") or "neutral").lower()
        win_expr = str(win.get("expr") or "neutral").lower()
        if lead_expr == "neutral" or win_expr == "neutral":
            neutral_shots += 1

    fix_neutrals = (neutral_shots * 2) > len(shots)

    for i, sh in enumerate(shots):
        if not isinstance(sh, dict):
            continue
        sc = scenes[i] if i < len(scenes) and isinstance(scenes[i], dict) else {}
        win = scene_windows[i] if i < len(scene_windows) and isinstance(scene_windows[i], dict) else None
        beat_text = " ".join(str(x or "") for x in (sc.get("chapter"), sc.get("voiceover"), sc.get("prompt"))).strip()
        speaker = str((win or {}).get("speaker") or sc.get("speaker") or "bunty").strip().lower()
        is_last = i == len(shots) - 1
        is_law_cta = bool(_LAW_CTA_RE.search(beat_text)) or (is_last and speaker in ("narrator", "viraj", "rahul"))
        set_id = str(sh.get("set_id") or "office_interior")
        actors = sh.get("actors") if isinstance(sh.get("actors"), list) else []

        inferred_expr = _infer_beat_expression(beat_text, speaker, i)
        inferred_action = _infer_beat_action(beat_text, set_id, is_law_cta)

        if actors and isinstance(actors[0], dict):
            cur_expr = str(actors[0].get("expression") or "neutral").strip().lower()
            win_expr = str((win or {}).get("expr") or "neutral").strip().lower()
            # If Director gave a real expression while Layer 1 defaulted to neutral, preserve Director's expression.
            chosen_expr = cur_expr if cur_expr != "neutral" else (win_expr if win_expr != "neutral" else cur_expr)
            if fix_neutrals and chosen_expr == "neutral":
                chosen_expr = inferred_expr
            actors[0]["expression"] = chosen_expr
            if win is not None:
                win["expr"] = chosen_expr

            cur_act = str(actors[0].get("action") or "idle").strip().lower()
            if cur_act in ("idle", "talk") and inferred_action in ("walk", "point", "wave", "shock"):
                actors[0]["action"] = inferred_action
                if win is not None:
                    win["action"] = inferred_action
                if inferred_action == "walk":
                    valid_set_anchors = ASSET_CATALOG["sets"].get(set_id, ASSET_CATALOG["sets"]["office_interior"])["anchors"]
                    walk_anchor = next((a for a in valid_set_anchors if a in OPEN_WALK_ANCHORS), "")
                    if walk_anchor:
                        actors[0]["anchor"] = walk_anchor
        elif win is not None and fix_neutrals and str(win.get("expr") or "neutral").lower() == "neutral":
            win["expr"] = inferred_expr
            win["action"] = inferred_action

        cur_props = normalize_shot_props(sh.get("props"), max_props=3)
        if not cur_props:
            cur_props = _infer_beat_props(beat_text, set_id)
        sh["props"] = cur_props


# Sprint 4: deterministic post-pass cinematography enrichment.
# Runs on every directed episode (AI, offline/fallback, and re-directed pasted
# scripts) so shots receive valid Sprint 1-3 directives normalized via schema.py.

_DYNAMIC_CAMERA_MOVES = ("prop_pullback", "ots_sparring", "punch_in", "parallax_track", "iso_sweep")
_SET_PALETTE = {
    "office_interior": "office",
    "indian_street_view": "golden",
    "town_river": "office",
    "city_street": "office",
    "park_hill": "home",
    "lab_interior": "office",
    "bunker_room": "dark_thriller",
    "dark_apartment": "dark_thriller",
    "stage_plaza": "courtroom",
}
_RECEIPT_WORDS = ("email", "mail", "chat", "whatsapp", "ping", "text", "message", "offer", "letter",
                  "receipt", "appraisal", "record", "proof", "timestamp", "cc'd", "cc", "shared drive", "excel")
_LAW_WORDS = ("law", "principle", "twist", "reveal", "power", "conceal", "intentions", "respect",
              "lesson", "48 laws", "why it worked")
_MONEY_WORDS = ("%", "salary", "money", "hike", "discount", "rupee", "₹", "lakh", "bonus", "pay", "paid")
_TIME_WORDS = ("second", "seconds", "hour", "hours", "deadline", "time", "timestamp", "clock", "am", "pm")
_PROP_WORDS = ("letter", "contract", "appraisal", "document", "offer letter", "agreement", "paper")
_OFFICE_WORDS = ("office", "desk", "cubicle", "cabin", "meeting", "conference", "boardroom", "workspace")
_TRANSIT_WORDS = ("commute", "road", "train", "transit", "street", "travel", "bus", "auto", "rickshaw")
_CITY_WORDS = ("city", "overview", "skyline", "aerial", "town", "map", "minimap")


def _camera_move_for_beat(beat_role: str, scene_text: str) -> str:
    """Pick a camera move by beat role, with transitions/establishing overrides."""
    if beat_role == "sensory_cold_open":
        return "prop_pullback"
    if beat_role == "sparring":
        return "ots_sparring"
    if beat_role == "planted_receipt":
        return "punch_in"
    if beat_role in ("payoff_law", "personal_cost", "closed_loop_cta"):
        return "static"
    # Unmapped beat: use scene text to pick a transition/establishing move.
    low = (scene_text or "").lower()
    if any(k in low for k in _TRANSIT_WORDS + _CITY_WORDS):
        return "parallax_track"
    return "iso_sweep"


_DEVANAGARI_RUN_RE = re.compile(r"[\u0900-\u097F]+")
_CARD_DASH_RE = re.compile(r"[\u2013\u2014]")
# Chapter names that carry no on-screen meaning (bare beat scaffolding).
_CARD_CHAPTER_NOISE = {
    "hook", "beat", "beats", "setup", "set up", "intro", "outro", "scene", "shot",
    "climax", "open", "cta", "end", "part", "segment", "act",
}


def _card_clean(text: str) -> str:
    """Romanized-Hinglish cleanup for card text: no Devanagari runs, no dash glyphs."""
    out = _DEVANAGARI_RUN_RE.sub(" ", str(text or ""))
    out = _CARD_DASH_RE.sub(",", out)
    out = " ".join(out.split())
    out = re.sub(r"\s+([,.;:!?])", r"\1", out)
    out = re.sub(r"(?:,\s*){2,}", ", ", out)
    return out.strip(" ,;:-")


def _card_truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars].rstrip()
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(" ,;:-") + "\u2026"


def _card_copy(scene: dict[str, Any] | None, max_chars: int = 150, fallback: str = "") -> str:
    """Concise line taken from the shot's own voiceover (never a generic placeholder)."""
    if isinstance(scene, dict):
        line = _card_clean(str(scene.get("voiceover") or ""))
        if line:
            return _card_truncate(line, max_chars)
    return fallback


def _card_title(scene: dict[str, Any] | None, fallback: str) -> str:
    """Card headline: the shot's chapter when it is meaningful, else a variant label."""
    if not isinstance(scene, dict):
        return fallback
    chapter = _card_clean(str(scene.get("chapter") or ""))
    bare = re.sub(r"[^a-z ]+", "", chapter.lower()).strip()
    if not chapter or len(chapter) > 48 or bare in _CARD_CHAPTER_NOISE:
        return fallback
    return chapter


def _card_badge(scene: dict[str, Any] | None, fallback: str) -> str:
    """Short real tag for the card header: the speaking character, else the fallback."""
    if isinstance(scene, dict):
        speaker = str(scene.get("speaker") or scene.get("speaker_name") or "").strip()
        tag = re.sub(r"[^A-Za-z0-9 ]+", " ", speaker).strip().upper()
        if tag:
            return " ".join(tag.split())[:18]
    return fallback


def _ui_card_for_beat(
    beat_role: str,
    scene_text: str,
    scene: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Build a ui_card for email/offer/letter, chat/message, or law/payoff beats.

    Card copy is derived from the shot's own script (``voiceover`` / ``chapter``) so every
    card says something real instead of a generic placeholder. ``scene_text`` is the
    lowercased keyword blob used only for beat classification.
    """
    low = (scene_text or "").lower()
    if any(k in low for k in ("email", "mail", "offer", "letter", "appraisal")):
        return {
            "variant": "email",
            "title": _card_title(scene, "Appraisal Mail"),
            "badge": _card_badge(scene, "INBOX"),
            "body": _card_copy(scene, fallback="Numbers shared. Sign off by EOD."),
        }
    if any(k in low for k in ("chat", "whatsapp", "ping", "text", "message")):
        return {
            "variant": "chat",
            "title": _card_title(scene, "Work Group"),
            "badge": _card_badge(scene, "NOW"),
            "body": _card_copy(scene, fallback="Deck bhej do review se pehle."),
        }
    if beat_role == "payoff_law" or any(k in low for k in _LAW_WORDS):
        law_no = re.search(r"\blaw\s*(\d{1,2})\b", low)
        return {
            "variant": "law",
            "title": _card_title(scene, f"Law {law_no.group(1)}" if law_no else "The Law"),
            "badge": f"LAW {law_no.group(1)}" if law_no else "LAW",
            "body": _card_copy(scene, fallback="Keep receipts ready."),
        }
    return None


def _hero_prop_for_beat(beat_role: str, scene_text: str) -> dict[str, Any] | None:
    """Build a hero_prop for visual-cue beats (document, money, phone, time)."""
    low = (scene_text or "").lower()
    if any(k in low for k in _PROP_WORDS):
        return {"type": "document_slab", "title": "Appraisal Letter", "value": ""}
    if any(k in low for k in _MONEY_WORDS):
        return {"type": "cash_tube", "title": "Salary Hike", "value": ""}
    if any(k in low for k in ("phone", "email", "chat", "whatsapp", "ping", "text", "message", "mobile")):
        return {"type": "smartphone", "title": "Work Phone", "value": ""}
    if any(k in low for k in _TIME_WORDS):
        return {"type": "clock_pie", "title": "Deadline", "value": ""}
    return None


def _stage_config_for_beat(beat_role: str, scene_text: str, shot: dict[str, Any]) -> dict[str, Any] | None:
    """Build a stage_config when it elevates the scene."""
    low = (scene_text or "").lower()
    set_id = str(shot.get("set_id") or "").strip().lower()
    palette = _SET_PALETTE.get(set_id, "office")

    if beat_role == "payoff_law" or any(k in low for k in ("psychology", "abstract", "reveal", "twist", "principle")):
        return {"archetype": "metaphor_void", "palette": "dark_thriller", "speed": 0.5}
    if any(k in low for k in _OFFICE_WORDS):
        stage = {"archetype": "reskinnable_room", "palette": palette, "speed": 1.0}
        if "wall" in low:
            stage["wall_text"] = "OFFICE FLOOR"
        return stage
    if any(k in low for k in _TRANSIT_WORDS):
        return {"archetype": "transit_strip", "palette": palette, "speed": 1.5}
    if any(k in low for k in _CITY_WORDS):
        return {"archetype": "iso_minimap", "palette": palette, "speed": 1.0}
    if beat_role == "sensory_cold_open":
        return {"archetype": "reskinnable_room", "palette": "office", "speed": 1.0}
    return None


def enrich_cinematography(blueprint: dict[str, Any], scenes: list[dict[str, Any]]) -> dict[str, Any]:
    """Deterministic post-pass: assign camera_move, ui_card, hero_prop, stage_config per shot.

    Runs on every directed episode. Caps ui_card and hero_prop at 3 each per
    episode to prevent clutter. Avoids overlapping ui_card and hero_prop on the
    exact same shot unless it is a climax receipt beat. Never repeats the same
    dynamic camera move 3+ shots in a row unless it is ots_sparring dialogue.

    All directives are normalized via schema.py (normalize_camera_move,
    normalize_ui_card, normalize_hero_prop, normalize_stage_config) so invalid
    values are safely dropped while valid ones survive validate_blueprint.
    """
    shots = blueprint.get("shots")
    if not isinstance(shots, list) or not shots:
        return blueprint

    scenes_work = list(scenes) if isinstance(scenes, list) else []
    infer_beat_roles(scenes_work)

    ui_card_count = 0
    hero_prop_count = 0
    prev_dynamic_move: str | None = None
    dynamic_streak = 0

    for i, shot in enumerate(shots):
        if not isinstance(shot, dict):
            continue

        beat_role = "sparring"
        scene_text = ""
        scene_src: dict[str, Any] | None = None
        if i < len(scenes_work) and isinstance(scenes_work[i], dict):
            scene_src = scenes_work[i]
            beat_role = str(scene_src.get("beat_role") or "sparring").strip()
            scene_text = " ".join(
                str(scene_src.get(k) or "")
                for k in ("chapter", "voiceover", "prompt", "image_prompt")
            ).strip().lower()

        # --- camera_move ---
        move = _camera_move_for_beat(beat_role, scene_text)
        if move in _DYNAMIC_CAMERA_MOVES and move != "ots_sparring":
            if prev_dynamic_move == move and dynamic_streak >= 3:
                # Break the run: switch to a different dynamic move.
                for alt in _DYNAMIC_CAMERA_MOVES:
                    if alt != move:
                        move = alt
                        break
                dynamic_streak = 1
            else:
                dynamic_streak = dynamic_streak + 1 if prev_dynamic_move == move else 1
        else:
            # ots_sparring is exempt from the repetition guard; static resets the streak.
            dynamic_streak = dynamic_streak + 1 if (prev_dynamic_move == move and move in _DYNAMIC_CAMERA_MOVES) else (1 if move in _DYNAMIC_CAMERA_MOVES else 0)
        prev_dynamic_move = move
        shot["camera_move"] = normalize_camera_move(move)

        # --- ui_card (max 3 per episode) ---
        if ui_card_count < 3:
            card = _ui_card_for_beat(beat_role, scene_text, scene_src)
            if card:
                has_prop = bool(shot.get("hero_prop"))
                is_climax_receipt = beat_role == "planted_receipt"
                if not has_prop or is_climax_receipt:
                    shot["ui_card"] = normalize_ui_card(card)
                    if shot["ui_card"] is not None:
                        ui_card_count += 1

        # --- hero_prop (max 3 per episode) ---
        if hero_prop_count < 3:
            prop = _hero_prop_for_beat(beat_role, scene_text)
            if prop:
                has_card = bool(shot.get("ui_card"))
                is_climax_receipt = beat_role == "planted_receipt"
                if not has_card or is_climax_receipt:
                    shot["hero_prop"] = normalize_hero_prop(prop)
                    if shot["hero_prop"] is not None:
                        hero_prop_count += 1

        # --- stage_config ---
        stage = _stage_config_for_beat(beat_role, scene_text, shot)
        if stage:
            shot["stage_config"] = normalize_stage_config(stage)

    return blueprint


def _build_offline_blueprint(
    script: dict[str, Any],
    scenes: list[dict[str, Any]],
    scene_windows: list[dict[str, Any]],
    chosen_set: str,
    chosen_light: str,
    total_duration: float,
) -> dict[str, Any]:
    """Deterministic EpisodeBlueprint used when every LLM provider is unavailable.

    Builds one shot per scene (strict 1-to-1), keeps the speaking character in
    frame, uses only catalog ids, and includes a full cast so
    lint_and_repair_storyboard / validate_blueprint / enrich_cinematography can
    turn it into a complete Sprint 1-4 blueprint with zero cloud LLM calls.
    """
    title = str(script.get("title") or "Untitled Short").strip()
    base_set = chosen_set or "office_interior"
    if base_set not in ASSET_CATALOG["sets"]:
        base_set = "office_interior"

    script_cast = script.get("cast") if isinstance(script.get("cast"), list) else []
    cast: list[dict[str, Any]] = []
    seen_cast_ids: set[str] = set()
    for c in script_cast:
        if isinstance(c, dict) and c.get("id"):
            cid = str(c["id"]).strip().lower()
            if cid not in seen_cast_ids:
                cast.append(dict(c))
                seen_cast_ids.add(cid)
    # Guarantee the four core cast ids exist; speaker-locked shots depend on them.
    for member in DEFAULT_CONTRAST_CAST:
        if member["id"] not in seen_cast_ids:
            cast.append(dict(member))
            seen_cast_ids.add(member["id"])
    for spk in ("narrator", "rahul", "viraj"):
        if spk not in seen_cast_ids and any(
            str(s.get("speaker") or "").strip().lower() == spk for s in scenes if isinstance(s, dict)
        ):
            cast.append(
                {
                    "id": "narrator",
                    "name": "Rahul",
                    "role": "storyteller",
                    "outfit_style": "coat",
                    "outfit_color": "#D97706",
                    "accent_color": "#F8FAFC",
                    "hair_style": "short",
                    "hair_color": "#1c1917",
                    "hat": "short",
                    "accessories": ["glasses"],
                    "scale": 1.0,
                }
            )
            seen_cast_ids.add("narrator")

    shots: list[dict[str, Any]] = []
    for i, sc in enumerate(scenes):
        sc = sc if isinstance(sc, dict) else {}
        win = scene_windows[i] if i < len(scene_windows) and isinstance(scene_windows[i], dict) else {}
        speaker = str(sc.get("speaker") or "bunty").strip().lower()
        if speaker not in seen_cast_ids:
            speaker = "bunty"
        start_sec = float(win.get("start_sec") or 0.0)
        end_sec = float(win.get("end_sec") or start_sec + 5.0)
        beat_text = " ".join(str(sc.get(k) or "") for k in ("chapter", "voiceover", "prompt")).strip()
        is_street = bool(_STREET_CHAI_RE.search(beat_text))
        set_id = base_set if chosen_set else ("indian_street_view" if is_street else "office_interior")
        anchors = ASSET_CATALOG["sets"][set_id]["anchors"]
        shots.append(
            {
                "id": f"shot_{i + 1:02d}",
                "start_sec": start_sec,
                "end_sec": end_sec,
                "set_id": set_id,
                "light": chosen_light or ("golden" if set_id == "indian_street_view" else "day"),
                "camera_preset": _CAMERA_PRESET_ROTATION[i % len(_CAMERA_PRESET_ROTATION)],
                "actors": [
                    {
                        "cast_id": speaker,
                        "anchor": anchors[i % len(anchors)],
                        "expression": str(sc.get("expr") or "neutral").strip().lower(),
                        "action": str(sc.get("action") or "talk").strip().lower(),
                        "facing": "camera",
                    }
                ],
                "sfx": [],
                "flash_at_start": i == 1,  # white flash on shot 2 after the opening hook
                "impact_kick": False,
                "beat_note": str(sc.get("chapter") or ""),
                "chapter": str(sc.get("chapter") or ""),
                "voiceover": str(sc.get("voiceover") or ""),
            }
        )
    if not shots:
        shots.append(
            {
                "id": "shot_01",
                "start_sec": 0.0,
                "end_sec": max(6.0, float(total_duration or 60.0)),
                "set_id": base_set,
                "light": chosen_light or "day",
                "camera_preset": "establishing_wide",
                "actors": [
                    {
                        "cast_id": "bunty",
                        "anchor": ASSET_CATALOG["sets"][base_set]["anchors"][0],
                        "expression": "curious",
                        "action": "talk",
                        "facing": "camera",
                    }
                ],
                "sfx": [],
                "flash_at_start": False,
                "impact_kick": False,
                "beat_note": "",
                "chapter": "",
                "voiceover": "",
            }
        )

    return {
        "title": title,
        "set_id": base_set,
        "style": "roundfolk_3d",
        "director_score": dict(_OFFLINE_DIRECTOR_SCORE),
        "cast": cast,
        "shots": shots,
    }


def direct_episode(
    script: dict[str, Any],
    words: list[dict[str, Any]],
    total_duration: float,
    job_dir: Path,
    aspect: str = "9:16",
    fps: int = 30,
    skill_ids: list[str] | None = None,
    model_override: str = "",
    voiceovers: list[dict[str, Any]] | None = None,
    default_set: str = "",
    default_light: str = "",
    director_score: dict[str, str] | None = None,
) -> dict[str, Any]:
    scenes = script.get("scenes") or []
    title = str(script.get("title") or "Untitled Short").strip()
    chosen_set = str(default_set or "").strip()
    if chosen_set not in ASSET_CATALOG["sets"]:
        chosen_set = ""
    chosen_light = str(default_light or "").strip().lower()
    if chosen_light not in ASSET_CATALOG["lighting_presets"]:
        chosen_light = ""
    scene_windows = build_scene_windows(script, voiceovers=voiceovers, total_duration=total_duration)
    narration_summary = "\n".join(
        f"- Scene {i+1} [{scene_windows[i]['start_sec']:.2f}s–{scene_windows[i]['end_sec']:.2f}s, "
        f"speaker={scene_windows[i]['speaker']}, expr={scene_windows[i]['expr']}, "
        f"action={scene_windows[i]['action']}]: "
        f"{s.get('voiceover', '')} | Visual: {s.get('prompt', '')}"
        for i, s in enumerate(scenes)
    )
    indexed_words = " ".join(f"[{i}:{w['w']}@{w['s']}s]" for i, w in enumerate(words[:320]))

    catalog_summary = json.dumps(
        {
            "sets": {k: {"desc": v["desc"], "anchors": v["anchors"]} for k, v in ASSET_CATALOG["sets"].items()},
            "lighting_presets": ASSET_CATALOG["lighting_presets"],
            "expressions": ASSET_CATALOG["expressions"],
            "actions": ASSET_CATALOG["actions"],
            "camera_presets": ASSET_CATALOG["camera_presets"],
            "sfx_cues": ASSET_CATALOG["sfx_cues"],
            "props": get_available_props(),
        },
        indent=1,
    )

    skill_block = compose_layer_instructions(skill_ids or ["cartoon_3d_short"], layer="director")
    override_lines = []
    if chosen_set:
        override_anchors = ASSET_CATALOG["sets"][chosen_set]["anchors"]
        override_lines.append(
            f"- REQUIRED 3D SET OVERRIDE: Set top-level `set_id` to `{chosen_set}` and set EVERY shot's `set_id` to `{chosen_set}` using ONLY anchors from {override_anchors}."
        )
    if chosen_light:
        override_lines.append(
            f"- REQUIRED LIGHTING OVERRIDE: Set `light` to `{chosen_light}` on EVERY shot."
        )
    override_block = ("\nUSER OVERRIDES:\n" + "\n".join(override_lines) + "\n") if override_lines else ""

    prompt = f"""You are the Animation Director for a 3D Roundfolk (`roundfolk_3d`: sculpted 3D characters with unlit white sticker heads in a 3D world) vertical cartoon short (Three.js + Remotion, {fps}fps, {total_duration:.1f}s total).
Convert the script and word timeline into a strict JSON EpisodeBlueprint using ONLY sets, anchors, expressions, actions, camera presets, and SFX cues in the catalog.

Title: {title}
Total duration: {total_duration:.2f} seconds
{override_block}
ACTIVE SKILL DIRECTION RULES:
{skill_block}

SCRIPT BEATS:
{narration_summary}

WORD TIMELINE ([index:word@seconds]):
{indexed_words}

AVAILABLE 3D ENGINE CATALOG:
{catalog_summary}

MANDATORY DIRECTION RULES:
1. Create EXACTLY {len(scenes)} shots locked 1-to-1 to Scene 1..Scene {len(scenes)} using the exact `[start_sec–end_sec]` windows above covering 0.0s to {total_duration:.2f}s cleanly. Frame 0 (`shot_01`) MUST start immediately in a strong visual hook pose (no fade-in, `flash_at_start: false`).
2. Put a white flash (`flash_at_start: true`) on shot 2 right after the opening hook.
3. Vary camera presets (`establishing_wide` -> `medium_two_shot` -> `closeup_eyes` -> `tracking_side` -> `low_hero`) and use `impact_kick: true` on dramatic reveals.
4. Set `trigger_word_index` to the exact word index where each shot lands.
5. Include a `director_score` object with the 6 Animation Director cues (`light`, `texture`, `depth`, `motion`, `effects`, `sound`), each written as one crisp direction line tailored to this episode's look & audio.
6. Return ONLY ONE valid JSON object with keys: title, set_id, style ("roundfolk_3d"), director_score, cast, shots.

CAST RULES:
6. Define 2 to 4 DISTINCT cast members (never a single actor for the whole episode). Every cast member needs a different `outfit_color` so they are readable at a glance:
   - bunty = protagonist, outfit_color "#E05A36" (loud orange), hat "curly"
   - boss = authority figure, outfit_color "#2B4C7E" (navy), hat "bald"
   - coworker = side character, outfit_color "#2E8B57" (emerald), hat "bun"
   - narrator = storyteller (Rahul), outfit_color "#D97706" (amber), hat "short"
   Give each a short role string ("irresponsible employee", "strict manager", ...) and keep the same id across every shot.

PER-SHOT SET & LIGHTING VARIETY:
7. Vary `set_id` and `light` PER SHOT to match the scene location and mood (do NOT leave the whole episode on `office_interior` + `day` unless overridden above):
   - Office / desk / meeting / appraisal / cabin beats -> `set_id: "office_interior"`, `light: "day"` (anchors: `bunty_desk`, `boss_cabin`, `conference_table`, `cubicle_aisle`, `watercooler`, `whiteboard_front`).
   - Chai break / street / outside / Law reveal / Outro CTA beats -> `set_id: "indian_street_view"`, `light: "golden"` (anchors: `chai_stall`, `sidewalk_left`, `crosswalk_center`, `bus_stop`, `shopfront_right`, `alley_entrance`). When it is a Law reveal or CTA, stage `narrator` speaking to camera (`action: "point"` or `"talk"`, `facing: "camera"`).

STAGING RULES:
8. Move the story around the set: across the episode use AT LEAST 3 different anchors from the catalog. Never park one actor at the same anchor for more than 2 consecutive shots.
9. SPEAKER-TO-SCREEN ALIGNMENT: Preserve each Layer 1 scene's exact `speaker` and `expr`! When a scene's `speaker` is `boss`, `boss` MUST be on screen with `action: "talk"` and that scene's exact `expr` (never replace `boss` with `bunty`!). When `speaker` is `coworker`, `coworker` must be talking on screen with that scene's `expr`.
10. TWO-SHOT BANTER & 180-DEGREE CONTINUITY: When characters converse (e.g. `bunty` replies to `boss`, or `boss` scolds `bunty`), stage a `medium_two_shot` or `over_shoulder` with BOTH actors sharing the same primary anchor (`bunty` first / screen-left with `facing: "right"`, `boss` second / screen-right with `facing: "left"`). Never swap their left/right sides across cuts.

ACTING RULES:
11. NEVER default to `neutral` across the episode! Match expressive faces per beat (`shocked`/`worried` on betrayal/zero/problem, `proud`/`happy` on promotion/comeback/win, `smug` on boss smirk/joke, `angry` on scolding, `curious`/`determined` on hooks & Laws). Keep `deadpan` and `neutral` to at most twice total in the whole episode.
12. Give each actor a fitting `action` per beat (`talk`, `point`, `wave`, `shock`, `idle`, `sit`; use `walk` on walking/street beats and `point` on Law/CTA callouts) and keep `facing` consistent with screen direction (`"right"` for left actor, `"left"` for right actor, `"camera"` for solo narrator/monologue).

MOTION HUD BADGES (hud_badge):
13. Attach an optional `hud_badge` object on 2 to 4 high-impact beats (set `hud_badge: null` on normal beats) whenever the script mentions a percentage, money, timestamp, performance stat, risk, or Law/Rule number.
    - Numeric counter example: `{{"label": "REPORT GROWTH", "from": 0, "to": 40, "prefix": "+", "suffix": "%", "tone": "good"}}`
    - Money / risk example: `{{"label": "QUARTERLY BONUS", "from": 0, "to": 5, "prefix": "₹", "suffix": "L", "tone": "bad"}}`
    - Law / Timestamp callout example: `{{"label": "LAW #3", "value_text": "CONCEAL INTENTIONS", "tone": "gold"}}` or `{{"label": "TIME STAMP", "value_text": "09:02 AM", "tone": "info"}}`
    - Allowed `tone` values: `"good"`, `"bad"`, `"gold"`, `"info"`. Always ground `hud_badge` directly in that scene's text.

3D PROPS PLACEMENT (`props`):
14. Optionally include a `props` array (0 to 3 items max per shot from catalog `props`) to enrich the frame without clutter:
    - `indian_street_view` beats: e.g. `["scooter", "auto_rickshaw", "chai_cup"]`
    - `office_interior` beats: e.g. `["laptop", "coffee_mug", "stack_of_files"]` or `["briefcase"]`

SCRIPT BEAT STRUCTURE (6-BEAT CINEMATIC ARC):
14b. Every scene carries a `beat_role` from Layer 1: `sensory_cold_open`, `personal_cost`,
    `sparring`, `planted_receipt`, `payoff_law`, `closed_loop_cta`. Honor the arc:
    cold open hook -> personal stakes -> sparring dialogue rounds -> planted receipt
    turning point -> law/power twist payoff -> closed-loop callback CTA.

CINEMATOGRAPHY DIRECTIVES (Sprint 1-3, optional per shot):
14c. `camera_move`: one of `static`, `prop_pullback`, `ots_sparring`, `punch_in`,
    `parallax_track`, `iso_sweep`. Match beat role: `sensory_cold_open` -> `prop_pullback`,
    `sparring` -> `ots_sparring`, `planted_receipt` / shock twist -> `punch_in`,
    transitions/establishing -> `parallax_track` or `iso_sweep`, calm beats -> `static`.
14d. `ui_card`: max 3 per episode. `email` on email/offer/appraisal/letter beats,
    `chat` on message/WhatsApp/ping/text beats, `law` on Law N / principle payoff beats.
    Populate `title`, `badge`, `body` in concise Romanized Hinglish.
14e. `hero_prop`: max 3 per episode. `document_slab` on letter/contract/appraisal beats,
    `cash_tube` or `impact_blocks` on %/salary/money/hike beats, `smartphone` on phone/email/chat beats,
    `clock_pie` on seconds/hours/deadline/time beats. Do not overlap `ui_card` on the same shot
    unless it is a climax `planted_receipt` beat.
14f. `stage_config`: `metaphor_void` for `payoff_law` / psychology / abstract reveals,
    `reskinnable_room` (palette matched to office/courtroom/cafe/home/dark_thriller) for
    office/courtroom/cafe/home beats, `transit_strip` for commute/road/train beats,
    `iso_minimap` for city/overview beats.

SPEAKER-IN-FRAME, STACKING & CAMERA-VARIETY GUARDS (v2):
15. SPEAKER-IN-FRAME GUARD: The speaking character (that scene's exact `speaker`) MUST be present in that shot's `actors` AND framed by the camera. Never leave the speaker off-camera or behind a `closeup_eyes` aimed at another actor. If an actor list would miss the speaker, put the speaker in the active (lead) slot instead and use a `medium_two_shot` (two actors) or a medium framing (solo) that visibly includes them.
16. NO STACKED ACTORS / NAMETAGS: Never repeat the same character twice in one shot's `actors`, and never stack two actors on the same screen slot. Keep at least a clear horizontal gap between actor slots (use distinct anchors / left-right slots) so nametags never sit on the same head.
17. CAMERA VARIETY: Never use the exact same `camera_preset` on 3+ consecutive shots. Vary the middle shot (e.g. `establishing_wide` -> `medium_two_shot` -> `closeup_eyes` -> `tracking_side` -> `low_hero`).
18. 2D MODE (`deadlock_2d` / `Deadlock2DShort`): Keep exactly one shot per user beat (never merge, drop, or invent beats) and give every blank shot a concise `on_screen_text` headline of at most 6 words (a punchy hook or stat from that beat).
"""
    try:
        raw, model, provider, tokens = call_json_llm(
            layer="director",
            prompt=prompt,
            temperature=0.35,
            max_tokens=8192,
            model_override=model_override,
        )
    except LLMError as exc:
        # Zero-crash directing: a cloud LLM outage must never fail Layer 03 /
        # rendering. Fall back to the deterministic blueprint builder and let
        # the normal lint + validate + cinematography post-pass enrich it.
        log.warning("All LLM providers failed during directing (%s); falling back to deterministic blueprint", exc)
        raw = _build_offline_blueprint(script, scenes, scene_windows, chosen_set, chosen_light, total_duration)
        model, provider, tokens = "deterministic", "local", 0
    if isinstance(raw, dict):
        raw.setdefault("style", "roundfolk_3d")
        script_cast = script.get("cast") if isinstance(script.get("cast"), list) else []
        cast_name_map = {
            str(c.get("id") or "").strip().lower(): str(c.get("name") or "").strip()
            for c in script_cast
            if isinstance(c, dict) and c.get("id") and c.get("name")
        }
        if isinstance(raw.get("cast"), list) and cast_name_map:
            for c in raw["cast"]:
                if isinstance(c, dict) and not c.get("name"):
                    cid = str(c.get("id") or "").strip().lower()
                    if cid in cast_name_map:
                        c["name"] = cast_name_map[cid]
        if director_score:
            raw["director_score"] = normalize_director_score(director_score)
        _apply_director_variety(raw, scenes, scene_windows, chosen_set, chosen_light)
        lint_and_repair_storyboard(raw, scene_windows=scene_windows, script=script)
    blueprint = validate_blueprint(
        raw,
        total_duration=total_duration,
        words=words,
        aspect=aspect,
        fps=fps,
        scene_windows=scene_windows,
    )
    # Sprint 4: deterministic cinematography enrichment on every directed
    # episode (AI, offline/fallback, and re-directed pasted scripts).
    enrich_cinematography(blueprint, scenes)
    blueprint["_meta"] = {"model": model, "provider": provider, "tokens": tokens, "skills": skill_ids or []}

    (Path(job_dir) / "episode.json").write_text(json.dumps(blueprint, indent=2), encoding="utf-8")
    return blueprint


def patch_blueprint(
    blueprint: dict[str, Any],
    annotations: list[dict[str, Any]],
    words: list[dict[str, Any]] | None = None,
    notes: str = "",
    model_override: str = "",
) -> dict[str, Any]:
    """Apply pinned frame annotations to a rendered episode, patching ONLY the targeted shots.

    The LLM gets the current shot list plus the user's numbered pins (`frame`, `shot_id`, `note`,
    optional `x_pct`/`y_pct`) and must echo every shot back, changing just the affected ones.
    Timings are carried over from the existing blueprint, then `validate_blueprint` re-checks the
    whole episode (catalog ids, anchor dedupe, contiguous frames).
    """
    fps = int(blueprint.get("fps") or 30)
    total_frames = int(blueprint.get("total_frames") or 0)
    if not total_frames:
        raise ValueError("Blueprint has no total_frames; cannot re-render it.")
    total_duration = total_frames / max(1, fps)
    words = words or []

    # `a`/`b` are frame numbers; the schema works in seconds, so convert before validating.
    raw_shots = []
    for s in blueprint.get("shots") or []:
        raw_shots.append({
            **{k: v for k, v in s.items() if k not in ("a", "b")},
            "start_sec": round(float(s.get("a") or 0) / fps, 3),
            "end_sec": round(float(s.get("b") or total_frames) / fps, 3),
        })

    shot_span = {
        str(s.get("id")): (int(s.get("a") or 0), int(s.get("b") or total_frames))
        for s in blueprint.get("shots") or []
    }

    def _shot_for_annotation(a: dict[str, Any]) -> str:
        sid = str(a.get("shot_id") or "").strip()
        if sid in shot_span:
            return sid
        frame = int(a.get("frame") or round(float(a.get("time_sec") or 0) * fps))
        for name, (start, end) in shot_span.items():
            if start <= frame < end:
                return name
        return ""

    pin_lines = []
    for i, a in enumerate(annotations, start=1):
        sid = _shot_for_annotation(a)
        where = ""
        if a.get("x_pct") is not None and a.get("y_pct") is not None:
            where = f" at x={float(a['x_pct']) * 100:.0f}% y={float(a['y_pct']) * 100:.0f}% of frame"
        pin_lines.append(f"{i}. shot={sid or '?'}{where} :: {str(a.get('note') or '').strip()[:220]}")

    shots_dump = json.dumps(raw_shots, indent=1)[:14000]
    skill_block = compose_layer_instructions(["cartoon_3d_short"], layer="director")

    prompt = f"""You are the Animation Director doing a SURGICAL EDIT pass on an already-rendered episode.
The user reviewed the rendered frames and pinned notes. Apply ONLY the pinned notes; every other
shot must be echoed back byte-for-byte identical.

EPISODE: {blueprint.get("title") or "Untitled"} | {total_frames} frames @ {fps}fps ({total_duration:.2f}s)
SET: {blueprint.get("set_id")}

CAST (never add or remove cast members, never rename ids):
{json.dumps(blueprint.get("cast") or [], indent=1)}

USER PINS ON RENDERED FRAMES:
{chr(10).join(pin_lines) or "(no pins provided)"}

EXTRA NOTE FROM THE USER:
{notes.strip() or "(none)"}

CURRENT SHOTS (edit only the pinned ones):
{shots_dump}

ENGINE CATALOG (only these ids are valid):
{json.dumps({"expressions": ASSET_CATALOG["expressions"], "actions": ASSET_CATALOG["actions"], "camera_presets": ASSET_CATALOG["camera_presets"], "sfx_cues": ASSET_CATALOG["sfx_cues"], "anchors": {k: v["anchors"] for k, v in ASSET_CATALOG["sets"].items()}}, indent=1)}

DIRECTOR RULES:
{skill_block}

MANDATORY:
1. Return ALL shots in the original order with the SAME `id` and the SAME `start_sec`/`end_sec`.
2. Change only `camera_preset`, `actors` (anchor/expression/action/facing), `light`, `sfx`,
   `impact_kick`, `flash_at_start`, `dof_blur_px`, `camera_roll_deg`, `foreground_prop`, `beat_note`.
3. A pin like "move boss left" means pick a different anchor from that set's anchor list.
   "change expression to shocked" means set that actor's `expression` to `shocked`.
   "switch camera to closeup_eyes" means set that shot's `camera_preset`.
4. Never put two actors on one anchor in a shot; never reuse an anchor inside one shot.
5. Return ONLY one JSON object: {{"shots": [...]}}.
"""
    raw, model, provider, tokens = call_json_llm(
        layer="director",
        prompt=prompt,
        temperature=0.2,
        max_tokens=8192,
        model_override=model_override,
    )

    patched = raw.get("shots") if isinstance(raw, dict) else None
    if not isinstance(patched, list) or not patched:
        raise ValueError("The director model did not return a usable shot list.")

    by_id = {str(s.get("id")): s for s in raw_shots}
    merged: list[dict[str, Any]] = []
    for s in patched:
        if not isinstance(s, dict):
            continue
        sid = str(s.get("id") or "").strip()
        base = by_id.get(sid)
        if not base:
            continue
        fixed = {
            **base,
            **s,
            # Timing is the render contract: always keep the original anchors of the cut.
            "start_sec": base["start_sec"],
            "end_sec": base["end_sec"],
        }
        merged.append(fixed)
    if not merged:
        raise ValueError("None of the returned shots matched the existing shot ids.")

    # Keep any shot the model dropped, so the episode never loses coverage.
    seen = {str(s.get("id")) for s in merged}
    for s in raw_shots:
        if str(s.get("id")) not in seen:
            merged.append(s)
    merged.sort(key=lambda s: float(s.get("start_sec") or 0))

    new_bp = validate_blueprint(
        {
            "title": blueprint.get("title"),
            "set_id": blueprint.get("set_id"),
            "style": blueprint.get("style") or "roundfolk_3d",
            "cast": blueprint.get("cast"),
            "shots": merged,
        },
        total_duration=total_duration,
        words=words,
        aspect=str(blueprint.get("aspect") or "9:16"),
        fps=fps,
    )
    new_bp["_meta"] = {
        "model": model,
        "provider": provider,
        "tokens": tokens,
        "mode": "ai_edit_patch",
        "annotations": len(annotations),
    }
    return new_bp

