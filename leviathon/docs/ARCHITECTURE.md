# Leviathon Architecture

Leviathon is a layered AI video generation system built on top of PeakCut's `studio/` package. It follows a strict **5-layer pipeline** where each layer produces inputs for the next.

## Module Map

```
leviathon/
├── __main__.py         # Entry point: python -m leviathon
├── config.py           # Shares studio.config settings (host, port, data dir)
├── server.py           # FastAPI app: all HTTP routes, lifespan, middleware
├── pipeline.py         # 5-layer job orchestrator (create + run + recover)
├── providers.py        # Media provider catalogs + AI backup pool
├── router.py           # Multi-provider AI caller + per-layer model scoring
├── scriptgen.py        # Topic → script helper (thin wrapper over studio.scriptgen)
├── assemble.py         # Delegates to studio.render.assemble_short()
├── sfx.py              # Sound effect presets and mastering
├── skills.py           # Six built-in 2D production skill definitions
├── skill_director.py   # PyCairo → FFmpeg 30fps puppet renderer
├── horror_engine.py    # Shared 2D drawing primitives (rooms, puppets, effects)
├── hyperframes_engine.py  # GSAP/HTML 24fps motion-card renderer
├── storyboards.py      # Saved script library (CRUD)
├── videogen.py         # Scene asset generation (video + image engines)
├── voiceover.py        # TTS per scene (Edge, Gemini, ElevenLabs, OpenAI, Azure)
├── watermark.py        # Watermark removal (video + images)
├── whisper_align.py    # Hybrid word-level alignment (faster-whisper → sherpa-onnx)
├── layers/
│   ├── __init__.py
│   ├── story.py        # Layer 1: hooks + storyboard (AI text generation)
│   ├── voice.py        # Layer 2: voiceover synthesis + word timeline
│   ├── visuals.py      # Layer 3: visual assets + video assembly
│   ├── thumbnail.py    # Layer 4: high-CTR key art
│   └── publish.py      # Layer 5: SEO + direct upload
└── web/
    └── index.html      # Single-file SPA frontend
```

## The 5-Layer Pipeline

### Layer 1 — Story & Viral Hooks (`layers/story.py`)
- **Input:** topic, duration, scene count, aspect, language, chosen hook, visual style, video skill, notes
- **AI call:** `router.call_layer_text("hooks", ...)` → 10 scored hooks; then `call_layer_text("story", ...)` → structured storyboard JSON
- **Output:** `{title, description, hashtags, thumbnail_prompt, thumbnail_text, scenes:[{chapter, prompt, image_prompt, voiceover, duration}]}`
- **Schema:** `STORYBOARD_SCHEMA` (title, description, hashtags, scenes array)

### Layer 2 — Voiceover & Word Alignment (`layers/voice.py`, `voiceover.py`)
- **Input:** script scenes, language, voice, TTS provider, voice style, optional custom voice file
- **TTS engines:** Edge (free, word-synced), Gemini 3.8 Flash TTS, VoiceStudio (local :3900), ElevenLabs, OpenAI, Azure
- **Word alignment:** faster-whisper → sherpa-onnx → Whisper API fallback for non-Edge TTS
- **Custom voice:** uploaded audio copied to every scene; caption timing estimated from scene text
- **Output:** `{voiceovers:[{path, duration, words}], words:[{w, s, e}], total_duration, engine, model}`

### Layer 3 — Visuals & Assembly (`layers/visuals.py`, `skill_director.py`, `videogen.py`)
- **Visual engines:** `skill_2d` (PyCairo puppets), `hyperframes` (GSAP motion cards), `pollinations`, `gemini_omni`, `gemini_banana`, `auto`
- **Skill system:** 6 built-in skills + user-uploaded `.md` skills; each pairs story blueprint + voice style + PyCairo engine
- **Assembly:** `studio.render.assemble_short()` — scenes + voiceover + captions + hook + SFX → final MP4
- **Output:** `{assets:[{kind, path, duration}], engine, model, style_preset}`

### Layer 4 — Thumbnail Studio (`layers/thumbnail.py`)
- **Input:** title, headline, aspect, prompt, overlay settings
- **Engines:** Pollinations Flux, skill_2d, Gemini Nano Banana, Hugging Face FLUX, HyperFrames snapshot
- **Output:** thumbnail image + metadata (engine, model, headline, overlay text, accent, text position, font scale)

### Layer 5 — SEO & Upload (`layers/publish.py`)
- **Input:** topic, title, description, scenes, durations, aspect, language, model override
- **AI call:** `router.call_layer_text("seo", ...)` → tagline, title, description, hashtags (+ chapters for 16:9)
- **Fallback:** heuristic metadata if AI fails (never blocks video completion)
- **Output:** `{tagline, title, description, hashtags, model, provider, tokens}`

## AI Router (`router.py`)

- **Providers:** Gemini, Anthropic, OpenAI-compatible (OpenRouter, Groq, DeepSeek, Ollama, LM Studio, custom)
- **Per-layer scoring:** `score_text_model()` ranks models specifically for hooks, story, or SEO
- **Fallback chain:** tries selected model first, then falls back through ranked candidates
- **Budget handling:** detects OpenRouter "can only afford" errors and retries with lower `max_tokens`
- **No global state:** `call_provider_direct()` never mutates `studio.ai._saved`

## Data Flow

```
User topic
    │
    ▼
POST /api/script          Layer 1: hooks + storyboard
    │
    ▼
POST /api/voices/upload   (optional) custom voice file
    │
    ▼
POST /api/videos          Layer 2: voiceover synthesis
                          Layer 3: visual assets + assembly → final MP4
                          Layer 4: thumbnail
                          Layer 5: SEO + optional upload
    │
    ▼
Job queued in studio.jobs (fair queue, per-user)
    │
    ▼
Poll /api/sync for progress
    │
    ▼
GET /media/{jid}/{name}   Download final MP4 / thumbnail
```

## Context & Auth

- `ctx.uid()` — who is asking (from session cookie, never request body)
- `ctx.as_user(u)` — background threads set user context themselves
- `ctx.bump()` — call whenever something the user can see changes; `/api/sync` polls this counter
- `PEAKCUT_ACCOUNTS=0` (default): single built-in owner, no sign-in
- `PEAKCUT_ACCOUNTS=1`: multi-user with email/Google sign-in

## File Locations (runtime)

| File | Purpose |
|---|---|
| `DATA_DIR/leviathon_ai_pool.json` | AI provider backup pool (persisted) |
| `DATA_DIR/leviathon_layers.json` | Per-layer routing overrides (persisted) |
| `DATA_DIR/leviathon_media.json` | Video/image/TTS provider settings (persisted) |
| `DATA_DIR/users/<uid>/jobs/<jid>/` | Per-job folder (script, assets, words.json, clips/final.mp4, job.json) |
| `DATA_DIR/users/<uid>/jobs/<jid>/assets/` | Generated scene images/videos and voiceovers |
| `DATA_DIR/users/<uid>/jobs/<jid>/clips/` | Final MP4 + thumbnail JPG |
| `DATA_DIR/video-assets/` | Shared generated assets directory |
