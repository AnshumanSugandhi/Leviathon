# Leviathon Studio v2.1

Clean, standalone 5-Layer AI Short-Form Video Studio — zero `studio`/PeakCut imports.

Dark creator studio UI (React + Vite + TypeScript) over a modular FastAPI + Pydantic v2 backend,
with free GPU offload to **Kaggle T4 x2** or **Google Colab T4**, voice cloning, a standalone
watermark remover and a post-render Frame Editor that can restyle or AI-patch a finished episode
without re-running Layers 1–2.

## Workspaces

The sidebar is fixed at 220px and contains exactly seven workspaces:

| Workspace | What it does |
| --- | --- |
| **Studio** | 5-layer creator: topic → hooks → storyboard → queue a job. Draft `0.5×` vs Final HD `1.0×` toggle, live 5-layer progress rail, 9:16 preview, cast-voice mapping. |
| **Frame Editor** | Frame scrubber + filmstrip, caption position/style/effect controls, click-to-pin AI edit markers, Draft→HD upgrade. |
| **Skills & IG Agent** | Category pills (`All`, `Instagram Agent`, `YouTube`, `Animation`), grouped skill list, `.md` uploader, multi-select chips, shows which layers each skill drives. |
| **Voice Clone** | Upload 6–10s reference clips (auto-transcoded to 22.05 kHz mono WAV), mirror them to the worker, audition lines through XTTS-v2 with ElevenLabs/Edge-TTS fallback. |
| **Watermark Remover** | Upload a clip/still, drag a rectangle over the badge, remove with `delogo`, `blur` or `crop`. Presets for Veo/Sora badges. |
| **GPU Worker (Kaggle / Colab)** | Two worker slots, connect/probe/diagnose, voice re-sync, provider API keys (values never echoed). |
| **Jobs Library** | Every job with thumbnail, layer state, publish pack and re-render options. |

## Repository Structure

```text
Leviathon/
├── backend/              # Modular FastAPI backend (zero PeakCut dependencies)
│   └── app/
│       ├── main.py       # FastAPI app + CORS + modular routers
│       ├── api/routes/   # studio, editor, skills, voices, watermark, worker, colab, settings
│       ├── core/         # config, jobs, llm, media
│       ├── layers/       # story (L1), voice (L2), publish (L5)
│       ├── engines/      # remotion_3d/ (L3), worker_client, colab_client
│       └── skills/       # Unified multi-layer .md skill registry
├── frontend/             # React + Vite + TypeScript studio (7 workspaces)
├── engines/remotion-3d/  # Three.js + Remotion 3D engine (sets, actors, captions, FX)
├── skills/               # Drop-in .md skills for Layers 1, 3 and 5
├── kaggle/               # Free Kaggle T4 x2 GPU worker notebook
└── colab/                # Free Colab T4 GPU worker notebook
```

## Quick Start (Windows / Linux)

1. **Backend (FastAPI on port 8765)**
   ```bash
   cp .env.example .env   # add GROQ_API_KEY (Gemini / OpenRouter / ElevenLabs optional)
   uv venv
   uv pip install -r backend/requirements.txt
   uv run uvicorn backend.app.main:app --host 127.0.0.1 --port 8765
   ```
2. **Frontend (Vite on port 5173)**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
3. **Layer 3 renderer dependencies** (needed for local rendering too)
   ```bash
   cd engines/remotion-3d && npm install
   ```

## Rendering: Draft vs HD, Local vs GPU

| Quality | Scale | Output | CRF | Typical use |
| --- | --- | --- | --- | --- |
| `draft` | `0.5` | 540×960 | 20 | fast staging review |
| `hd` | `1.0` | 1080×1920 | 16 | upload master |

Remotion/three.js rendering is CPU-raster + x264 bound. A local run measured **0.57 s/frame** at
1080×1920; with `concurrency = min(4, cores/2)` a 44 s episode lands in ≈13 min. A GPU worker only
helps through EGL-backed WebGL raster (`--gl=angle-egl`), so local rendering is a first-class path.

Re-renders (`restyle`, `ai-edits`, `draft → hd`) go through `render_from_props()`: they reuse the
stored `episode.json` + `remotion_props.json` + `mix.wav` and never re-run Layer 1 or Layer 2.

## GPU Worker (Kaggle T4 x2 / Colab T4)

- **Kaggle:** open `kaggle/leviathon_kaggle_gpu_worker.ipynb`, set *Accelerator = GPU T4 x2* and
  *Internet = On*, run Cells 1→6, then paste the printed `https://…trycloudflare.com` URL into
  **GPU Worker → Kaggle T4 x2**.
- **Colab:** open `colab/leviathon_unified_colab_gpu_worker.ipynb`, run Cells 1→5, then Cell 6 for
  the tunnel.
- The worker serves `GET /health`, `POST /voices/upload`, `POST /tts` (XTTS-v2) and an **async**
  `POST /render` → `job_id` → `GET /render/{id}` → `GET /render/{id}/result`. Async is mandatory:
  Cloudflare quick tunnels return HTTP 524 on requests open longer than ~100 s.
- Both notebooks update the checkout **in place** and refuse to run while `active_renders > 0`, so a
  long render never loses `node_modules` mid-flight.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/healthz` | App health, active/total jobs, worker kind, quality presets |
| POST | `/api/hooks` | Generate hook options |
| POST | `/api/script` | Generate a structured storyboard |
| POST | `/api/jobs` | Queue a 5-layer episode (`quality: "draft" \| "hd"`) |
| GET | `/api/jobs` | List jobs |
| GET | `/api/jobs/{id}` | Job detail + per-layer progress |
| GET | `/api/jobs/{id}/video` | Stream the rendered MP4 |
| GET | `/api/jobs/{id}/thumbnail` | Poster frame |
| GET | `/api/jobs/{id}/frames?fps=2` | Cached JPEG thumbnails + timestamp→`shot_id` map |
| GET | `/api/jobs/{id}/frames/{idx}` | Full-resolution PNG for one frame |
| POST | `/api/jobs/{id}/restyle` | Patch `captionConfig`/`fxConfig`, re-render Layer 3 only |
| POST | `/api/jobs/{id}/ai-edits` | Pinned annotations → Director LLM → patch those shots → re-render |
| POST | `/api/jobs/{id}/rerender` | Draft ↔ HD quality switch at the same edit state |
| GET | `/api/skills` | List repo + uploaded skills (category, layers, captions) |
| POST | `/api/skills/upload` | Upload a `.md` skill |
| DELETE | `/api/skills/{id}` | Delete an uploaded skill |
| GET | `/api/voices` | Local clips, remote-only names, sync state |
| POST | `/api/voices/upload` | Save a clip (22.05 kHz mono WAV) and push it to the worker |
| POST | `/api/voices/audition` | Return inline WAV audio from the worker / ElevenLabs / Edge-TTS |
| DELETE | `/api/voices/{name}` | Delete a clip locally and on the worker |
| GET | `/api/watermark/presets` | Badge presets + removal methods |
| POST | `/api/watermark/upload` | Preview PNG (frame 1) + real dimensions |
| POST | `/api/watermark/remove` | `{file_id, x, y, w, h, method}` or `{file_id, preset}` |
| GET | `/api/worker/status` | Cached `/health` of the active worker + both slots |
| POST | `/api/worker/config` | Save + test a worker URL under `kind: kaggle \| colab` |
| GET | `/api/worker/diagnose` | Per-phase probe of the active worker |
| POST | `/api/worker/voices/sync` | Re-push every local reference clip |
| GET | `/api/settings` | Configured providers (booleans + lengths, never values) |
| POST | `/api/settings/keys` | Upsert a provider key in `.env` |
| GET/POST | `/api/colab/*` | Legacy aliases for the worker routes |

## Skills

Each `.md` file declares frontmatter:

```yaml
---
id: ig_reel
name: Instagram Reels • Hook + Retention
category: instagram        # instagram | youtube | animation
layers: [story, director, publish]
captions: true
---
```

Then `## Story`, `## Director` and `## Publish` sections carry the prompt rules that get injected
into the matching layer. Uploaded skills land in the same registry and are filterable in
**Skills & IG Agent**.

## Verification

```bash
uv run python -m compileall backend
cd engines/remotion-3d && npm run typecheck
cd frontend && npm run build
```
