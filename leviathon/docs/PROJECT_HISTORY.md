# Leviathon Project History

## Origins

Leviathon grew out of **PeakCut**, an open-source tool that turns long videos and live streams into captioned vertical clips (Shorts, Reels, TikToks). PeakCut works by:

1. Accepting a YouTube / Twitch / Kick link or uploaded file
2. Transcribing the audio
3. Using AI to pick the moments worth clipping
4. Rendering each clip to 9:16 with word-by-word captions
5. Optionally posting to connected social accounts

PeakCut lives in the `studio/` directory of this repository and is documented in the root [`AGENTS.md`](D:\CODE\Leviation\AGENTS.md) and [`README.md`](D:\CODE\Leviation\README.md).

## The Leviathon Pivot

Leviathon was created to solve a different problem: **starting from a topic instead of a video link**. Rather than finding clips inside existing footage, Leviathon generates a brand-new video from scratch using AI:

| Stage | PeakCut | Leviathon |
|---|---|---|
| Input | Video link / file | Topic or idea |
| Step 1 | Transcribe audio | Generate script + storyboard |
| Step 2 | AI picks clip moments | Synthesize voiceover |
| Step 3 | Cut + caption clips | Generate visuals per scene |
| Step 4 | Render 9:16 clip | Assemble into final MP4 |
| Step 5 | (Optional) post | Thumbnail + SEO + post |

## Key Milestones

### Initial Leviathon Implementation
- 5-layer background generation pipeline (`leviathon/pipeline.py`)
- Layer 1: Story & viral hooks (`leviathon/layers/story.py`)
- Layer 2: Voiceover synthesis + word alignment (`leviathon/layers/voice.py`, `leviathon/voiceover.py`)
- Layer 3: Visuals & 3D animation (`leviathon/layers/visuals.py`, `leviathon/skill_director.py`, `leviathon/videogen.py`)
- Layer 4: High-CTR thumbnail studio (`leviathon/layers/thumbnail.py`)
- Layer 5: SEO optimizer + direct upload (`leviathon/layers/publish.py`)
- Multi-provider AI router (`leviathon/router.py`) with per-layer model scoring
- Media provider catalogs (`leviathon/providers.py`) for video, image, and TTS
- Six built-in 2D production skills (`leviathon/skills.py`) with PyCairo 30fps lip-sync
- FastAPI server (`leviathon/server.py`) + SPA frontend (`leviathon/web/index.html`)

### Custom Voice Upload Feature
- Added `POST /api/voices/upload` to accept custom mp3/wav/m4a files
- `synthesize()` in `layers/voice.py` now accepts a `custom_voice` path
- Custom audio is copied to every scene instead of TTS synthesis
- Frontend Layer 3 page gained a "Custom Voice (Optional)" upload section

### Custom Skill Upload Feature
- Added `POST /api/skills/upload` and `GET /api/skills` to `leviathon/server.py`
- Users can upload `.md` skill definition files (YAML frontmatter or `#`/`##` headers)
- Uploaded skills are stored in memory (`UPLOADED_SKILLS` dict) and registered in `skills._SKILL_MAP`
- Frontend Layer 3 gained a "Upload Custom Skill (.md)" section; uploaded skills appear in the skill grid

### Watermark Remover Image Support
- `leviathon/watermark.py` extended to handle images (JPG, PNG, WebP, BMP, TIFF) in addition to video
- `watermark_remover/app.py` updated to accept image uploads and browse
- `watermark_remover/index.html` UI updated for image workflow (no timeline, image result display)

## Testing

Leviathon has its own end-to-end test suite at `D:\CODE\Leviation\tests\test_leviathon.py`, covering:

- Provider catalog & persistence
- Gemini Omni video & Nano Banana image generation (mocked `google.genai.Client`)
- Long-script scaling (600s target duration)
- Full pipeline render (offline HyperFrames + Edge TTS → 16:9 MP4)
- All FastAPI routes including layer previews and skill previews
- AI provider fallback chains (429 quota, 401 auth, retry logic)
- Interrupted job recovery (Layers 4-5)
- HyperFrames style previews and skill previews
- Watermark removal and restore

Run with:

```bash
.venv\Scripts\python.exe tests\test_leviathon.py
```

## Relationship to PeakCut

Leviathon is **not a separate install**. It imports heavily from `studio/`:

- `studio.config` — settings, data dir, AI provider defaults
- `studio.ctx` — per-user session context (`ctx.uid()`, `ctx.bump()`)
- `studio.jobs` — fair queue, job lifecycle, clip render
- `studio.ai` — AI service caller (primary provider fallback)
- `studio.brain` — prompt sanitization (`_safe`, `_text`)
- `studio.media` — yt-dlp download, ffmpeg probing/audio
- `studio.render` — cutting, layouts, captions, `assemble_short()`
- `studio.posting` — auto-upload queue to YouTube/Instagram/TikTok
- `studio.db` — SQLAlchemy core tables (SQLite or PostgreSQL)
- `studio.auth`, `studio.accounts`, `studio.admin` — sign-in and admin

Both apps share the same data folder (`DATA_DIR`), job store, and auth/session model. They are separate FastAPI apps but can run side-by-side on different ports.
