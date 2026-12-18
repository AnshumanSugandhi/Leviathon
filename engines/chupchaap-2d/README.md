# chupchaap-2d — Fast-Paced 100%-Code 2D Remotion Engine (Production)

Production copy of the polished `lab/engines/chupchaap_2d/` lab snapshot
(keep the lab folder untouched; this engine is what Leviathon Studio +
the Colab worker render from).

Purpose-built for ChupChaap Shorts: **1.5–3.0s visual beats**, camera shifts,
pointed callout tags, speech bubbles, slamming rubber stamps, full-screen
prop close-ups and thick-bordered info cards — modeled on top Indian
animated-explainer Shorts (Icks-style motion graphics).

## Hard rules (enforced)

- **Pure 2D**: SVG + HTML/CSS only. ZERO Three.js/WebGL.
- **CPU render budget**: no CSS `filter: blur()`, no `drop-shadow()`, no
  heavy multi-layer `box-shadow`. Depth = hard offset blocks. Whips are
  eased slides, never blur smears.
- **Zero prop guessing**: held props are explicit `actor.prop` enum values
  or explicit `prop_macro` kinds — never inferred at runtime.
- **180° screen-direction lock**: Bunty always screen-left of Boss
  (`validate.ts` / `scripts/validate_blueprint.mjs` fail the build otherwise).
- **Solo close-ups**: `tight_left` / `tight_right` hide off-focus actors.
- All motion deterministic from frame number (no `Math.random`).

## Dynamic composition (any episode, no code changes)

`ChupChaap2DShort` derives `durationInFrames` from `blueprint.total_frames`
via `calculateMetadata`; `src/law08_fast_blueprint.json` is bundled ONLY as
`defaultProps` (Studio preview). Accepted `--props` JSON:

```json
{
  "blueprint": { "...chupchaap_2d/v1..." : true },
  "audioFile": "<public-relative voice file or absolute URL>",
  "sfxFile": "<public-relative synth SFX wav>",
  "captionStyle": "punch_pills | karaoke_gold | comic_minimal | none"
}
```

(Raw top-level blueprints also work — Remotion shallow-merges `--props` over
`defaultProps`; legacy `audio`/`sfxAudio`/`muteSfx` keys still honored.)

### Caption styles (`src/overlays/Captions.tsx`)

| style | behavior |
| :--- | :--- |
| `punch_pills` (default) | 2–3 word bold punch pills on `scene` beats only |
| `karaoke_gold` | word-synced active-gold karaoke, 3–4 words/line, bottom safe zone |
| `comic_minimal` | compact high-contrast subtitle strip, dark ink outline |
| `none` | no bottom captions (CalloutTag / SpeechBubble / StampOverlay / InfoCard remain) |

### Generic prop macros & info cards (Laws #9–#12 ready)

Beyond the five Law #8 macros, `prop_macro` accepts generic reusable kinds —
`document_sheet`, `dustbin_file`, `phone_alert`, `email_screen`,
`calendar_grid` — whose text/labels come from the beat's `prop_macro_spec`
(`caption`, `title`, `lines`, `badge`, `app_name`, `message`, `sender`,
`subject`, `header`, `today`, `ticked`, `deadline`, `file_label`). Info-card
layouts `split_compare` / `ledger_math` / `stamp_verdict` / `law_title` /
`calendar_check` are driven by `beat.card`. No hardcoded Law #8 strings.

## Blueprint (`chupchaap_2d/v1`)

`src/law08_fast_blueprint.json` — Law #8 v3 re-cut into **28 beats**
(18 scenes, 6 prop macros, 4 info cards) across frames **0..1871** @ 30fps,
avg beat **2.23s**. All **172 Whisper word timestamps** included verbatim;
voice is the bundled `chupchaap_law08_viraj.mp3` (62.35s).

Beat kinds:

| kind | fields | rendered by |
| :--- | :--- | :--- |
| `scene` | `set`, `camera`, `actors[]`, optional `callout_tag` / `speech_bubble` / `stamp` / `punch_text` | `BossCabinSet` / `WorliRooftopSet` + `CharacterRig` + `CameraRig` |
| `prop_macro` | `prop_macro` (10 kinds), `prop_macro_spec?`, `backdrop` | `PropMacro` over `CardBackdrop` |
| `info_card` | `layout` (5 layouts), `card`, `backdrop` | `InfoCard` over `CardBackdrop` |

Cameras: `hold` `push_in` `pull_out` `whip_left` `whip_right` `tight_left` `tight_right`.
Poses (spring-blended on every beat cut): `rest` `hands_on_hips`
`present_prop` `arms_up_shock` `point_out`.

## Commands

```powershell
# Typecheck (0 errors required)
npx tsc --noEmit

# Validate ANY blueprint (contiguity, bounds, enums, 180° lock; the verbatim
# word check only runs when the lab source timing JSON is present)
node scripts/validate_blueprint.mjs [blueprint.json]

# Generate a sparse, episode-matched synth SFX bed
node scripts/make_sfx_track.mjs --blueprint <episode.json> --out public/<ep>_sfx.wav
```

## Exact fast Colab CPU render command (worker template)

The backend/worker runs episode SFX synthesis first, then renders with fast
CPU flags — **NO `--gl`, NO NVIDIA EGL env vars, NO `--chromium-options`**:

```bash
cd <repo>/engines/chupchaap-2d
npm install --no-audit --no-fund
npx remotion browser ensure --chrome-mode=headless-shell

# 1) sparse episode-matched SFX bed
node scripts/make_sfx_track.mjs --blueprint <blueprint.json> --out public/<job>_sfx.wav

# 2) render (audio + sfx embedded by the engine via --props audioFile/sfxFile)
npx remotion render src/index.ts ChupChaap2DShort final.mp4 \
  --props <props.json> \
  --codec=h264 --crf=21 --scale=1 --x264-preset=ultrafast \
  --chrome-mode=headless-shell \
  --image-format=jpeg --jpeg-quality=88 \
  --concurrency=2 --timeout=120000
```

Target: ~2 minutes on a Colab free CPU (pure 2D frames, no WebGL, no filter
passes). Run the standard L4 QA (ffprobe + 5-band tile-flicker sweep) after
download.