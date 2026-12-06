# Leviathon Studio v2

Clean, standalone 5-Layer AI Short-Form Video Studio (decoupled from PeakCut & Watermark Remover).

## Repository Structure

```text
Leviathon/
├── backend/              # Modular FastAPI backend (Zero PeakCut dependencies)
│   ├── app/
│   │   ├── main.py       # FastAPI app + CORS + modular routers
│   │   ├── api/routes/   # studio.py, skills.py, colab.py
│   │   ├── core/         # config.py, jobs.py, llm.py, media.py
│   │   ├── layers/       # story.py (L1), voice.py (L2), publish.py (L5)
│   │   ├── engines/      # remotion_3d/ (L3), colab_client.py
│   │   └── skills/       # Unified multi-layer .md skill registry
│   └── requirements.txt
├── frontend/             # Dedicated React + Vite + TypeScript frontend
├── engines/
│   └── remotion-3d/      # Fixed Three.js + Remotion 3D engine (real 3D sets & 2D actors)
├── skills/               # Drop-in .md skills wired into Layers 1, 3, and 5
└── colab/
    └── leviathon_unified_colab_gpu_worker.ipynb  # Free Colab T4 GPU worker (TTS + Remotion 3D)
```

## Quick Start (Windows / Linux)

1. **Backend (FastAPI on port 8765)**:
   ```bash
   cp .env.example .env   # Add GROQ_API_KEY, GEMINI_API_KEY, ELEVENLABS_API_KEY
   uv venv
   uv pip install -r backend/requirements.txt
   uv run uvicorn backend.app.main:app --host 127.0.0.1 --port 8765
   ```
2. **Frontend (Vite + React on port 5173)**:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
3. **Layer 2 & 3 GPU offload (free Colab T4)**:
   - Open `colab/leviathon_unified_colab_gpu_worker.ipynb` in Google Colab (T4 GPU), run Cells 1→6, paste the printed tunnel URL into the **Colab GPU** tab. The URL is remembered in `data/colab_worker_url.txt`, so a backend restart keeps it.
   - Cell 6 uses a **cloudflared quick tunnel** and falls back to **ngrok** when Cloudflare rate-limits it (HTTP 429). Add a `NGROK_AUTHTOKEN` Colab secret to enable the fallback, and `NGROK_DOMAIN` (free static `*.ngrok-free.app` domain) to get a URL that survives runtime restarts.
   - The unified worker serves **`POST /tts`** (XTTS-v2 voice cloning / optional Indic-Parler-TTS) and **`POST /render`** (Remotion 3D) on one tunnel.
   - **Local fallback**: Run `npm install` inside `engines/remotion-3d`.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/healthz` | App health, active/total jobs, Colab configured flag |
| POST | `/api/hooks` | Generate viral hook options |
| POST | `/api/script` | Generate a structured storyboard |
| POST | `/api/jobs` | Queue a full 5-layer episode |
| GET | `/api/jobs` | List jobs |
| GET | `/api/jobs/{id}` | Job detail + layer progress |
| GET | `/api/jobs/{id}/video` | Stream the rendered MP4 |
| GET | `/api/skills` | List repo + uploaded skills |
| POST | `/api/skills/upload` | Upload a `.md` skill |
| DELETE | `/api/skills/{id}` | Delete an uploaded skill |
| GET | `/api/colab/status` | Colab worker health (cached 15s, never blocks the UI; `?fresh=1` forces a probe) |
| GET | `/api/colab/diagnose` | DNS / TCP / `/health` timings for a slow or dead tunnel |
| POST | `/api/colab/config` | Save + test the tunnel URL (persisted to `data/colab_worker_url.txt`) |

## Verification

```bash
python -m compileall backend
cd engines/remotion-3d && npm run typecheck
cd frontend && npm install && npm run build
```
