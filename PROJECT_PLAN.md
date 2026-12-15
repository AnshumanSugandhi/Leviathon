# PROJECT_PLAN.md — Leviathon Studio v3

**Baseline commit:** `981f191` `fix(studio): eliminate 0:43 audio cutoff, 40-mesh/frame leak, string/cta leaks, ui duplicates & add 2-speaker tts mode` (HEAD, applied — read-only audit pass, no code edited here).

**Sources of truth:** `AUDIT.md` (read-only audit, `path:line` findings), `git show 981f191` (verified fixes), `SPRINT_CURRENT.md`.

---

## 1. Stability Baseline — Verified Fixes (Prompts 2–6)

All items below are **already merged** in `981f191`. Tests pass: `cd backend && pytest` (new guardrail + hygiene suites), `cd engines/remotion-3d && npx tsc --noEmit` (the 3 pre-existing cartoon3d errors are gone), `cd frontend && npm run build` passes.

### 1.1 Audio sync — 0:43 VO cutoff eliminated (AUDIT §1.1)

| Finding (AUDIT) | Fix | File |
|---|---|---|
| Pause trim `on by default` carved a 51.1s VO down to ~42s | `trim_pauses` default `True → False`; new conservative `CUSTOM_VO_TRIM_FILTER` (-55 dB, ≥0.80 s silence → 0.55 s) replaces the aggressive -42 dB/0.30 s gate | `backend/app/api/routes/studio.py:49-38`, `:1334`, `:1424-1424` |
| `total_dur` probed from the *trimmed* master; stale `mix.wav` won over a longer master | `resolve_episode_duration` now takes `max()` across audio candidates (no `break` on first) | `backend/app/engines/remotion_3d/renderer.py:674-679 → :780-795` |
| `-t {dur}` + `-shortest` silently truncated audio longer than video | `_mix_audio` grows the audio bus to `master_dur + 0.05 s` instead of `-t`-trimming the voice | `renderer.py:303-307` |
| Draft→HD / restyle / AI-edit re-applied a stale short `total_frames` (no re-probe) | `render_from_props` calls new `reprobe_episode_audio()` before reading props; `_rerender_worker` re-probes on every Layer-3-only pass | `renderer.py:387-473`, `:628-631`, `:1027-1031`; `pipeline.py:264-269` |
| `total_frames = round((audio+0.4)*fps)` drifted ±0.5 frame per round trip | `sync_episode_to_voiceovers` uses `ceil((audio_dur + 0.35) * fps)` with `SHOT_LEAD_IN_SEC=0.12`, `EPISODE_TAIL_SEC=0.35`; shots stay contiguous/ordered | `renderer.py:292-295`, `:560-604` |
| QA only *reported* duration; an 8 s loss passed silently | `qa.check_rendered_animation` hard-fails when MP4 is >0.5 s shorter than `voice_master.wav`; reports `duration_s`, `voice_duration_s`, `duration_shortfall_s` | `backend/app/engines/remotion_3d/qa.py:201-266`, `QA_MAX_VO_SHORTFALL_S=0.5` |
| Stale short `total_frames` re-applied on every re-sync / restyle pass | `render_from_props` and `_rerender_worker` re-probe `voice_master.wav` before trusting `episode.json`/`remotion_props.json`, so a stale short length can never survive (the post-upload re-sync now runs through the same re-probe path instead of trusting a persisted short blueprint) | `renderer.py:387-473`, `:628-631`, `:1027-1031`; `pipeline.py:264-269` |

### 1.2 String / tag hygiene — `{next_num}`, markup, Devanagari leaks (AUDIT §2)

| Finding (AUDIT) | Fix | File |
|---|---|---|
| Literal `{next_num}` injected into the exact-CTA prompt | Prompt now prints `next episode {next_number}`; no literal placeholder | `backend/app/layers/story.py:299,305 → :326-336` |
| `resolve_series_cta` returned the unresolved template when no episode parsed | Substitutes `{next_num}`, `{N}`, `{ep}`, `{law_no}`; strips **all** brace placeholders and falls back to a clean Romanized CTA when no episode number | `backend/app/layers/script_quality.py:887-840` |
| No sanitizer stripped `{...}`, `<...>`, `[...]`, Devanagari | New `sanitize_romanized_line()` — strips braces, speaker/markup prefixes (`Name:`, `[Boss]`, `<Speaker1>`, `<Scene>`), stray Devanagari; applied in `_clean_voiceover`, `_normalize_scenes`, `/import-script`, and caption-word export | `story.py:173-216`, `:393-416`; `script_quality.py`; `renderer.py:_sync_words_to_shots` (`:352-371`); `studio.py:_normalize_scenes` |
| Devanagari anchor label (`लॉ 8`) concatenated into Romanized voiceover | `_ANCHOR_LABEL_RE` no longer matches Devanagari | `story.py:852` |
| JSON `/* ... */` comment example broke model output | Removed `/* */` comments from the storyboard prompt example | `story.py:394,416` |
| Em dashes in law titles/principles contradicted the no-em-dash prompt | Law titles/principles/constraint wrapper use `:` / `-` instead of `—` | `backend/app/layers/laws_of_power.py` |
| Two-speaker TTS mode (new feature) | `max_speakers=2` collapses 3+ speakers into Speaker 1 (narrator/protagonist) / Speaker 2 (antagonist); exposed through `studio.py`, `tts_export.py`, frontend `client.ts` | `tts_export.py:1027-1084`, `studio.py:1192-1235`, `client.ts:2741-2761` |

### 1.3 UI duplicates removed (AUDIT §3)

| Finding (AUDIT) | Fix | File |
|---|---|---|
| "Paste My Script" tab vs "Import Custom Script" modal — two writers, opposite dirty semantics, incompatible grammars | Removed the modal state/handler; import now parses `[Speaker]`, `Speaker:`, `<Speaker>` into distinct speakers, sanitizes every line, auto-computes duration (1.8–10.0 s, not hardcoded 5.0), uses beat labels ("Opening Hook"/"Beat N"/"Final Payoff") | `frontend/src/components/StudioWorkspace.tsx` (modal state removed; import logic folded into the paste tab / `_normalize_scenes`) |
| `SceneCard` declared inside `StudioWorkspace` → remounted every keystroke, losing focus | `SceneCard` hoisted to module scope, `React.memo`, stable reference | `StudioWorkspace.tsx:497-3054` |
| `CHAPTER_PRESETS` duplicated inline | Hoisted once to module scope | `StudioWorkspace.tsx:801-810` |
| Dead `uploadJobVideo` client method (no caller) | Removed | `frontend/src/api/client.ts:1932-1979` |
| `chitraverse` unreachable from Studio (hardcoded option lists) | `CHANNEL_LIST = ["chupchaap","chitraverse","deadlock","clipper"]` exported | `StudioWorkspace.tsx:891` |

### 1.4 Remotion 3D render fixes (AUDIT §1.3)

| Finding (AUDIT) | Fix | File |
|---|---|---|
| Entire ~40-mesh roundfolk rig rebuilt **every frame** (`frame`/`localFrame` in `useMemo` deps) | Rig builds once; new `update(frame, localFrame, fps, isSpeaking, impactKick)` applies pose/nod/mouth/arms imperatively on existing objects | `engines/remotion-3d/src/roundfolk.ts:541-638`, `:1236-1261` |
| `dispose: () => undefined` no-op; cleanup ran 1530× doing nothing | Real `dispose()` traverses and disposes geometries/materials (skipping shared cache) | `roundfolk.ts:1214-1230` |
| Prop geometries/materials leaked on every shot cut | `disposePropGroup()` + `useEffect` disposes outgoing `propPlacements` mesh groups on shot change/unmount | `EpisodePlayer.tsx:1819-1888` |
| `visual_insert` cards vanished after ~0.5 s (absolute frame fed to spring) | Fade-out feeds elapsed frames since fade start; card stays visible full `duration_s`, fades only in final 15% window | `EpisodePlayer.tsx:974-1012` |
| `dramatic_dim` set `toneMappingExposure=0.7` and never restored | Exposure always set: `isDramaticDim ? 0.7 : 1.0` every shot | `EpisodePlayer.tsx:1707-1745` |
| `foreground_bg_blur` rewrote anchor to non-existent `_bg`, teleporting 2nd actor to first anchor | Anchor preserved; 2nd actor offset on Z (-1.5) after position resolution | `EpisodePlayer.tsx:1379-1389`, `:1396-1400` |
| `activeShot` fell back to `orderedShots[0]` → hard `TypeError` on empty `shots` | Empty-blueprint guard returns a safe `empty-shot` | `EpisodePlayer.tsx:2022-2050` |
| Lip-sync required strict word containment; straddling words matched nothing | Word matched by **overlap** of shot window; first word of each shot drives mouth/nod | `EpisodePlayer.tsx:2058-2068` |
| Captions rendered under the 35 % insert backdrop | `CaptionBar` `zIndex: 40` | `EpisodePlayer.tsx:503-506` |
| Camera rig wrote `camera.rotation.z +=` twice (non-idempotent); could spawn behind walls | `computeCameraRig` refactored to single `pos`/`lookAt`/`fov`; clamps to new `SET_INTERIOR_BOUNDS` per set; optional `lookAtTarget` | `EpisodePlayer.tsx:171-2023`; `sets.ts:674-716` (`SET_INTERIOR_BOUNDS`, `clampVec3`) |
| Gesture actions (point/wave/shrug/…) overwritten by talk branch | Gesture set takes priority over the default is-speaking talk wave | `roundfolk.ts:644-650`, `:856-885` |
| Build errors: missing `@react-three/drei`, two 0-byte modules | Deleted `PropGLB.tsx` (orphan, only consumer of missing dep); deleted 0-byte `DesertedClassroom.tsx` and `props/procedural/index.tsx`; `TrainCoach.tsx` inlined its deps; `cartoon3d/sets/index.ts` registry emptied (`Cartoon3DSetId = never`) | `engines/remotion-3d/src/engines/cartoon3d/...` |
| `WordTiming` lacked shot index; captions couldn't break per shot | `shot_index?: number` added; every exported caption word tagged with its shot index | `engines/remotion-3d/src/types.ts:3`, `renderer.py:_sync_words_to_shots` |

### 1.5 Repo cleanup

`.gitignore` now ignores the stray scratch artifacts so they no longer pollute `git status` / future commits:

- `scripts/*.wav` (`scripts/vo.wav`, `scripts/chitraverse_ep1_vo.wav`, `scripts/bed.wav`)
- `scripts/fix_vo.py` (one-off Groq keyterm/loop-tail repair, superseded by `voice.py` alignment)
- `deadlock_ep/` (full episode artifact dump: `final*.mp4`, `final_mix.wav`, Gemini PNGs, ElevenLabs MP3)

Note: these are **gitignored, not deleted** — the working-tree files remain; they are simply excluded from version control going forward. `backend/tmpdbg/` was already absent (AUDIT §4.1 — nothing to do).

### 1.6 New regression tests (all passing)

- `backend/tests/test_audio_sync_guardrails.py` — 0:43 cutoff, trim default, Draft→HD re-probe, shot alignment/contiguity, `shot_index` tagging, QA shortfall hard-fail
- `backend/tests/test_string_hygiene.py` — no `{next_num}` leak, all brace variants resolved, `[Boss]`/`<Speaker1>`/Devanagari stripped, `/import-script` speaker parsing
- `backend/tests/test_tts_export_and_styles.py` — extended: Devanagari validation → fallback, fallback never cached, two-speaker collapse

---

## 2. Remaining Tech Debt (Deferred from AUDIT.md)

Short, intentionally scoped list. These were **not** touched by `981f191` and are carried forward into the cinematography roadmap where relevant.

| # | Item | AUDIT ref | Why it matters |
|---|------|-----------|----------------|
| TD-1 | Frame-rate independent, **seconds-based** animation constants (`Math.sin(frame * 0.28)`, `localFrame < 9`, `frame / 30`) | 1.3 #12 | Any `fps != 30` changes speed of every punch, bob, blink by the fps ratio |
| TD-2 | Unused `ShotSpec` schema fields accepted by `schema.py` but ignored by the player (`dof_blur_px`, `xfade`, `foreground_prop`, `crowd_mode`, `lighting_mode`, `pov_action`, `camera_shake`, `speaker_role`, `set_sign_text`) | 4.4 #8 | API accepts values that can never render — misleading contract |
| TD-3 | `buildSet` deep-`clone(true)` of the whole set graph on every set/light change; previous clone never disposed | 1.3 #15, 3.05 | GPU memory creep across a 51 s render (~1530 frames) |
| TD-4 | `resolve_episode_duration` / `director.py:430-434` still derive length from old blueprint or padded director budget instead of the real audio | 1.2 #74 | Residual length drift on director-v2 patch path |
| TD-5 | `_normalize_scenes` truncates pasted-script duration to whole seconds; auto-batch clamped to 90 s | 1.2 #65-66 | Fractional precision lost before VO exists |
| TD-6 | Channel-switch polling snap-back (`StudioContext.tsx:271` / `:1131-1134` rewrites `channelId` every 3 s) | 3.2 | Topbar/sidebar channel switch reverts within one poll tick |
| TD-7 | Duplicate controls still present: two duration controls, two caption-style pickers, two voice-engine pickers, two hooks systems, duplicate SEO/render CTAs, duplicate thumbnailText edit points | 3.3 | State drift and confusing UI |
| TD-8 | `Root.tsx:74` `DEFAULT_PROPS.blueprint.total_frames = 180` → blueprint missing `total_frames` silently renders a 6 s composition | 1.3 #11 | Silent 6 s default |
| TD-9 | Devanagari still survives into thumbnail (`thumbnail.py:28-33`) and social captions (`publish.py:16-75`) | 2.2 #127-128 | Leak layer not fully closed |
| TD-10 | `lint_and_repair_storyboard` has no language/placeholder/tag lint | 2.4 #142 | Last hook before props is unguarded |

---

## 3. Next-Phase Cinematography Roadmap (4 Sprints, 1 Ticket per Turn)

One ticket per turn. Work on one sprint at a time; verify with the acceptance tests before starting the next sprint.

### Sprint 1 — Camera Keyframe Rig + Top-Half Floating UI Cards

**Goal:** Smooth Start→End camera moves on named presets, plus upper-third React/Remotion proof cards that never collide with bottom captions.

**File targets**
- `engines/remotion-3d/src/EpisodePlayer.tsx` — `computeCameraRig` presets: `prop_pullback`, `ots_sparring`, `punch_in`, `parallax_track`, `iso_sweep` (seconds-based easing, `clampVec3` bounds, `lookAtTarget`)
- `engines/remotion-3d/src/types.ts` — add `cameraPreset` preset enum + `CardSpec` (`ChatCard`, `EmailCard`, `LawCard`)
- `engines/remotion-3d/src/Cards.tsx` (new) — upper-third floating card components, `zIndex` above captions (40+), clear of bottom caption band
- `frontend/src/components/StudioWorkspace.tsx` — card preview toggles / preset selector

**Acceptance tests**
- `npm run build` + `npx tsc --noEmit` pass in `engines/remotion-3d`
- 5-frame render check: each preset produces a camera path strictly inside `SET_INTERIOR_BOUNDS`, start≠end, monotonic ease
- Cards render in top third (`y < 0.33 * height`) and never overlap `CaptionBar` region (z-order + rect intersection test)

**Dependencies:** Remotion 3D engine (`@remotion/three`, `@react-three/fiber`, `three`), existing `sets.ts` bounds

**Effort estimate:** ~5 days (1 ticket)

---

### Sprint 2 — 5 Parametric 3D Hero Props

**Goal:** JSON-driven canvas-textured meshes that render as 3D hero objects in shots.

**File targets**
- `engines/remotion-3d/src/props/HeroProps.tsx` (new) — `Smartphone3D`, `DocumentSlab3D`, `StackingImpactBlocks3D`, `ClockPie3D`, `CashTube3D`
- `engines/remotion-3d/src/props/canvasTexture.ts` (new) — shared offscreen-canvas texturing helper (text, QR-ish codes, progress)
- `engines/remotion-3d/src/types.ts` — `HeroPropSpec` in `ShotSpec.props`
- `engines/remotion-3d/src/EpisodePlayer.tsx` — mount hero props in `propPlacements` with `dispose` (reuse Sprint-1 dispose pattern)

**Acceptance tests**
- `npx tsc --noEmit` passes; each hero prop loads under `delayRender`/`continueRender` (non-determinism guard)
- Canvas textures update imperatively per frame (no texture rebuild per frame)
- Props dispose cleanly on shot change (no GPU leak across 100+ cuts)

**Dependencies:** Sprint 1 (dispose pattern, bounds), `three`

**Effort estimate:** ~6 days (1 ticket)

---

### Sprint 3 — 4 Modular Stage Archetypes

**Goal:** Reskinnable stage set components driven by a `set_id` + skin JSON.

**File targets**
- `engines/remotion-3d/src/stages/RoomStage.tsx` (new) — reskinnable Room (walls/floor/props from skin JSON)
- `engines/remotion-3d/src/stages/TransitStrip.tsx` (new) — scrolling transit strip (repeating facade, parallax)
- `engines/remotion-3d/src/stages/IsometricMinimap.tsx` (new) — isometric mini-map stage
- `engines/remotion-3d/src/stages/MetaphorVoid.tsx` (new) — empty void with a single metaphor prop
- `engines/remotion-3d/src/sets.ts` — register archetypes in `getSetComponent` / `buildSet` (replace placeholder plaza fallback), `SET_INTERIOR_BOUNDS` for each
- `engines/remotion-3d/src/EpisodePlayer.tsx` — stage selection by `shot.set_id`

**Acceptance tests**
- Unknown `set_id` **errors** instead of silently rendering plaza (revert AUDIT 3.05 behavior)
- Each archetype renders within its `SET_INTERIOR_BOUNDS`; `buildSet` clone disposed on set change (no memory growth over 50 cuts)
- Skin JSON reskins colors/props without code change

**Dependencies:** Sprint 2 (hero props), Sprint 1 (bounds, dispose)

**Effort estimate:** ~7 days (1 ticket)

---

### Sprint 4 — Director v3 & 6-Beat Narrative Engine

**Goal:** Upgrade `story.py` + `director.py` for planted-prop, personal-stakes, 3-round sparring, closed-loop callback scripts with automatic camera/prop/stage directives.

**File targets**
- `backend/app/layers/director.py` — Director v3: 6-beat structure (Hook → Stakes → Round 1 → Round 2 → Round 3 → Callback Payoff), planted-prop and personal-stakes beats, automatic `camera_preset`, `props[]`, `set_id`, `scene_direction` directives per shot
- `backend/app/layers/story.py` — emit Director v3 blueprint; `generate_storyboard` validates the 6-beat shape
- `backend/app/engines/remotion_3d/schema.py` — validate Director v3 shot directives (`camera_preset` preset enum, `hero_prop`, `stage_skin`)
- `backend/tests/test_director_v3.py` (new) — 6-beat shape, directive presence, prop/stage/camera coherence

**Acceptance tests**
- `pytest backend/tests/test_director_v3.py -q` passes
- Generated blueprint passes `lint_and_repair_storyboard` and `sync_episode_to_voiceovers`; every shot has a valid `camera_preset` and inside-bounds camera path
- 3-round sparring produces 3 distinct `ots_sparring`/`punch_in` camera moves with planted prop present in rounds 1–3 and callback in payoff

**Dependencies:** Sprint 1–3 (camera presets, hero props, stage archetypes)

**Effort estimate:** ~8 days (1 ticket)

---

### Summary table

| Sprint | Focus | Primary files | Est. effort | Acceptance gate |
|---|---|---|---|---|
| 1 | Camera keyframe rig + top-half cards | `EpisodePlayer.tsx`, `types.ts`, `Cards.tsx` (new), `StudioWorkspace.tsx` | ~5 days | tsc + build + 5-frame render + card/caption separation |
| 2 | 5 parametric 3D hero props | `props/HeroProps.tsx` (new), `props/canvasTexture.ts` (new), `types.ts`, `EpisodePlayer.tsx` | ~6 days | tsc + `delayRender` load + per-frame texture + dispose |
| 3 | 4 modular stage archetypes | `stages/*.tsx` (new), `sets.ts`, `EpisodePlayer.tsx` | ~7 days | unknown set_id errors + bounds + dispose + skin JSON |
| 4 | Director v3 + 6-beat engine | `director.py`, `story.py`, `schema.py`, `test_director_v3.py` (new) | ~8 days | pytest + 6-beat shape + directive coherence |

**Total estimated effort:** ~26 days across 4 tickets (one per turn). Validate `cd backend && pytest`, `cd engines/remotion-3d && npx tsc --noEmit`, and `cd frontend && npm run build` at the end of every sprint.
