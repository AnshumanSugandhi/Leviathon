# Architecture — Leviathon Lab & LV Studio

## 1. Lab vs. Factory Split

Leviathon operates as a two-stage system:

1. **Leviathon Lab (`Antigravity + .agents/skills + lab/`)**
   - Fast, agent-driven R&D environment for testing new visual styles, story formats, and 3-clip style reverse-engineering.
   - Zero changes to production Factory code during R&D sprints.
   - Validates styles through 5–6 episode sprints against real retention metrics before promotion.
2. **LV Studio Factory (`backend/ + frontend/ + engines/remotion-3d/`)**
   - Production FastAPI + React/Vite web app and compiled Remotion 3D engine.
   - Only proven, gate-passing Lab styles are promoted into LV Studio.

## 2. Universal Episode Folder Contract

Every Lab episode lives at `lab/episodes/<style>/<ep_id>/` and follows a uniform artifact contract:

| Artifact | Producer | Purpose |
| :--- | :--- | :--- |
| `script.json` | L1 Story | Structured beats, speakers, Romanized Hinglish captions, TopCard receipt metadata |
| `tts_devanagari.txt` | L1 Story | Pure Devanagari Hinglish narration text for human TTS/VO generation |
| `voice.mp3` | Human (L2 Pause) | Raw recorded or externally generated voiceover |
| `voice_clean.mp3` | L2 Voice Align | FFmpeg-trimmed & loudnorm-polished audio (`silenceremove` + `loudnorm=I=-14:TP=-1.5:LRA=11`) |
| `words.json` | L2 Voice Align | Groq Whisper word-level timestamps aligned to `script.json` |
| `render_props.json` | L3 Director | Engine-ready props / `EpisodeBlueprint` compiled from `script.json`, `words.json`, and style tokens |
| `final.mp4` | L4 Render + QA | Rendered 1080×1920 vertical short verified against 5-band tile flicker |
| `publish_pack.md` | L5 Publish | YouTube Shorts / Instagram Reels title, hook, description, hashtags, pinned comment |
| `meta.json` | L1–L5 | Episode state, style ID, render job ID, QA pass/fail, and retention metrics |

## 3. Shared Colab / Kaggle HTTP Render Contract

Defined by `colab/leviathon_final_t4_gpu_worker.ipynb` (port `8899` via tunnel):

- `GET /health` — Worker status, GPU availability, default GL/concurrency settings.
- `POST /render` — Multipart form (`props`, `audio`, optional `frames`, `composition_id`, `scale`, `concurrency`). Returns `job_id`.
- `GET /render/{job_id}` — Poll job progress and stage status.
- `GET /render/{job_id}/result` — Download rendered `final.mp4`.
- `GET /render/{job_id}/frames/{filename}` — Local worker URL serving uploaded 2D frames for `Deadlock2DShort`.

**Post-Render QA Gate**: Every downloaded `final.mp4` undergoes automated 5-band vertical tile-flicker QA (checking 384px band boundaries) before marking L4 complete.

## 4. Key Code Hubs (From `graphify-out/GRAPH_REPORT.md`)

Do not duplicate directory trees here; query `graphify-out/GRAPH_REPORT.md` for live edges. Core architectural hubs:

- **Frontend Studio**: `StudioWorkspace()` (106 edges), `Btn()` (44 edges), `client.ts`, `FrameEditor.tsx`, `EpisodePlayer.tsx`.
- **Blueprint & Schema**: `validate_blueprint()` (59 edges) and `lint_and_repair_storyboard()` (35 edges) in `backend/app/engines/remotion_3d/schema.py`.
- **Director & Story**: `backend/app/engines/remotion_3d/director.py`, `backend/app/layers/story.py`.
- **Voice & Media**: `backend/app/layers/voice.py` (cast resolution, FFmpeg polish, Groq Whisper alignment), `probe()` (43 edges) and `run_ffmpeg()` (37 edges) in `backend/app/core/media.py`.
- **Config & Rendering**: `normalize_channel_id()` (48 edges) in `backend/app/core/config.py`, `render_from_props()` (35 edges) in `backend/app/engines/remotion_3d/renderer.py`.
