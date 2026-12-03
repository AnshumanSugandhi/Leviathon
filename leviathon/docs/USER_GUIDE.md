# Leviathon User Guide

This guide walks you through creating your first AI-generated video with Leviathon, from topic to finished MP4.

## Prerequisites

1. **PeakCut/Leviathon installed** — the repo at `D:\CODE\Leviation` (or wherever you cloned it)
2. **Python 3.10+** with the `.venv` at `D:\CODE\Leviation\.venv`
3. **ffmpeg** installed and on your PATH
4. An AI provider key (optional for offline mode; required for AI script/storyboard/voice generation)

## Step 1: Start the Server

```powershell
# From D:\CODE\Leviation
.venv\Scripts\python.exe -m leviathon
```

Open your browser to **`http://127.0.0.1:8765`**.

> Leviathon is a single-page app. Everything happens in one browser tab — no build step, no separate frontend server.

## Step 2: Set Up Your AI Provider (Layer 0 / AI Page)

Before generating scripts, connect an AI provider:

1. Go to the **AI** page (or `/api/ai` settings)
2. Choose a provider: Gemini, OpenAI, Groq, OpenRouter, Anthropic, Ollama, or custom
3. Paste your API key and (optionally) a base URL and model list
4. Save

Leviathon's router will use your primary provider with automatic fallback to backup providers you add under **AI Pool**.

> **Free offline option:** If you have no AI key, you can still render videos using the built-in topic draft (write your own script in Layer 1) and HyperFrames visuals + Edge TTS voiceover — no API calls needed.

## Step 3: Layer 1 — Write the Script

Go to **Layer 01 · Story & Hooks**:

1. Enter your **topic** (e.g. "Zombie apocalypse survival day 1")
2. Choose **aspect ratio** (9:16 for Shorts, 16:9 for YouTube, 1:1 for square)
3. Set **duration** (e.g. 30 seconds) and **scene count** (e.g. 6)
4. Optionally pick a **video skill** (horror, mystery, explainer, storytime, true crime, mythology)
5. Click **Generate Hooks** — get 10 scored opening lines
6. Pick your favorite hook, then click **Generate Storyboard**

The AI produces a full script: title, description, hashtags, thumbnail brief, and scenes with chapters, visual prompts, and voiceover lines. You can edit any field directly in the review dialog.

## Step 4: Layer 2 — Choose the Voice

Go to **Layer 02 · Voice & Audio**:

1. Pick a **TTS provider**: Edge (free, no key), Gemini TTS, ElevenLabs, OpenAI, Azure, or VoiceStudio (local :3900)
2. Choose a **voice** and **delivery style** (storyteller, hype_shorts, documentary, suspense, comic, conversational)
3. Set the **language** (en, hi, ar, es, fr, de, pt, ja, ur, etc.)
4. Click **Audition** to hear a sample with your chosen style

**Or upload a custom voice:**
1. Click **Upload Voice** and choose an mp3/wav/m4a file
2. That audio will be used for every scene instead of TTS
3. Caption timing is estimated from your scene text so captions stay in sync

## Step 5: Layer 3 — Build the Video

Go to **Layer 03 · Video Studio**. This page pulls in your script from Layer 1 and voice from Layer 2 automatically.

### Configure
- **Aspect ratio** and **caption style** (bounce, hype, clean)
- **Burn captions** on/off

### Choose a Skill
Pick one of the 6 built-in 2D production skills, or upload your own `.md` skill file:
- **Horror Cutout Studio** — cutout puppets, lanterns, Indian rooms, suspense
- **Lineless Dark Mystery** — flat vectors, night vignettes, glowing eyes
- **Mythology Cosmos** — temples, serpents, golden embers, sage narrators
- **Explainer Presenter** — studio deck, waveforms, bar charts, host puppet
- **Storytime Cartoon** — bright rooms, comedic expressions, bounce captions
- **True Crime Dossier** — midnight study, evidence board, pendulum clock

Uploaded skills appear with an "Uploaded" pill. See [`SKILL_UPLOAD.md`](SKILL_UPLOAD.md) for the `.md` format.

### Choose AI Model / Visual Engine
- **skill_2d** — PyCairo 30fps lip-synced puppets (zero API key)
- **hyperframes** — GSAP 24fps motion cards (zero API key)
- **pollinations** — free AI images/video
- **gemini_omni** — native AI video (needs Gemini key)
- **gemini_banana** — AI still images (needs Gemini key)
- **auto** — router decides

Optionally enter an **AI model id** (e.g. `gemini-4-neon`) to override the router's pick.

### Custom Voice (optional)
If you uploaded a custom voice in Layer 2, it shows here as active. It will narrate every scene.

### Create
1. Click **Preview 3s Skill Clip** to audition Scene 1 with lip-synced audio
2. Click **Create Output Video →** to queue the full job
3. Track progress in **Videos** — the job runs through all 5 layers with per-stage progress

## Step 6: Layer 4 — Thumbnail

Once the video is done, go to **Layer 04 · Thumbnail Studio** to generate or restyle the cover image:
- Choose headline, accent color, text position, font scale
- Pick engine (Pollinations, skill_2d, Gemini, HyperFrames)
- Preview before/after

## Step 7: Layer 5 — SEO & Publish

Go to **Layer 05 · SEO & Publish**:
- Review AI-optimized title, description, hashtags, and chapters
- Connect YouTube/Instagram/TikTok accounts (if you want auto-post)
- Choose post now or schedule
- Click **Post**

## Step 8: Download

Go to **Videos**, find your finished job, and click **Download MP4**. The file is at:

```
DATA_DIR/users/<uid>/jobs/<jid>/clips/final.mp4
```

## Re-using Finished Videos

From Layer 3, click **Load Scenes** on any finished video to:
- Inspect individual scene assets
- Edit scene prompts
- Regenerate a single scene with a different skill/engine
- Re-synthesize voiceover with a new voice
- Re-render with new captions/style/hook

## Tips for Viral Shorts

- **Keep it tight:** 15–30 seconds maximizes completion rate
- **Hook in 3 seconds:** Start mid-tension, contradiction, or secret reveal
- **Loop the ending:** End on "…because" so replays flow back into the opening line
- **Word-by-word captions:** Animate key words in white bold with yellow/red highlights
- **One clear subject per scene:** Avoid cluttered compositions
