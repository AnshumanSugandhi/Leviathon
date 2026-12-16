# Leviathon Engineering & Content Rules

Canonical source of truth for all non-negotiable guardrails in **Leviathon Lab** and **LV Studio**.

## 1. Read-Only Production Code During Lab Sprints
- **DO NOT** modify files in `backend/`, `frontend/`, `engines/remotion-3d/`, or `colab/` during Lab R&D sprints.
- Inspect them read-only to align contracts (`schema.py`, `director.py`, `voice.py`, `leviathon_final_t4_gpu_worker.ipynb`).
- Lab experiments, scripts, episodes, and style packs live exclusively under `lab/`, `docs/`, and `.agents/`.

## 2. Never Render Locally (8GB RAM Hardware Limit)
- Local workstation has 8GB RAM (i5-8350U). **Never** run local Remotion/Chromium renders or keep LV Studio dev servers running during Lab sprints.
- All video renders MUST be dispatched over HTTP to the Colab/Kaggle T4 GPU worker.

## 3. Mandatory Colab T4 Zero-Flicker Flags
- Every Remotion 3D render on Colab T4 must use:
  ```text
  --gl=angle-egl --chrome-mode=headless-shell --concurrency=1 --image-format=png
  ```
- Never use `chrome-for-testing` with `concurrency=2` for 3D renders; it triggers 5-band 384px vertical tile flicker.

## 4. Audio & Script Language Separation
- **TTS Narration (`tts_devanagari.txt`)**: Pure **Devanagari Hinglish** only (no Romanized English words where Devanagari phonetics belong, no stray JSX/tags).
- **On-Screen Captions (`script.json` / `words.json`)**: Clean **Romanized Hinglish** only (no Devanagari characters leaking into captions, no `{placeholder}` leaks, no engine jargon like `3D`, `CGI`, `HD`).

## 5. Verification Gate Before Reporting Done
- Every code or script edit must pass its relevant verification gate before completion:
  - Python: `cd backend; uv run pytest` (or `uv run python <script> --help` smoke test for Lab CLI tools).
  - TypeScript: `cd engines/remotion-3d; npx tsc --noEmit`.
  - Docs/Governance: verify line-count budgets, valid YAML frontmatter, and `git status -s`.
- Always use `uv` for Python execution/packages and `$env:PYTHONUTF8="1"` on Windows PowerShell.

## 6. Graph-First Navigation & Git Discipline
- Always query `graphify-out/GRAPH_REPORT.md` (or `graphify query` / `def` / `callers`) before cross-file edits.
- Run `graphify update .` after modifying code files.
- **Never** run `git commit`, `git push`, or destructive git commands without explicit user approval.
