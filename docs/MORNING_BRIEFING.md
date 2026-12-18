# Morning Briefing — Sprint 2 (Gullak 2D R&D, Morning Batch Pack, Morning Briefing)

> Scope executed: **Phases 2, 3, and 4 only**, strictly inside `lab/` and `docs/`.  
> No edits were made to `backend/`, `frontend/`, `engines/remotion-3d/`, or `colab/`.  
> No local Remotion/Chromium render, no Colab dispatch, no Git write/commit commands were run.

## Verification Gate

| Check | Command | Result |
|---|---|---|
| TypeScript | `cd lab/engines/gullak_2d; npx tsc --noEmit` | **PASS** (exit 0) |
| Lab tests | `$env:PYTHONUTF8="1"; uv run pytest lab/tests -q` | **PASS** — 37 passed |
| Blueprint validate | `uv run python lab/engines/gullak_2d/director.py --validate lab/morning_batch/deadlock_gullak_pilot_01_blueprint.json` | **valid: true** — `deadlock_gullak_horror`, 9:16, 8 shots, 1576 frames |
| Reference outputs | phase 1–4 only; no render dispatch | Not rendered (by design) |

---

## 1. Reference Findings & Path Note

### Path note (`chater` folder)
No `chater` / `chapter` / `character` / generic `gullak` reference folder exists in the workspace. Exact paths checked (all absent):

- `lab/styles/chater` — absent
- `lab/styles/chapter` — absent
- `lab/styles/character` — absent
- `lab/styles/gullak` — absent
- `lab/reference/gullak` — absent
- Recursive directory scan (depth 3) for names matching `chat|gullak` found only our new `lab/engines/gullak_2d` and `lab/references/gullak_frames`.

Fuzzy-match fallback used: `lab/styles/2D-chaipter/refs/` contains the 4 `thegullaktales_*.mp4` reference clips. Analysis artifacts were written to `lab/references/gullak_frames/`. Pre-existing untracked frames/refs were left intact; canonical `kf_*.png` keyframes + manifest + analysis JSON + contact sheet were added alongside them.

### Clip measurements (`reference_analysis.json`)

All 4 clips are **720×1280 portrait (9:16)**, **30 fps**, H.264 video + AAC 44.1 kHz stereo audio. Audio is loudness-normalized (mean ≈ −16.7 to −17.0 dB, max ≈ −0.6 to −2.6 dB) with no silence events.

| Clip | Duration | Scene cuts (t=0.35 s) | Avg shot length | Edit character |
|---|---:|---:|---:|---|
| C1 `thegullaktales_1795421746_4036612421497159747_75161630993.mp4` | 86.029 s | 79 | 1.075 s | Rapid comedic cut rhythm (hook cuts within first 1 s) |
| C2 `thegullaktales_1795686577_4038833369512756085_75161630993.mp4` | 80.361 s | 57 | 1.386 s | Fast dialogue/beat cutting |
| C3 `thegullaktales_1796031073_4041722877740677468_75161630993.mp4` | 70.981 s | 35 | 1.972 s | Medium slice-of-life shot holds |
| C4 `thegullaktales_1796374287_4044602242069065064_75161630993.mp4` | 96.522 s | 3 | 24.13 s | Slow-burn emotional single-take framing |

Keyframes extracted: **16** (`4 per clip`) as `lab/references/gullak_frames/kf_01_1_c1_t008.6.png` … `kf_04_4_c4_t083.0.png`, plus `keyframes_manifest.json`, `reference_analysis.json`, and `keyframes_contact_sheet.png`.

### Style synthesis
- **Shared Gullak grammar:** warm paper/paint palette with bold ink outlines, flat-shaded cutout layers, dark vignette + grain, deadpan omniscient narrator, no 3D/WebGL assets, dialogue-first audio mix, and readable kinetic captions in the lower third.
- **`deadlock_gullak_horror`** (9:16 only): night indigo + sodium amber + sickly teal, cold-tube flicker, high-contrast shadows, horror overlays (fog, dust, flash on cuts, impact shake, zoom punch), `deserted_classroom_night` / `chawl_corridor_night` / `terrace_night` sets.
- **`chupchaap_2d_film`** (9:16 and 16:9): warm golden-hour orange/teal palette, soft lamp glow, slice-of-life sets (`office_evening`, `chai_stall_evening`, `balcony_evening`, `courtyard_morning`), restrained FX (vignette/grain/dust only).
- **Pacing:** C1–C3 cut every ~1.1–2.0 s; the 8-beat L1 map keeps one engine shot per spoken line (~5–7 s in 9:16 Shorts) while camera motion, expression swaps, and FX supply internal micro-beats (~1.6 s for horror, ~2.0 s for film).
- **Overlay rules:** TopCard top 8% 9:16 (7% / 46 px in 16:9), strictly spoken words ≤ 6 words, no 3D/CGI/HD jargon; captions bottom 18% 9:16 (12% / 46 px in 16:9), ≤ 3 words per line; overlays are locked outside the camera rig.
- Full contracts are in `lab/style_bibles/gullak_2d_style_bible.md` and `lab/style_bibles/gullak_2d_spec.json`.

---

## 2. Gullak 2D Prototype Architecture

Location: `lab/engines/gullak_2d/` — pure 2D Remotion-ready TSX, procedural SVG only (no Three.js/@react-three, no external assets, deterministic from frame number). Dependencies reuse the existing workspace install via git-ignored directory junction `node_modules` → `engines/remotion-2d-chaipter/node_modules`.

| File | Responsibility |
|---|---|
| `src/types.ts` | Blueprint contract types: `GullakBlueprint`, shots, actors, layers, overlay configs, expressions, camera presets, `ShotDirectorStrip` props |
| `src/spec.ts` | TS mirror of palette/typography/rig tokens, `VARIANT_DEFAULTS`, `buildDefaultBlueprintProps`, expression resolver |
| `src/CameraRig.tsx` | Camera motion presets: `slow_dread_push`, `parallax_pan`, `whip_cut`, `handheld_tension`, `establishing_hold`; deterministic transform from frame + shot camera config |
| `src/Stage.tsx` | Multi-plane SVG parallax stage (sky 0.06 → far backdrop 0.16 → mid architecture 0.34 → floor 0.52 → foreground frame 0.88), plus transparent split-plane support so foreground frames render in front of characters |
| `src/CharacterRig.tsx` | Expressive SVG character rig for Kabir + supporting cast: 7 states `calm`, `smug`, `shocked`, `dread`, `angry`, `warm`, `whisper`; blink/tilt/action driven deterministically |
| `src/Overlays.tsx` | Decoupled `topCardConfig` / `captionConfig` / `fxConfig` stack: `TopCard`, `Captions` (active-word highlight), `FxLayer` (vignette, grain, fog, dust, flash, zoom punch, impact shake), `OverlayStack` |
| `src/ShotDirectorStrip.tsx` | Preview-only director cheat-sheet strip (default hidden; `showDirectorStrip: true` enables): shot index, time window, camera preset, active expression, TopCard, FX badges |
| `src/Gullak2DShort.tsx` | Main composition wiring camera → background stages → foreground stage split → character rig → overlay stack → optional director strip |
| `src/Root.tsx` / `src/index.ts` | Remotion Root/composition entry + exports |
| `director.py` | L3 director CLI: `script.json` (+ optional `words.json`) → validated `gullak_2d/v1` blueprint JSON |
| `package.json` / `tsconfig.json` | Minimal TS check workspace (`npx tsc --noEmit`) |

### `director.py` behavior
- Loads `lab/style_bibles/gullak_2d_spec.json` as the single source of truth; mirrors same contract in TS `spec.ts`.
- Resolves variant from explicit `--variant`, `script.variant`, `script.style`, `script.channel`, `script.episode_id`, or title keywords.
- Validates aspect against variant (`deadlock_gullak_horror` = 9:16 only; `chupchaap_2d_film` = 9:16 and 16:9).
- Normalizes 8-beat scripts into contiguous shots; if `words.json` supplied, aligns timings, computes trigger word indices, and carries per-word `shot_index`; otherwise estimates timings deterministically from target-duration pacing curves.
- Builds cast aliases (Kabir narrator default, custom cast support), sets/lights from keyword scoring, camera sequence with open/climax/CTA rules, expression sequences (explicit override → overrides/sequence → clause keyword inference → variant default), monotonic parallax layers, spoken-only TopCard receipts (≤ 6 words, fallback when invalid/non-spoken/jargon), decoupled overlay configs with aspect-safe-zone overrides (16:9 top 7% / captions bottom 12% / 46 px).
- `validate_blueprint` checks schema/variant/aspect, contiguous shot bounds, cast/expression validity, TopCard rules, camera presets, monotonic parallax depth, word timing, overlay config bounds; CLI returns exit code 1 on invalid blueprints.

---

## 3. Morning Batch Deliverables

| File | Contents |
|---|---|
| `lab/style_bibles/gullak_2d_style_bible.md` | Dual-variant style bible: measured reference analysis, shared grammar, both variants, 9:16 vs 16:9 rules, do/don't, engine contract |
| `lab/style_bibles/gullak_2d_spec.json` | Machine-readable spec: variants, palettes, lighting presets, typography, shot pacing curves, camera presets, parallax depths, expression rig, sets, overlay rules |
| `lab/references/gullak_frames/` | 16 canonical keyframes + `keyframes_manifest.json` + `reference_analysis.json` + `keyframes_contact_sheet.png` |
| `lab/engines/gullak_2d/` | Engine TSX prototype + `director.py` + `package.json` / `tsconfig.json` |
| `lab/morning_batch/deadlock_gullak_pilot_01.md` | Pilot 01 (`The Last Bench`): 8-line spoken-only L1 script, Devanagari Google AI Studio TTS (CTA included), per-shot `ShotDirectorStrip` cheat sheet, visual locks, reproduce commands |
| `lab/morning_batch/deadlock_gullak_pilot_01_script.json` | L1 source JSON for the pilot |
| `lab/morning_batch/deadlock_gullak_pilot_01_blueprint.json` | Validated `gullak_2d/v1` blueprint: `deadlock_gullak_horror`, 9:16 1080×1920, 30 fps, 8 shots, **52.533 s / 1576 frames / 132 words**, sets `deserted_classroom_night` → `chawl_corridor_night` → `terrace_night`, cast Kabir hoodie `#2B3566` |
| `lab/morning_batch/chupchaap_batch_days_9_to_11.md` | Days 9–11 batch, one law per day: Day 9 Law #9 (*Kaam Bolta Hai, Bahas Nahi*), Day 10 Law #10 (*Negative Log Se Door Raho*), Day 11 Law #11 (*Indispensable Bano, Sirf Mehnat Mat Becho*); each with exactly 8 `Kabir:` spoken-only lines, pure-Devanagari Google AI Studio TTS block ending in CTA (~50–56 s), and 8-shot `ShotDirectorStrip` expression cheat sheet |
| `lab/tests/conftest.py` | Inserts repo root into `sys.path` so plain `uv run pytest lab/tests -q` collects properly |
| `lab/tests/test_gullak_2d.py` | 21 tests covering spec/bible/keyframes, pure-2D decoupling, blueprint build/validate both variants + 16:9, words alignment, TopCard receipts, expression/camera/parallax contracts, cast normalization, validator failures, CLI, pilot blueprint, and batch markdown completeness |

**Human gate next (all episodes):** copy the Devanagari TTS block into Google AI Studio → render `voice.mp3` → L2 (`prepare_audio.py` → `voice_clean.mp3` + `words.json`) → L3 (`director.py --words ...`) → L4 remote Colab T4 gate only after L2/L3.

---

## 4. Instagram `.env` Audit (Read-Only, No Secrets Printed)

Checked `.env` presence, key names, and non-empty lengths only; no values were logged. Backend was not modified.

### Present and non-empty (IG-related)
| Key | Present | Non-empty length |
|---|---|---|
| `IG_TOKEN_CHUPCHAAP` | yes | 252 chars |
| `IG_TOKEN_DEADLOCK` | yes | 253 chars |
| `IG_USER_ID_CHUPCHAAP` | yes | 17 chars |
| `IG_USER_ID_DEADLOCK` | yes | 17 chars |

Also non-empty for reference (non-secret config names only): `GROQ_API_KEY`, `GEMINI_API_KEY`, `GOOGLE_API_KEYS`, `OPENROUTER_API_KEY`, `ELEVENLABS_API_KEY`, `NVIDIA_API_KEY`, `COLAB_RENDER_TIMEOUT`, `HOST`, `PORT`, `DEFAULT_*`, `PUBLIC_BASE_URL` (41 chars). `GOOGLE_API_KEY` and `COLAB_WORKER_URL` are present but empty.

### Missing from `.env`
`IG_ACCESS_TOKEN`, `IG_USER_ID`, `IG_ACCESS_TOKEN_CHUPCHAAP`, `IG_ACCESS_TOKEN_DEADLOCK`, `INSTAGRAM_APP_ID`, `INSTAGRAM_APP_SECRET`, `INSTAGRAM_CONFIG_ID`.  
(`IG_USER_ID_CHUPCHAAP` / `IG_USER_ID_DEADLOCK` **are** present and non-empty.)

### Code-vs-env mismatch (report only)
- `backend/app/services/instagram_publisher.py::_credentials()` reads `settings.ig_access_token_<channel>` / `settings.ig_user_id_<channel>` (and global `settings.ig_access_token` / `settings.ig_user_id`), i.e. env names `IG_ACCESS_TOKEN_CHUPCHAAP` / `IG_ACCESS_TOKEN_DEADLOCK` and `IG_USER_ID_CHUPCHAAP` / `IG_USER_ID_DEADLOCK`. Because `.env` sets `IG_TOKEN_*` instead of `IG_ACCESS_TOKEN_*`, `_credentials()` currently resolves as **not configured** and raises `Instagram credentials are not configured for channel '...'` before any publish call.
- `backend/app/api/routes/instagram.py::api_instagram_config_status()` checks `p["api_keys"]` from `get_channel_presets()` for keys `ig_access_token`, `ig_access_token_chupchaap`, `ig_access_token_deadlock` and `ig_user_id*`. Those IG keys are not emitted into `api_keys` by channel presets, so `/api/instagram/config-status` reports `configured: false` and `token_key: null` / `user_id_key: null` even with valid env tokens; it also hardcodes `"missing_env_vars": []`, so missing keys are never surfaced. (Phase 1 uncommitted work in `backend/`; not touched in this sprint.)

**Action needed before enabling IG publish (outside this sprint's scope):** either rename `.env` keys to `IG_ACCESS_TOKEN_CHUPCHAAP` / `IG_ACCESS_TOKEN_DEADLOCK` (and optionally add `INSTAGRAM_APP_ID` / `INSTAGRAM_APP_SECRET` / `INSTAGRAM_CONFIG_ID`), or update the backend credential resolver/config-status contract to read the `IG_TOKEN_*` names; also confirm `PUBLIC_BASE_URL` is publicly reachable over HTTPS before publishing.

---

## 5. `git status -s` Split (branch `feat/antigravity-lab`)

### Phase 1 — production changes (pre-existing, untouched by this sprint)
```text
 M backend/app/api/routes/instagram.py
 M backend/app/layers/story.py
 M backend/tests/test_script_quality.py
?? backend/tests/test_instagram_credentials.py
?? .agents/rules/graphify.md
?? .agents/workflows/graphify.md
```

### Phase 2–3 — Gullak 2D R&D + morning batch deliverables (this sprint)
```text
?? lab/engines/gullak_2d/director.py
?? lab/engines/gullak_2d/package.json
?? lab/engines/gullak_2d/tsconfig.json
?? lab/engines/gullak_2d/src/CameraRig.tsx
?? lab/engines/gullak_2d/src/CharacterRig.tsx
?? lab/engines/gullak_2d/src/Gullak2DShort.tsx
?? lab/engines/gullak_2d/src/Overlays.tsx
?? lab/engines/gullak_2d/src/Root.tsx
?? lab/engines/gullak_2d/src/ShotDirectorStrip.tsx
?? lab/engines/gullak_2d/src/Stage.tsx
?? lab/engines/gullak_2d/src/index.ts
?? lab/engines/gullak_2d/src/spec.ts
?? lab/engines/gullak_2d/src/types.ts
?? lab/morning_batch/chupchaap_batch_days_9_to_11.md
?? lab/morning_batch/deadlock_gullak_pilot_01.md
?? lab/morning_batch/deadlock_gullak_pilot_01_blueprint.json
?? lab/morning_batch/deadlock_gullak_pilot_01_script.json
?? lab/references/gullak_frames/keyframes_contact_sheet.png
?? lab/references/gullak_frames/keyframes_manifest.json
?? lab/references/gullak_frames/reference_analysis.json
?? lab/references/gullak_frames/kf_01_1_c1_t008.6.png
?? lab/references/gullak_frames/kf_01_2_c1_t030.1.png
?? lab/references/gullak_frames/kf_01_3_c1_t053.3.png
?? lab/references/gullak_frames/kf_01_4_c1_t074.0.png
?? lab/references/gullak_frames/kf_02_1_c2_t008.0.png
?? lab/references/gullak_frames/kf_02_2_c2_t028.1.png
?? lab/references/gullak_frames/kf_02_3_c2_t049.8.png
?? lab/references/gullak_frames/kf_02_4_c2_t069.1.png
?? lab/references/gullak_frames/kf_03_1_c3_t007.1.png
?? lab/references/gullak_frames/kf_03_2_c3_t024.8.png
?? lab/references/gullak_frames/kf_03_3_c3_t044.0.png
?? lab/references/gullak_frames/kf_03_4_c3_t061.0.png
?? lab/references/gullak_frames/kf_04_1_c4_t009.7.png
?? lab/references/gullak_frames/kf_04_2_c4_t033.8.png
?? lab/references/gullak_frames/kf_04_3_c4_t059.8.png
?? lab/references/gullak_frames/kf_04_4_c4_t083.0.png
?? lab/style_bibles/gullak_2d_spec.json
?? lab/style_bibles/gullak_2d_style_bible.md
?? lab/tests/conftest.py
?? lab/tests/test_gullak_2d.py
?? docs/MORNING_BRIEFING.md
```

### Pre-existing untracked Lab assets (left intact, not created this sprint)
```text
?? lab/references/gullak_frames/cut_01.png … cut_16.png
?? lab/references/gullak_frames/g1_01_t10.png … g1_01_t81s6.png
?? lab/references/gullak_frames/g4_01_t5.png … g4_04_t90.png
?? lab/references/gullak_frames/mid_10s.png … mid_70s.png
?? lab/references/gullak_frames/v4_20s.png, v4_60s.png
?? lab/styles/2D-chaipter/contact_sheet.png
?? lab/styles/2D-chaipter/style_metrics.json
?? lab/styles/2D-chaipter/refs/thegullaktales_*.mp4 (4 clips)
```

> `lab/engines/gullak_2d/node_modules` is a git-ignored directory junction to `engines/remotion-2d-chaipter/node_modules`; it does not appear in `git status`. No `*.pyc`/scratch files were left in the repo root.

---

## 6. Exact Commit Commands (Requires Explicit Approval — NOT Executed)

Conventional Commits, split into Phase 1 production vs Phase 2–3 R&D. Run from repo root `D:\CODE\Leviation`.

### Commit 1 — Phase 1 production changes
```powershell
git add backend/app/api/routes/instagram.py backend/app/layers/story.py backend/tests/test_script_quality.py backend/tests/test_instagram_credentials.py .agents/rules/graphify.md .agents/workflows/graphify.md
git commit -m "feat(instagram): add per-channel credential validation and config status checks"
```

### Commit 2 — Phase 2–4 Gullak 2D R&D, morning batch pack, briefing
```powershell
git add lab/style_bibles/gullak_2d_spec.json lab/style_bibles/gullak_2d_style_bible.md lab/engines/gullak_2d lab/morning_batch lab/tests/conftest.py lab/tests/test_gullak_2d.py docs/MORNING_BRIEFING.md
git add lab/references/gullak_frames/kf_*.png lab/references/gullak_frames/keyframes_manifest.json lab/references/gullak_frames/reference_analysis.json lab/references/gullak_frames/keyframes_contact_sheet.png
git commit -m "feat(lab): add Gullak 2D style pack, director prototype, and morning batch days 9-11"
```

Pre-existing untracked reference binaries/frames under `lab/styles/2D-chaipter/` and the older `lab/references/gullak_frames/` scan frames are intentionally left unstaged (commit them separately only if you want them versioned).

### Post-commit verification
```powershell
cd lab/engines/gullak_2d; npx tsc --noEmit
cd ../..; $env:PYTHONUTF8="1"; uv run pytest lab/tests -q
```
