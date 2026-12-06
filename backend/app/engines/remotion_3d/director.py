"""Layer 3A AI Shot Director: turns Script + words.json + Active Skills into a validated episode.json."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ...core.llm import call_json_llm
from ...skills.registry import compose_layer_instructions
from .schema import ASSET_CATALOG, validate_blueprint


def direct_episode(
    script: dict[str, Any],
    words: list[dict[str, Any]],
    total_duration: float,
    job_dir: Path,
    aspect: str = "9:16",
    fps: int = 30,
    skill_ids: list[str] | None = None,
    model_override: str = "",
) -> dict[str, Any]:
    scenes = script.get("scenes") or []
    title = str(script.get("title") or "Untitled Short").strip()
    narration_summary = "\n".join(
        f"- Scene {i+1} (~{s.get('duration', 5)}s, speaker={s.get('speaker', 'narrator')}, "
        f"expr={s.get('expr', 'neutral')}, action={s.get('action', 'talk')}): "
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

    prompt = f"""You are the Animation Director for a 2D-characters-in-a-3D-world vertical cartoon short (Three.js + Remotion, {fps}fps, {total_duration:.1f}s total).
Convert the script and word timeline into a strict JSON EpisodeBlueprint using ONLY sets, anchors, expressions, actions, camera presets, and SFX cues in the catalog.

Title: {title}
Total duration: {total_duration:.2f} seconds

ACTIVE SKILL DIRECTION RULES:
{skill_block}

SCRIPT BEATS:
{narration_summary}

WORD TIMELINE ([index:word@seconds]):
{indexed_words}

AVAILABLE 3D ENGINE CATALOG:
{catalog_summary}

MANDATORY DIRECTION RULES:
1. Create 8 to 14 rhythmic shots covering 0.0s to {total_duration:.1f}s cleanly.
2. Put a white flash (`flash_at_start: true`) on shot 2 right after the opening hook.
3. Vary camera presets (`establishing_wide` -> `medium_two_shot` -> `closeup_eyes` -> `tracking_side` -> `low_hero`) and use `impact_kick: true` on dramatic reveals.
4. Set `trigger_word_index` to the exact word index where each shot lands.
5. Return ONLY ONE valid JSON object with keys: title, set_id, cast, shots.

CAST RULES:
6. Define 2 to 3 DISTINCT cast members (never a single actor for the whole episode). Every cast member needs a different `outfit_color` so they are readable at a glance:
   - bunty = protagonist, outfit_color "#C84B31" (rust)
   - boss = authority figure, outfit_color "#2B4C7E" (navy)
   - coworker = side character, outfit_color "#2F7D57" (green)
   Give each a short role string ("irresponsible employee", "strict manager", ...) and keep the same id across every shot.

STAGING RULES:
7. Move the story around the set: across the episode use AT LEAST 3 different anchors from the catalog (e.g. bunty_desk, conference_table, boss_cabin, cubicle_aisle). Never park one actor at the same anchor for more than 2 consecutive shots.
8. Never place two actors on the same anchor in the same shot, and never reuse an anchor inside one shot.
9. When two characters interact (boss scolding bunty, two coworkers talking), use a two-shot camera (`medium_two_shot` or `over_shoulder`) with both actors in that shot's `actors` array.

ACTING RULES:
10. Change `expression` on every narrative beat. `deadpan` may appear at most twice in the whole episode. Pick from smug, shocked, angry, worried, proud, panicked, confused, determined, relieved, awkward, curious, happy, neutral.
11. Give each actor a fitting `action` per beat (talk, point, wave, march, sit, jump, idle) and set `facing` to the person they speak to ("camera", "left", "right") — the engine yaw-billboards each actor toward that side.
"""
    raw, model, provider, tokens = call_json_llm(
        layer="director",
        prompt=prompt,
        temperature=0.35,
        max_tokens=8192,
        model_override=model_override,
    )
    blueprint = validate_blueprint(raw, total_duration=total_duration, words=words, aspect=aspect, fps=fps)
    blueprint["_meta"] = {"model": model, "provider": provider, "tokens": tokens, "skills": skill_ids or []}

    (Path(job_dir) / "episode.json").write_text(json.dumps(blueprint, indent=2), encoding="utf-8")
    return blueprint
