# chupchaap_2d — Fast-Paced 100%-Code 2D Remotion Engine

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

## Blueprint (`chupchaap_2d/v1`)

`src/law08_fast_blueprint.json` — Law #8 v3 re-cut into **28 beats**
(18 scenes, 6 prop macros, 4 info cards) across frames **0..1871** @ 30fps,
avg beat **2.23s**. All **172 Whisper word timestamps** reused verbatim from
`lab/morning_batch/chupchaap_law08_gullak_demo.json`; voice is the copied
`chupchaap_law08_viraj.mp3` (62.35s).

Beat kinds:

| kind | fields | rendered by |
| :--- | :--- | :--- |
| `scene` | `set`, `camera`, `actors[]`, optional `callout_tag` / `speech_bubble` / `stamp` / `punch_text` | `BossCabinSet` / `WorliRooftopSet` + `CharacterRig` + `CameraRig` |
| `prop_macro` | `prop_macro` (5 coded props), `backdrop` | `PropMacro` over `CardBackdrop` |
| `info_card` | `layout` (5 layouts), `card`, `backdrop` | `InfoCard` over `CardBackdrop` |

Cameras: `hold` `push_in` `pull_out` `whip_left` `whip_right` `tight_left` `tight_right`.
Poses (spring-blended on every beat cut): `rest` `hands_on_hips`
`present_prop` `arms_up_shock` `point_out`.

## Commands

```powershell
# Typecheck (0 errors required)
npx tsc --noEmit

# Validate the bundled blueprint (contiguity, bounds, enums, 180° lock,
# and all 172 words byte-identical vs the source timing JSON)
node scripts/validate_blueprint.mjs

# Regenerate the deterministic synth SFX bed (whooshes / stamp thuds /
# pop chimes, low volume behind the VO) -> public/law08_sfx.wav
node scripts/make_sfx_track.mjs

# Regenerate the blueprint from the demo words JSON (auditable, deterministic)
python scripts/build_law08_blueprint.py
```

## Exact fast Colab CPU render command

The blueprint is bundled in `src/` — **no `--props` flag needed**:

```bash
cd <repo>/lab/engines/chupchaap_2d
npm install --no-audit --no-fund
npx remotion browser ensure --chrome-mode=headless-shell

npx remotion render src/index.ts ChupChaap2DShort final.mp4 \
  --codec h264 --crf 23 --scale 1 \
  --concurrency 1 \
  --gl swangle \
  --chrome-mode headless-shell \
  --image-format jpeg --jpeg-quality 90 \
  --x264-preset veryfast \
  --timeout 120000 \
  --chromium-options "--no-sandbox,--disable-dev-shm-usage"
```

Target: ~2–3 minutes on a Colab free CPU (pure 2D frames, no WebGL, no
filter passes). Run the standard L4 QA (ffprobe + 5-band tile-flicker
sweep) after download.
