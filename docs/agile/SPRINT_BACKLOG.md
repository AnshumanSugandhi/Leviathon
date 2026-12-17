# Sprint 0 Backlog — Graphify, Governance & Lab Foundation

**Sprint Goal:** Stand up Graphify code intelligence, lean governance/agile docs (Part 1), and the 5-Layer Lab CLI + Colab HTTP client + skills/skeletons (Part 2) without touching production code.

---

## Part 1: Graphify + Governance & Architecture Docs
- [x] `EP0-1` **(Hydrogen)** Run `graphify update .` (AST-only, 0 LLM tokens) and verify `graphify-out/GRAPH_REPORT.md` + `graph.json`.
- [x] `EP0-1b` **(Hydrogen)** Inspect `graphify-out/GRAPH_REPORT.md` and read-only contracts (`voice.py`, `director.py`, `schema.py`, `leviathon_final_t4_gpu_worker.ipynb`).
- [x] `EP0-2a` **(Hydrogen)** Create `AGENTS.md` (< 80 lines) with repo map, 5-layer flow, model routing, and doc pointer table.
- [x] `EP0-2b` **(Hydrogen)** Create `docs/RULES.md` and `.agents/rules/project-rules.md` (< 90 lines, `trigger: always_on` YAML frontmatter).
- [x] `EP0-2c` **(Hydrogen)** Create `docs/ARCHITECTURE.md`, `docs/DESIGN.md`, and `docs/MEMORY.md` (pre-seeded with 2026-12-16 verified facts).
- [x] `EP0-2d` **(Hydrogen)** Create `docs/agile/AGILE.md`, `docs/agile/PRODUCT_BACKLOG.md`, and `docs/agile/SPRINT_BACKLOG.md`.

## Part 2: Lab Scripts, Render Client, Skills & Skeletons (Next Prompt)
- [x] `EP0-3` **(auto:smart)** Build 5-Layer Lab CLI scripts (`extract_style_pack.py`, `prepare_audio.py`, `dispatch_gpu.py`, `log_experiment.py`) + `--help` smoke tests.
  - *Acceptance:* Creates `lab/scripts/*.py`; `uv run python lab/scripts/*.py --help` exits 0.
- [x] `EP0-4` **(auto:smart)** Build Colab/Kaggle HTTP render client (`dispatch_gpu.py`) & 5-band tile-flicker QA + `universal_gpu_worker.py`.
  - *Acceptance:* Talks to `/health`, `/render`, `/render/{job_id}`, `/render/{job_id}/result` with mandatory zero-flicker flags; passes unit/smoke test without local rendering.
- [x] `EP0-5` **(Hydrogen / auto:smart)** Create `lab/` episode/style skeletons (`remotion-3d`, `2d-chaipter`, `cel-anime`) and Antigravity Lab skills under `.agents/skills/`.
  - *Acceptance:* Directory structure matches `docs/ARCHITECTURE.md` and `docs/DESIGN.md`; `git status -s` shows zero modifications in `backend/`, `frontend/`, `engines/remotion-3d/`, `colab/`.

**Sprint 0 Status: COMPLETE**

---

# Sprint 1 Backlog — Control Proof (`remotion-3d`) & Lab Validation

**Sprint Goal:** Run the first full 5-layer Lab episode (`EP1-1`: ChupChaap Day 9 on `remotion-3d`) to validate L1–L5 end-to-end without touching production code.

- [x] `EP1-1` **(Human + Hydrogen)** Kick off Control Proof Day 9 (`remotion-3d` omniscient Kabir) L1 script + `tts_devanagari.txt`.
  - *Acceptance:* `script.json` (clean Romanized Hinglish) and `tts_devanagari.txt` (pure Devanagari) generated and paused for human VO.
