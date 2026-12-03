# Leviathon Development

This guide covers local setup, running tests, and contributing to Leviathon.

## Local Setup

### 1. Clone / Locate the Repo

Leviathon lives inside the PeakCut monorepo at `D:\CODE\Leviation`. On Windows, use a short, permanent path like `C:\peakcut` to avoid the 260-character path limit that breaks ffmpeg caption rendering.

> See the root [`AGENTS.md`](D:\CODE\Leviation\AGENTS.md) for installation and folder-moving guidance.

### 2. Create the Virtual Environment

```powershell
# From D:\CODE\Leviation
uv venv .venv
.venv\Scripts\activate
uv pip install -r requirements.txt
```

`requirements.txt` includes: fastapi, httpx, numpy, psycopg, python-multipart, sherpa-onnx, soundfile, SQLAlchemy, uvicorn, yt-dlp, pillow, pycairo, edge-tts, faster-whisper, google-genai, opencv-python-headless.

### 3. Install ffmpeg

Leviathon and PeakCut require ffmpeg on the system PATH. Download from https://ffmpeg.org or use a package manager.

### 4. Create `.env`

Copy `.env.example` to `.env` and adjust:

```ini
PEAKCUT_DATA=C:\peakcut\data
PEAKCUT_PORT=8765
PEAKCUT_HOST=127.0.0.1
PEAKCUT_ACCOUNTS=0
PEAKCUT_AI_PROVIDER=gemini
PEAKCUT_VIDEO_PROVIDER=none
PEAKCUT_TTS_PROVIDER=edge
PEAKCUT_VIDEO_IMAGE_PROVIDER=pollinations
```

Secrets go in `.env` or `*_FILE` paths — never in tracked files.

### 5. Fetch the Speech Model (optional, for captions/alignment)

```powershell
.venv\Scripts\python.exe -m studio.fetch_model          # English (~480 MB)
.venv\Scripts\python.exe -m studio.fetch_model ar       # Arabic (~107 MB)
```

### 6. Run

```powershell
.venv\Scripts\python.exe -m leviathon
# → http://127.0.0.1:8765
```

## Running Tests

Leviathon has its own test suite:

```powershell
.venv\Scripts\python.exe tests\test_leviathon.py
```

The PeakCut test runner starts a throwaway server on a spare port:

```powershell
.venv\Scripts\python.exe tests\run.py
```

Run both before and after any change to `leviathon/` or `studio/`.

## Project Structure (leviathon/)

| File | Purpose |
|---|---|
| `server.py` | FastAPI app + all routes |
| `pipeline.py` | 5-layer job orchestrator |
| `router.py` | Multi-provider AI caller + per-layer model scoring |
| `providers.py` | Media provider catalogs + AI backup pool |
| `layers/story.py` | Layer 1: hooks + storyboard |
| `layers/voice.py` | Layer 2: voiceover + word alignment |
| `layers/visuals.py` | Layer 3: visuals + assembly |
| `layers/thumbnail.py` | Layer 4: thumbnail studio |
| `layers/publish.py` | Layer 5: SEO + upload |
| `skills.py` | 6 built-in 2D production skills |
| `skill_director.py` | PyCairo → FFmpeg 30fps puppet renderer |
| `horror_engine.py` | Shared 2D drawing primitives |
| `hyperframes_engine.py` | GSAP 24fps motion-card renderer |
| `videogen.py` | Scene asset generation |
| `voiceover.py` | TTS per scene |
| `watermark.py` | Watermark removal (video + images) |
| `whisper_align.py` | Hybrid word alignment |
| `scriptgen.py` | Topic → script helper |
| `assemble.py` | Delegates to studio.render.assemble_short() |
| `sfx.py` | Sound effect presets |
| `storyboards.py` | Saved script library |
| `web/index.html` | SPA frontend |
| `config.py` | Shares studio.config settings |

## Adding a New Feature

1. **Backend route** — Add to `leviathon/server.py` following the existing pattern (`@app.post(...)`, `Body(...)`, `HTTPException`)
2. **Frontend** — Update `leviathon/web/index.html` (single-file SPA, vanilla JS)
3. **Tests** — Add coverage to `tests/test_leviathon.py`
4. **Docs** — Update this `docs/` folder

## Code Style

- Follow the existing file's conventions (docstrings, type hints, `# noqa: BLE001` for broad excepts)
- Secrets from env / `*_FILE`, never hardcoded
- User context from `ctx.uid()` / `ctx.as_user()`, never request body
- Call `ctx.bump()` when something the user can see changes
- Plain HTML/CSS/JS frontend; dark minimal palette; no shadows; hover states change color only

## Contributing

1. Fork the repo
2. Create a feature branch
3. Make your change + tests + docs
4. Run `tests/test_leviathon.py` and `tests/run.py`
5. Open a pull request

Use Conventional Commit messages when committing (e.g. `feat: add custom voice upload`).
