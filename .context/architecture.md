# Architecture

- Branch `feat/leviathon-studio-v3`. Entrypoint is `backend/app/main.py` (not `server.py`).
- Five layers in `backend/app/pipeline.py:77` `run_pipeline`.

## Pipeline

- Layer 01 story: `pipeline.py:93-120` calls `layers/story.py:125` `generate_storyboard` (or keeps an existing script). Writes `script.json`.
- Scene JSON from the story prompt (`story.py:176-209`): `title`, `description`, `hashtags`, `thumbnail_prompt`, `thumbnail_text`, `scenes[]`.
- Each scene (`story.py:185-194`): `chapter`, `prompt`, `image_prompt`, `voiceover` (8-14 words), `speaker` (`narrator|bunty|boss|coworker`), `expr`, `action` (`talk|point|idle|wave`), `light` (`day|golden`), `duration`.
- Optional 7s split: `pipeline.py:19` `_enforce_max_scene_duration`.
- Layer 02 voice: `pipeline.py:123-141` calls `layers/voice.py:217` `synthesize` (file is `voice.py`, not `voiceover.py`). Per-scene TTS, then `voice_master` + word timings (`voice.py:168` `_rebuild_from_disk`).
- Layer 03 visuals: `pipeline.py:144-167` calls `engines/remotion_3d/renderer.py:560` `render_episode`.
- Director: `renderer.py:602` → `director.py` `direct_episode` → `schema.py:585` `validate_blueprint` → `episode.json`.
- Remotion input: `renderer.py:255` `_write_props` writes `remotion_props.json` with `blueprint`, `words`, `captionConfig`, `fxConfig` (`renderer.py:286-293`). CLI `--props` at `renderer.py:240`.
- Composition: `engines/remotion-3d/src/Root.tsx:56` `Cartoon3DShort` → `EpisodePlayer.tsx:1303`.
- Layer 04 thumbnail: `pipeline.py` after visuals, `layers/thumbnail.py:72`.
- Layer 05 publish: `layers/publish.py` / `layers/auto_publish.py`.

## Routes (`main.py:42-52`)

- `/api` studio: `api/routes/studio.py:37` — jobs, layers, `/render/still` (`studio.py:1480`).
- `/api/assets` : `api/routes/assets.py:17` — `/catalog` (`assets.py:244`), `/cast` (`assets.py:354`), `/previews` (`assets.py:332`). Props are a string list on the catalog (`assets.py:327`), not their own route.
- `/api/jobs` editor: `api/routes/editor.py:26`.
- Also mounted: skills, watermark, worker, colab, settings, publish, clipper, series. Health: `main.py:55` `/healthz`.

## Episode blueprint (what Remotion actually receives)

- Schema object: `schema.py:162` `EPISODE_BLUEPRINT_JSON_SCHEMA`. Dataclass: `schema.py:263`.
- Top keys: `title`, `set_id`, `style`, `visual_style`, `show_character_labels`, `fps`, `total_frames`, `aspect`, `cast[]`, `shots[]`, `director_score` (`schema.py:276-289`).
- Cast member after clean (`schema.py:297` `_clean_cast_member`): `id` (lowercased), `name`, `role`, `outfit_style`, `outfit_color`, `accent_color`, `hair_style`, `hair_color`, `hat`, `accessories`, `voice_id`, `scale`.
- Shot after validate (`schema.py:887-908`): `id`, `a`, `b` (frames), `set_id`, `visual_style`, `light`, `camera_preset`, `camera_roll_deg`, `dof_blur_px`, `xfade`, `flash_at_start`, `impact_kick`, `foreground_prop`, `props` (max 3), `crowd_mode`, `actors[]`, `sfx`, `beat_note`, `hud_badge`.
- Actor (`schema.py:716-718`): `cast_id`, `anchor`, `expression`, `action`, `facing`.
- TS mirror: `engines/remotion-3d/src/types.ts:128` `EpisodeBlueprint`, `:92` `ShotSpec`.
