# Product Backlog — Leviathon Lab & LV Studio

Prioritized Epics (`P0` = Critical Path, `P1` = Next Up, `P2` = Future Scale).

---

### EP0 (P0): Graphify, Agile Governance, 5-Layer Lab CLI & Multi-Engine Worker
- **Goal**: Establish zero-bloat governance, AST knowledge graph, and the standalone 5-Layer Lab CLI + Colab T4 worker client.
- **Stories**:
  - `EP0-1`: Build Graphify AST knowledge graph (`graphify-out/GRAPH_REPORT.md`, `graph.json`) — **Done (Sprint 0 Part 1)**
  - `EP0-2`: Create governance, architecture, design, memory, and agile docs (9 files) — **Done (Sprint 0 Part 1)**
  - `EP0-3`: Build 5-Layer Lab CLI (`lab/scripts/lab_cli.py`) covering L1–L5 episode lifecycle
  - `EP0-4`: Build Colab/Kaggle HTTP render client + 5-band tile-flicker QA (`lab/scripts/render_client.py`)
  - `EP0-5`: Add Antigravity Lab skills (`.agents/skills/`) and style/episode folder skeletons (`lab/`)

### EP1 (P0): Control Proof — Day 9 (`remotion-3d` Omniscient Kabir)
- **Goal**: Prove the Antigravity Lab 5-Layer pipeline end-to-end using our existing `remotion-3d` ChupChaap style.
- **Stories**:
  - `EP1-1`: L1 Story + `tts_devanagari.txt` generation for Day 9
  - `EP1-2`: L2 Human VO + FFmpeg polish + Groq Whisper `words.json` alignment
  - `EP1-3`: L3 Direct `render_props.json` + L4 Colab T4 render + 5-band QA -> `final.mp4`
  - `EP1-4`: L5 `publish_pack.md` + `meta.json` retention tracking

### EP2 (P0): 3-Clip Style Reverse-Engineering & 5–6 Video Sprints
- **Goal**: Reverse-engineer `2d-chaipter` and `cel-anime` from 3 reference clips and run 5–6 episode sprints to test Promotion Gate.
- **Stories**:
  - `EP2-1`: Build `extract_style_pack.py` (`refs/*.mp4` -> `contact_sheet.png` + `style_metrics.json`)
  - `EP2-2`: Synthesize `STYLE_BIBLE.md` + `tokens.json` for `2d-chaipter` and `cel-anime`
  - `EP2-3`: Produce 5–6 episode sprint for `2d-chaipter` and log `stayed_pct` / `avg_view_pct`
  - `EP2-4`: Produce 5–6 episode sprint for `cel-anime` and evaluate Promotion Gate

### EP3 (P1): Factory Promotion — Winning Lab Style Into LV Studio
- **Goal**: Promote the first gate-passing Lab style (`episodes >= 5`, `>= 2` at `stayed_pct >= 65%`, `avg_view_pct >= 85%`) into LV Studio.
- **Stories**:
  - `EP3-1`: Port winning `tokens.json` + director rules into `backend/app/engines/`
  - `EP3-2`: Wire style preset into `frontend/` Studio UI and add regression tests

### EP4 (P1): Parallel Colab/Kaggle Batch Render Queue + Multi-VM Dispatch
- **Goal**: Dispatch multiple episode renders concurrently across Colab and Kaggle T4 workers.
- **Stories**:
  - `EP4-1`: Multi-worker health registry & round-robin/least-busy dispatcher
  - `EP4-2`: Batch status dashboard & automatic retry on tunnel drop

### EP5 (P2): Automated YouTube Shorts / IG Reels Scheduling & Analytics Feedback Loop
- **Goal**: Automate post-publish scheduling and pull retention metrics back into `meta.json` for style scoring.
- **Stories**:
  - `EP5-1`: Scheduled upload adapter reading `publish_pack.md` + `final.mp4`
  - `EP5-2`: Automated retention fetcher updating `meta.json` and Promotion Gate status
