---
trigger: always_on
description: Core guardrails for Leviathon Lab and LV Studio
---

# Project Rules (Always On)

Canonical reference: `docs/RULES.md`. Follow these non-negotiable guardrails on every turn:

1. **Production Read-Only in Lab Sprints**: Never modify `backend/`, `frontend/`, `engines/remotion-3d/`, or `colab/` unless explicitly instructed for a Factory sprint.
2. **No Local Rendering**: Never run Remotion/Chromium locally (8GB RAM limit). Dispatch all renders to the Colab/Kaggle T4 HTTP worker.
3. **Colab T4 Zero-Flicker Flags**: Always enforce `--gl=angle-egl --chrome-mode=headless-shell --concurrency=1 --image-format=png`.
4. **Script/Audio Separation**: `tts_devanagari.txt` = pure Devanagari Hinglish; `script.json` & `words.json` captions = clean Romanized Hinglish.
5. **Verify Before Done**: Run `pytest`, `npx tsc --noEmit`, or `--help` smoke tests after edits. Use `uv` and `$env:PYTHONUTF8="1"` in PowerShell.
6. **Graphify & Git**: Check `graphify-out/GRAPH_REPORT.md` before cross-file edits. Never run `git commit` without explicit user approval.
