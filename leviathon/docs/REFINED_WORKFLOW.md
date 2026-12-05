# Leviathon Codebase Audit, Bug Fixes & Remotion 3D Workflow Upgrade

This guide documents every bug, broken logic path, and architectural mismatch found across `leviathon/` in [AnshumanSugandhi/Leviathon](https://github.com/AnshumanSugandhi/Leviathon), along with the refined workflow and drop-in replacement files packaged in `leviathon_remotion3d_upgrade.zip`.

## 1. Bugs, Broken Logic & Mismatches Found

| Severity | File & Location | What Was Broken | Fix Included in Bundle |
|---|---|---|---|
| **Critical** | `leviathon/layers/voice.py` (lines 49–58) | Uploading a custom voiceover copied the **entire audio file into every scene** (`voice-00.mp3` … `voice-0N.mp3`). A 60s track across 8 scenes became an 8-minute repeating loop and ran Whisper 8 times. Raw `.wav`/`.m4a`/`.ogg` bytes were also blindly renamed to `.mp3`. | Transcodes the uploaded voiceover **once** via FFmpeg to 48 kHz `voice_master.wav` + `voice_master.mp3`, runs Whisper **once**, and slices clean per-scene windows by word proportion. |
| **Security** | `leviathon/pipeline.py` (line 48) & `layers/voice.py` (line 34) | `custom_voice` accepted any arbitrary local filesystem path from the HTTP request body and copied it into job assets. | `_validate_custom_voice()` restricts `custom_voice` strictly to the active user's `voice-uploads/` directory. |
| **Critical** | `leviathon/layers/visuals.py` (line 132) | `if resolved_engine == "skill_2d" or (caller_auto and norm_skill):` hijacked **every** selected or uploaded skill into the hardcoded PyCairo puppet renderer (`skill_director.py`), ignoring the skill's own `visual_engine`. | Resolves `sk["visual_engine"]` first and routes `remotion_3d` directly to `leviathon/remotion_3d/renderer.py`. |
| **Critical** | `leviathon/pipeline.py` (lines 242–253) | Layer 3 unconditionally ran `visuals.render_video()` → `studio.render.assemble_short()` on every job, overwriting or crashing engines that already output a final muxed MP4. | Detects `vis_res.get("final_mp4")` and skips `assemble_short()` when an engine (such as `remotion_3d`) produces a finished MP4 directly. |
| **High** | `leviathon/router.py` (lines 149–158, 212–233) | `score_text_model()` ranked fictional model slugs (`claude-opus-5.5`, `gemini-4-neon`, `deepseek-v4`) instead of real OpenRouter IDs; capped `max_tokens` at 8192 and timeout at 90s; lacked OpenRouter headers (`HTTP-Referer`, `X-Title`), `director` layer, `remotion_3d` visual candidate, and multimodal vision QA calls. | Updated rankings to real OpenRouter slugs (`claude-opus-4`, `claude-sonnet-4`, `gemini-2.5-pro`, `gpt-4.1`, `deepseek-chat-v3`, `qwen3-coder`), raised `max_tokens` to 16384 / timeout to 180s, added `director` layer + `remotion_3d` candidate + `call_vision_direct()`. |
| **High** | `leviathon/server.py` (lines 56–103, 402–425) | Uploaded `.md` skills lived only in an in-memory `UPLOADED_SKILLS` dict (lost on every restart), frontmatter `id` was unsanitized, and there was no delete route. | Persists uploaded skills to `DATA_DIR/leviathon_skills/*.json`, sanitizes IDs via `skills.sanitize_skill_id()`, and adds `DELETE /api/skills/{skill_id}`. |
| **Medium** | `leviathon/pipeline.py` (lines 46–50) | `hook_banner` checked legacy alias names (`explainer_hud`, `cartoon_2d`, `comic_noir`) and ignored skill-level `captions: false` defaults. | Normalizes style defaults and respects `captions` and `hook_banner` directly from the selected skill (so `cartoon_3d_short` renders clean, caption-free video automatically). |

## 2. Refined End-to-End Workflow (De-Cluttered)

Instead of juggling four overlapping visual engines (`horror_engine.py`, `skill_director.py`, `hyperframes_engine.py`, `videogen.py`) and hoping a text prompt makes PyCairo render 3D worlds, the refined pipeline is a clean 4-stage loop:

1. **Layer 1 · Story & Hook (`layers/story.py` + `skills.py`):** Select the built-in `cartoon_3d_short` skill (enforces 55–70s cause-and-effect arc, steady tone, no captions, no hook banner).
2. **Layer 2 · Voice-First Timing (`layers/voice.py`):** Generate TTS or upload your custom voiceover. Produces one 48 kHz `voice_master.wav` + exact word timestamps (`words.json`).
3. **Layer 3 · OpenRouter Director → Remotion 3D Render → QA (`remotion_3d/`):**
   - `director.py` sends the script + `words.json` + `ASSET_CATALOG` to your OpenRouter model (`director` layer) and outputs a strict, validated `episode.json` (snapping every visual beat 2 frames before its trigger word, enforcing creeping cameras, DOF rules, and contiguous frame boundaries).
   - `qa.py` renders fast `0.5x` keyframe stills into `qa_contact_sheet.png` and optionally runs an OpenRouter vision check (`call_vision_direct`) to catch blocked cameras or framing issues before the full render.
   - `renderer.py` renders `Cartoon3DShort` via `npx remotion render` at 2K (`1440x2560`, `--scale 1.3333`) inside an isolated per-job `TEMP` directory, muxes `mix.wav` with `-map 0:v:0 -map 1:a:0`, runs `ffprobe` verification, and deletes all `remotion-webpack-bundle-*` temp folders immediately.
4. **Layers 4 & 5 · Thumbnail + SEO & Publish (`layers/thumbnail.py`, `layers/publish.py`):** Unchanged, runs automatically once `clips/final.mp4` is verified.

## 3. Drop-In Installation Steps

1. **Unzip `leviathon_remotion3d_upgrade.zip`** directly into your `Leviathon` repository root (it overwrites the 6 fixed files and adds `leviathon/remotion_3d/`):
   - `leviathon/layers/voice.py`
   - `leviathon/layers/visuals.py`
   - `leviathon/pipeline.py`
   - `leviathon/providers.py`
   - `leviathon/router.py`
   - `leviathon/server.py`
   - `leviathon/skills.py`
   - `leviathon/remotion_3d/` (`__init__.py`, `schema.py`, `director.py`, `qa.py`, `renderer.py`, `template_project/`)
2. **Install the Remotion 3D player dependencies** (one time):
   ```bash
   cd leviathon/remotion_3d/template_project
   npm install
   ```
   *(Or set `LEVIATHON_REMOTION_DIR=/path/to/your/existing/remotion-project` in `.env` and wire `EpisodePlayer.tsx` to your proven `lights.ts`, `shade.ts`, `ink.ts`, `lensblur.ts`, `grade.ts`, `paint.ts`, `toon.ts`, `cast.ts`, and `cardshade.ts` modules.)*
3. **Configure OpenRouter in Leviathon** (`AI & Connections` → add OpenRouter key → assign `anthropic/claude-sonnet-4` or `google/gemini-2.5-pro` to Layer `01B · Story` and Layer `03A · 3D Shot Director`), select **`Cartoon 3D World Studio (Three.js + Remotion)`** in Layer 3, and run a job.

## 4. What You Can Safely Retire Later to Reduce Clutter

Once `remotion_3d` is wired to your Three.js look modules, you can archive or remove the unused legacy visual bloat (~3,000+ lines) without affecting the core pipeline:
- `leviathon/horror_engine.py` (2,181 lines) & `leviathon/skill_director.py` (560 lines) — if you no longer need PyCairo cutout puppets.
- `leviathon/playbook.py` (309 lines) — currently only serves `/api/styles/playbook` and is not used by `pipeline.py`.
