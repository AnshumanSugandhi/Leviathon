# OpenCode Local Execution Handoff — Leviathon `remotion_3d` Upgrade

Drop this file into the root of your local `Leviathon` repository alongside `leviathon_remotion3d_upgrade.zip`, then tell OpenCode:

> Read `HANDOFF_OPENCODE.md` and execute Steps 1 through 5 in order. Stop immediately on any failing command and print the exact error log.

## Guardrails for OpenCode

- Create and work on a new branch (`feat/remotion-3d`) before overwriting any files.
- Never commit `.env`, `data/`, `node_modules/`, or API keys.
- Never delete existing user jobs or `DATA_DIR`.
- Always set `TEMP` and `TMP` to a local scratch folder inside the repo (for example `tmp_remotion/`) before running Remotion renders, and delete `remotion-webpack-bundle-*` / `puppeteer_dev_chrome_profile-*` folders afterward.

## Step 1 — Branch & Apply Upgrade Archive

```bash
git checkout -b feat/remotion-3d
python -c "import zipfile; zipfile.ZipFile('leviathon_remotion3d_upgrade.zip').extractall('.')"
git status --short
```

**Verify:**
- Modified files: `leviathon/layers/voice.py`, `leviathon/layers/visuals.py`, `leviathon/pipeline.py`, `leviathon/providers.py`, `leviathon/router.py`, `leviathon/server.py`, `leviathon/skills.py`.
- Added folder: `leviathon/remotion_3d/` (including `template_project/src/` with `lights.ts`, `shade.ts`, `ink.ts`, `lensblur.ts`, `grade.ts`, `cardshade.ts`, `toon.ts`, `paint.ts`, `sets.ts`, `actors.ts`, `EpisodePlayer.tsx`).

## Step 2 — Python Syntax & Backend Checks

```bash
.venv\Scripts\python.exe -m py_compile ^
  leviathon/layers/voice.py ^
  leviathon/layers/visuals.py ^
  leviathon/pipeline.py ^
  leviathon/providers.py ^
  leviathon/router.py ^
  leviathon/server.py ^
  leviathon/skills.py ^
  leviathon/remotion_3d/schema.py ^
  leviathon/remotion_3d/director.py ^
  leviathon/remotion_3d/qa.py ^
  leviathon/remotion_3d/renderer.py
```

Then run the existing test suite to confirm zero regressions:

```bash
.venv\Scripts\python.exe tests\test_leviathon.py
```

## Step 3 — Install & Typecheck Remotion 3D Engine

```bash
cd leviathon\remotion_3d\template_project
npm install
npm run typecheck
```

If `npm run typecheck` reports any TypeScript error, **stop and paste the exact `tsc` output** back for a targeted fix before attempting a render.

## Step 4 — Fast 0.5x Still Render Smoke Test

From `leviathon\remotion_3d\template_project`:

```powershell
$env:TEMP = (Resolve-Path "..\..\..").Path + "\tmp_remotion"
$env:TMP  = $env:TEMP
New-Item -ItemType Directory -Force -Path $env:TEMP | Out-Null
New-Item -ItemType Directory -Force -Path "out" | Out-Null

node scripts/render-stills.mjs out/smoke_ 30,90 0.5
```

**Verify:**
- `out/smoke_0030.png` and `out/smoke_0090.png` exist and are > 20 KB each.
- Clean up `tmp_remotion/` after the check completes.

## Step 5 — Boot Leviathon & Verify API Routes

From the repository root:

```bash
.venv\Scripts\python.exe -m leviathon
```

In a second terminal, verify the new skill and engine are live:

```bash
curl -s http://127.0.0.1:8765/api/skills
curl -s http://127.0.0.1:8765/api/layers/config
```

**Verify:**
- `/api/skills` returns `cartoon_3d_short` in `built_in`.
- `/api/layers/config` lists the `director` layer and `remotion_3d` in `visuals` candidates.

## Report Back Template (for Review)

When finished (or if blocked), paste this summary back into chat:

- **Step 1 (Extract):** Pass / Fail
- **Step 2 (Python compile + tests):** Pass / Fail (paste exact traceback if failed)
- **Step 3 (`npm install` + `typecheck`):** Pass / Fail (paste exact `tsc` lines if failed)
- **Step 4 (Still render smoke test):** Pass / Fail (include file sizes of `smoke_0030.png` & `smoke_0090.png`)
- **Step 5 (Server & API check):** Pass / Fail
