"""Layer 3A AI Shot Director: turns Script + words.json + Active Skills into a validated episode.json."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from ...core.llm import LLMError, call_json_llm
from ...layers.laws_of_power import get_law_title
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
    normalize_office_mood,
    normalize_shot_props,
    normalize_stage_config,
    normalize_ui_card,
    validate_blueprint,
)

# MP4: canonical ChupChaap narrator identity is KABIR. Every narrator-slot alias resolves to
# the same on-screen storyteller so Day 8 and all future episodes never show RAHUL on
# narrator / Law payoff / outro shots.
_NARRATOR_IDS = ("narrator", "viraj", "rahul", "kabir")
_NARRATOR_DISPLAY_NAME = "Kabir"


def _is_narrator_id(raw: Any) -> bool:
    return str(raw or "").strip().lower() in _NARRATOR_IDS


_STREET_CHAI_RE = re.compile(
    r"\b(chai|tapri|tea\s*stall|street|outside|outdoor|bahar|road|sidewalk|crosswalk|bus\s*stop|sunset|evening|break|walk(?:ing)?)\b",
    re.I,
)
# MP4: `share` alone is too greedy — Day 8 scripts are full of "screen-share" beats, which are
# story beats, not CTAs. Only a real share call-to-action ("share this / share karo") matches.
_LAW_CTA_RE = re.compile(
    r"\b(law\s*#?\d*|rule\s*#?\d*|golden\s*rule|moral|lesson|secret|outro|cta|subscribe|follow|comment|(?<!screen-)(?<!screen\s)share\s+(?:this|that|it|video|post|kar|karo|button)|save\s*this|part\s*2)\b",
    re.I,
)
_OFFICE_BEAT_RE = re.compile(
    r"\b(office|desk|cubicle|meeting|appraisal|cabin|boss|salary|bonus|laptop|presentation|conference|report|email|hr|team)\b",
    re.I,
)
# Ordered most-specific first. Hinglish keywords and punctuation are first-class cues so a
# "Rival company?!" beat reads shocked/panicked instead of holding a flat neutral face.
_EXPRESSION_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(warning|law\s*#?\d*|legal|notice|strict|deadline|conceal|intention)\b", re.I), "stern"),
    (re.compile(r"\b(good\s+boy|discount|40\s*%|5\s*%|hike|offer|deal|smirk|flex|easy|chuckle)\b", re.I), "confident"),
    (re.compile(r"\b(ghabra|panic|scared|bachao|help|darr|ruko|arey)\b", re.I), "panicked"),
    (re.compile(r"(\?|\brival\b|\bkab\b|\bkya\b|\bshock\b|\bbusted\b|unbeliev|wait\s+what|\bzero\b)", re.I), "shocked"),
    (re.compile(r"\b(promot|comeback|win|won|success|nailed|salary\s*hike|champion|respect|boom)\b", re.I), "proud"),
    (re.compile(r"\b(happy|relieved|finally|done|congrat|badhai|party)\b", re.I), "happy"),
    (re.compile(r"\b(sorry|shukriya|thank|please|humble|calm|composed)\b", re.I), "humble"),
    (re.compile(r"\b(smug|joke|laugh|haha|taunt|enjoy|chill|chai)\b", re.I), "smug"),
    (re.compile(r"\b(angry|furious|scold|shout|idiot|useless|yell|blast|mad)\b", re.I), "angry"),
    (re.compile(r"\b(worry|worried|tension|nervous|fear|risk|problem|fail|mistake|caught|trouble)\b", re.I), "worried"),
    (re.compile(r"\b(confus|kaise|why|huh|mystery|secret|clue|rule)\b", re.I), "skeptical"),
]
_FALLBACK_EXPRESSIONS = ("curious", "determined", "smug", "worried", "proud", "confident")

# Reaction cues shared by the speaker and listener inference passes.
_SHOCK_CUE_RE = re.compile(r"(\?|\brival\b|\bkab\b|\bruko\b|\barey\b|\bzero\b|\bshock)", re.I)
_SMUG_CUE_RE = re.compile(r"\b(good\s+boy|discount|40\s*%|5\s*%|hike|zero|offer|deal|smart)\b", re.I)
# Perspective contrast: a confident counter-offer/rival reveal flips the power dynamic to the
# lower-power speaker, so the authority listener is the one who gets caught off guard.
_RIVAL_TWIST_RE = re.compile(r"\brival\b|\b40\s*%|\bcounter[- ]?offer\b|\btwist\b|\bcompeting\b", re.I)
_CONDESCEND_RE = re.compile(r"\b(5\s*%|zero|no\s+hike|good\s+boy|discount|final\s+offer|take\s+it)\b", re.I)
_LOSE_CONTROL_EXPR = frozenset({"shocked", "panicked", "worried", "scared", "nervous", "angry"})
_SELF_ASSURED_EXPR = frozenset({"smug", "confident", "proud", "happy", "relieved", "determined"})


def _infer_beat_expression(text: str, speaker: str, idx: int) -> str:
    """Readable expression for the SPEAKER, inferred from the beat's spoken keywords."""
    low = str(text or "").lower()
    speaker = str(speaker or "").strip().lower()
    # "zero hike" flips by who says it: the boss hands it down smugly; Bunty takes it as a shock.
    if _SMUG_CUE_RE.search(low) and re.search(r"\b(zero|no\s+hike|5\s*%)\b", low):
        if speaker in ("boss", "manager") or re.search(r"\b(boss|sir|manager)\b", low):
            return "smug" if idx % 2 == 0 else "confident"
        return "shocked"
    for pat, expr in _EXPRESSION_RULES:
        if pat.search(low):
            return expr
    if speaker == "boss":
        return "smug" if idx % 2 == 0 else "stern"
    if _is_narrator_id(speaker):
        return "determined" if idx > 0 else "curious"
    return _FALLBACK_EXPRESSIONS[idx % len(_FALLBACK_EXPRESSIONS)]


def _infer_reaction_expression(
    text: str,
    listener: str,
    speaker_expr: str,
    idx: int,
    speaker: str = "",
) -> str:
    """Perspective-aware expression for the LISTENER in a two-shot (reaction shot).

    The listener reads THEIR OWN side of the power dynamic — never a mirror of the speaker's
    shock. ``speaker`` is optional so older 4-arg callers stay backward compatible.
    """
    low = str(text or "").lower()
    listener = str(listener or "").strip().lower()
    speaker = str(speaker or "").strip().lower()
    se = str(speaker_expr or "").strip().lower()
    authority_listener = listener in ("boss", "manager")
    authority_speaker = speaker in ("boss", "manager")

    # 1) Speaker losing control (shocked/panicked/angry — "Rival company?!", "Arey ruko Bunty!"):
    #    the listener who holds leverage stays calm/smug and NEVER mirrors the shock.
    if se in _LOSE_CONTROL_EXPR:
        return "smug" if authority_listener else "calm"

    # 2) Confident/smug twist or counter-offer from the lower-power side (Bunty's "0%, 40% hike
    #    rival offer"): the authority listener is caught off guard -> shocked / panicked.
    if _RIVAL_TWIST_RE.search(low) and se in _SELF_ASSURED_EXPR and not authority_speaker:
        return "panicked" if authority_listener and idx % 2 == 0 else "shocked"

    # 3) Condescending power move (Boss offering 5% / zero / "good boy"): the listener keeps a
    #    composed calm / skeptical / humble poker face, never a wide-eyed shocked reaction.
    if (_CONDESCEND_RE.search(low) or authority_speaker) and se in _SELF_ASSURED_EXPR:
        if authority_listener:
            return "skeptical"
        return "humble" if _CONDESCEND_RE.search(low) and idx % 2 == 0 else "calm"

    # Default: a distinct, power-aware reaction with no shock mirroring.
    if _SHOCK_CUE_RE.search(low):
        return "calm" if authority_listener else "curious"
    if _SMUG_CUE_RE.search(low):
        return "skeptical" if authority_listener else "confident"
    if se in ("stern", "serious"):
        return "skeptical" if authority_listener else "worried"
    if authority_listener:
        return "stern" if idx % 2 == 0 else "skeptical"
    return "curious"


def _shot_char_expressions(actors: list[dict[str, Any]]) -> dict[str, str]:
    """Per-character expression map for every visible actor in a shot (additive, backward
    compatible). The renderer resolves these FIRST, so each face matches its own perspective.
    """
    out: dict[str, str] = {}
    for act in actors or []:
        if not isinstance(act, dict):
            continue
        cid = str(act.get("cast_id") or "").strip().lower()
        expr = str(act.get("expression") or "").strip().lower()
        if cid and expr:
            out[cid] = expr
    return out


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
        is_law_cta = bool(_LAW_CTA_RE.search(beat_text)) or (is_last and _is_narrator_id(speaker))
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
        elif is_law_cta and _is_narrator_id(speaker):
            # MP4: Law payoff / closing CTA beats cut to Kabir on camera even off the street set.
            if actors and not any(_is_narrator_id(a.get("cast_id")) for a in actors if isinstance(a, dict)):
                for act in actors:
                    if isinstance(act, dict):
                        act["cast_id"] = "narrator"
                        act["facing"] = "camera"
                        break
            needs_narrator_in_cast = True
        elif _is_narrator_id(speaker) and not is_last:
            # MP4: omniscient Kabir narration — his third-person VO plays OVER the scene, so the
            # scene characters (bunty / boss / coworker) stay on-screen acting and emoting instead
            # of replacing every beat with Kabir. Kabir only appears on Law payoff / closing beats.
            if actors and all(_is_narrator_id(a.get("cast_id")) for a in actors if isinstance(a, dict)):
                if re.search(r"\bboss\b", beat_text, re.I) and not re.search(r"\bbunty\b", beat_text, re.I):
                    on_screen = "boss"
                elif re.search(r"\b(coworker|rohan)\b", beat_text, re.I) and not re.search(r"\b(bunty|boss)\b", beat_text, re.I):
                    on_screen = "coworker"
                else:
                    on_screen = "bunty"
                for act in actors:
                    if isinstance(act, dict):
                        act["cast_id"] = on_screen
                        break

        # Expressions: give the speaker a beat-matched face and the VISIBLE LISTENER a distinct
        # reaction face instead of leaving every non-lead actor neutral.
        speaker_expr = _infer_beat_expression(beat_text, speaker, i)
        speaker_ids = {
            str(act.get("cast_id") or "").strip().lower()
            for act in actors if isinstance(act, dict)
        }
        for ai, act in enumerate(actors):
            if not isinstance(act, dict):
                continue
            if act.get("anchor") not in valid_anchors:
                pool = street_anchors if target_set == "indian_street_view" else (office_anchors if target_set == "office_interior" else valid_anchors)
                act["anchor"] = pool[(i + ai) % len(pool)]
            cid = str(act.get("cast_id") or "").strip().lower()
            cur_expr = str(act.get("expression") or "neutral").strip().lower()
            if cur_expr not in ("", "neutral", "deadpan"):
                continue  # preserve an already-expressive director / LLM choice
            if cid == speaker or (speaker and speaker not in speaker_ids and ai == 0):
                act["expression"] = speaker_expr
            else:
                act["expression"] = _infer_reaction_expression(
                    beat_text, cid, speaker_expr, i, speaker=speaker
                )
        # Perspective map travels with the shot; schema.py preserves it through validation.
        sh["char_expressions"] = _shot_char_expressions(actors)

    if needs_narrator_in_cast:
        cast_list = raw.get("cast") if isinstance(raw.get("cast"), list) else []
        if not any(isinstance(c, dict) and _is_narrator_id(c.get("id")) for c in cast_list):
            cast_list.append({
                "id": "narrator",
                "name": _NARRATOR_DISPLAY_NAME,
                "role": "storyteller",
                # MP4.5: Kabir's signature wardrobe — charcoal hoodie, never Bunty-adjacent
                # amber/orange (roundfolk enforces the same signature at render time).
                "outfit_style": "hoodie",
                "outfit_color": "#23262F",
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
        is_law_cta = bool(_LAW_CTA_RE.search(beat_text)) or (is_last and _is_narrator_id(speaker))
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


def _card_clean(text: str) -> str:
    """Romanized-Hinglish cleanup for card text: no Devanagari runs, no dash glyphs."""
    out = _DEVANAGARI_RUN_RE.sub(" ", str(text or ""))
    out = _CARD_DASH_RE.sub(",", out)
    out = " ".join(out.split())
    out = re.sub(r"\s+([,.;:!?])", r"\1", out)
    out = re.sub(r"(?:,\s*){2,}", ", ", out)
    return out.strip(" ,;:-")


def _card_badge(scene: dict[str, Any] | None, fallback: str) -> str:
    """Short real tag for the card header: the speaking character, else the fallback."""
    if isinstance(scene, dict):
        speaker = str(scene.get("speaker") or scene.get("speaker_name") or "").strip()
        tag = re.sub(r"[^A-Za-z0-9 ]+", " ", speaker).strip().upper()
        if tag:
            return " ".join(tag.split())[:18]
    return fallback


# MP4: non-spoiler receipt headers. Hinglish/English filler words that never make a header.
_RECEIPT_HEADER_STOPWORDS = frozenset(
    """ne ka ki ke ko hai thi tha the ho hain hoon mein main maine par per aur bhi hi toh sir ji yeh yah
    woh kya kab kaise isse us uske iska apna apni apne tera tera aapka mujhe tumhe tum aap kar kiya kiye
    karna bola liya liye gaya gayi abhi ab tak bas only just very really a an the of and is it that this
    with for from was were are been be do does did have has had you your his her our their there here""".split()
)
# Punchy receipt nouns (priority order): the first one found leads the header.
_RECEIPT_KEYWORDS = (
    "offer", "hike", "appraisal", "salary", "bonus", "promotion", "deadline", "receipt", "email",
    "mail", "letter", "proof", "excel", "deck", "review", "increment", "notice", "client", "rival",
    "whatsapp", "chat", "cc", "hr", "timestamp", "shared", "drive",
)
_RECEIPT_HEADER_MAX_WORDS = 6

# MP4.6: production/engine jargon that must NEVER surface on an on-screen receipt card.
# Day 8 Shot 8 rendered "APPRAISAL: 40% 3D LETTER" because the scene's VISUAL prompt
# ("3D letter ... camera push-in") fed tokens into the header, and "3D" even qualified as
# a numeric "fact" in _receipt_facts. Receipt copy is spoken-text only, and engine terms
# are stripped from the card source before tokenization.
_RECEIPT_JARGON_TOKENS = frozenset(
    "3D 2D CGI CG HD FPS SFX VO REMOTION SHOT CAMERA SCENE".split()
)
_RECEIPT_JARGON_RE = re.compile(
    r"\b(?:CGI|CG|3D|2D|HD|FPS|SFX|VO|REMOTION|SHOT|CAMERA|SCENE)\b", re.I
)

# MP4.5: "40 percent" must format as "40%" — never as a bare "40" that later duplicates
# into "APPRAISAL: 40 40 LETTER" (Day 8 shipped exactly that: the voiceover and the scene
# text each carried "40 percent", and the bare number never picked up its "%" sign).
_PERCENT_WORDS = frozenset({"percent", "pct"})
_BARE_NUMBER_RE = re.compile(r"[+-]?\d+(?:\.\d+)?")


def _receipt_facts(tokens: list[str]) -> list[str]:
    """Numeric facts from receipt tokens: ``N`` + ``percent`` folds into ``N%``, and
    repeated numeric facts (same digits) collapse to one entry, preferring the ``%`` form."""
    out: list[str] = []
    seen: dict[str, int] = {}
    i = 0
    while i < len(tokens):
        token = tokens[i]
        # MP4.6: engine jargon is never a receipt fact — "3D" contains a digit and used to
        # sneak into headers as "APPRAISAL: 40% 3D LETTER" (Day 8 Shot 8).
        if token.strip(".:#'-").upper() in _RECEIPT_JARGON_TOKENS:
            i += 1
            continue
        if (
            _BARE_NUMBER_RE.fullmatch(token)
            and i + 1 < len(tokens)
            and tokens[i + 1].lower() in _PERCENT_WORDS
        ):
            token = f"{token}%"
            i += 1
        if re.search(r"\d", token) or "%" in token or "₹" in token:
            core = re.sub(r"[^0-9]", "", token)
            key = core or token.lower()
            if key in seen:
                prev = out[seen[key]]
                if "%" in token and "%" not in prev:
                    out[seen[key]] = token.upper()
            else:
                seen[key] = len(out)
                out.append(token.upper())
        i += 1
    return out


def _receipt_header(text: str, max_words: int = _RECEIPT_HEADER_MAX_WORDS) -> str:
    """Build a punchy <=6-word receipt header from a beat (e.g. ``OFFER: +40% HIKE RIVAL``).

    Extracts concrete facts (percentages, money, timestamps) and receipt nouns instead of
    pasting the full spoken dialogue, so the on-screen card never spoils the twist.
    """
    raw = _card_clean(str(text or ""))
    # MP4.6: strip engine jargon from the card source BEFORE tokenizing, so production
    # terms (3D/2D/CGI/CG/HD/FPS/SFX/VO/REMOTION/SHOT/CAMERA/SCENE) can never reach the
    # header — spoken "APPRAISAL: 40% LETTER" stays clean even if jargon rides along.
    raw = _RECEIPT_JARGON_RE.sub(" ", raw)
    low = raw.lower()
    tokens = re.findall(r"[A-Za-z0-9+%₹:.#'-]+", raw)
    facts = _receipt_facts(tokens)
    kws: list[str] = []
    for kw in _RECEIPT_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", low) and kw not in kws:
            kws.append(kw)
    out: list[str] = []
    if kws and facts:
        out.append(f"{kws[0].upper()}:")
        out.extend(f.upper() for f in facts[:2])
        for kw in kws[1:]:
            if len(out) >= max_words:
                break
            out.append(kw.upper())
    elif facts:
        out = [f.upper() for f in facts[:max_words]]
    else:
        content = [
            t for t in tokens
            if t.lower().strip("'-:.#") not in _RECEIPT_HEADER_STOPWORDS and re.search(r"[A-Za-z0-9]", t)
        ]
        out = [t.upper() for t in content[:max_words]]
    if not out:
        out = ["RECEIPT ON SCREEN"]
    return " ".join(out[:max_words])


# MP4.5: Law titles are proper nouns — "LAW #8 · MAKE OTHER PEOPLE COME TO YOU" must never
# be chopped to "LAW #8 · MAKE OTHER PEOPLE" mid-phrase. The cap covers the longest official
# title first clause in the 48-Laws catalog (Law 7 = 16 words including the prefix); a
# future longer title still trims at a word boundary and never ends on a dangling
# function word.
_LAW_HEADER_MAX_WORDS = 16
_LAW_DANGLING_TRAILERS = frozenset(
    "TO THE A AN OF IN ON AT BY FOR AND BUT OR IF AS IS ARE BE WITH FROM INTO YOUR THEIR HIS HER".split()
)


def _law_receipt_header(law_no: int | None, scene_text: str) -> str:
    """Law reveal header: ``LAW #8 · MAKE OTHER PEOPLE COME TO YOU`` — the full official
    title clause, capped only when a title exceeds the longest known Law."""
    if law_no is None:
        return _receipt_header(scene_text)
    title = get_law_title(law_no) or ""
    first_clause = re.split(r"[:;—-]", title)[0]
    words = re.findall(r"[A-Za-z0-9]+", first_clause)
    head = ["LAW", f"#{law_no}", "·"] + [w.upper() for w in words]
    if len(head) > _LAW_HEADER_MAX_WORDS:
        head = head[:_LAW_HEADER_MAX_WORDS]
        while len(head) > 4 and head[-1] in _LAW_DANGLING_TRAILERS:
            head = head[:-1]
    return " ".join(head)


def _ui_card_for_beat(
    beat_role: str,
    scene_text: str,
    scene: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Build a non-spoiler ui_card ONLY on real proof/receipt or Law reveal beats.

    MP4: cards used to fire on any beat mentioning email/chat keywords and paste the full
    spoken dialogue, spoiling the twist early. Now a card spawns ONLY on ``planted_receipt``
    (proof) or ``payoff_law`` (Law reveal) beats, and its copy is a short punchy <=6-word
    receipt header (e.g. ``OFFER: +40% HIKE RIVAL`` / ``LAW #8 · MAKE OTHER PEOPLE``)
    derived from the beat's concrete facts — never the full spoken line.

    MP4.6: header tokens come STRICTLY from the spoken voiceover/dialogue + clean chapter,
    never from visual/prompt/action descriptions, and engine jargon (3D/CGI/CAMERA/...) is
    filtered out so Day 8 Shot 8's "APPRAISAL: 40% 3D LETTER" can never ship again.
    """
    low = (scene_text or "").lower()
    is_receipt_beat = beat_role == "planted_receipt"
    is_law_beat = beat_role == "payoff_law"
    if not (is_receipt_beat or is_law_beat):
        return None
    # MP4.6: receipt copy is built STRICTLY from the scene's SPOKEN text (voiceover /
    # dialogue / narration) plus the clean chapter title — NEVER from the visual
    # prompt / image_prompt / action descriptions baked into ``scene_text``. Day 8 Shot 8
    # leaked "3D" from the visual description into the TopCard header
    # ("APPRAISAL: 40% 3D LETTER"); visual metadata must never reach the card.
    spoken_scene = scene if isinstance(scene, dict) else {}
    header_source = " ".join(
        str(part or "")
        for part in (
            spoken_scene.get("voiceover"),
            spoken_scene.get("dialogue"),
            spoken_scene.get("narration"),
            spoken_scene.get("chapter"),
        )
    ).strip()
    if is_law_beat:
        # The Law number is a story fact (badge/title), so spoken text is searched first
        # with the scene text kept only as a fallback for empty-voiceover beats.
        law_no_m = re.search(r"\blaw\s*(\d{1,2})\b", header_source.lower()) or re.search(
            r"\blaw\s*(\d{1,2})\b", low
        )
        law_no = int(law_no_m.group(1)) if law_no_m else None
        header = _law_receipt_header(law_no, header_source)
        return {
            "variant": "law",
            "title": header,
            "badge": f"LAW #{law_no}" if law_no else "LAW",
            "body": header,
        }
    if any(k in low for k in ("chat", "whatsapp", "ping", "text", "message")):
        return {
            "variant": "chat",
            "title": _receipt_header(header_source),
            "badge": _card_badge(scene, "NOW"),
            "body": _receipt_header(header_source),
        }
    return {
        "variant": "email",
        "title": _receipt_header(header_source),
        "badge": _card_badge(scene, "INBOX"),
        "body": _receipt_header(header_source),
    }


def _hero_prop_for_beat(beat_role: str, scene_text: str) -> dict[str, Any] | None:
    """Build a hero_prop for visual-cue beats (document, phone, time).

    MP4: auto-spawn is limited to the high-contrast trio (`smartphone`, `document_slab`,
    `clock_pie`). `cash_tube` and `impact_blocks` remain valid in schema.py (hand-authored
    blueprints may still use them) but the director never auto-spawns them — money beats are
    carried by the receipt ui_card instead.
    """
    low = (scene_text or "").lower()
    if any(k in low for k in _PROP_WORDS):
        return {"type": "document_slab", "title": "Appraisal Letter", "value": ""}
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

    # MP4.5: the closing Law/CTA outro (``closed_loop_cta``) belongs in the same clean dark
    # cyclorama as the Law payoff. Day 8 dropped it into the generic golden office room with
    # the street set's rickshaw/chai-stall props sticking in beside Kabir at 0:48-0:51.
    if (
        beat_role in ("payoff_law", "closed_loop_cta")
        or any(k in low for k in ("psychology", "abstract", "reveal", "twist", "principle"))
    ):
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

    MP4: ui_card spawns ONLY on real proof/receipt (``planted_receipt``) or Law
    reveal (``payoff_law``) beats with a punchy <=6-word receipt header (never the
    full spoken dialogue); hero_prop auto-spawn is limited to the high-contrast
    trio (smartphone / document_slab / clock_pie); office stage_config carries the
    episode ``office_mood`` (day/evening) without touching the locked palette tuple.

    All directives are normalized via schema.py (normalize_camera_move,
    normalize_ui_card, normalize_hero_prop, normalize_stage_config) so invalid
    values are safely dropped while valid ones survive validate_blueprint.
    """
    shots = blueprint.get("shots")
    if not isinstance(shots, list) or not shots:
        return blueprint

    scenes_work = list(scenes) if isinstance(scenes, list) else []
    infer_beat_roles(scenes_work)

    # MP3/MP4: office stage configs carry the episode Day/Evening dressing mood. The locked
    # 6-palette STAGE_PALETTES tuple stays untouched — mood is a separate stage_config field.
    office_mood = normalize_office_mood(blueprint.get("office_mood"))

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
            if str(stage.get("palette") or "") == "office":
                stage["mood"] = office_mood
            shot["stage_config"] = normalize_stage_config(stage)

        # --- expressions: speaker + visible listener reaction ---
        # This post-pass runs after schema validation, so it is the final word on the painted
        # faces. The speaker gets the beat-matched preset; every other on-screen actor gets a
        # distinct reaction preset so two-shots visibly emote to each other instead of holding
        # a flat neutral face (the renderer also forces non-speakers neutral unless we fix it).
        expr_actors = shot.get("actors") if isinstance(shot.get("actors"), list) else []
        speaker_id = str(
            (scene_src or {}).get("speaker") or shot.get("speaker") or ""
        ).strip().lower()
        dialogue = " ".join(
            str((scene_src or {}).get(k) or "")
            for k in ("voiceover", "dialogue", "chapter", "prompt")
        ).strip()
        if not dialogue:
            dialogue = str(shot.get("beat_note") or "")
        speaker_expr = _infer_beat_expression(dialogue, speaker_id, i)
        speaker_ids = {
            str(act.get("cast_id") or "").strip().lower()
            for act in expr_actors if isinstance(act, dict)
        }
        for ai, act in enumerate(expr_actors):
            if not isinstance(act, dict):
                continue
            cid = str(act.get("cast_id") or "").strip().lower()
            is_speaker = cid == speaker_id or (speaker_id not in speaker_ids and ai == 0)
            cur_expr = str(act.get("expression") or "neutral").strip().lower()
            if is_speaker:
                if cur_expr in ("", "neutral", "deadpan"):
                    act["expression"] = speaker_expr
            else:
                act["expression"] = _infer_reaction_expression(
                    dialogue, cid, speaker_expr, i, speaker=speaker_id
                )
        # Perspective map is the final word on painted faces: one entry per visible character,
        # resolved independently by the renderer, so listeners never mirror the speaker's shock.
        shot["char_expressions"] = _shot_char_expressions(expr_actors)
        # Keep scene_direction.character_poses in sync — computeShotSceneState applies those
        # over the actor expression, so a stale pose must never revert a freshly inferred face.
        sd = shot.get("scene_direction")
        if isinstance(sd, dict) and isinstance(sd.get("character_poses"), dict):
            for cid, pose in sd["character_poses"].items():
                if not isinstance(pose, dict):
                    continue
                act = next(
                    (a for a in expr_actors if isinstance(a, dict)
                     and str(a.get("cast_id") or "").strip().lower() == str(cid).strip().lower()),
                    None,
                )
                if act:
                    pose["expression"] = act["expression"]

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
    for spk in _NARRATOR_IDS:
        if spk not in seen_cast_ids and any(
            str(s.get("speaker") or "").strip().lower() == spk for s in scenes if isinstance(s, dict)
        ):
            cast.append(
                {
                    "id": "narrator",
                    "name": _NARRATOR_DISPLAY_NAME,
                    "role": "storyteller",
                    # MP4.5: Kabir's signature wardrobe — charcoal hoodie, never Bunty-adjacent
                    # amber/orange (roundfolk enforces the same signature at render time).
                    "outfit_style": "hoodie",
                    "outfit_color": "#23262F",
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
        raw_expr = str(sc.get("expr") or "neutral").strip().lower()
        beat_expr = raw_expr if raw_expr not in ("", "neutral", "deadpan") else _infer_beat_expression(beat_text, speaker, i)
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
                        "expression": beat_expr,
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
   - narrator = KABIR, the omniscient storyteller (name is ALWAYS "Kabir", never Rahul), outfit_color "#D97706" (amber), hat "short"
   Give each a short role string ("irresponsible employee", "strict manager", ...) and keep the same id across every shot.

PER-SHOT SET & LIGHTING VARIETY:
7. Vary `set_id` and `light` PER SHOT to match the scene location and mood (do NOT leave the whole episode on `office_interior` + `day` unless overridden above):
   - Office / desk / meeting / appraisal / cabin beats -> `set_id: "office_interior"`, `light: "day"` (anchors: `bunty_desk`, `boss_cabin`, `conference_table`, `cubicle_aisle`, `watercooler`, `whiteboard_front`).
   - Chai break / street / outside / Law reveal / Outro CTA beats -> `set_id: "indian_street_view"`, `light: "golden"` (anchors: `chai_stall`, `sidewalk_left`, `crosswalk_center`, `bus_stop`, `shopfront_right`, `alley_entrance`). When it is a Law reveal or CTA, stage `narrator` speaking to camera (`action: "point"` or `"talk"`, `facing: "camera"`).

STAGING RULES:
8. Move the story around the set: across the episode use AT LEAST 3 different anchors from the catalog. Never park one actor at the same anchor for more than 2 consecutive shots.
9. SPEAKER-TO-SCREEN ALIGNMENT: Preserve each Layer 1 scene's exact `speaker` and `expr`! When a scene's `speaker` is `boss`, `boss` MUST be on screen with `action: "talk"` and that scene's exact `expr` (never replace `boss` with `bunty`!). When `speaker` is `coworker`, `coworker` must be talking on screen with that scene's `expr`.
10. TWO-SHOT BANTER & 180-DEGREE CONTINUITY: When characters converse (e.g. `bunty` replies to `boss`, or `boss` scolds `bunty`), stage a `medium_two_shot` or `over_shoulder` with BOTH actors sharing the same primary anchor (`bunty` first / screen-left with `facing: "right"`, `boss` second / screen-right with `facing: "left"`). Never swap their left/right sides across cuts.
10b. OMNISCIENT KABIR NARRATION STAGING: Most scenes are narrated by KABIR (`speaker: "narrator"`) as a third-person omniscient voiceover OVER the scene. While Kabir's VO plays, keep the scene's characters (`bunty` / `boss` / `coworker`) ON SCREEN, acting and emoting per the beat (match their `expr` / `action`) — NEVER park Kabir on camera for every narration beat. Cut to Kabir solo on camera (`facing: "camera"`) ONLY on Law payoff (`payoff_law`) and closing CTA (`closed_loop_cta`) beats.

ACTING RULES:
11. NEVER default to `neutral` across the episode! Match expressive faces per beat (`shocked`/`panicked` on "Rival company?" / "kab?" / "arey ruko!" / zero-hike reveals, `smug`/`confident` when Boss offers 5% or Bunty drops the 40% rival offer / "good boy" / "discount", `angry`/`stern` on scolding / warnings / Law notices, `humble`/`calm`/`skeptical` on apologies and careful pushback, `happy`/`relieved` on wins, `curious`/`determined` on hooks & Laws). Keep `deadpan` and `neutral` to at most twice total in the whole episode.
11b. REACTIONS ARE PERSPECTIVE-AWARE & MANDATORY: in every two-shot set a DISTINCT `expression` on the LISTENER based on THEIR OWN power position, never a mirror of the speaker: (a) Speaker panicked/shocked/angry and losing control ("Rival company?!", "Arey ruko Bunty!") -> the leverage-holding listener stays `calm`/`smug`, NEVER `shocked`; (b) Speaker smug/condescending with authority (Boss offering 5% / zero / "good boy") -> listener keeps a composed `calm`/`skeptical`/`humble` poker face, NOT wide-eyed `shocked`; (c) Speaker confident/smug dropping a twist or counter-offer (Bunty: "0%, 40% hike rival offer") -> listener (Boss) reacts `shocked`/`panicked`. Optionally mirror the final per-character faces into `char_expressions` (an object mapping cast id -> expression preset, one entry per visible actor); the renderer treats it as the highest-priority face source. Never leave the non-speaking actor `neutral`.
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
14d. `ui_card`: max 3 per episode. NON-SPOILER RECEIPTS ONLY: spawn a card ONLY on real proof/receipt
    (`planted_receipt`) or Law reveal (`payoff_law`) beats — never on setup/sparring beats. `email` on
    proof beats anchored by an email/offer/letter/appraisal, `chat` on message/WhatsApp/ping beats,
    `law` on Law N / principle payoff beats. `title` and `body` MUST be a punchy receipt header of at
    most 6 words built from concrete facts (e.g. "OFFER: +40% HIKE RIVAL CO." or "LAW #8 MAKE OTHER
    PEOPLE") — NEVER paste the full spoken dialogue line (it spoils the twist). `badge` stays short
    ("INBOX", "NOW", "LAW #8").
14e. `hero_prop`: max 3 per episode. High-contrast trio ONLY: `document_slab` on letter/contract/
    appraisal beats, `smartphone` on phone/email/chat beats, `clock_pie` on seconds/hours/deadline/
    time beats. Do NOT use `cash_tube` or `impact_blocks` (they stay valid in the schema for
    hand-authored blueprints, but the director never auto-spawns them). Do not overlap `ui_card` on
    the same shot unless it is a climax `planted_receipt` beat.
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
        # MP4: canonical KABIR narrator identity — every narrator-slot cast member (narrator /
        # viraj / rahul / kabir) renders as KABIR, never RAHUL, on narrator & outro shots.
        if isinstance(raw.get("cast"), list):
            for c in raw["cast"]:
                if isinstance(c, dict) and _is_narrator_id(c.get("id")):
                    c["name"] = _NARRATOR_DISPLAY_NAME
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
2. Change only `camera_preset`, `actors` (anchor/expression/action/facing), `char_expressions`,
   `light`, `sfx`, `impact_kick`, `flash_at_start`, `dof_blur_px`, `camera_roll_deg`,
   `foreground_prop`, `beat_note`.
3. A pin like "move boss left" means pick a different anchor from that set's anchor list.
   "change expression to shocked" means set that actor's `expression` to `shocked` AND mirror it
   in `char_expressions` for that cast id. Keep one `char_expressions` entry per visible actor:
   listeners must reflect their own perspective (never mirror the speaker's shock).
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

