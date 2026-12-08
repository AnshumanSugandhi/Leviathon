"""Layer 3A AI Shot Director: turns Script + words.json + Active Skills into a validated episode.json."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ...core.llm import call_json_llm
from ...skills.registry import compose_layer_instructions
from .schema import ASSET_CATALOG, build_scene_windows, normalize_director_score, validate_blueprint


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
6. Define 2 to 3 DISTINCT cast members (never a single actor for the whole episode). Every cast member needs a different `outfit_color` so they are readable at a glance:
   - bunty = protagonist, outfit_color "#E05A36" (loud orange), hat "curly"
   - boss = authority figure, outfit_color "#2B4C7E" (navy), hat "bald"
   - coworker = side character, outfit_color "#2E8B57" (emerald), hat "bun"
   Give each a short role string ("irresponsible employee", "strict manager", ...) and keep the same id across every shot.

STAGING RULES:
7. Move the story around the set: across the episode use AT LEAST 3 different anchors from the catalog (e.g. bunty_desk, conference_table, boss_cabin, cubicle_aisle). Never park one actor at the same anchor for more than 2 consecutive shots.
8. SPEAKER-TO-SCREEN ALIGNMENT: Preserve each Layer 1 scene's exact `speaker` and `expr`! When a scene's `speaker` is `boss`, `boss` MUST be on screen with `action: "talk"` and that scene's exact `expr` (never replace `boss` with `bunty`!). When `speaker` is `coworker`, `coworker` must be talking on screen with that scene's `expr`.
9. TWO-SHOT BANTER & 180-DEGREE CONTINUITY: When characters converse (e.g. `bunty` replies to `boss`, or `boss` scolds `bunty`), stage a `medium_two_shot` or `over_shoulder` with BOTH actors sharing the same primary anchor (`bunty` first / screen-left with `facing: "right"`, `boss` second / screen-right with `facing: "left"`). Never swap their left/right sides across cuts.

ACTING RULES:
10. Carry over every scene's `expr` faithfully onto the speaking actor, and vary reactions on the listening partner (`smug`, `shocked`, `angry`, `worried`, `proud`, `panicked`, `confused`, `determined`, `relieved`, `awkward`, `curious`, `happy`, `deadpan`). Keep `deadpan` to at most twice in the whole episode.
11. Give each actor a fitting `action` per beat (`talk`, `point`, `wave`, `idle`, `sit`; reserve `walk`/`march` for open aisle/street anchors only) and keep `facing` consistent with screen direction (`"right"` for left actor, `"left"` for right actor, `"camera"` for solo narrator/monologue).

MOTION HUD BADGES (hud_badge):
12. Attach an optional `hud_badge` object on 2 to 4 high-impact beats (set `hud_badge: null` on normal beats) whenever the script mentions a percentage, money, timestamp, performance stat, risk, or Law/Rule number.
    - Numeric counter example: `{{"label": "REPORT GROWTH", "from": 0, "to": 40, "prefix": "+", "suffix": "%", "tone": "good"}}`
    - Money / risk example: `{{"label": "QUARTERLY BONUS", "from": 0, "to": 5, "prefix": "₹", "suffix": "L", "tone": "bad"}}`
    - Law / Timestamp callout example: `{{"label": "LAW #3", "value_text": "CONCEAL INTENTIONS", "tone": "gold"}}` or `{{"label": "TIME STAMP", "value_text": "09:02 AM", "tone": "info"}}`
    - Allowed `tone` values: `"good"`, `"bad"`, `"gold"`, `"info"`. Always ground `hud_badge` directly in that scene's text.
"""
    raw, model, provider, tokens = call_json_llm(
        layer="director",
        prompt=prompt,
        temperature=0.35,
        max_tokens=8192,
        model_override=model_override,
    )
    if isinstance(raw, dict):
        raw.setdefault("style", "roundfolk_3d")
        if director_score:
            raw["director_score"] = normalize_director_score(director_score)
        if chosen_set:
            raw["set_id"] = chosen_set
            valid_anchors = ASSET_CATALOG["sets"][chosen_set]["anchors"]
            for sh in (raw.get("shots") or []):
                if not isinstance(sh, dict):
                    continue
                sh["set_id"] = chosen_set
                for ai, act in enumerate(sh.get("actors") or []):
                    if isinstance(act, dict) and act.get("anchor") not in valid_anchors:
                        act["anchor"] = valid_anchors[ai % len(valid_anchors)]
        if chosen_light:
            for sh in (raw.get("shots") or []):
                if isinstance(sh, dict):
                    sh["light"] = chosen_light
    blueprint = validate_blueprint(
        raw,
        total_duration=total_duration,
        words=words,
        aspect=aspect,
        fps=fps,
        scene_windows=scene_windows,
    )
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

