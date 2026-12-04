"""OpenRouter AI Director: turns Script + words.json into a validated episode.json blueprint."""
import json
from pathlib import Path

from .. import router
from .schema import ASSET_CATALOG, EPISODE_BLUEPRINT_JSON_SCHEMA, validate_blueprint


def direct_episode(script: dict, words: list[dict], total_duration: float, job_dir: Path,
                   aspect: str = "9:16", fps: int = 30, model_override: str = "") -> dict:
    """Ask the OpenRouter director model to produce a structured EpisodeBlueprint JSON."""
    scenes = script.get("scenes") or []
    title = str(script.get("title") or "Untitled Short").strip()
    narration_summary = "\n".join(
        f"- Scene {i+1} (~{s.get('duration', 5)}s, {s.get('chapter', '')}): {s.get('voiceover', '')} | Visual idea: {s.get('prompt', '')}"
        for i, s in enumerate(scenes)
    )
    # Compact word index sample so the director can snap key cuts/reactions to exact word indices
    indexed_words = " ".join(f"[{i}:{w['w']}@{w['s']}s]" for i, w in enumerate(words[:320]))

    catalog_summary = json.dumps({
        "sets": {k: {"desc": v["desc"], "anchors": v["anchors"]} for k, v in ASSET_CATALOG["sets"].items()},
        "lighting_presets": ASSET_CATALOG["lighting_presets"],
        "expressions": ASSET_CATALOG["expressions"],
        "actions": ASSET_CATALOG["actions"],
        "camera_presets": ASSET_CATALOG["camera_presets"],
        "sfx_cues": ASSET_CATALOG["sfx_cues"],
    }, indent=1)

    prompt = f"""You are the Animation Director for a 2D-characters-in-a-3D-world vertical cartoon short (Three.js + Remotion, {fps}fps, {total_duration:.1f}s total).
Convert the script and word timeline below into a strict JSON EpisodeBlueprint using ONLY the sets, anchors, expressions, actions, camera presets, and SFX cues in the catalog.

Title: {title}
Total duration: {total_duration:.2f} seconds

SCRIPT BEATS:
{narration_summary}

WORD TIMELINE ([index:word@seconds]):
{indexed_words}

AVAILABLE 3D ENGINE CATALOG:
{catalog_summary}

DIRECTION RULES (MANDATORY):
1. Create 8 to 14 rhythmic shots covering 0.0s to {total_duration:.1f}s cleanly.
2. Put a white flash (`flash_at_start: true`) on shot 2 right after the opening hook.
3. Vary camera presets (`establishing_wide` -> `medium_two_shot` -> `closeup_eyes` -> `tracking_side` -> `low_hero`) and use `impact_kick: true` on dramatic reveals/snaps.
4. Use `dof_blur_px: 0` on `establishing_wide` and `aerial_drop`, and `10-14` on `closeup_eyes` / `medium_two_shot`.
5. Use `xfade: true` only when switching sets or jumping time/lighting (`day` <-> `golden`).
6. Set `trigger_word_index` to the exact word index where each shot or reaction should land (the engine automatically leads it by 2 frames).
7. Return ONLY ONE valid JSON object matching the schema.
"""
    raw, model, provider, tokens = router.call_layer_text(
        "director",
        prompt,
        EPISODE_BLUEPRINT_JSON_SCHEMA,
        usage_label="Layer 3 · 3D Director",
        temperature=0.35,
        max_tokens=8192,
        model_override=model_override,
    )
    blueprint = validate_blueprint(raw, total_duration=total_duration, words=words, aspect=aspect, fps=fps)
    blueprint["_meta"] = {"model": model, "provider": provider, "tokens": tokens}

    out_path = Path(job_dir) / "episode.json"
    out_path.write_text(json.dumps(blueprint, indent=2), encoding="utf-8")
    return blueprint
