"""Deterministic Layer 3 blueprint builder for the ChupChaap 2D engine.

Takes an episode's L1 script (scenes) + L2 Whisper word timings and produces
a validated `chupchaap_2d/v1` beat blueprint:

  - contiguous, gap-free frame coverage 0..total_frames
  - every beat 1.5-3.0s (45-90 frames @ 30fps), cut-snapped to word starts
  - explicit `actor.prop` (zero prop guessing) + 180° screen-direction lock
    (Bunty always screen-LEFT of Boss)
  - coded sets (`boss_cabin` / `worli_rooftop`), fast camera cycle
  - generic prop macros (`document_sheet`, `phone_alert`, `email_screen`,
    `calendar_grid`, `dustbin_file`) with blueprint text overrides, so
    Laws #9-#12 need zero hardcoded Law #8 strings
  - info cards (`split_compare` / `ledger_math` / `calendar_check` /
    `stamp_verdict` / `law_title`) driven by `beat.card`
  - scene stamps authored for the upper safe zone (engine renders them at
    18% frame height, never over faces)

Everything mirrors the engine's `src/validate.ts` rules so a blueprint that
passes `validate_chupchaap_blueprint` also passes the in-engine validator.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Caption styles (mirror engines/chupchaap-2d/src/spec.ts CAPTION_STYLE_ORDER)
# ---------------------------------------------------------------------------

CAPTION_STYLES = ("punch_pills", "karaoke_gold", "comic_minimal", "none")
DEFAULT_CAPTION_STYLE = "punch_pills"


def normalize_caption_style(value: Any) -> str:
    """Normalize any incoming caption style; unknown/empty -> punch_pills."""
    v = str(value or "").strip().lower()
    v = re.sub(r"[\s\-]+", "_", v)
    if v in ("karaoke_gold", "karaokegold", "karaoke"):
        return "karaoke_gold"
    if v in ("comic_minimal", "comicminimal", "comic"):
        return "comic_minimal"
    if v in ("none", "off", "hidden"):
        return "none"
    return DEFAULT_CAPTION_STYLE


# ---------------------------------------------------------------------------
# Enums — mirrored from engines/chupchaap-2d/src/spec.ts + validate.ts
# ---------------------------------------------------------------------------

EXPRESSIONS = ("calm", "composed", "smug", "stern", "shocked", "warm")
POSES = ("rest", "hands_on_hips", "present_prop", "arms_up_shock", "point_out")
CAMERAS = ("hold", "push_in", "pull_out", "whip_left", "whip_right", "tight_left", "tight_right")
SETS = ("boss_cabin", "worli_rooftop")
BACKDROPS = ("teal", "mustard", "crimson", "slate")
TAG_THEMES = ("yellow", "green", "red", "white")
STAMP_THEMES = ("red", "green", "ink")
HAND_PROPS = ("appraisal_paper", "white_envelope", "offer_letter", "paper", "chai_cup")
PROP_MACROS = (
    "appraisal_5pct", "white_envelope_drop", "offer_letter_40pct", "calendar_3days", "dustbin_teaser",
    "document_sheet", "dustbin_file", "phone_alert", "email_screen", "calendar_grid",
)
INFO_LAYOUTS = ("split_compare", "ledger_math", "calendar_check", "stamp_verdict", "law_title")

MIN_BEAT_FRAMES = 45  # 1.5s @ 30fps
MAX_BEAT_FRAMES = 90  # 3.0s @ 30fps
TARGET_BEAT_SEC = 2.2

# Canonical 180-degree screen order: lower index = more screen-LEFT.
SCREEN_ORDER: dict[str, int] = {"bunty": 0, "kabir": 1, "boss": 2}

# Cast mirrors the Law #8 blueprint (bunty + boss on screen; kabir narrates).
DEFAULT_CAST: list[dict[str, Any]] = [
    {
        "id": "bunty", "name": "Bunty", "role": "protagonist",
        "outfit_style": "shirt_smart", "outfit_color": "#CFE0EE", "accent_color": "#2C7A7B",
        "hair_style": "textured", "hair_color": "#1B1725", "accessories": [],
        "skin_color": "#E3A35D", "voice_id": "", "scale": 0.96,
    },
    {
        "id": "boss", "name": "Boss", "role": "authority",
        "outfit_style": "suit", "outfit_color": "#2B3242", "accent_color": "#D9A86A",
        "hair_style": "side_part", "hair_color": "#1B1725", "accessories": ["moustache"],
        "skin_color": "#D9954A", "voice_id": "", "scale": 1.04,
    },
    {
        "id": "kabir", "name": "Kabir", "role": "narrator",
        "outfit_style": "mandarin", "outfit_color": "#2B2320", "accent_color": "#C9A86A",
        "hair_style": "side_swept", "hair_color": "#1B1725", "accessories": ["glasses", "stubble"],
        "skin_color": "#E3A35D", "voice_id": "", "scale": 1,
    },
]

# Bunty screen-left / Boss screen-right (180° lock anchors).
BUNTY_ANCHOR = {"x": 0.30, "y": 0.87}
BOSS_ANCHOR = {"x": 0.72, "y": 0.87}

CAMERA_CYCLE = ("push_in", "hold", "whip_left", "tight_right", "pull_out", "hold", "whip_right", "tight_left")
EXPRESSION_CYCLE = ("composed", "stern", "smug", "shocked", "calm", "warm")
BUNTY_POSE_CYCLE = ("rest", "point_out", "rest", "arms_up_shock", "rest", "hands_on_hips")

ROOFTOP_KEYS = ("chhat", "roof", "worli", "bahar", "balcony", "terrace", "street")

_STOPWORDS = {
    "hai", "ho", "hoti", "hota", "the", "tha", "thi", "tho", "tha", "aur", "aur", "ka", "ki", "ke",
    "ko", "mein", "me", "par", "per", "se", "ek", "toh", "bhi", "nahi", "kya", "kaun", "and", "the",
    "of", "to", "a", "is", "in", "on", "it", "you", "your", "that", "this", "with", "for", "he", "she",
}

_NUM_TOKEN_RE = re.compile(
    r"(?:₹\s?[\d,]+(?:\s?[kK])?|\d+\s?%|\d+\s?(?:lakh|crore|hafta|mahine|saal|sal|din|day|days|weeks|hafte))",
    re.IGNORECASE,
)


def _scene_text(scene: Any) -> str:
    if not isinstance(scene, dict):
        return str(scene or "")
    for key in ("dialogue", "line", "text", "narration", "voiceover", "vo", "script"):
        val = scene.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def scene_texts(script: dict[str, Any] | None) -> list[str]:
    """Narration text per L1 scene (dialogue/line/text), empties dropped."""
    scenes = (script or {}).get("scenes") or []
    return [t for t in (_scene_text(s) for s in scenes) if t]


def derive_law_title(text: str) -> str:
    """'Law 9 ke liye...' / 'LAW #9' -> 'LAW #9' (empty when no law number)."""
    m = re.search(r"law\s*#?\s*(\d{1,2})", str(text or ""), re.IGNORECASE)
    return f"LAW #{int(m.group(1))}" if m else ""


def _content_words(text: str) -> list[str]:
    words = [w for w in re.split(r"\s+", str(text or "").strip()) if w]
    return [w for w in words if w.lower().strip(".,!?;:'\"") not in _STOPWORDS]


def _punch_text(text: str) -> str | None:
    """2-3 content words, uppercase — the beat's bottom punch pill."""
    words = _content_words(text)
    if len(words) >= 2:
        return " ".join(words[:3])[:26].upper()
    if len(words) == 1:
        return words[0].upper()[:20]
    return None


def _first_numbers(text: str, limit: int = 3) -> list[str]:
    return _NUM_TOKEN_RE.findall(str(text or ""))[:limit]


# ---------------------------------------------------------------------------
# Beat timeline
# ---------------------------------------------------------------------------


def _beat_bounds(total_frames: int, words: list[dict[str, Any]], fps: int) -> list[int]:
    """Contiguous beat boundaries: every beat 45-90f, word-start snapped where close.

    Distribution: ~TARGET_BEAT_SEC per beat (n = ceil(total/target)), spread
    evenly (±1 frame) so no beat can ever fall outside the 1.5-3.0s rule —
    a greedy walk can leave sub-45f tails, even distribution cannot.
    """
    total_frames = max(MIN_BEAT_FRAMES, int(total_frames))
    target = max(MIN_BEAT_FRAMES, int(round(TARGET_BEAT_SEC * fps)))
    n = max(1, math.ceil(total_frames / target))
    base, rem = divmod(total_frames, n)
    # Safety repairs (normally no-ops): keep every beat inside [MIN, MAX].
    while base < MIN_BEAT_FRAMES and n > 1:
        n -= 1
        base, rem = divmod(total_frames, n)
    while base + (1 if rem else 0) > MAX_BEAT_FRAMES:
        n += 1
        base, rem = divmod(total_frames, n)

    bounds = [0]
    for i in range(n):
        bounds.append(bounds[-1] + base + (1 if i < rem else 0))

    # Snap internal cuts to the nearest word start within ±0.35s, keeping the
    # 45-90f rule (revert any snap that would violate it).
    if len(bounds) > 2 and words:
        starts = [float(w.get("s") or 0.0) for w in words if isinstance(w, dict)]
        if starts:
            snapped = [bounds[0]]
            for i in range(1, len(bounds) - 1):
                f = bounds[i]
                cand = min(starts, key=lambda s: abs(s * fps - f))
                cf = int(round(cand * fps))
                if abs(cf - f) <= int(0.35 * fps):
                    lo = bounds[i - 1] + MIN_BEAT_FRAMES
                    hi = bounds[i + 1] - MIN_BEAT_FRAMES
                    if lo <= cf <= hi:
                        f = cf
                snapped.append(f)
            snapped.append(bounds[-1])
            bounds = snapped
    return bounds


def _scene_windows_for_texts(texts: list[str], total_frames: int, fps: int) -> list[tuple[int, int, str]]:
    """Map scene texts onto the timeline proportionally to text length."""
    if not texts:
        return [(0, total_frames, "")]
    total_chars = sum(max(1, len(t)) for t in texts)
    windows: list[tuple[int, int, str]] = []
    cursor = 0
    for idx, text in enumerate(texts):
        share = max(1, len(text)) / total_chars
        end = total_frames if idx == len(texts) - 1 else min(total_frames, cursor + int(round(share * total_frames)))
        end = max(end, cursor + 1)
        windows.append((cursor, end, text))
        cursor = end
        if cursor >= total_frames:
            break
    while len(windows) < len(texts):
        windows.append((total_frames, total_frames, texts[len(windows)]))
    return windows


def _text_at(windows: list[tuple[int, int, str]], frame: int) -> str:
    for a, b, text in windows:
        if a <= frame < b:
            return text
    return windows[-1][2] if windows else ""


# ---------------------------------------------------------------------------
# Generic prop macro / info card selection (keyword-driven, Law-agnostic)
# ---------------------------------------------------------------------------


def _pick_prop_macro(text: str) -> str:
    t = str(text or "").lower()
    if any(k in t for k in ("phone", "call", "notification", "ghanti", "message")):
        return "phone_alert"
    if any(k in t for k in ("email", "mail", "inbox")):
        return "email_screen"
    if any(k in t for k in ("calendar", "din", "date", "deadline", "days", "time")):
        return "calendar_grid"
    if any(k in t for k in ("dustbin", "phenk", "fek ", "trash", "kude", "faltu")):
        return "dustbin_file"
    return "document_sheet"


def _macro_spec(macro: str, text: str, law_title: str) -> dict[str, Any]:
    """Blueprint text overrides for a generic macro (never hardcoded strings)."""
    punch = _punch_text(text) or law_title or "DEKHO"
    spec: dict[str, Any] = {"caption": punch}
    clean = re.sub(r"\s+", " ", str(text or "").strip())
    if macro == "document_sheet":
        spec["title"] = (law_title or "OFFICIAL FILE")
        spec["lines"] = [ln.strip()[:40] for ln in re.split(r"[.!?;]", clean) if ln.strip()][:4]
    elif macro == "phone_alert":
        spec["app_name"] = "NEW ALERT"
        spec["message"] = clean[:70]
    elif macro == "email_screen":
        spec["app_name"] = "INBOX"
        spec["subject"] = clean[:34].upper()
        spec["sender"] = "HR"
        spec["message"] = clean[34:130]
    elif macro == "calendar_grid":
        spec["header"] = "DEADLINE"
        nums = [int(n) for n in re.findall(r"\d{1,2}", clean) if 1 <= int(n) <= 28]
        if nums:
            spec["today"] = max(1, nums[0] - 2)
            spec["deadline"] = nums[0]
    elif macro == "dustbin_file":
        label_words = _content_words(text)[:2]
        spec["file_label"] = " ".join(label_words).upper() if label_words else "FILE"
    return spec


def _pick_info_layout(text: str) -> str:
    t = str(text or "").lower()
    if any(k in t for k in ("vs", "compare", "difference", "farak", "versus")):
        return "split_compare"
    if any(k in t for k in ("salary", "paise", "total", "hisaab", "amount", "₹", "lakh")):
        return "ledger_math"
    if any(k in t for k in ("din", "days", "deadline", "date", "calendar")):
        return "calendar_check"
    return "stamp_verdict"


def _card_spec(layout: str, text: str, law_title: str) -> dict[str, Any]:
    punch = _punch_text(text) or law_title or "VERDICT"
    nums = _first_numbers(text, 3)
    card: dict[str, Any] = {}
    if layout == "split_compare" and len(nums) >= 2:
        card["left"] = {"label": "PEHLE", "value": nums[0], "theme": "white"}
        card["right"] = {"label": "AB", "value": nums[1], "theme": "red"}
        card["center_badge"] = "VS"
    elif layout == "ledger_math" and nums:
        card["title"] = law_title or "HISAAB"
        card["rows"] = [{"label": (_content_words(text)[0].upper() if _content_words(text) else "ITEM"), "value": nums[0]}]
        if len(nums) > 1:
            card["rows"].append({"label": "TOTAL", "value": nums[1], "emphasis": True})
        else:
            card["total"] = nums[0]
    elif layout == "calendar_check":
        days = [int(n) for n in re.findall(r"\d{1,2}", str(text or "")) if 1 <= int(n) <= 28][:7]
        card["title"] = "DEADLINE DIN"
        card["days"] = days or [1]
        card["subtitle"] = punch
    else:  # stamp_verdict / fallback
        card["verdict"] = punch
        card["stamp"] = law_title or "DONE"
        card["subtitle"] = ""
    return card


# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------


def build_chupchaap_blueprint(
    script: dict[str, Any] | None,
    words: list[dict[str, Any]],
    total_duration: float,
    *,
    job_dir: Path | str | None = None,
    aspect: str = "9:16",
    fps: int = 30,
    episode_id: str = "",
    channel: str = "",
    law_title: str = "",
    cta: str = "",
    title: str = "",
    caption_style: str = DEFAULT_CAPTION_STYLE,
) -> dict[str, Any]:
    """Build a validated `chupchaap_2d/v1` blueprint from L1 script + L2 words."""
    fps = max(1, int(fps or 30))
    texts = scene_texts(script)
    words = [w for w in (words or []) if isinstance(w, dict) and w.get("w")]

    # Timeline length: real voice duration wins; whisper tail as fallback.
    dur = float(total_duration or 0.0)
    if dur <= 0.0 and words:
        dur = float(words[-1].get("e") or 0.0) + 0.35
    if dur <= 0.0:
        dur = 30.0
    total_frames = max(MIN_BEAT_FRAMES, int(round(dur * fps)))

    law_title = (law_title or derive_law_title(str((script or {}).get("title") or "")) or "").upper()
    episode_title = str(title or (script or {}).get("title") or "").strip() or "ChupChaap Short"

    bounds = _beat_bounds(total_frames, words, fps)
    windows = _scene_windows_for_texts(texts, total_frames, fps)
    n = len(bounds) - 1

    # Special-beat plan: first = cold-open scene, last = law_title card,
    # prop macros every 6th beat, info cards near 35% / 65%.
    macro_slots = {i for i in range(2, n - 1) if i % 6 == 2}
    card_slots: set[int] = set()
    for frac in (0.35, 0.65):
        slot = min(n - 2, max(1, int(round(n * frac))))
        while slot in macro_slots or slot in card_slots:
            slot += 1
        card_slots.add(slot)

    beats: list[dict[str, Any]] = []
    stamps_placed = 0
    for i in range(n):
        a, b = bounds[i], bounds[i + 1]
        beat_text = _text_at(windows, (a + b) // 2)
        is_last = i == n - 1
        beat: dict[str, Any] = {
            "id": f"beat_{i + 1:02d}",
            "index": i,
            "a": a,
            "b": b,
            "start_sec": round(a / fps, 3),
            "end_sec": round(b / fps, 3),
        }

        if is_last:
            beat.update(
                kind="info_card",
                layout="law_title",
                backdrop="mustard",
                card={"title": law_title or "CHUPCHAP", "subtitle": (cta or episode_title)[:60]},
            )
            beats.append(beat)
            continue

        if i in card_slots:
            layout = _pick_info_layout(beat_text)
            beat.update(
                kind="info_card",
                layout=layout,
                backdrop=("teal", "crimson", "slate")[i % 3],
                card=_card_spec(layout, beat_text, law_title),
            )
            beats.append(beat)
            continue

        if i in macro_slots:
            macro = _pick_prop_macro(beat_text)
            beat.update(
                kind="prop_macro",
                prop_macro=macro,
                prop_macro_spec=_macro_spec(macro, beat_text, law_title),
                backdrop=("slate", "teal", "mustard", "crimson")[i % 4],
            )
            beats.append(beat)
            continue

        # --- scene beat ---
        text_l = beat_text.lower()
        set_id = "worli_rooftop" if any(k in text_l for k in ROOFTOP_KEYS) else "boss_cabin"
        camera = CAMERA_CYCLE[i % len(CAMERA_CYCLE)]
        expression = EXPRESSION_CYCLE[i % len(EXPRESSION_CYCLE)]

        boss_prop = "paper"
        for key, prop in (("envelope", "white_envelope"), ("lifafa", "white_envelope"),
                          ("offer", "offer_letter"), ("appraisal", "appraisal_paper"),
                          ("chai", "chai_cup")):
            if key in text_l:
                boss_prop = prop
                break

        actors = [
            {
                "cast_id": "boss",
                "expression": expression,
                "pose": "present_prop" if boss_prop else "rest",
                "facing": "left",
                "anchor": dict(BOSS_ANCHOR),
                "prop": boss_prop,  # explicit — never inferred
                "talk": False,
                "look_at": "bunty",
            },
            {
                "cast_id": "bunty",
                "expression": EXPRESSION_CYCLE[(i + 2) % len(EXPRESSION_CYCLE)],
                "pose": BUNTY_POSE_CYCLE[i % len(BUNTY_POSE_CYCLE)],
                "facing": "right",
                "anchor": dict(BUNTY_ANCHOR),
                "talk": False,
                "look_at": "boss",
            },
        ]

        beat.update(
            kind="scene",
            set=set_id,
            camera=camera,
            actors=actors,
        )

        # Callout tag from the first number/money token in the scene text.
        tokens = _first_numbers(beat_text, 1)
        if tokens:
            tag_text = " ".join(tokens[0].split()).upper()[:22]
            if len(tag_text.split()) <= 4:
                beat["callout_tag"] = {
                    "text": tag_text,
                    "theme": TAG_THEMES[i % len(TAG_THEMES)],
                    "variant": "stat" if "%" in tag_text else "pill",
                    "at_pct": 0.18 + (i % 3) * 0.06,
                    "side": "left" if i % 2 else "right",
                }

        punch = _punch_text(beat_text)
        if punch:
            beat["punch_text"] = punch

        # Sparse scene stamps (upper safe zone) on verdict-ish beats only.
        if stamps_placed < 2 and any(
            k in text_l for k in ("verdict", "final", "reject", "approve", "comment", "law")
        ):
            beat["stamp"] = {"text": law_title or "DEKHO", "theme": "red", "at_pct": 0.35}
            stamps_placed += 1

        beats.append(beat)

    blueprint: dict[str, Any] = {
        "schema_version": "chupchaap_2d/v1",
        "engine": "chupchaap_2d",
        "title": episode_title,
        "episode_id": episode_id,
        "channel": channel,
        "aspect": "9:16" if aspect in ("9:16", "16:9") else "9:16",
        "width": 1080,
        "height": 1920,
        "fps": fps,
        "total_frames": total_frames,
        "duration_sec": round(total_frames / fps, 3),
        "audio": "",  # stamped by the renderer (worker copies VO into engine public/)
        "sfx_audio": "",  # stamped by the renderer (make_sfx_track.mjs output)
        "cast": json.loads(json.dumps(DEFAULT_CAST)),
        "beats": beats,
        "words": [{"w": str(w.get("w", "")), "s": float(w.get("s", 0.0)), "e": float(w.get("e", 0.0))} for w in words],
        "meta": {
            "built_by": "leviathon.chupchaap_2d",
            "job_id": Path(job_dir).name if job_dir else "",
            "law": law_title,
            "caption_style": normalize_caption_style(caption_style),
        },
    }
    return blueprint


# ---------------------------------------------------------------------------
# Validator (mirrors engines/chupchaap-2d/src/validate.ts)
# ---------------------------------------------------------------------------


def _in_enum(value: Any, order: tuple[str, ...]) -> bool:
    return isinstance(value, str) and value in order


def validate_chupchaap_blueprint(bp: dict[str, Any] | None) -> list[str]:
    """Return a list of human-readable errors; empty list == valid blueprint."""
    errors: list[str] = []
    if not isinstance(bp, dict):
        return ["blueprint is missing"]

    if bp.get("schema_version") != "chupchaap_2d/v1":
        errors.append(f"schema_version {bp.get('schema_version')!r} != chupchaap_2d/v1")
    if bp.get("engine") != "chupchaap_2d":
        errors.append(f"engine {bp.get('engine')!r} != chupchaap_2d")
    if bp.get("width") != 1080 or bp.get("height") != 1920:
        errors.append(f"dims {bp.get('width')}x{bp.get('height')} != 1080x1920")
    if bp.get("fps") != 30:
        errors.append(f"fps {bp.get('fps')} != 30")
    cast = bp.get("cast") or []
    if not isinstance(cast, list) or not cast:
        errors.append("cast is empty")
    beats = bp.get("beats") or []
    if not isinstance(beats, list) or not beats:
        errors.append("beats[] is empty")
        return errors

    cast_ids = {c.get("id") for c in cast if isinstance(c, dict)}
    prev_b = 0
    for i, beat in enumerate(beats):
        if not isinstance(beat, dict):
            errors.append(f"beat[{i}] is not an object")
            continue
        at = f"beat[{i}] ({beat.get('id', '?')})"
        a, b = beat.get("a"), beat.get("b")
        if not isinstance(a, int) or not isinstance(b, int):
            errors.append(f"{at}: a/b must be integers")
            continue
        if i == 0 and a != 0:
            errors.append(f"{at}: a={a} != 0")
        if a != prev_b:
            errors.append(f"{at}: gap/overlap (a={a}, prev b={prev_b})")
        prev_b = b
        frames = b - a
        if frames < MIN_BEAT_FRAMES or frames > MAX_BEAT_FRAMES:
            errors.append(f"{at}: duration {frames}f outside 45-90 (1.5-3.0s @ 30fps)")
        kind = beat.get("kind")
        if kind not in ("scene", "prop_macro", "info_card"):
            errors.append(f"{at}: unknown kind {kind!r}")
            continue
        if beat.get("backdrop") is not None and not _in_enum(beat.get("backdrop"), BACKDROPS):
            errors.append(f"{at}: unknown backdrop {beat.get('backdrop')!r}")

        if kind == "scene":
            if beat.get("set") not in SETS:
                errors.append(f"{at}: scene needs set boss_cabin|worli_rooftop")
            if not _in_enum(beat.get("camera"), CAMERAS):
                errors.append(f"{at}: scene needs explicit camera")
            actors = beat.get("actors") or []
            if not actors:
                errors.append(f"{at}: scene needs at least one actor")
            positions = [(ac.get("cast_id"), float((ac.get("anchor") or {}).get("x", 0.5))) for ac in actors]
            for p in range(len(positions)):
                for q in range(p + 1, len(positions)):
                    aid, ax = positions[p]
                    bid, bx = positions[q]
                    oa, ob = SCREEN_ORDER.get(aid), SCREEN_ORDER.get(bid)
                    if oa is None or ob is None:
                        continue
                    expected = ax < bx if oa < ob else ax > bx
                    if not expected:
                        errors.append(f"{at}: 180-deg lock violated {aid}@{ax} vs {bid}@{bx}")
            for ai, actor in enumerate(actors):
                who = f"{at}.actors[{ai}] ({actor.get('cast_id')})"
                if actor.get("cast_id") not in cast_ids:
                    errors.append(f"{who}: cast_id not in cast")
                if not _in_enum(actor.get("expression"), EXPRESSIONS):
                    errors.append(f"{who}: unknown expression {actor.get('expression')!r}")
                if actor.get("pose") is not None and not _in_enum(actor.get("pose"), POSES):
                    errors.append(f"{who}: unknown pose {actor.get('pose')!r}")
                if actor.get("facing") not in ("left", "right", "camera"):
                    errors.append(f"{who}: facing must be left|right|camera")
                if actor.get("prop") is not None and not _in_enum(actor.get("prop"), HAND_PROPS):
                    errors.append(f"{who}: prop {actor.get('prop')!r} not an explicit hand prop")
                ax = (actor.get("anchor") or {}).get("x")
                ay = (actor.get("anchor") or {}).get("y")
                if not isinstance(ax, (int, float)) or not 0.05 <= ax <= 0.95:
                    errors.append(f"{who}: anchor.x out of 0.05..0.95")
                if not isinstance(ay, (int, float)) or not 0.3 <= ay <= 0.99:
                    errors.append(f"{who}: anchor.y out of 0.3..0.99")
            tag = beat.get("callout_tag")
            if tag:
                if not str(tag.get("text") or "").strip():
                    errors.append(f"{at}: callout_tag needs text")
                if not _in_enum(tag.get("theme"), TAG_THEMES):
                    errors.append(f"{at}: callout theme invalid")
                if tag.get("variant") is not None and tag.get("variant") not in ("pill", "stat"):
                    errors.append(f"{at}: callout variant invalid")
                if len(str(tag.get("text") or "").split()) > 4:
                    errors.append(f"{at}: callout_tag text > 4 words")
            bubble = beat.get("speech_bubble")
            if bubble and not any(ac.get("cast_id") == bubble.get("cast_id") for ac in actors):
                errors.append(f"{at}: speech_bubble.cast_id not among beat actors")
            stamp = beat.get("stamp")
            if stamp and not _in_enum(stamp.get("theme") or "red", STAMP_THEMES):
                errors.append(f"{at}: stamp theme invalid")
            punch = beat.get("punch_text")
            if punch and len(str(punch).split()) > 3:
                errors.append(f"{at}: punch_text must be 2-3 words")
        elif kind == "prop_macro":
            if not _in_enum(beat.get("prop_macro"), PROP_MACROS):
                errors.append(f"{at}: prop_macro {beat.get('prop_macro')!r} invalid")
            if not beat.get("backdrop"):
                errors.append(f"{at}: prop_macro needs a backdrop")
            spec = beat.get("prop_macro_spec")
            if spec is not None and not isinstance(spec, dict):
                errors.append(f"{at}: prop_macro_spec must be an object")
        elif kind == "info_card":
            if not _in_enum(beat.get("layout"), INFO_LAYOUTS):
                errors.append(f"{at}: info_card layout {beat.get('layout')!r} invalid")
            if not beat.get("backdrop"):
                errors.append(f"{at}: info_card needs a backdrop")
            if not isinstance(beat.get("card"), dict):
                errors.append(f"{at}: info_card needs card spec")
            if beat.get("punch_text"):
                errors.append(f"{at}: info_card must not carry punch_text")

    total_frames = bp.get("total_frames")
    if beats and isinstance(beats[-1], dict) and beats[-1].get("b") != total_frames:
        errors.append(f"last beat b={beats[-1].get('b')} != total_frames={total_frames}")

    words = bp.get("words") or []
    if not words:
        errors.append("words[] is empty")
    prev_end = -1.0
    for i, w in enumerate(words):
        if not isinstance(w, dict) or not w.get("w"):
            errors.append(f"words[{i}]: missing text")
            continue
        s, e = w.get("s"), w.get("e")
        if not isinstance(s, (int, float)) or not isinstance(e, (int, float)) or e <= s:
            errors.append(f"words[{i}] ({w.get('w')}): bad window {s}-{e}")
            continue
        if s < prev_end - 0.001:
            errors.append(f"words[{i}] ({w.get('w')}): non-monotonic")
        prev_end = float(e)

    return errors