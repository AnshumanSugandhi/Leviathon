# Leviathon Setup Pack — New Machine

Run this on any Windows machine to get Leviathon Studio up and running. You only need to provide your own API keys.

## What's Included

- Full Leviathon source code (`leviathon/`)
- All 6 production skills (`leviathon/skills.py`)
- Custom voice upload + custom `.md` skill upload features
- Watermark remover (video + images) (`watermark_remover/`)
- 10 documentation files (`leviathon/docs/`)
- Setup script (`leviathon/setup.ps1`)
- Environment template (`leviathon/.env.example`)

---

## Step 0: Where to Put It

**Use a short, permanent folder.** On Windows, don't clone into a temp or scratch directory (long paths break ffmpeg caption rendering).

Recommended:
- Windows: `C:\peakcut`
- Mac/Linux: `~/peakcut`

Clone the repo there:
```bash
git clone https://github.com/AnshumanSugandhi/Leviathon.git C:\peakcut
cd C:\peakcut
```

---

## Step 1: Run the Setup Script

Open PowerShell in `C:\peakcut` and run:

```powershell
Set-ExecutionPolicy RemoteSigned -Scope CurrentUser -Force
.\leviathon\setup.ps1
```

The script will:
1. Check Python 3.10+ and ffmpeg are installed
2. Create a `.venv` and install `requirements.txt`
3. Copy `leviathon/.env.example` → `.env`
4. Optionally download the English speech model (~480 MB)
5. Offer to launch Leviathon

If you prefer to do it manually, see "Manual Setup" below.

---

## Step 2: Add Your API Keys

Edit `C:\peakcut\.env` and fill in the keys you want to use. You write these yourself — none are included in the repo.

**Minimum needed to generate AI videos:**
```ini
PEAKCUT_AI_PROVIDER=gemini
PEAKCUT_AI_KEY=your_gemini_api_key_here
```

Other providers you can use instead/additionally:
```ini
PEAKCUT_AI_PROVIDER=openai
PEAKCUT_AI_KEY=your_openai_key_here
PEAKCUT_AI_PROVIDER=groq
PEAKCUT_AI_KEY=your_groq_key_here
PEAKCUT_AI_PROVIDER=openrouter
PEAKCUT_AI_KEY=your_openrouter_key_here
```

**Video / image / TTS providers (optional — leave `none`/`edge` for free offline mode):**
```ini
PEAKCUT_VIDEO_PROVIDER=none
PEAKCUT_VIDEO_IMAGE_PROVIDER=pollinations
PEAKCUT_TTS_PROVIDER=edge
```

Save `.env` when done. Secrets are never committed to git.

---

## Step 3: Start Leviathon

```powershell
cd C:\peakcut
.venv\Scripts\python.exe -m leviathon
```

Open your browser to: **`http://127.0.0.1:8765`**

---

## Manual Setup (without the script)

```powershell
# 1. Create venv
python -m venv .venv
.venv\Scripts\Activate.ps1

# 2. Install requirements
pip install -r requirements.txt

# 3. Copy env template and edit it
Copy-Item leviathon\.env.example .env
# Edit .env with your API keys

# 4. Download speech model (optional, for captions)
python -m studio.fetch_model

# 5. Run
python -m leviathon
```

---

## The 6 Production Skills

All skills are in `leviathon/skills.py` and included by default:

| Skill | Name | Style | Best For |
|---|---|---|---|
| `horror_cutout_studio` | Manish Tech 2D Horror Studio | Cutout puppet, 30fps | Horror/suspense |
| `lineless_dark_mystery` | Lineless Dark Cinema Mystery | Lineless 2D, 30fps | Mystery/noir |
| `mythology_cosmos_2d` | Mythology, Serpents & Folklore 2D | Mythic 2D, 30fps | Mythology/folklore |
| `explainer_presenter_2d` | Tech & AI Studio Explainer | Explainer studio, 30fps | Tech/educational |
| `storytime_cartoon_2d` | Daytime 2D Storytime & Comedy | Daytime 2D, 30fps | Comedy/storytime |
| `true_crime_dossier` | Midnight Noir & Casefile Doc | Noir doc, 30fps | True crime |

You can also upload your own `.md` skill file from Layer 03 in the UI (see `leviathon/docs/SKILL_UPLOAD.md`).

---

## Custom Voice & Custom Skills

Both features are built in:

- **Custom voice:** Upload an mp3/wav/m4a on Layer 03 to narrate every scene instead of TTS (see `leviathon/docs/CUSTOM_VOICE.md`)
- **Custom skill:** Upload a `.md` skill definition file on Layer 03 (see `leviathon/docs/SKILL_UPLOAD.md`)

---

## Full Documentation

All docs live in `leviathon/docs/`:

| File | Purpose |
|---|---|
| `OVERVIEW.md` | What Leviathon is, 5 layers, tech stack |
| `ARCHITECTURE.md` | Module map, data flow, AI router |
| `API_REFERENCE.md` | Every route with request/response shapes |
| `USER_GUIDE.md` | Step-by-step: topic → finished MP4 |
| `DEVELOPMENT.md` | Local setup, tests, contributing |
| `SCOPE.md` | What Leviathon does / doesn't do, limits |
| `PROJECT_HISTORY.md` | How Leviathon evolved from PeakCut |
| `SETUP_PACK.md` | This file |
| `CUSTOM_VOICE.md` | Custom voice upload guide |
| `SKILL_UPLOAD.md` | Custom `.md` skill upload guide |

---

## System Requirements

- **OS:** Windows 10/11 (also works on Mac/Linux)
- **Python:** 3.10+
- **RAM:** 8 GB minimum (matches your HP EliteBook)
- **ffmpeg:** Required (for video rendering and captions)
- **Disk:** ~5 GB for code + models + generated videos
- **GPU:** Optional. AI video/image providers run in the cloud; local rendering uses CPU.

---

## Ports

Leviathon runs on `http://127.0.0.1:8765` by default. Change `PEAKCUT_PORT` in `.env` if needed.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `DLL load failed` / path too long | Move the folder to `C:\peakcut` (short path) |
| `ffmpeg not found` | Install ffmpeg and add to PATH |
| `No AI key` | Set `PEAKCUT_AI_PROVIDER=gemini` and `PEAKCUT_AI_KEY` in `.env` |
| `ModuleNotFoundError` | Run `.venv\Scripts\python.exe -m pip install -r requirements.txt` |
| Captions out of sync | Download the speech model: `python -m studio.fetch_model` |

---

## License

MIT. See [`LICENSE`](D:\CODE\Leviation\LICENSE) and [`TRADEMARKS.md`](D:\CODE\Leviation\TRADEMARKS.md).
