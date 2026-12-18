# cartoon_3d_law08 — ChupChaap Law #8 · 100%-Code 3D Test Render

Isolated lab engine for the side-by-side comparison of **ChupChaap Law #8 —
"Use Bait (Bunty's Silent Power Play)"** rendered two ways:

| | `lab/engines/gullak_2d/` | `lab/engines/cartoon_3d_law08/` (this folder) |
|---|---|---|
| Render mode | 2D multi-plane cutout parallax | True 3D Three.js world (R3F) |
| Sets | PNG/cutout planes | Code-built Mumbai boss cabin + Worli Sea Link rooftop |
| Characters | 2D SVG rigs | 3D bean-head toon rigs with ink outlines |
| Blueprint | `chupchaap_law08_gullak_demo.json` | **Same file, byte-identical** (`src/law08_blueprint.json`) |
| Voice | `chupchaap_law08_viraj.mp3` (62.35s, Viraj) | **Same file, byte-identical** (`public/`) |

Hard guardrails honored: nothing outside this folder was modified; no local
Remotion/Chromium render was ever run (only `tsc --noEmit`); no git writes.

## Episode constants (verified from the bundled blueprint)

- Composition id: **`Cartoon3DShort`**
- **1871 frames @ 30 fps** = 62.367 s, **1080×1920 (9:16)**
- 8 shots (frames `0-204 | 204-379 | 379-577 | 577-807 | 807-999 | 999-1243 | 1243-1593 | 1593-1871`)
- 172 word timestamps (word-window lip sync + karaoke captions)
- TopCards: `5% HIKE?!` · `THE WHITE ENVELOPE` · `0% HIKE?!` · `GOOD BOY?` · `+40% RIVAL OFFER` · `3 DAYS LEFT` · `LAW #8 — USE BAIT` · `COMMENT: LAW 8`

## What is built in code (zero external plates)

**Shots 1–6 — Mumbai Boss Cabin (`src/sets/BossCabin.tsx`)**
Mahogany desk + swivel chair, glass window wall with mullions, deterministic
Mumbai skyline silhouette block field + evening sun, wall clock (hands are a
pure function of `frame`), potted plant, water cooler, hanging lamp with warm
point light, lamp-lit plum-evening fog.

**Shots 7–8 — Worli Sea Link Rooftop (`src/sets/WorliRooftop.tsx`)**
Golden-twilight terrace: glass railing, two catenary string-light strands with
glowing bulbs, chai table with steaming cups (deterministic steam), planters,
harbour sea plane, and the Bandra-Worli Sea Link cable-stayed bridge silhouette
(deck + 2 pylons + 20-cable fans) over the water, golden haze fog.

**Cast (`src/actors/BeanHead.tsx`)** — one procedural bean-head rig:
- **Bunty** (terracotta `#C2603E` shirt, curly hair, calm → smug) — screen LEFT
- **Boss** (slate-blue `#47596B` shirt, moustache, smug → warm → shocked → dread) — screen RIGHT
- **Kabir** (charcoal kurta `#3D3430`, glasses + stubble, stern → composed → smug) — center (shots 7–8)
- Word-window mouth sync (per-word syllable envelope, gesture holds through
  transcription gaps), expression-token brows/eyes/mouth, seeded blinks,
  relaxed speaking gestures, `point` pose, 180° screen-direction lock
  (body yaw ±0.24 rad + head look-yaw toward the counterpart).

**Hand props (`src/actors/HandProps.tsx`)** — attached per-actor per-shot from
the blueprint's `actor.prop`/`hand_prop`, so only the right character holds
each prop: `appraisal_paper` ("5%", Boss shot 1 / Bunty shot 3),
`white_envelope` (Bunty shot 2), `offer_letter` ("+40%", Bunty shot 5),
`resignation_letter`, `chai_cup` (rooftop table), `law_book` (Kabir, shot 7).
Labels are deterministic canvas textures — no images.

**Cinematography (`src/CameraDirector.tsx`)** — pure-function 3D camera:
`establishing_hold` (wide 2-shot drift) → `parallax_pan` (lateral glide,
close-up dolly+re-aim) → `slow_dread_push` (dolly-in) → `handheld_tension`
(deterministic micro-shake) → rooftop reveal: the final shot pulls out from
Kabir's close-up to reveal the Sea Link.

**Overlays (`src/overlays/Overlays.tsx`)** — same decoupled stack as gullak_2d
(TopCard → karaoke captions → FX), chupchaap film palette, bundled
BebasNeue + Poppins ExtraBold TTFs (font-gated via `delayRender`), vignette /
film grain / dust motes.

**Audio mix (`scripts/make_audio_bed.mjs`, deterministic, zero-dependency)**
- VO: `chupchaap_law08_viraj.mp3` @ volume **1.0**
- Bed: synthesized office drone → rooftop pad + sea hush crossfade @ **0.5**
- SFX: soft pulse per shot cut + paper-slide accent @ **0.5**
(half voice level, per the skill's audio mix rules)

## File map

```
lab/engines/cartoon_3d_law08/
├── package.json / tsconfig.json
├── public/
│   ├── chupchaap_law08_viraj.mp3      # byte-identical copy of the VO
│   ├── bed_ambient.wav                # generated (npm run make-audio)
│   ├── sfx_cuts.wav                   # generated
│   └── fonts/                         # BebasNeue + Poppins ExtraBold (OFL)
├── scripts/make_audio_bed.mjs
└── src/
    ├── index.ts / Root.tsx            # registers Cartoon3DShort (1871f)
    ├── law08_blueprint.json           # VERBATIM episode data
    ├── blueprint.ts / types.ts / spec.ts
    ├── Cartoon3DShort.tsx             # composition root
    ├── CameraDirector.tsx / InkMesh.tsx
    ├── sets/BossCabin.tsx / WorliRooftop.tsx
    ├── actors/BeanHead.tsx / HandProps.tsx
    └── overlays/Overlays.tsx
```

## Verification status

- `npx tsc --noEmit` → **0 errors**
- Blueprint + VO verified **byte-identical** to `lab/morning_batch/` sources
- No render executed locally (Colab T4 only)

## Exact Colab T4 render command

The HTTP worker's `ALLOWED_ENGINES` intentionally does **not** include this
lab engine (isolation), so render manually inside the synced folder — same
zero-flicker T4 lock the worker uses (concurrency 1, headless-shell, png):

```bash
# 1) Sync this folder to the worker, then:
cd <repo>/lab/engines/cartoon_3d_law08
npm install --no-audit --no-fund
npx remotion browser ensure --chrome-mode=headless-shell

# 2) T4 GPU render (angle-egl):
export __EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/10_nvidia.json
export __GLX_VENDOR_LIBRARY_NAME=nvidia
export NVIDIA_DRIVER_CAPABILITIES=all

npx remotion render src/index.ts Cartoon3DShort final.mp4 \
  --codec h264 --crf 16 --scale 1 \
  --concurrency 1 \
  --gl angle-egl \
  --chrome-mode headless-shell \
  --image-format png \
  --timeout 120000 \
  --chromium-options "--no-sandbox,--disable-dev-shm-usage"
```

CPU fallback: swap `--gl angle-egl` → `--gl swangle` and skip the EGL exports.
No `--props` flag is needed — the blueprint is bundled verbatim in `src/`.

After download, run the standard L4 QA (ffprobe + 5-band tile-flicker sweep)
before comparing against the `gullak_2d` render.