"""Gullak 2D director — turns an L1 script (+ optional words.json) into a
validated ``gullak_2d/v1`` blueprint JSON.

Usage (repo root)::

    $env:PYTHONUTF8="1"; uv run python lab/engines/gullak_2d/director.py \
        --script lab/morning_batch/<script>.json \
        --words lab/episodes/<...>/words.json \
        --out lab/morning_batch/<episode>_blueprint.json

    uv run python lab/engines/gullak_2d/director.py --validate <blueprint.json>

Design goals:
- Deterministic: identical inputs always produce the identical blueprint.
- Stdlib only: no extra Python dependencies.
- Spec-driven: all palettes, typography, camera presets, parallax depths, set
  keywords and overlay rules come from ``lab/style_bibles/gullak_2d_spec.json``.
- No local rendering: this module only writes/validates JSON.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
SPEC_REL_PATH = "lab/style_bibles/gullak_2d_spec.json"
SPEC_PATH = REPO_ROOT / SPEC_REL_PATH
SCHEMA_VERSION = "gullak_2d/v1"
ENGINE = "gullak_2d"

DEFAULT_FORBIDDEN_WORDS = ("3d", "cgi", "hd", "render", "engine", "prompt", "blueprint")
FORBIDDEN_TOP_CARD_RE = re.compile(r"\b(3d|cgi|hd|render|engine|prompt|blueprint)\b", re.IGNORECASE)

VALID_TOP_CARD_VARIANTS = ("horror", "law", "receipt", "nostalgia")
VALID_FACINGS = ("left", "right", "camera")
VALID_CAMERA_DIRECTIONS = (-1, 1)
VALID_FRAMING_PRESETS = ("wide_2shot", "closeup_left", "closeup_right", "closeup_center")
VALID_HAND_PROPS = (
    "appraisal_paper",
    "white_envelope",
    "offer_letter",
    "envelope",
    "paper",
    "chai_cup",
)


def _hand_prop_for(prop_name: str) -> str | None:
    """Map a prop name to a distinct pinned hand prop (checked most-specific first)."""
    p = str(prop_name or "").lower()
    if "offer" in p:
        return "offer_letter"
    if "appraisal" in p:
        return "appraisal_paper"
    if "envelope" in p or "lifafa" in p:
        return "white_envelope"
    if "chai" in p or "cup" in p or "tea" in p:
        return "chai_cup"
    if any(k in p for k in ("paper", "letter", "resignation")):
        return "paper"
    return None


def _infer_framing(actors: list[dict[str, Any]]) -> str:
    if len(actors) >= 2:
        return "wide_2shot"
    ax = float((actors[0].get("anchor") or {}).get("x", 0.5)) if actors else 0.5
    if ax < 0.42:
        return "closeup_left"
    if ax > 0.58:
        return "closeup_right"
    return "closeup_center"

# Set -> theme tag for the procedural planes in Stage.tsx.
_MID_TAG_BY_SET = {
    "deserted_classroom_night": "classroom",
    "chawl_corridor_night": "chawl",
    "terrace_night": "terrace",
    "office_evening": "office",
    "chai_stall_evening": "market",
    "balcony_evening": "chawl",
    "courtyard_morning": "courtyard",
}
_FAR_TAG_BY_SET = {
    "deserted_classroom_night": "school",
    "chawl_corridor_night": "chawl",
    "terrace_night": "skyline",
    "office_evening": "office",
    "chai_stall_evening": "mohalla",
    "balcony_evening": "mohalla",
    "courtyard_morning": "courtyard",
}
_FOREGROUND_TAG_BY_SET = {
    "deserted_classroom_night": "desk",
    "chawl_corridor_night": "railing",
    "terrace_night": "railing",
    "office_evening": "desk",
    "chai_stall_evening": "awning",
    "balcony_evening": "railing",
    "courtyard_morning": "railing",
}

_PROP_KEYWORDS = (
    ("white_envelope", ("white envelope", "envelope", "lifafa")),
    ("appraisal_paper", ("appraisal", "increment letter")),
    ("blackboard", ("blackboard", "chalk", "board")),
    ("bench", ("bench", "desk")),
    ("ceiling_fan", ("fan", "pankha")),
    ("tubelight", ("tubelight", "tube light", "lamp", "light")),
    ("ledger", ("ledger", "register", "report", "file", "files", "khata")),
    ("calendar", ("calendar", "taareekh", "date")),
    ("chai_glass", ("chai", "tea", "kettle", "cup")),
    ("phone", ("phone", "mobile", "smartphone")),
    ("water_tank", ("tank", "water")),
    ("door", ("door", "darwaza", "gate")),
)


class BlueprintValidationError(ValueError):
    """Raised when a generated blueprint violates the gullak_2d/v1 contract."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = list(errors)
        super().__init__("Invalid gullak_2d blueprint:\n" + "\n".join(f"- {e}" for e in self.errors))


# ---------------------------------------------------------------------------
# Spec helpers
# ---------------------------------------------------------------------------


def load_spec(path: str | Path | None = None) -> dict[str, Any]:
    """Load the Gullak 2D machine spec (palette, pacing, camera, parallax, overlays)."""
    spec_path = Path(path) if path else SPEC_PATH
    if not spec_path.is_file():
        raise FileNotFoundError(f"Gullak 2D spec not found: {spec_path}")
    return json.loads(spec_path.read_text(encoding="utf-8"))


def _forbidden_words() -> set[str]:
    return set(DEFAULT_FORBIDDEN_WORDS)


def _is_hex_color(value: Any) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?", value.strip()))


# ---------------------------------------------------------------------------
# Text / token helpers
# ---------------------------------------------------------------------------


def _strip_outer_punct(word: str) -> str:
    return re.sub(r"^[^\w\u0900-\u097F]+|[^\w\u0900-\u097F]+$", "", str(word or "").strip())


def _norm_token(word: str) -> str:
    return re.sub(r"[^a-z0-9\u0900-\u097f]", "", str(word or "").lower())


def _display_words(text: str) -> list[str]:
    out: list[str] = []
    for raw in str(text or "").split():
        w = _strip_outer_punct(raw)
        if w and _norm_token(w):
            out.append(w)
    return out


def _spoken_tokens(text: str) -> set[str]:
    return {_norm_token(w) for w in str(text or "").split() if _norm_token(w)}


def _strip_speaker_prefix(text: str, speaker: str) -> str:
    """Allow inputs written as 'Kabir: ...' while keeping inner colons intact."""
    m = re.match(r"^([A-Za-z][A-Za-z0-9 _-]{0,24})\s*:\s+(.+)$", text, flags=re.S)
    if not m:
        return text
    label = m.group(1).strip().lower()
    if label in {str(speaker or "").lower(), "kabir", "narrator"}:
        return m.group(2).strip()
    return text


def _slug_id(value: str) -> str:
    slug = re.sub(r"[^a-z0-9_]+", "_", str(value or "").lower()).strip("_")
    return slug or "actor"


def _receipt_has_forbidden(text: str) -> bool:
    return bool(FORBIDDEN_TOP_CARD_RE.search(str(text or "")))


def _auto_receipt(beat_text: str, max_words: int = 6) -> str:
    """Spoken-only receipt: first <=6 spoken words, minus any forbidden jargon."""
    forbidden = _forbidden_words()
    words: list[str] = []
    for raw in str(beat_text or "").split():
        clean = _strip_outer_punct(raw)
        token = _norm_token(clean)
        if not clean or not token or token in forbidden:
            continue
        words.append(clean)
        if len(words) >= max(1, max_words):
            break
    return " ".join(words)


def _receipt_is_valid(text: str, beat_text: str, max_words: int) -> bool:
    clean_words = str(text or "").split()
    if not clean_words or len(clean_words) > max(1, max_words):
        return False
    if _receipt_has_forbidden(text):
        return False
    spoken = _spoken_tokens(beat_text)
    tokens = [_norm_token(w) for w in clean_words]
    if any(not t for t in tokens):
        return False
    return all(t in spoken for t in tokens)


# ---------------------------------------------------------------------------
# Script normalization
# ---------------------------------------------------------------------------


def _normalize_beats(script: dict[str, Any]) -> list[dict[str, Any]]:
    raw = script.get("beats")
    if not raw:
        raw = script.get("lines")
    if not raw:
        raw = []
    if not isinstance(raw, list):
        raise ValueError("Script field 'beats' must be a list.")

    beats: list[dict[str, Any]] = []
    for item in raw:
        if isinstance(item, str):
            data: dict[str, Any] = {"speaker": "narrator", "text": item}
        elif isinstance(item, dict):
            data = dict(item)
        else:
            continue
        text = str(
            data.get("text") or data.get("line") or data.get("spoken") or data.get("content") or ""
        ).strip()
        if not text:
            continue
        speaker = str(data.get("speaker") or "narrator").strip() or "narrator"
        text = _strip_speaker_prefix(text, speaker)
        if not text:
            continue
        data["speaker"] = speaker
        data["text"] = text
        data["index"] = len(beats)
        beats.append(data)

    if not beats:
        raise ValueError("Script must contain at least one non-empty spoken beat.")
    return beats


def _normalize_input_words(words_raw: Any) -> list[dict[str, Any]]:
    if words_raw is None:
        return []
    if isinstance(words_raw, dict):
        words_raw = words_raw.get("words") or words_raw.get("items") or []
    if not isinstance(words_raw, list):
        raise ValueError("words.json must be a list of {w, s, e} objects.")

    out: list[dict[str, Any]] = []
    for item in words_raw:
        if not isinstance(item, dict):
            continue
        w = _strip_outer_punct(str(item.get("w") or item.get("word") or ""))
        if not w or not _norm_token(w):
            continue
        try:
            s = float(item.get("s", item.get("start", 0.0)))
            e = float(item.get("e", item.get("end", s)))
        except (TypeError, ValueError):
            continue
        if s < 0:
            s = 0.0
        if e < s:
            e = s
        entry: dict[str, Any] = {"w": w, "s": round(s, 3), "e": round(e, 3)}
        if item.get("speaker"):
            entry["speaker"] = str(item["speaker"])
        out.append(entry)

    out.sort(key=lambda w: (w["s"], w["e"]))
    return out


def resolve_variant(script: dict[str, Any], explicit: str | None, spec: dict[str, Any]) -> str:
    if explicit and explicit in spec["variants"]:
        return explicit
    for key in ("variant", "style"):
        cand = str(script.get(key) or "").strip()
        if cand in spec["variants"]:
            return cand
    hay = " ".join(
        str(script.get(k) or "") for k in ("style", "channel", "episode_id", "title")
    ).lower()
    if "deadlock" in hay or "horror" in hay:
        return "deadlock_gullak_horror"
    return "chupchaap_2d_film"


# ---------------------------------------------------------------------------
# Timing
# ---------------------------------------------------------------------------


def _allocate_word_times(words: list[str], start_sec: float, end_sec: float) -> list[tuple[str, float, float]]:
    if not words:
        return []
    duration = max(0.05, end_sec - start_sec)
    weights = [max(1.0, float(len(_norm_token(w))) + 1.5) for w in words]
    total_w = sum(weights)
    out: list[tuple[str, float, float]] = []
    cursor = start_sec
    for i, (word, weight) in enumerate(zip(words, weights)):
        w_dur = duration * (weight / total_w)
        s = cursor
        e = end_sec if i == len(words) - 1 else cursor + w_dur
        out.append((word, round(s, 3), round(e, 3)))
        cursor = e
    return out


def _ceil_frame(sec: float, fps: int) -> int:
    return int(math.ceil(max(0.0, sec) * fps - 1e-9))


def _compute_beat_timings(
    beats: list[dict[str, Any]],
    input_words: list[dict[str, Any]],
    pacing: dict[str, Any],
    fps: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    """Return (beat_timings, words, total_frames) with contiguous frame windows."""
    if input_words:
        counts = [max(1, len(_display_words(b["text"]))) for b in beats]
        total_counts = sum(counts)
        n_words = len(input_words)
        bounds = [0]
        acc = 0
        for c in counts:
            acc += c
            bounds.append(min(n_words, int(round(acc / total_counts * n_words))))
        bounds[-1] = n_words
        # Ensure monotonic boundaries.
        for i in range(1, len(bounds)):
            if bounds[i] < bounds[i - 1]:
                bounds[i] = bounds[i - 1]

        beat_times: list[dict[str, Any]] = []
        words: list[dict[str, Any]] = []
        prev_frame = 0
        for i, beat in enumerate(beats):
            a = prev_frame
            slice_start = bounds[i]
            slice_end = bounds[i + 1]
            sl = input_words[slice_start:slice_end]
            if sl:
                end_t = float(sl[-1]["e"])
            else:
                end_t = (a / fps) + counts[i] * 0.35
            b_frame = max(prev_frame + 1, _ceil_frame(end_t, fps))
            prev_frame = b_frame
            beat_times.append(
                {
                    "a": a,
                    "b": b_frame,
                    "start_sec": round(a / fps, 3),
                    "end_sec": round(b_frame / fps, 3),
                    "trigger_word_index": slice_start,
                    "word_start": slice_start,
                    "word_end": slice_end,
                }
            )
            for w in sl:
                entry = {
                    "w": w["w"],
                    "s": round(float(w["s"]), 3),
                    "e": round(float(w["e"]), 3),
                    "speaker": str(w.get("speaker") or beat["speaker"]),
                    "shot_index": i,
                }
                words.append(entry)
        total_frames = prev_frame
        # A script word can never sit beyond the composition duration.
        for w in words:
            if w["e"] > total_frames / fps + 1e-6:
                total_frames = max(total_frames, _ceil_frame(w["e"], fps))
        return beat_times, words, total_frames

    # No words.json yet: deterministic estimate from word counts + pacing shape.
    spw = float(pacing.get("estimate_sec_per_word", 0.4))
    gap = float(pacing.get("estimate_gap_sec", 0.18))
    shape = pacing.get("beat_duration_shape") or [1.0]
    raw_durations: list[float] = []
    for i, beat in enumerate(beats):
        wc = max(1, len(_display_words(beat["text"])))
        weight = float(shape[i % len(shape)]) if shape else 1.0
        raw_durations.append(max(0.8, wc * spw * weight + gap))

    total = sum(raw_durations)
    target = pacing.get("target_duration_sec") or [45, 60]
    lo, hi = float(target[0]), float(target[1])
    if total < lo and total > 0:
        factor = lo / total
        raw_durations = [d * factor for d in raw_durations]
    elif total > hi and total > 0:
        factor = hi / total
        raw_durations = [d * factor for d in raw_durations]

    beat_times = []
    words = []
    prev_frame = 0
    cursor = 0.0
    trigger = 0
    for i, (beat, dur) in enumerate(zip(beats, raw_durations)):
        cursor += dur
        b_frame = max(prev_frame + 1, int(round(cursor * fps)))
        a_frame = prev_frame
        prev_frame = b_frame
        start_sec = a_frame / fps
        end_sec = b_frame / fps
        tokens = _display_words(beat["text"])
        for w, s, e in _allocate_word_times(tokens, start_sec, end_sec):
            words.append(
                {
                    "w": w,
                    "s": s,
                    "e": e,
                    "speaker": beat["speaker"],
                    "shot_index": i,
                }
            )
        beat_times.append(
            {
                "a": a_frame,
                "b": b_frame,
                "start_sec": round(start_sec, 3),
                "end_sec": round(end_sec, 3),
                "trigger_word_index": trigger,
                "word_start": trigger,
                "word_end": trigger + len(tokens),
            }
        )
        trigger += len(tokens)
    return beat_times, words, prev_frame


# ---------------------------------------------------------------------------
# Cast
# ---------------------------------------------------------------------------


def _palette_choice(palette: dict[str, str], cast_id: str, keys: list[str]) -> str:
    candidates = [palette[k] for k in keys if isinstance(palette.get(k), str) and _is_hex_color(palette[k])]
    if not candidates:
        return palette.get("accent") or "#E4572E"
    idx = sum(ord(c) for c in cast_id) % len(candidates)
    return candidates[idx]


def _default_cast_member(
    cast_id: str,
    variant: str,
    variant_spec: dict[str, Any],
    role: str = "supporting",
    name: str | None = None,
) -> dict[str, Any]:
    palette = variant_spec["palette"]
    ink = palette.get("ink", "#15111C")
    is_narrator = role == "narrator" or cast_id in ("narrator", "kabir")
    if is_narrator:
        role = "narrator"
        if variant == "deadlock_gullak_horror":
            return {
                "id": cast_id,
                "name": name or "Kabir",
                "role": "narrator",
                "outfit_style": "hoodie",
                "outfit_color": palette.get("midnight_blue", "#2B3566"),
                "accent_color": palette.get("highlight", "#FFC857"),
                "hair_style": "messy",
                "hair_color": ink,
                "accessories": ["moustache"],
                "skin_color": palette.get("skin_ochre", "#D9954A"),
                "voice_id": "",
                "scale": 1.0,
            }
        return {
            "id": cast_id,
            "name": name or "Kabir",
            "role": "narrator",
            "outfit_style": "kurta",
            "outfit_color": palette.get("chai_orange", "#F08A3C"),
            "accent_color": palette.get("turmeric_gold", "#F2B33D"),
            "hair_style": "short",
            "hair_color": ink,
            "accessories": ["moustache"],
            "skin_color": palette.get("skin_warm", "#E3A35D"),
            "voice_id": "",
            "scale": 1.0,
        }

    outfit_color = _palette_choice(
        palette,
        cast_id,
        ["brick_red", "peacock_teal", "mehndi_green", "turmeric_gold", "sky_blue", "accent"],
    )
    return {
        "id": cast_id,
        "name": name or cast_id.replace("_", " ").title(),
        "role": role or "supporting",
        "outfit_style": "kurta" if variant == "chupchaap_2d_film" else "shirt",
        "outfit_color": outfit_color,
        "accent_color": palette.get("highlight", "#FFD166"),
        "hair_style": "short",
        "hair_color": ink,
        "accessories": [],
        "skin_color": palette.get("skin_warm", palette.get("skin_ochre", "#D9954A")),
        "voice_id": "",
        "scale": 1.0,
    }


def _normalize_cast(
    script: dict[str, Any],
    variant: str,
    variant_spec: dict[str, Any],
) -> list[dict[str, Any]]:
    cast: list[dict[str, Any]] = []
    seen: set[str] = set()
    raw = script.get("cast")
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            cid = _slug_id(str(item.get("id") or item.get("cast_id") or item.get("name") or "actor"))
            if cid in seen:
                continue
            role = str(item.get("role") or ("narrator" if cid in ("narrator", "kabir") else "supporting"))
            base = _default_cast_member(cid, variant, variant_spec, role=role, name=item.get("name"))
            for key in (
                "name",
                "role",
                "outfit_style",
                "outfit_color",
                "accent_color",
                "hair_style",
                "hair_color",
                "skin_color",
                "voice_id",
            ):
                if item.get(key) not in (None, ""):
                    base[key] = str(item[key])
            if isinstance(item.get("accessories"), list):
                base["accessories"] = [str(a) for a in item["accessories"]]
            if isinstance(item.get("scale"), (int, float)) and float(item["scale"]) > 0:
                base["scale"] = float(item["scale"])
            base["id"] = cid
            cast.append(base)
            seen.add(cid)
    return cast


# ---------------------------------------------------------------------------
# Set / camera / expression helpers
# ---------------------------------------------------------------------------


def _sets_for_variant(spec: dict[str, Any], variant: str) -> dict[str, Any]:
    return {
        sid: s for sid, s in spec.get("sets", {}).items() if s.get("variant") == variant
    }


def _choose_set(
    beat: dict[str, Any],
    variant: str,
    variant_spec: dict[str, Any],
    spec: dict[str, Any],
) -> str:
    candidate = str(beat.get("set_id") or "").strip()
    sets = _sets_for_variant(spec, variant)
    if candidate in sets:
        return candidate
    hay = f"{beat.get('text', '')} {beat.get('visual', '')}".lower()
    best_id = variant_spec.get("default_set") or next(iter(sets), "office_evening")
    best_score = 0
    for sid, s in sets.items():
        score = 0
        for kw in s.get("keywords", []):
            kwl = str(kw).strip().lower()
            if not kwl:
                continue
            # Word-boundary match so "steaming" never triggers "team".
            score += len(re.findall(r"(?<![a-z])" + re.escape(kwl) + r"(?![a-z])", hay))
        if score > best_score:
            best_score = score
            best_id = sid
    return best_id


def _choose_light(beat: dict[str, Any], set_spec: dict[str, Any], variant_spec: dict[str, Any]) -> str:
    presets = variant_spec.get("lighting", {}).get("presets", {})
    explicit = str(beat.get("light") or "").strip()
    if explicit in presets:
        return explicit
    candidate = str(set_spec.get("light") or variant_spec.get("lighting", {}).get("default") or "")
    if candidate in presets:
        return candidate
    return next(iter(presets), "sodium_lamp_night")


def _choose_camera_preset(
    beat: dict[str, Any],
    i: int,
    n: int,
    climax_idx: int,
    variant_spec: dict[str, Any],
    spec: dict[str, Any],
) -> str:
    presets = spec.get("camera_motion_presets", {})
    cycle = variant_spec.get("camera_cycle") or list(presets.keys()) or ["establishing_hold"]
    explicit = str(beat.get("camera_preset") or "").strip()
    if explicit in presets:
        return explicit
    preset = cycle[i % len(cycle)]
    if preset not in presets:
        preset = next(iter(presets), "establishing_hold")
    if i == 0:
        preset = variant_spec.get("open_camera", preset)
    if n > 1 and i == n - 1:
        preset = variant_spec.get("cta_camera", preset)
    elif n > 2 and i == climax_idx:
        preset = variant_spec.get("climax_camera", "slow_dread_push")
    return preset if preset in presets else next(iter(presets), "establishing_hold")


def _infer_expression(text: str, variant_spec: dict[str, Any], valid_exprs: set[str]) -> str | None:
    lower = str(text or "").lower()
    keywords = variant_spec.get("expression_keywords", {})
    best: str | None = None
    best_score = 0
    for expr, kws in keywords.items():
        if expr not in valid_exprs:
            continue
        score = 0
        for kw in kws or []:
            kwl = str(kw).strip().lower()
            if not kwl:
                continue
            pattern = r"(?<![a-z])" + re.escape(kwl) + r"(?![a-z])"
            score += len(re.findall(pattern, lower))
        if score > best_score:
            best_score = score
            best = expr
    return best


def _split_clauses(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"[.!?।;]+", str(text or "")) if p.strip()]


def _build_expression_sequence(
    beat: dict[str, Any],
    i: int,
    n: int,
    text: str,
    variant_spec: dict[str, Any],
    valid_exprs: set[str],
) -> list[dict[str, Any]]:
    default_exprs = variant_spec.get("default_expressions") or ["calm"]
    fallback = default_exprs[i % len(default_exprs)]
    if fallback not in valid_exprs:
        fallback = "calm"

    raw_seq = beat.get("expression_sequence")
    if isinstance(raw_seq, list) and raw_seq:
        seq: list[dict[str, Any]] = []
        for idx, item in enumerate(raw_seq):
            if isinstance(item, str):
                expr = item if item in valid_exprs else None
                at_pct = 0.0 if idx == 0 else round(min(0.9, idx / max(1, len(raw_seq))), 3)
            elif isinstance(item, dict):
                expr = str(item.get("expression") or "")
                if expr not in valid_exprs:
                    expr = None
                try:
                    at_pct = float(item.get("at_pct", 0.0))
                except (TypeError, ValueError):
                    at_pct = 0.0
            else:
                continue
            if expr is None:
                continue
            seq.append({"at_pct": round(max(0.0, min(1.0, at_pct)), 3), "expression": expr})
        if seq:
            seq.sort(key=lambda x: x["at_pct"])
            # Anchor the first expression at the start of the shot and drop
            # consecutive duplicates (e.g. 0.0 calm + 0.1 calm -> 0.0 calm).
            seq[0]["at_pct"] = 0.0
            deduped: list[dict[str, Any]] = []
            for item in seq:
                if deduped and deduped[-1]["expression"] == item["expression"]:
                    continue
                deduped.append(item)
            return deduped

    explicit = str(beat.get("expression") or "").strip()
    if explicit in valid_exprs:
        seq = [{"at_pct": 0.0, "expression": explicit}]
        end_expr = str(beat.get("expression_end") or "").strip()
        if end_expr in valid_exprs and end_expr != explicit:
            seq.append({"at_pct": 0.55, "expression": end_expr})
        return seq

    clauses = _split_clauses(text)
    if len(clauses) >= 2:
        start_expr = _infer_expression(clauses[0], variant_spec, valid_exprs) or fallback
        end_expr = _infer_expression(" ".join(clauses[1:]), variant_spec, valid_exprs)
        seq = [{"at_pct": 0.0, "expression": start_expr}]
        if end_expr and end_expr != start_expr:
            seq.append({"at_pct": 0.55, "expression": end_expr})
        return seq

    inferred = _infer_expression(text, variant_spec, valid_exprs) or fallback
    return [{"at_pct": 0.0, "expression": inferred}]


def _infer_props(text: str, visual: str) -> list[str]:
    hay = f"{text} {visual}".lower()
    props: list[str] = []
    for prop, keywords in _PROP_KEYWORDS:
        if any(kw in hay for kw in keywords) and prop not in props:
            props.append(prop)
        if len(props) >= 3:
            break
    return props


def _build_layers(
    set_id: str,
    set_spec: dict[str, Any],
    spec: dict[str, Any],
    variant: str,
    light: str,
) -> list[dict[str, Any]]:
    parallax = spec.get("parallax_depths", {})
    planes = parallax.get("planes", {})
    plane_order = set_spec.get("layers") or parallax.get("depth_ladder") or [
        "sky",
        "far_backdrop",
        "mid_architecture",
        "set_floor",
        "foreground_frame",
    ]
    sky_tag = "night"
    if variant == "chupchaap_2d_film":
        if "morning" in set_id or light == "morning_courtyard":
            sky_tag = "morning"
        elif set_id in ("chai_stall_evening", "balcony_evening") or light == "golden_hour_balcony":
            sky_tag = "sunset"
        else:
            sky_tag = "evening"

    layers: list[dict[str, Any]] = []
    for plane in plane_order:
        if plane not in planes:
            continue
        p = planes[plane]
        depth = float(p.get("depth", 0.3))
        drift_mult = float(p.get("drift_multiplier", 1.0))
        if plane == "sky":
            tag = sky_tag
        elif plane == "far_backdrop":
            tag = _FAR_TAG_BY_SET.get(set_id, "chawl")
        elif plane == "mid_architecture":
            tag = _MID_TAG_BY_SET.get(set_id, set_id)
        elif plane == "set_floor":
            tag = set_id
        elif plane == "foreground_frame":
            tag = _FOREGROUND_TAG_BY_SET.get(set_id, "railing")
        else:
            tag = set_id
        layer: dict[str, Any] = {
            "id": plane,
            "plane": plane,
            "asset": f"proc:{plane}:{tag}",
            "parallax_depth": round(depth, 3),
            "drift": round(18.0 * drift_mult, 2),
            "z": int(p.get("z", round(depth * 70))),
            "base_scale": float(p.get("base_scale", 1.0 + depth * 0.1)),
        }
        blur_px = float(p.get("blur_px", 0.0) or 0.0)
        if blur_px > 0:
            layer["blur_px"] = blur_px
        layers.append(layer)
    return layers


def _anchor_presets(aspect: str) -> list[tuple[float, float]]:
    if aspect == "16:9":
        return [(0.36, 0.88), (0.62, 0.88), (0.44, 0.88), (0.56, 0.88), (0.5, 0.88), (0.38, 0.88), (0.64, 0.88), (0.5, 0.88)]
    return [(0.5, 0.9), (0.45, 0.9), (0.55, 0.9), (0.48, 0.9), (0.52, 0.9), (0.46, 0.9), (0.54, 0.9), (0.5, 0.9)]


def _normalize_anchor(value: Any, fallback: tuple[float, float]) -> dict[str, float]:
    if isinstance(value, dict):
        try:
            x = float(value.get("x"))
            y = float(value.get("y"))
            if 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0:
                return {"x": round(x, 3), "y": round(y, 3)}
        except (TypeError, ValueError):
            pass
    return {"x": fallback[0], "y": fallback[1]}


# ---------------------------------------------------------------------------
# Blueprint build
# ---------------------------------------------------------------------------


def build_blueprint(
    script: dict[str, Any],
    words_raw: Any = None,
    *,
    variant: str | None = None,
    aspect: str | None = None,
    fps: int | None = None,
    title: str | None = None,
    episode_id: str | None = None,
    spec: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build and validate a deterministic gullak_2d/v1 blueprint."""
    spec = spec or load_spec()
    variant_resolved = resolve_variant(script, variant, spec)
    variant_spec = spec["variants"][variant_resolved]
    palette = variant_spec["palette"]
    pacing = spec["shot_pacing_curves"][variant_resolved]

    aspect_resolved = str(aspect or script.get("aspect") or variant_spec.get("default_aspect") or "9:16")
    if aspect_resolved not in spec.get("aspects", {}):
        raise ValueError(f"Unsupported aspect {aspect_resolved!r}; expected one of {list(spec.get('aspects', {}))}.")
    if aspect_resolved not in variant_spec.get("allowed_aspects", []):
        raise ValueError(
            f"Aspect {aspect_resolved!r} is not allowed for variant {variant_resolved!r} "
            f"(allowed: {variant_spec.get('allowed_aspects')})."
        )
    dims = spec["aspects"][aspect_resolved]

    fps_resolved = int(fps or script.get("fps") or spec.get("fps", 30))
    if fps_resolved <= 0:
        raise ValueError("fps must be positive.")

    beats = _normalize_beats(script)
    n = len(beats)
    input_words = _normalize_input_words(
        words_raw if words_raw is not None else script.get("words")
    )
    beat_times, words, total_frames = _compute_beat_timings(beats, input_words, pacing, fps_resolved)
    if total_frames <= 0:
        raise ValueError("Computed total_frames must be positive.")

    # --- Cast -------------------------------------------------------------
    cast = _normalize_cast(script, variant_resolved, variant_spec)
    cast_ids = {c["id"] for c in cast}

    def ensure_narrator() -> str:
        for c in cast:
            if c.get("role") == "narrator":
                return c["id"]
        for cid in ("narrator", "kabir"):
            if cid in cast_ids:
                return cid
        member = _default_cast_member("narrator", variant_resolved, variant_spec, role="narrator")
        cast.insert(0, member)
        cast_ids.add(member["id"])
        return member["id"]

    narrator_id = ensure_narrator()

    def resolve_cast_id(speaker: str) -> str:
        speaker_l = str(speaker or "narrator").strip().lower()
        if speaker_l in ("narrator", "kabir", "host", "viraj", "rahul"):
            return narrator_id
        cid = _slug_id(speaker_l)
        if cid not in cast_ids:
            cast.append(_default_cast_member(cid, variant_resolved, variant_spec, role="supporting"))
            cast_ids.add(cid)
        return cid

    # --- Overlay configs (variant defaults + aspect safe zones) -----------
    top_cfg = copy.deepcopy(variant_spec["top_card_config"])
    caption_cfg = copy.deepcopy(variant_spec["caption_config"])
    fx_cfg = copy.deepcopy(variant_spec["fx_config"])
    overlay_rules = spec.get("overlay_rules", {})
    safe_zones = overlay_rules.get("safe_zones", {}).get(aspect_resolved, {})
    if aspect_resolved == "16:9":
        top_cfg["topPct"] = safe_zones.get("top_card_top_pct", 7)
        caption_cfg["bottomPct"] = safe_zones.get("caption_bottom_pct", 12)
        top_cfg["fontSize"] = int(
            variant_spec.get("typography", {}).get("top_card_size_px_16x9", top_cfg.get("fontSize", 46))
        )
        caption_cfg["fontSize"] = int(
            variant_spec.get("typography", {}).get("caption_size_px_16x9", caption_cfg.get("fontSize", 46))
        )
    else:
        top_cfg["topPct"] = safe_zones.get("top_card_top_pct", top_cfg.get("topPct", 8))
        caption_cfg["bottomPct"] = safe_zones.get("caption_bottom_pct", caption_cfg.get("bottomPct", 18))
    top_cfg["maxWords"] = min(6, int(top_cfg.get("maxWords", 6)))
    caption_cfg["wordsPerLine"] = max(1, min(4, int(caption_cfg.get("wordsPerLine", 3))))
    max_top_words = int(top_cfg.get("maxWords", 6))

    # --- Receipts map -----------------------------------------------------
    receipts_map: dict[int, str] = {}
    raw_receipts = script.get("top_card_receipts")
    if isinstance(raw_receipts, list):
        for item in raw_receipts:
            if not isinstance(item, dict):
                continue
            try:
                bidx = int(item.get("beat_index"))
            except (TypeError, ValueError):
                continue
            text = item.get("text")
            if isinstance(text, str) and text.strip():
                receipts_map[bidx] = text
    elif isinstance(raw_receipts, dict):
        for k, v in raw_receipts.items():
            try:
                bidx = int(k)
            except (TypeError, ValueError):
                continue
            if isinstance(v, str) and v.strip():
                receipts_map[bidx] = v

    valid_exprs = set(spec.get("expression_rig", {}).keys())
    climax_ratio = float(pacing.get("climax_index_ratio", 0.78))
    climax_idx = max(0, min(n - 1, int(round((n - 1) * climax_ratio))))
    scheduled_cards = sorted({i for i in (0, 2, 4, 6, n - 1) if 0 <= i < n})
    anchors = _anchor_presets(aspect_resolved)
    char_depth = float(spec.get("parallax_depths", {}).get("planes", {}).get("characters", {}).get("depth", 0.66))
    default_top_variant = top_cfg.get("variant", "horror" if variant_resolved == "deadlock_gullak_horror" else "law")

    # --- Shots ------------------------------------------------------------
    shots: list[dict[str, Any]] = []
    camera_sequence: list[str] = []
    set_sequence: list[str] = []
    expr_sequence_meta: list[list[str]] = []
    top_card_sequence: list[str] = []

    for i, beat in enumerate(beats):
        bt = beat_times[i]
        text = beat["text"]
        visual = str(beat.get("visual") or "")
        set_id = _choose_set(beat, variant_resolved, variant_spec, spec)
        set_spec = spec.get("sets", {}).get(set_id, {})
        light = _choose_light(beat, set_spec, variant_spec)
        camera_preset = _choose_camera_preset(beat, i, n, climax_idx, variant_spec, spec)
        camera_sequence.append(camera_preset)
        set_sequence.append(set_id)

        raw_dir = beat.get("camera_direction", 1 if i % 2 == 0 else -1)
        try:
            direction = int(raw_dir)
        except (TypeError, ValueError):
            direction = 1 if i % 2 == 0 else -1
        if direction not in VALID_CAMERA_DIRECTIONS:
            direction = 1 if direction >= 0 else -1
        try:
            intensity = float(beat.get("camera_intensity", 1.0))
        except (TypeError, ValueError):
            intensity = 1.0
        intensity = max(0.25, min(2.0, intensity))

        layers = _build_layers(set_id, set_spec, spec, variant_resolved, light)

        expr_seq = _build_expression_sequence(beat, i, n, text, variant_spec, valid_exprs)
        primary_expr = expr_seq[0]["expression"]
        expr_sequence_meta.append([s["expression"] for s in expr_seq])

        # Actors
        raw_actors = beat.get("actors")
        actors: list[dict[str, Any]] = []
        if isinstance(raw_actors, list) and raw_actors:
            for aidx, item in enumerate(raw_actors):
                if not isinstance(item, dict):
                    continue
                cid_raw = str(item.get("cast_id") or item.get("speaker") or beat["speaker"] or "narrator")
                cid = resolve_cast_id(cid_raw)
                expr = str(item.get("expression") or (primary_expr if aidx == 0 else "calm"))
                if expr not in valid_exprs:
                    expr = primary_expr if aidx == 0 else "calm"
                facing = str(item.get("facing") or "camera")
                if facing not in VALID_FACINGS:
                    facing = "camera"
                anchor = _normalize_anchor(item.get("anchor"), anchors[min(aidx, len(anchors) - 1)])
                try:
                    act_scale = float(item.get("scale", 1.0))
                except (TypeError, ValueError):
                    act_scale = 1.0
                actors.append(
                    {
                        "cast_id": cid,
                        "expression": expr,
                        "action": str(item.get("action") or "talk"),
                        "facing": facing,
                        "anchor": anchor,
                        "layer_depth": round(float(item.get("layer_depth", char_depth)), 3),
                        "talk": bool(item.get("talk", aidx == 0)),
                        "scale": round(max(0.4, min(2.0, act_scale)), 3),
                    }
                )
        if not actors:
            cid = resolve_cast_id(beat["speaker"])
            facing = str(beat.get("facing") or "camera")
            if facing not in VALID_FACINGS:
                facing = "camera"
            anchor = _normalize_anchor(beat.get("anchor"), anchors[i % len(anchors)])
            try:
                act_scale = float(beat.get("scale", 1.0))
            except (TypeError, ValueError):
                act_scale = 1.0
            actors.append(
                {
                    "cast_id": cid,
                    "expression": primary_expr,
                    "action": str(beat.get("action") or "talk"),
                    "facing": facing,
                    "anchor": anchor,
                    "layer_depth": round(float(beat.get("layer_depth", char_depth)), 3),
                    "talk": bool(beat.get("talk", True)),
                    "scale": round(max(0.4, min(2.0, act_scale)), 3),
                }
            )

        # Explicit per-actor look_at / hand_prop passthrough (raw actors or beat-level).
        if isinstance(raw_actors, list):
            for aidx, item in enumerate(raw_actors[: len(actors)]):
                if not isinstance(item, dict):
                    continue
                if isinstance(item.get("look_at"), str) and item["look_at"].strip():
                    actors[aidx]["look_at"] = str(item["look_at"]).strip()
                if isinstance(item.get("hand_prop"), str) and item["hand_prop"].strip():
                    actors[aidx]["hand_prop"] = str(item["hand_prop"]).strip()
                # Explicit per-actor prop (preferred spelling) wins over shot.props.
                explicit_prop = item.get("prop") or item.get("hand_prop")
                if isinstance(explicit_prop, str) and explicit_prop.strip():
                    actors[aidx]["prop"] = str(explicit_prop).strip()
                    actors[aidx]["hand_prop"] = str(explicit_prop).strip()
        if len(actors) == 1 and not isinstance(raw_actors, list):
            if isinstance(beat.get("look_at"), str) and beat["look_at"].strip():
                actors[0]["look_at"] = str(beat["look_at"]).strip()
            if isinstance(beat.get("hand_prop"), str) and beat["hand_prop"].strip():
                actors[0]["hand_prop"] = str(beat["hand_prop"]).strip()
            beat_prop = beat.get("prop") or beat.get("hand_prop")
            if isinstance(beat_prop, str) and beat_prop.strip():
                actors[0]["prop"] = str(beat_prop).strip()
                actors[0]["hand_prop"] = str(beat_prop).strip()

        # Top card (strictly spoken-only receipt)
        card: dict[str, Any] | None = None
        candidate_text = ""
        candidate_highlight = ""
        candidate_variant = str(default_top_variant)
        candidate_variant = candidate_variant if candidate_variant in VALID_TOP_CARD_VARIANTS else "horror"
        explicit_off = False

        if "top_card" in beat:
            raw_card = beat.get("top_card")
            if raw_card in (None, False, ""):
                explicit_off = True
            elif isinstance(raw_card, str):
                candidate_text = raw_card
            elif isinstance(raw_card, dict):
                candidate_text = str(raw_card.get("text") or "")
                candidate_highlight = str(raw_card.get("highlight") or "")
                rv = str(raw_card.get("variant") or "")
                if rv in VALID_TOP_CARD_VARIANTS:
                    candidate_variant = rv
        elif i in receipts_map:
            candidate_text = receipts_map[i]

        if explicit_off:
            card = None
        else:
            schedule_auto = candidate_text == "" and i in scheduled_cards
            if candidate_text == "" and not schedule_auto:
                card = None
            else:
                if candidate_text:
                    if not _receipt_is_valid(candidate_text, text, max_top_words):
                        candidate_text = _auto_receipt(text, max_top_words)
                elif schedule_auto:
                    candidate_text = _auto_receipt(text, max_top_words)
                if candidate_text and _receipt_is_valid(candidate_text, text, max_top_words):
                    card = {"text": candidate_text, "variant": candidate_variant}
                    if candidate_highlight and not _receipt_has_forbidden(candidate_highlight):
                        card["highlight"] = candidate_highlight
                else:
                    card = None

        if card:
            top_card_sequence.append(str(i))

        # Per-shot FX
        beat_fx = beat.get("fx") if isinstance(beat.get("fx"), dict) else {}
        is_horror = variant_resolved == "deadlock_gullak_horror"
        flash_at_start = bool(
            beat_fx.get(
                "flash_at_start",
                bool(fx_cfg.get("flashOnCuts")) and (i == 0 or camera_preset == "whip_cut"),
            )
        )
        impact_kick = bool(
            beat_fx.get(
                "impact_kick",
                bool(fx_cfg.get("impactShake"))
                and (primary_expr in ("shocked", "angry") or camera_preset == "whip_cut"),
            )
        )
        zoom_punch = bool(
            beat_fx.get(
                "zoom_punch",
                bool(fx_cfg.get("zoomPunch"))
                and (i == 0 or i == climax_idx or camera_preset == "whip_cut"),
            )
        )
        rain = bool(beat_fx.get("rain", beat.get("rain", bool(fx_cfg.get("rain")))))
        fog = bool(beat_fx.get("fog", beat.get("fog", bool(fx_cfg.get("fog")) or is_horror)))

        props = beat.get("props")
        if isinstance(props, list):
            prop_list = [str(p) for p in props if str(p).strip()][:3]
        else:
            prop_list = _infer_props(text, visual)

        # Auto gaze: duo actors look at each other; solo looks at camera.
        for aidx, actor in enumerate(actors):
            if not actor.get("look_at"):
                if len(actors) >= 2:
                    other = actors[1 - aidx] if len(actors) == 2 else actors[(aidx + 1) % len(actors)]
                    actor["look_at"] = str(other.get("cast_id") or "camera")
                else:
                    actor["look_at"] = "camera"
        # Auto hand prop: first actor holds the hero shot prop when mappable
        # (explicit per-actor prop/hand_prop above always wins).
        if actors and not actors[0].get("hand_prop"):
            for prop_name in prop_list:
                hp = _hand_prop_for(prop_name)
                if hp:
                    actors[0]["hand_prop"] = hp
                    actors[0]["prop"] = hp
                    break

        # Framing preset: explicit beat field / camera_preset alias / inferred.
        framing_candidates = [
            beat.get("framing_preset"),
            beat.get("framing"),
            beat.get("camera_framing"),
            beat.get("camera_preset"),
        ]
        framing_preset = next(
            (str(c) for c in framing_candidates if isinstance(c, str) and c in VALID_FRAMING_PRESETS),
            None,
        ) or _infer_framing(actors)

        # Optional painted 2D background plate (procedural planes are fallback).
        background_image = beat.get("background_image") or beat.get("backgroundImage")
        background_image = (
            str(background_image).strip()
            if isinstance(background_image, str) and background_image.strip()
            else None
        )

        shot: dict[str, Any] = {
            "id": f"shot_{i + 1:02d}",
            "index": i,
            "a": int(bt["a"]),
            "b": int(bt["b"]),
            "start_sec": float(bt["start_sec"]),
            "end_sec": float(bt["end_sec"]),
            "trigger_word_index": int(bt["trigger_word_index"]),
            "set_id": set_id,
            "light": light,
            "camera_preset": camera_preset,
            "camera": {
                "preset": camera_preset,
                "direction": direction,
                "intensity": round(intensity, 3),
            },
            "framing_preset": framing_preset,
            "layers": layers,
            "actors": actors,
            "props": prop_list,
            "expression_sequence": expr_seq,
            "top_card": card,
            "fx": {
                "flash_at_start": flash_at_start,
                "impact_kick": impact_kick,
                "zoom_punch": zoom_punch,
                "rain": rain,
                "fog": fog,
            },
            "beat_text": text,
        }
        if beat.get("on_screen_text"):
            shot["on_screen_text"] = str(beat["on_screen_text"])
        if background_image:
            shot["background_image"] = background_image
        shots.append(shot)

    duration_sec = round(total_frames / fps_resolved, 3)

    director_score = {
        "light": f"{light} on {set_id} (sodium/warm key vs indigo shadow)",
        "texture": "Thick ink outline + paper grain + chalk/plaster wear",
        "depth": "Multi-plane cutout parallax (sky 0.06 → foreground 0.88)",
        "motion": " → ".join(camera_sequence),
        "effects": " / ".join(k for k, v in fx_cfg.items() if v) or "clean frame",
        "sound": "Room-tone bed + soft pulse per cut (voice-first mix)",
    }

    blueprint: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "engine": ENGINE,
        "title": str(title or script.get("title") or "Gullak 2D Episode"),
        "variant": variant_resolved,
        "channel": "deadlock"
        if variant_resolved == "deadlock_gullak_horror"
        else str(script.get("channel") or "chupchaap"),
        "visual_style": variant_resolved,
        "visual_render_mode": "2d_gullak",
        "aspect": aspect_resolved,
        "width": int(dims["width"]),
        "height": int(dims["height"]),
        "fps": fps_resolved,
        "total_frames": int(total_frames),
        "duration_sec": duration_sec,
        "cast": cast,
        "shots": shots,
        "topCardConfig": top_cfg,
        "captionConfig": caption_cfg,
        "fxConfig": fx_cfg,
        "words": words,
        "director_score": director_score,
        "meta": {
            "episode_id": str(episode_id or script.get("episode_id") or ""),
            "hook_type": str((script.get("meta") or {}).get("hook_type") or ""),
            "director_version": "gullak_2d_director/v1",
            "spec_path": SPEC_REL_PATH,
            "pacing": {
                "micro_beat_interval_sec": pacing.get("micro_beat_interval_sec"),
                "hook_window_sec": pacing.get("hook_window_sec"),
                "beat_duration_shape": pacing.get("beat_duration_shape"),
                "average_shot_sec": round(duration_sec / max(1, n), 3),
                "climax_index": climax_idx,
                "target_duration_sec": pacing.get("target_duration_sec"),
                "timing_source": "words.json" if input_words else "estimated",
            },
            "camera_sequence": camera_sequence,
            "set_sequence": set_sequence,
            "expression_sequence": expr_sequence_meta,
            "top_card_sequence": top_card_sequence,
            "word_count": len(words),
        },
    }

    errors = validate_blueprint(blueprint, spec)
    if errors:
        raise BlueprintValidationError(errors)
    blueprint["meta"]["validation"] = {
        "valid": True,
        "errors": [],
        "checked_by": "gullak_2d_director/v1",
    }
    return blueprint


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def validate_blueprint(bp: dict[str, Any], spec: dict[str, Any] | None = None) -> list[str]:
    """Validate a gullak_2d/v1 blueprint dict. Returns a list of error strings."""
    spec = spec or load_spec()
    errors: list[str] = []

    if not isinstance(bp, dict):
        return ["Blueprint must be a JSON object."]

    def err(msg: str) -> None:
        errors.append(msg)

    if bp.get("schema_version") != SCHEMA_VERSION:
        err(f"schema_version must be {SCHEMA_VERSION!r}, got {bp.get('schema_version')!r}")
    if bp.get("engine") != ENGINE:
        err(f"engine must be {ENGINE!r}, got {bp.get('engine')!r}")
    if not isinstance(bp.get("title"), str) or not bp.get("title", "").strip():
        err("title must be a non-empty string")

    variant = bp.get("variant")
    variants = spec.get("variants", {})
    if variant not in variants:
        err(f"variant {variant!r} not in spec variants {list(variants)}")
        variant_spec: dict[str, Any] = {}
    else:
        variant_spec = variants[variant]

    aspect = bp.get("aspect")
    aspects = spec.get("aspects", {})
    if aspect not in aspects:
        err(f"aspect {aspect!r} not supported; expected one of {list(aspects)}")
    elif variant_spec:
        allowed = variant_spec.get("allowed_aspects", [])
        if aspect not in allowed:
            err(f"aspect {aspect!r} not allowed for variant {variant!r} (allowed: {allowed})")
        dims = aspects[aspect]
        if bp.get("width") != dims.get("width") or bp.get("height") != dims.get("height"):
            err(
                f"width/height must be {dims.get('width')}x{dims.get('height')} for aspect {aspect}; "
                f"got {bp.get('width')}x{bp.get('height')}"
            )

    fps = bp.get("fps")
    if not isinstance(fps, (int, float)) or fps <= 0:
        err("fps must be a positive number")
        fps = 30
    fps = int(fps)
    total_frames = bp.get("total_frames")
    if not isinstance(total_frames, int) or total_frames <= 0:
        err("total_frames must be a positive integer")
        total_frames = 0
    duration_sec = bp.get("duration_sec")
    if not isinstance(duration_sec, (int, float)):
        err("duration_sec must be a number")
    elif total_frames > 0 and abs(float(duration_sec) - total_frames / fps) > 0.06:
        err(
            f"duration_sec {duration_sec} does not match total_frames/fps "
            f"({round(total_frames / fps, 3)})"
        )

    # Cast
    cast = bp.get("cast")
    cast_ids: set[str] = set()
    if not isinstance(cast, list) or not cast:
        err("cast must be a non-empty list")
        cast = []
    for i, member in enumerate(cast):
        if not isinstance(member, dict):
            err(f"cast[{i}] must be an object")
            continue
        cid = member.get("id")
        if not isinstance(cid, str) or not cid.strip():
            err(f"cast[{i}].id must be a non-empty string")
        elif cid in cast_ids:
            err(f"duplicate cast id {cid!r}")
        else:
            cast_ids.add(cid)
        for key in ("role", "outfit_style", "outfit_color", "hair_style", "hair_color"):
            if not isinstance(member.get(key), str) or not member.get(key, "").strip():
                err(f"cast[{i}].{key} must be a non-empty string")
        for key in ("outfit_color", "hair_color", "accent_color", "skin_color"):
            if key in member and member[key] not in (None, "") and not _is_hex_color(member[key]):
                err(f"cast[{i}].{key} must be a hex color, got {member[key]!r}")
        if not isinstance(member.get("accessories", []), list):
            err(f"cast[{i}].accessories must be a list")
        if not isinstance(member.get("scale", 1.0), (int, float)) or member.get("scale", 1.0) <= 0:
            err(f"cast[{i}].scale must be a positive number")

    # Overlay configs
    top_cfg = bp.get("topCardConfig")
    max_top_words = 6
    if not isinstance(top_cfg, dict):
        err("topCardConfig must be an object")
        top_cfg = {}
    else:
        max_top_words = int(top_cfg.get("maxWords", 6)) if isinstance(top_cfg.get("maxWords", 6), (int, float)) else 6
        if max_top_words < 1 or max_top_words > 6:
            err(f"topCardConfig.maxWords must be between 1 and 6, got {max_top_words}")
        if top_cfg.get("position") not in ("top", "center", "bottom"):
            err(f"topCardConfig.position invalid: {top_cfg.get('position')!r}")
        if top_cfg.get("variant") not in VALID_TOP_CARD_VARIANTS:
            err(f"topCardConfig.variant invalid: {top_cfg.get('variant')!r}")
        if not isinstance(top_cfg.get("enabled"), bool):
            err("topCardConfig.enabled must be a boolean")
        if not isinstance(top_cfg.get("fontFamily"), str) or not top_cfg.get("fontFamily", "").strip():
            err("topCardConfig.fontFamily must be a non-empty string")
        if not isinstance(top_cfg.get("fontSize"), (int, float)) or top_cfg.get("fontSize", 0) < 12:
            err("topCardConfig.fontSize must be >= 12")
        for key in ("accent", "backgroundColor", "textColor", "borderColor"):
            if not isinstance(top_cfg.get(key), str) or not top_cfg.get(key, "").strip():
                err(f"topCardConfig.{key} must be a non-empty string")

    caption_cfg = bp.get("captionConfig")
    if not isinstance(caption_cfg, dict):
        err("captionConfig must be an object")
    else:
        if not isinstance(caption_cfg.get("enabled"), bool):
            err("captionConfig.enabled must be a boolean")
        if caption_cfg.get("position") not in ("bottom", "middle", "top"):
            err(f"captionConfig.position invalid: {caption_cfg.get('position')!r}")
        if caption_cfg.get("style") not in ("pill", "bold", "karaoke", "minimal"):
            err(f"captionConfig.style invalid: {caption_cfg.get('style')!r}")
        if not isinstance(caption_cfg.get("fontSize"), (int, float)) or caption_cfg.get("fontSize", 0) < 12:
            err("captionConfig.fontSize must be >= 12")
        wpl = caption_cfg.get("wordsPerLine")
        if not isinstance(wpl, int) or wpl < 1 or wpl > 4:
            err(f"captionConfig.wordsPerLine must be an integer 1..4, got {wpl!r}")
        if not isinstance(caption_cfg.get("outlineWidth"), (int, float)) or caption_cfg.get("outlineWidth", -1) < 0:
            err("captionConfig.outlineWidth must be >= 0")
        if not isinstance(caption_cfg.get("fontFamily"), str) or not caption_cfg.get("fontFamily", "").strip():
            err("captionConfig.fontFamily must be a non-empty string")
        if not isinstance(caption_cfg.get("highlightColor"), str) or not caption_cfg.get("highlightColor", "").strip():
            err("captionConfig.highlightColor must be a non-empty string")
        bpct = caption_cfg.get("bottomPct")
        if not isinstance(bpct, (int, float)) or not (0 <= bpct <= 50):
            err(f"captionConfig.bottomPct must be 0..50, got {bpct!r}")

    fx_cfg = bp.get("fxConfig")
    fx_keys = ("vignette", "filmGrain", "zoomPunch", "flashOnCuts", "impactShake", "dustMotes", "rain", "fog")
    if not isinstance(fx_cfg, dict):
        err("fxConfig must be an object")
    else:
        for key in fx_keys:
            if not isinstance(fx_cfg.get(key), bool):
                err(f"fxConfig.{key} must be a boolean")

    # Shots
    shots = bp.get("shots")
    shot_ranges: list[tuple[int, int]] = []
    if not isinstance(shots, list) or not shots:
        err("shots must be a non-empty list")
        shots = []
    camera_presets = set(spec.get("camera_motion_presets", {}).keys())
    expr_rig = set(spec.get("expression_rig", {}).keys())
    parallax_planes = spec.get("parallax_depths", {}).get("planes", {})
    sets = spec.get("sets", {})
    light_presets = set(variant_spec.get("lighting", {}).get("presets", {}).keys()) if variant_spec else set()
    prev_b = 0
    prev_trigger = 0
    for i, shot in enumerate(shots):
        if not isinstance(shot, dict):
            err(f"shots[{i}] must be an object")
            continue
        sid = shot.get("id")
        if not isinstance(sid, str) or not sid.strip():
            err(f"shots[{i}].id must be a non-empty string")
        if shot.get("index") != i:
            err(f"shots[{i}].index must equal {i}, got {shot.get('index')!r}")
        a, b = shot.get("a"), shot.get("b")
        if not isinstance(a, int) or not isinstance(b, int):
            err(f"shots[{i}] a/b must be integers")
            continue
        if b <= a:
            err(f"shots[{i}] must satisfy b > a (got a={a}, b={b})")
        if a != prev_b:
            err(f"shots[{i}] is not contiguous: a={a} but previous b={prev_b}")
        if total_frames and b > total_frames:
            err(f"shots[{i}].b={b} exceeds total_frames={total_frames}")
        for key, expected in (("start_sec", a / fps), ("end_sec", b / fps)):
            val = shot.get(key)
            if not isinstance(val, (int, float)) or abs(float(val) - expected) > 0.02:
                err(f"shots[{i}].{key} must be ~{round(expected, 3)}, got {val!r}")
        prev_b = b
        shot_ranges.append((a, b))

        twi = shot.get("trigger_word_index", 0)
        if not isinstance(twi, int) or twi < 0:
            err(f"shots[{i}].trigger_word_index must be a non-negative integer")
        elif twi < prev_trigger:
            err(f"shots[{i}].trigger_word_index decreased ({twi} < {prev_trigger})")
        else:
            prev_trigger = twi

        set_id = shot.get("set_id")
        if set_id not in sets:
            err(f"shots[{i}].set_id {set_id!r} not in spec sets")
        elif sets[set_id].get("variant") != variant:
            err(f"shots[{i}].set_id {set_id!r} belongs to variant {sets[set_id].get('variant')!r}")
        light_name = shot.get("light")
        if light_presets and light_name not in light_presets:
            err(f"shots[{i}].light {light_name!r} not in variant lighting presets")

        preset = shot.get("camera_preset")
        if preset not in camera_presets:
            err(f"shots[{i}].camera_preset {preset!r} not in camera_motion_presets")
        camera = shot.get("camera")
        if camera is not None:
            if not isinstance(camera, dict):
                err(f"shots[{i}].camera must be an object")
            else:
                if camera.get("preset") != preset:
                    err(f"shots[{i}].camera.preset must match camera_preset {preset!r}")
                if "direction" in camera and camera["direction"] not in VALID_CAMERA_DIRECTIONS:
                    err(f"shots[{i}].camera.direction must be -1 or 1")
                if "intensity" in camera and (
                    not isinstance(camera["intensity"], (int, float)) or camera["intensity"] <= 0
                ):
                    err(f"shots[{i}].camera.intensity must be a positive number")

        framing_preset = shot.get("framing_preset")
        if framing_preset is not None and framing_preset not in VALID_FRAMING_PRESETS:
            err(f"shots[{i}].framing_preset {framing_preset!r} invalid; expected one of {list(VALID_FRAMING_PRESETS)}")
        framing_alias = shot.get("framing")
        if framing_alias is not None and framing_alias not in VALID_FRAMING_PRESETS:
            err(f"shots[{i}].framing {framing_alias!r} invalid; expected one of {list(VALID_FRAMING_PRESETS)}")
        for bg_key in ("background_image", "backgroundImage"):
            bg_val = shot.get(bg_key)
            if bg_val is not None and (not isinstance(bg_val, str) or not bg_val.strip()):
                err(f"shots[{i}].{bg_key} must be a non-empty string")

        layers = shot.get("layers")
        if not isinstance(layers, list) or not layers:
            err(f"shots[{i}].layers must be a non-empty list")
        else:
            prev_depth: float | None = None
            for li, layer in enumerate(layers):
                if not isinstance(layer, dict):
                    err(f"shots[{i}].layers[{li}] must be an object")
                    continue
                if not isinstance(layer.get("asset"), str) or not layer.get("asset", "").strip():
                    err(f"shots[{i}].layers[{li}].asset must be a non-empty string")
                depth = layer.get("parallax_depth")
                if not isinstance(depth, (int, float)) or not (0 <= float(depth) <= 1):
                    err(f"shots[{i}].layers[{li}].parallax_depth must be 0..1, got {depth!r}")
                    continue
                plane = layer.get("plane")
                if plane is not None and plane not in parallax_planes:
                    err(f"shots[{i}].layers[{li}].plane {plane!r} not in parallax_depths.planes")
                if prev_depth is not None:
                    if float(depth) < prev_depth - 1e-9:
                        err(
                            f"shots[{i}].layers depth must increase back-to-front "
                            f"(layer {li} depth {depth} < previous {prev_depth})"
                        )
                    elif abs(float(depth) - prev_depth) <= 1e-9 and plane != "overlay":
                        err(
                            f"shots[{i}].layers depth must strictly increase back-to-front "
                            f"(layer {li} repeats depth {depth})"
                        )
                prev_depth = float(depth)

        actors = shot.get("actors")
        if not isinstance(actors, list) or not actors:
            err(f"shots[{i}].actors must be a non-empty list")
        else:
            for ai, actor in enumerate(actors):
                if not isinstance(actor, dict):
                    err(f"shots[{i}].actors[{ai}] must be an object")
                    continue
                if actor.get("cast_id") not in cast_ids:
                    err(f"shots[{i}].actors[{ai}].cast_id {actor.get('cast_id')!r} not in cast")
                if actor.get("expression") not in expr_rig:
                    err(f"shots[{i}].actors[{ai}].expression {actor.get('expression')!r} invalid")
                if actor.get("facing") not in VALID_FACINGS:
                    err(f"shots[{i}].actors[{ai}].facing {actor.get('facing')!r} invalid")
                anchor = actor.get("anchor")
                if not isinstance(anchor, dict):
                    err(f"shots[{i}].actors[{ai}].anchor must be an object")
                else:
                    ax, ay = anchor.get("x"), anchor.get("y")
                    if not isinstance(ax, (int, float)) or not (0 <= ax <= 1):
                        err(f"shots[{i}].actors[{ai}].anchor.x must be 0..1")
                    if not isinstance(ay, (int, float)) or not (0 <= ay <= 1):
                        err(f"shots[{i}].actors[{ai}].anchor.y must be 0..1")
                if "layer_depth" in actor and (
                    not isinstance(actor["layer_depth"], (int, float))
                    or not (0 <= actor["layer_depth"] <= 1)
                ):
                    err(f"shots[{i}].actors[{ai}].layer_depth must be 0..1")
                if "scale" in actor and (
                    not isinstance(actor["scale"], (int, float)) or actor["scale"] <= 0
                ):
                    err(f"shots[{i}].actors[{ai}].scale must be positive")
                if "look_at" in actor and (
                    not isinstance(actor["look_at"], str) or not actor["look_at"].strip()
                ):
                    err(f"shots[{i}].actors[{ai}].look_at must be a non-empty string")
                if "hand_prop" in actor and (
                    not isinstance(actor["hand_prop"], str) or not actor["hand_prop"].strip()
                ):
                    err(f"shots[{i}].actors[{ai}].hand_prop must be a non-empty string")
                if "prop" in actor and (
                    not isinstance(actor["prop"], str) or not actor["prop"].strip()
                ):
                    err(f"shots[{i}].actors[{ai}].prop must be a non-empty string")

        seq = shot.get("expression_sequence")
        if not isinstance(seq, list) or not seq:
            err(f"shots[{i}].expression_sequence must be a non-empty list")
        else:
            prev_pct = -1.0
            for si, beat_e in enumerate(seq):
                if not isinstance(beat_e, dict):
                    err(f"shots[{i}].expression_sequence[{si}] must be an object")
                    continue
                if beat_e.get("expression") not in expr_rig:
                    err(
                        f"shots[{i}].expression_sequence[{si}].expression "
                        f"{beat_e.get('expression')!r} invalid"
                    )
                pct = beat_e.get("at_pct")
                if not isinstance(pct, (int, float)) or not (0 <= float(pct) <= 1):
                    err(f"shots[{i}].expression_sequence[{si}].at_pct must be 0..1")
                    continue
                if si == 0 and abs(float(pct)) > 1e-9:
                    err(f"shots[{i}].expression_sequence must start at at_pct=0")
                if float(pct) < prev_pct - 1e-9:
                    err(f"shots[{i}].expression_sequence must be sorted by at_pct")
                prev_pct = float(pct)

        beat_text = shot.get("beat_text", "")
        if not isinstance(beat_text, str):
            err(f"shots[{i}].beat_text must be a string")
            beat_text = ""

        card = shot.get("top_card")
        if card is not None:
            if not isinstance(card, dict):
                err(f"shots[{i}].top_card must be an object or null")
            else:
                card_text = card.get("text")
                if not isinstance(card_text, str) or not card_text.strip():
                    err(f"shots[{i}].top_card.text must be a non-empty string")
                else:
                    word_count = len(card_text.split())
                    if word_count > max_top_words:
                        err(
                            f"shots[{i}].top_card.text has {word_count} words; "
                            f"max is {max_top_words}"
                        )
                    if _receipt_has_forbidden(card_text):
                        err(
                            f"shots[{i}].top_card.text contains forbidden engine/visual jargon: "
                            f"{card_text!r}"
                        )
                    if card.get("editorial") is True:
                        # Explicit editorial label (e.g. an English TopCard over Hinglish VO).
                        # Keeps word-cap + jargon checks, skips spoken-token receipt check.
                        pass
                    elif not beat_text.strip():
                        err(
                            f"shots[{i}].top_card requires beat_text to verify spoken-only receipt"
                        )
                    else:
                        spoken = _spoken_tokens(beat_text)
                        missing = [
                            tok for tok in (_norm_token(w) for w in card_text.split()) if tok not in spoken
                        ]
                        if missing:
                            err(
                                f"shots[{i}].top_card.text must use spoken words only; "
                                f"missing from beat_text: {missing}"
                            )
                if "variant" in card and card["variant"] not in VALID_TOP_CARD_VARIANTS:
                    err(f"shots[{i}].top_card.variant invalid: {card['variant']!r}")
                if "highlight" in card and _receipt_has_forbidden(str(card["highlight"])):
                    err(f"shots[{i}].top_card.highlight contains forbidden jargon")

        on_screen = shot.get("on_screen_text")
        if on_screen is not None:
            if not isinstance(on_screen, str):
                err(f"shots[{i}].on_screen_text must be a string")
            elif _receipt_has_forbidden(on_screen):
                err(f"shots[{i}].on_screen_text contains forbidden jargon")

        fx = shot.get("fx")
        if fx is not None and not isinstance(fx, dict):
            err(f"shots[{i}].fx must be an object")

    if total_frames and shots and isinstance(shots[-1], dict):
        last_b = shots[-1].get("b")
        if isinstance(last_b, int) and last_b != total_frames:
            err(f"last shot b={last_b} must equal total_frames={total_frames}")

    # Words
    words = bp.get("words")
    if not isinstance(words, list):
        err("words must be a list")
    else:
        prev_s = -1.0
        for wi, w in enumerate(words):
            if not isinstance(w, dict):
                err(f"words[{wi}] must be an object")
                continue
            if not isinstance(w.get("w"), str) or not w.get("w", "").strip():
                err(f"words[{wi}].w must be a non-empty string")
            s, e = w.get("s"), w.get("e")
            if not isinstance(s, (int, float)) or not isinstance(e, (int, float)):
                err(f"words[{wi}] s/e must be numbers")
                continue
            if s < 0:
                err(f"words[{wi}].s must be >= 0")
            if e < s:
                err(f"words[{wi}].e must be >= s")
            if float(s) < prev_s - 1e-6:
                err(f"words[{wi}].s must be non-decreasing")
            prev_s = float(s)
            if duration_sec and isinstance(duration_sec, (int, float)) and float(e) > float(duration_sec) + 0.06:
                err(f"words[{wi}].e={e} exceeds duration_sec={duration_sec}")
            si = w.get("shot_index")
            if si is not None:
                if not isinstance(si, int) or si < 0 or si >= len(shots):
                    err(f"words[{wi}].shot_index {si!r} out of range")
            if "speaker" in w and not isinstance(w["speaker"], str):
                err(f"words[{wi}].speaker must be a string")

    # Director score
    score = bp.get("director_score")
    if not isinstance(score, dict):
        err("director_score must be an object")
    else:
        for key in ("light", "texture", "depth", "motion", "effects", "sound"):
            if not isinstance(score.get(key), str) or not score.get(key, "").strip():
                err(f"director_score.{key} must be a non-empty string")

    if not isinstance(bp.get("meta"), dict):
        err("meta must be an object")

    # No forbidden jargon inside any TopCard config text fields / shot presets left.
    if isinstance(top_cfg, dict):
        for key in ("fontFamily",):
            if _receipt_has_forbidden(str(top_cfg.get(key, ""))):
                err(f"topCardConfig.{key} contains forbidden jargon")

    return errors


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _load_json_file(path: str | Path) -> Any:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"File not found: {p}")
    return json.loads(p.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Gullak 2D director: script (+ words.json) -> validated gullak_2d blueprint JSON."
    )
    parser.add_argument("--script", help="Path to L1 script JSON (beats/lines + optional top_card_receipts).")
    parser.add_argument("--words", help="Optional words.json path from L2 Whisper alignment.")
    parser.add_argument("--out", help="Output blueprint JSON path (defaults to stdout when omitted).")
    parser.add_argument("--variant", help="Override variant (deadlock_gullak_horror | chupchaap_2d_film).")
    parser.add_argument("--aspect", help="Override aspect (9:16 | 16:9).")
    parser.add_argument("--fps", type=int, help="Override fps (default 30).")
    parser.add_argument("--title", help="Override title.")
    parser.add_argument("--episode-id", help="Override episode_id.")
    parser.add_argument("--json", action="store_true", help="Print the blueprint JSON to stdout.")
    parser.add_argument("--validate", metavar="BLUEPRINT_JSON", help="Validate an existing blueprint JSON.")
    parser.add_argument("--show-spec", action="store_true", help="Print a compact spec summary.")
    args = parser.parse_args(argv)

    try:
        spec = load_spec()
        if args.show_spec:
            summary = {
                "spec_path": SPEC_REL_PATH,
                "variants": list(spec.get("variants", {}).keys()),
                "aspects": list(spec.get("aspects", {}).keys()),
                "camera_presets": list(spec.get("camera_motion_presets", {}).keys()),
                "expressions": list(spec.get("expression_rig", {}).keys()),
                "sets": list(spec.get("sets", {}).keys()),
            }
            print(json.dumps(summary, indent=2, ensure_ascii=False))
            return 0

        if args.validate:
            bp = _load_json_file(args.validate)
            errors = validate_blueprint(bp, spec)
            if errors:
                print(json.dumps({"valid": False, "errors": errors}, indent=2, ensure_ascii=False), file=sys.stderr)
                return 1
            print(
                json.dumps(
                    {
                        "valid": True,
                        "variant": bp.get("variant"),
                        "aspect": bp.get("aspect"),
                        "shots": len(bp.get("shots", [])),
                        "total_frames": bp.get("total_frames"),
                    },
                    indent=2,
                    ensure_ascii=False,
                )
            )
            return 0

        if not args.script:
            parser.error("--script is required unless --validate or --show-spec is used.")
        script = _load_json_file(args.script)
        if not isinstance(script, dict):
            raise ValueError("Script JSON must be an object.")
        words_raw = _load_json_file(args.words) if args.words else script.get("words")
        bp = build_blueprint(
            script,
            words_raw,
            variant=args.variant,
            aspect=args.aspect,
            fps=args.fps,
            title=args.title,
            episode_id=args.episode_id,
            spec=spec,
        )
        if args.out:
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(bp, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if args.json or not args.out:
            print(json.dumps(bp, indent=2, ensure_ascii=False))
        elif args.out:
            print(
                f"Wrote {args.out} (variant={bp['variant']}, aspect={bp['aspect']}, "
                f"shots={len(bp['shots'])}, frames={bp['total_frames']}, duration={bp['duration_sec']}s)"
            )
        return 0
    except BlueprintValidationError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - CLI should report clean errors
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
