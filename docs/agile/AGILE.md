# Agile Process — Leviathon Lab

## 1. Sprint Cadence & Rules
- **Sprint Length**: 1 week (or 1 focused style/control sprint of 5–6 episodes).
- **WIP Limit**: 1 active ticket (`[ ]` -> `[/]` -> `[x]`) at a time from `docs/agile/SPRINT_BACKLOG.md`.
- **Lab Isolation**: Production code (`backend/`, `frontend/`, `engines/remotion-3d/`, `colab/`) stays read-only during Lab sprints.

## 2. Definition of Ready (DoR)
A story is ready for sprint pull when:
- It has a unique Story ID (`EP<n>-<m>`), Owner/Model assignment, and clear Acceptance Criteria.
- Any required reference clips, style tokens, or upstream contracts are identified.

## 3. Definition of Done (DoD)
A story is done when:
- All acceptance criteria are met and verified in the repo.
- Code/scripts pass their compiler, test, or `--help` smoke gate (`uv run`, `pytest`, `npx tsc --noEmit`).
- No unintended files in `backend/`, `frontend/`, `engines/remotion-3d/`, or `colab/` were modified (`git status -s` clean on prod).

## 4. Style Promotion Gate (Lab -> Factory)
A Lab visual style is eligible for promotion into LV Studio (`EP3`) **only** when all three conditions hold:
```text
episodes >= 5  AND  count(stayed_pct >= 65%) >= 2  AND  avg_view_pct >= 85%
```
- `stayed_pct`: YouTube Shorts / Reels "Stayed to watch" percentage.
- `avg_view_pct`: Average percentage viewed across the sprint's episodes.

## 5. Sprint Retro Checklist
1. Log new gotchas, model quirks, or render findings into `docs/MEMORY.md` (prune if > 150 lines).
2. Run `graphify update .` if any code files changed.
3. Update `docs/agile/SPRINT_BACKLOG.md` and `docs/agile/PRODUCT_BACKLOG.md` statuses.
4. Evaluate Promotion Gate metrics for active Lab styles.

## 6. New Feature / Epic Template (Copy-Paste)
```markdown
### EP<N> (P0|P1|P2): <Feature / Epic Name>
- **Goal**: <1-sentence outcome>
- **Stories**:
  - `EP<N>-1`: <Story title> — *Acceptance*: <verifiable check>
  - `EP<N>-2`: <Story title> — *Acceptance*: <verifiable check>
```
