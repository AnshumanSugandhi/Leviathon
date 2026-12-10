# AGENTS.md

## Tech Stack
- Backend: FastAPI (`backend/app/`)
- Frontend: React + Vite (`frontend/`)
- Remotion 3D: `engines/remotion-3d/src/`

## Verify Commands
- TypeScript: `cd engines/remotion-3d && npx tsc --noEmit`
- Frontend build: `cd frontend && npm run build`
- Backend tests: `cd backend && pytest`

## Rule
Always work on 1 ticket at a time from `.agile/SPRINT_CURRENT.md`.
Before any git commit, summarize what changed and why in 3 short bullets; only require full manual feature tests for major features or pipeline changes.
