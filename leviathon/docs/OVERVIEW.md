# Leviathon Overview

Leviathon is the **AI Short & Long Video Studio** — a self-hosted tool that generates complete videos from a topic or idea, without needing any existing footage.

```
Topic → Script → Voiceover → Visuals → Thumbnail → SEO → Upload
```

## Core Idea

PeakCut (the sibling project in `studio/`) clips existing videos. Leviathon does the opposite: it **creates** videos from scratch using AI. You type a topic, and the system writes a script, synthesizes a voiceover, generates visuals per scene, designs a thumbnail, optimizes SEO, and can even post to your social accounts — all in one queue with per-stage progress.

## The 5 Layers

| Layer | What it does | Key files |
|---|---|---|
| **1 · Story & Hooks** | Writes 10 scored hooks + a full storyboard (title, scenes, voiceover lines, durations) | `layers/story.py` |
| **2 · Voiceover** | Synthesizes speech per scene + computes word-level caption timing | `layers/voice.py`, `voiceover.py` |
| **3 · Visuals** | Generates per-scene assets (2D puppets, AI video/images, motion cards) and assembles the final MP4 | `layers/visuals.py`, `skill_director.py`, `videogen.py` |
| **4 · Thumbnail** | Creates high-CTR key art with customizable headline and styling | `layers/thumbnail.py` |
| **5 · SEO & Publish** | Writes title, description, chapters, hashtags; optional direct upload | `layers/publish.py` |

## What You Can Build

- **YouTube Shorts / Reels / TikToks** (9:16, 15–60s)
- **Long-form YouTube videos** (16:9, chapters, SEO metadata)
- **Square videos** (1:1 for Instagram/LinkedIn)
- **2D animated explainers** with lip-synced puppets (PyCairo 30fps)
- **AI-generated cinematic scenes** (Gemini Omni video, Nano Banana images)
- **Custom-narrated videos** (upload your own mp3/wav/m4a voice)
- **Custom-branded styles** (upload `.md` skill files)

## Tech Stack

- **Backend:** Python, FastAPI, SQLAlchemy (SQLite/PostgreSQL), ffmpeg, OpenCV, PyCairo
- **AI:** Multi-provider router (Gemini, OpenAI, Anthropic, Groq, OpenRouter, Ollama, custom) with per-layer model scoring and fallback chains
- **TTS:** Edge (free), Gemini 3.8 Flash, ElevenLabs, OpenAI, Azure, VoiceStudio (local :3900)
- **Visual AI:** Pollinations, Hugging Face, ComfyUI, OpenHiggsfield/Fal, Gemini Omni, Nano Banana
- **Motion fallback:** HyperFrames GSAP 24fps HTML/CSS cards (zero API key)
- **Frontend:** Single-file vanilla JS SPA (`web/index.html`), dark minimal UI

## Shared Foundation

Leviathon is built on top of PeakCut's `studio/` package and reuses:
- Config, data folder, job fair queue, auth/session model
- AI provider settings and usage tracking
- Rendering, captions, posting, media download/probing
- Database tables and admin dashboard

Both apps share `DATA_DIR` and can run side-by-side on different ports.

## Files You'll Touch Most

| Path | What it is |
|---|---|
| `leviathon/server.py` | All HTTP routes |
| `leviathon/pipeline.py` | 5-layer job runner |
| `leviathon/router.py` | AI model routing + fallback |
| `leviathon/layers/story.py` | Script + hook generation |
| `leviathon/layers/voice.py` | Voiceover + word alignment |
| `leviathon/layers/visuals.py` | Visuals + final assembly |
| `leviathon/layers/thumbnail.py` | Thumbnail studio |
| `leviathon/layers/publish.py` | SEO + upload |
| `leviathon/skills.py` | Built-in 2D skills |
| `leviathon/skill_director.py` | PyCairo puppet renderer |
| `leviathon/watermark.py` | Watermark removal (video + images) |
| `leviathon/web/index.html` | SPA frontend |
| `tests/test_leviathon.py` | End-to-end test suite |

## Getting Started

1. `cd D:\CODE\Leviation`
2. `.venv\Scripts\python.exe -m leviathon`
3. Open `http://127.0.0.1:8765`
4. See [`docs/USER_GUIDE.md`](USER_GUIDE.md) for a step-by-step walkthrough

## License

MIT. See the root [`LICENSE`](D:\CODE\Leviation\LICENSE) and [`TRADEMARKS.md`](D:\CODE\Leviation\TRADEMARKS.md). The licence covers the code, not the PeakCut/Leviathon name or logo.
