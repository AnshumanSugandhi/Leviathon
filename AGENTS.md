# AGENTS.md — Leviathon Lab & LV Studio

> Lean workspace index for Antigravity and OpenCode. Load only the doc you need.

## Repo Map
- `backend/` — LV Studio FastAPI factory (`app/layers/`, `app/engines/remotion_3d/`, `tests/`) **[Read-Only in Lab sprints]**
- `frontend/` — LV Studio React + Vite UI **[Read-Only in Lab sprints]**
- `engines/` — Remotion 3D (`engines/remotion-3d/src/`) & experimental 2D/cel-anime engines
- `colab/` — Colab T4 GPU worker notebook (`leviathon_final_t4_gpu_worker.ipynb`) **[Read-Only in Lab sprints]**
- `lab/` — Antigravity Lab workspace (`episodes/<style>/<ep_id>/`, `styles/`, `scripts/`)
- `docs/` — Governance, Architecture, Design, Memory, and Agile boards (`docs/agile/`)
- `.agents/` — Always-on rules (`.agents/rules/project-rules.md`) and Lab skills
- `graphify-out/` — AST code knowledge graph (`GRAPH_REPORT.md`, `graph.json`)

## 5-Layer Lab Flow
1. **L1 Story + Devanagari TTS**: Generate `script.json` (Romanized Hinglish) + `tts_devanagari.txt` (pure Devanagari). **Pause** for human VO.
2. **L2 User VO + Align**: Human drops `voice.mp3` -> FFmpeg silence-trim/loudnorm -> `voice_clean.mp3` + Groq Whisper `words.json`.
3. **L3 Direct**: Compile `render_props.json` (from `script.json` + `words.json` + style tokens).
4. **L4 Colab T4 Render + QA**: Dispatch to Colab/Kaggle T4 HTTP worker -> `final.mp4` -> 5-band tile-flicker QA.
5. **L5 Publish Pack + Metrics**: Generate `publish_pack.md` and log retention metrics in `meta.json`.

## Model Routing
| Task Type | Model |
| :--- | :--- |
| L1 scripts, 3-clip vision, planning | `Gemini 4 Hydrogen` |
| Coding, L3 directing, debugging | `auto:smart` |
| Free upstream timeouts (IST peak) | `auto:reliable` |
| Docs, changelogs, sprint boards | `auto:fast` |

## Standard PowerShell Commands
- Python env/run: `$env:PYTHONUTF8="1"; uv run <cmd>`
- Backend tests: `cd backend; uv run pytest`
- TypeScript check: `cd engines/remotion-3d; npx tsc --noEmit`
- Refresh Graphify: `graphify update .`

## Which Doc to Read When
| Need | Read |
| :--- | :--- |
| Hard rules & guardrails | `docs/RULES.md` |
| System & folder contracts | `docs/ARCHITECTURE.md` |
| Channels, 5-layer UX, 3-clip style | `docs/DESIGN.md` |
| Past bugs & environment gotchas | `docs/MEMORY.md` |
| Sprint process & Promotion Gate | `docs/agile/AGILE.md` |
| Epics & priorities | `docs/agile/PRODUCT_BACKLOG.md` |
| Current Sprint 0 tasks | `docs/agile/SPRINT_BACKLOG.md` |
| Codebase symbols & hubs | `graphify-out/GRAPH_REPORT.md` |
