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
    └── leviathon_layer3_gpu_worker.ipynb  # Free Google Colab T4 GPU Layer 3 worker
```

## Quick Start (Windows / Linux)

1. **Backend (FastAPI on port 8765)**:
   ```bash
   cp .env.example .env   # Add GROQ_API_KEY, GEMINI_API_KEY, ELEVENLABS_API_KEY
   python -m venv .venv
   .venv\Scripts\pip install -r backend/requirements.txt
   .venv\Scripts\uvicorn backend.app.main:app --host 127.0.0.1 --port 8765
   ```
2. **Frontend (Vite + React on port 5173)**:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
3. **Layer 3 Rendering**:
   - **Recommended (Fast T4 GPU)**: Open `colab/leviathon_layer3_gpu_worker.ipynb` in Google Colab (T4 GPU), run all cells, paste the `https://*.trycloudflare.com` URL into the **Colab GPU** tab.
   - **Local fallback**: Run `npm install` inside `engines/remotion-3d`.