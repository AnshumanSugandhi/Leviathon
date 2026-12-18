# Gullak 2D Style Bible

> Style family: `gullak_2d` · Source of truth for machine tokens: `lab/style_bibles/gullak_2d_spec.json`
> Variants: **`deadlock_gullak_horror`** (9:16 only) and **`chupchaap_2d_film`** (9:16 & 16:9).
> Reference evidence: `lab/references/gullak_frames/reference_analysis.json`.

---

## 0. Reference Findings (Gullak `chater` Lookup)

**Folder lookup note:** No directory literally named `chater` exists in the repo, `D:\CODE`, `C:\Users\imans` (Downloads/Desktop/Videos/Documents), or `D:\IDM\refernce videos`. The closest fuzzy match is **`lab/styles/2D-chaipter/refs/`**, which already holds **4 Gullak Tales reference clips** (`thegullaktales_*.mp4`). All analysis below comes from those 4 clips; raw refs remain untracked (large binaries).

| Clip | Dur (s) | Resolution / Aspect | FPS | Scene cuts (t=0.35) | ASL (s) | Shot std (s) | Audio mean / max (dB) |
|---|---:|---|---:|---:|---:|---:|---|
| C1 | 86.03 | 720×1280 · 9:16 | 30 | 79 | 1.075 | 0.526 | −16.7 / −1.0 |
| C2 | 80.36 | 720×1280 · 9:16 | 30 | 57 | 1.386 | 0.907 | −17.0 / −2.2 |
| C3 | 70.98 | 720×1280 · 9:16 | 30 | 35 | 1.972 | 1.013 | −16.9 / −0.6 |
| C4 | 96.52 | 720×1280 · 9:16 | 30 | 3 (7 @ t=0.25) | 24.13 | 24.599 | −16.9 / −2.6 |

- **Container/audio:** H.264 ~1.1–1.7 Mbps + AAC stereo 44.1 kHz ~56–59 kbps; mean loudness sits around −17 dBFS with peaks near −1 to −2.6 dB, zero silence gaps below −35 dB.
- **Pacing takeaway:** C1–C3 are the canonical fast-cut Gullak rhythm (**1.1–2.0 s ASL**, micro-cuts inside dialogue beats). C4 is a deliberate slow-burn dramatic outlier (~24 s ASL). The 8-beat L1 format therefore keeps **one engine shot per spoken beat (4.5–7 s)** while the camera/FX layer supplies **internal micro-beats every 1.2–2.0 s** (push-ins, whip reveals, cut reaction expressions).
- **Visual takeaway (from 16 keyframes + contact sheet):**
  - Big **round heads (~38–45% of body height)**, tiny torsos and stick-thin limbs, **thick near-black ink outline (#15111C / #1B1725)**, flat fills with a single soft highlight.
  - **Character acting lives in the eyebrows, eyelids, mouth and moustache/tilak/bindi/cap** — not in detailed lip-sync.
  - **Richly textured flat-perspective sets**: narrow Indian shopfronts, chawl/mohalla walls, classroom benches, ledgers/profit-loss boards, Hindi signage lettering, ceiling fans, water tanks, sunset gradients and blue-violet pavement shadows.
  - **Saturated primaries against cool shadows**: paratha-orange, turmeric yellow, peacock teal, rani pink, brick red, cream — never muddy grey.
  - **Signage & ledger inserts** are treated as in-world graphic props (₹ amounts, "MAY" calendar, "UC0-7" barrel, "EZ-LOAN LEDGER") and doubled as narrative receipts.
  - **Brand bug** (small pennant/logo) sits top-right corner; captions stay clear of it.

---

## 1. Shared Gullak 2D Grammar (Both Variants)

| Element | Rule |
|---|---|
| **Art style** | Self-contained pure 2D cutout vector (HTML/CSS/SVG, **no Three.js/WebGL**), thick ink outlines, layered paper/watercolor texture. |
| **Resolution** | 1080×1920 (9:16) default; 1920×1080 (16:9) for `chupchaap_2d_film` long-form only. 30 fps. |
| **Character rig** | 7 layered SVG expressions: `calm`, `smug`, `shocked`, `dread`, `angry`, `warm`, `whisper`. Blink cycle (≈3.6 s) + talk flap + breathing bob; deterministic only. |
| **Parallax ladder** | `sky 0.06 → far_backdrop 0.16 → mid_architecture 0.34 → set_floor 0.52 → characters 0.66 → foreground_frame 0.88`; overlays locked at `0.0`. Offset = `depth × camera_translate × parallax_gain`. |
| **Camera presets** | `slow_dread_push`, `parallax_pan`, `whip_cut`, `handheld_tension`, `establishing_hold` (smooth, eased, deterministic; no random jitter). |
| **Overlay stack** | Strictly decoupled: `topCardConfig` → `captionConfig` → `fxConfig`, rendered **outside** the camera transform so text never wobbles with parallax. |
| **TopCard** | Top safe zone, **≤ 6 words**, strictly from spoken text (zero engine jargon: `3D`, `CGI`, `HD`, `render`, `engine`, `prompt`). |
| **Captions** | Bottom safe zone, 3 words per line, bold Poppins ExtraBold with ink outline, active-word spring pop synced to `words.json`. |
| **Audio bed** | Reference mean −17 dBFS; target TTS master stays loudnorm −14 LUFS, peaks ≤ −1.5 dB, no silent gaps. |

---

## 2. Variant A — `deadlock_gullak_horror` (9:16)

**Mood:** A familiar Indian middle-class room at night that has quietly gone wrong. Gullak-like deadpan household framing (benches, ledgers, railings, tube lights) invaded by horror shadow.

### Palette
| Role | Hex | Usage |
|---|---|---|
| Ink | `#15111C` | Outlines, deepest shadows |
| Night Indigo | `#1D2748` | Night ambient, sky base |
| Midnight Blue | `#2B3566` | Background walls |
| Sodium Amber | `#F0A33C` | Street/tube-lamp key light |
| Lamp Gold | `#FFC857` | Rim glow, TopCard accent, highlights |
| Sickly Teal | `#2E6F68` | Damp walls, corridor tiles |
| Moss Teal | `#3F8F82` | Moonlit rim, foliage |
| Brick Rust | `#A9412F` | Doors, signage, muted warm props |
| Dried Blood | `#7A1E1E` | Single danger accent (never whole frame) |
| Bone Cream | `#EFE3C8` | Faces, paper, caption fill |

Lighting presets: `sodium_lamp_night` (default), `moonlit_teal`, `blackout_torch`, `red_alarm`, `cold_tube_flicker`.

### Typography
- Display / horror title: **Bangers** · Heading / TopCard: **Anton** · Captions: **Poppins ExtraBold**, 54–56 px (9:16), uppercase, outline 4 px.
- Caption highlight: `#FFC857`; TopCard variant `horror` (ink glass panel, `#E4572E` border, `#FFC857` accent).

### Shot Pacing & Camera
- Target 48–58 s for 8 beats; hook in first **4.2 s**; body 3.5–6 s per beat; climax around 78% of runtime.
- Camera cycle: `establishing_hold` → `slow_dread_push` → `handheld_tension` → `parallax_pan` → `whip_cut` → `slow_dread_push` → `handheld_tension` → `slow_dread_push` (CTA).
- Internal micro-beat every **~1.6 s**; never more than 2 cuts in the hook.
- FX defaults: vignette ✔, film grain ✔, zoom punch ✔, flash on cuts ✔, impact shake ✔, dust motes ✔, fog ✔, rain per-shot.
- Micro-cuts should use `whip_cut` as a reveal punch (e.g., empty bench → eyes in the doorway) and `handheld_tension` for POV dread.

### Character Expressions (Horror Arc)
Default 8-beat expression arc: `calm → dread → dread → whisper → shocked → dread → angry → whisper`.
- `calm`: deadpan Gullak face before the turn — neutral brows, soft closed smile.
- `dread`: lowered brows, tight flat mouth, under-eye shadow.
- `whisper`: head tilt + finger-to-lips + whisper lines (secrets, warnings, CTA).
- `shocked`: wide eyes, open O mouth, sweat drop + radial speed lines.
- `angry`: sharp V brows, narrow eyes, vein mark + speed lines.
- `smug`: half-lid eyes, crooked smirk (used sparingly for the entity/antagonist).
- `warm`: arc-smile eyes + blush — used only for false-memory flashes.

### 9:16 Framing Rules
- Top 8% reserved for TopCard; bottom 20% reserved for captions; 6% side margins.
- Hero prop / face lock sits in the middle 55% of frame; horizon/eye-line between 38–46% from top.
- Foreground frame layer (doorframe, fan blade, bench edge) occupies left or right 15–22% for depth.

---

## 3. Variant B — `chupchaap_2d_film` (9:16 & 16:9)

**Mood:** Warm-nostalgia Indian slice-of-life film — evening chai stalls, balcony tubelights, office corners and mohalla terraces told with Gullak sincerity and ChupChaap's sharp life-lesson narration.

### Palette
| Role | Hex | Usage |
|---|---|---|
| Ink | `#1B1725` | Outlines, text stroke |
| Paper Cream | `#F4E4C1` | Paper grain, light plaster, cards |
| Chai Orange | `#F08A3C` | Dominant warm accent, outfits |
| Turmeric Gold | `#F2B33D` | Lamps, signage, TopCard accent |
| Brick Red | `#B9472F` | Bricks, signage, garments |
| Mehndi Green | `#3F7D5A` | Trees, saris, registers |
| Peacock Teal | `#2C7A7B` | Doors, shutters, secondary dark |
| Indigo Shadow | `#26305C` | Evening shadows, pants |
| Sunset Rose | `#E07A6B` | Sky wash, skin flush |
| Sky Blue | `#3F7FC1` | Afternoon sky, uniforms |
| Highlight | `#FFD166` | Caption active word, rim light |

Lighting presets: `golden_hour_balcony` (default), `evening_tube_warm`, `lamp_lit_interior`, `morning_courtyard`.

### Typography
- Display: **Righteous** · Heading / TopCard: **BebasNeue** · Captions: **Poppins ExtraBold**.
- Sizes: captions 54 px (9:16) / 46 px (16:9); TopCard 54 px / 46 px. Letter-spacing 0.4 px, uppercase captions with 4 px ink outline.
- Caption highlight `#FFD166`. TopCard variants: `law` (evening office) or `nostalgia` / `receipt` (warm daylight).

### Shot Pacing & Camera
- Target 48–56 s for 8 beats; hook window 4.5 s; camera cycle `establishing_hold → parallax_pan → slow_dread_push → handheld_tension → parallax_pan → slow_dread_push → establishing_hold → slow_dread_push`.
- Internal micro-beat every **~2.0 s**; `whip_cut` is reserved for scene-location jumps only.
- FX defaults: vignette ✔, film grain ✔, dust motes ✔; **no** flash/zoom-punch/impact shake by default (cozy, not aggressive).
- Lens language is warm & patient: slow push-ins on Kabir's reflection in glass, parallax pans across shopfronts, foreground chai steam / curtain wipes.

### Character Expressions (Slice-of-Life Arc)
Default arc: `warm → calm → calm → smug → warm → calm → warm → calm`.
- Prefer `warm`, `calm`, `smug`; use `shocked`/`dread` only for the turn (e.g., "Boss ne aapka idea apne naam se bhej diya").
- `angry` is rare and comic, never abusive; `whisper` marks the "secret rule" line before CTA.
- Outfits & cast draw from Indian everyday wardrobe: kurta, saree, school uniform, security uniform, hoodie, office shirt, apron.

### Aspect Rules
| Rule | 9:16 (1080×1920) | 16:9 (1920×1080) |
|---|---|---|
| Safe zones | top 8% · bottom 20% · sides 6% | top 7% · bottom 14% · sides 8% |
| TopCard position | top 8%, max width 84% | top 7%, max width 60% |
| Caption baseline | bottom 18%, max width 88% | bottom 12%, max width 72% |
| Character staging | 1–2 characters, stacked depth planes | 2–3 characters across thirds, fuller set width |
| Parallax range | pan ±4.0%, push to 1.14× | pan ±5.0%, push to 1.10× (gentler so edges never show) |
| Micro-beat interval | 2.0 s | 2.6 s (longer breathing room) |

---

## 4. Do / Don't Checklist

**Do**
- Keep one dominant ink outline weight (~8–12 px at 1080p) and let eyebrows/mouth carry 80% of the emotion.
- Pair saturated warm accents with cool indigo/teal shadow planes so the image reads like a printed Indian storybook.
- Let background props tell the story (₹ ledgers, calendar, blackboard, chai kettle, tubelight, peeling plaster).
- Keep TopCard to a spoken-text receipt of ≤ 6 words and let captions own the bottom third.
- Drive every motion from `frame` deterministically so remote T4 renders are reproducible.

**Don't**
- No 3D shading, WebGL, realistic textures or glossy gradients — this is cutout 2D.
- No random jitter (`Math.random()`), no per-frame noise that flickers across the 5-band vertical luma audit.
- No engine jargon or visual prompt text in TopCard / on-screen text.
- No more than two speakers mid-sentence; cut on reactions, not during caption word changes.
- No dark-on-dark contrast: faces and captions must clear WCAG-like luminance against their local background.

---

## 5. Engine & Blueprint Contract (Quick Reference)

- Engine prototype: `lab/engines/gullak_2d/` (Composition `Gullak2DShort`).
- Director CLI: `lab/engines/gullak_2d/director.py` (`script` + optional `words.json` → validated `gullak_2d/v1` blueprint JSON).
- Blueprint top-level keys: `schema_version`, `engine`, `title`, `variant`, `aspect`, `width`, `height`, `fps`, `total_frames`, `duration_sec`, `cast[]`, `shots[]`, `topCardConfig`, `captionConfig`, `fxConfig`, `words[]`, `director_score`, `meta`.
- Per-shot keys: `id`, `index`, `a`, `b`, `start_sec`, `end_sec`, `trigger_word_index`, `set_id`, `light`, `camera_preset`, `camera`, `layers[]`, `actors[]`, `props[]`, `expression_sequence[]`, `top_card`, `fx`, `beat_text`.
- Validate: `npx tsc --noEmit` (inside `lab/engines/gullak_2d/`) and `uv run pytest lab/tests -q`.
