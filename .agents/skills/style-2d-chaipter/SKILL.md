---
name: style-2d-chaipter
description: Defines the 2D flat-vector / layered Indian slice-of-life (Chaipter / Gullak) visual grammar and render_props.json contract for engines/remotion-2d-chaipter (1080x1920, warm palette, parallax cutout layers, shared words.json kinetic caption structure).
---

# Style: 2D Chaipter (Chitraverse)

**Trigger**: Invoked by `lab-5layer-orchestrator` at L3 for `chitraverse` channel episodes using the 2D Chaipter style. Reads `script.json` + `words.json` + `lab/styles/2d-chaipter/tokens.json` → writes `render_props.json`.

**Negative triggers**: Do NOT use for 3D ChupChaap or Cel-anime styles — use `style-remotion-3d` or `style-cel-anime` instead. Do NOT modify `engines/remotion-2d-chaipter/` or `backend/`.

## Engine & Composition

- Engine: `remotion-2d-chaipter` (experimental, in `engines/remotion-2d-chaipter/`)
- Composition: `ChaipterShort`
- Resolution: 1080×1920 (9:16)
- FPS: 30
- Visual Style: `deadlock_2d` (flat vector, layered cutouts)

## Visual Grammar (Chaipter / Gullak Slice-of-Life)

| Element | Spec |
|---|---|
| **Art Style** | Flat vector, hand-drawn textures, warm Indian palette |
| **Layering** | Parallax cutout layers (background → mid → foreground → UI) |
| **Palette** | Warm: chai orange `#FF8C42`, turmeric `#FFB800`, mehndi green `#4CAF50`, brick `#C84B31`, cream `#FFF8E7` |
| **Typography** | Rajdhani / Poppins, bold (700), kinetic captions synced to `words.json` |
| **Caption Zone** | Top 15% safe, bottom 20% safe, animation: `bold_bounce` or `typewriter` |
| **Characters** | Expressive 2D cutouts, simple rigs (blink, mouth flip, head bob) |
| **Camera** | Static with parallax drift, occasional slow zoom, whip pan on cuts |
| **Mood** | Cozy, nostalgic, everyday Indian moments (chai stall, living room, balcony) |

## render_props.json Contract (EpisodeBlueprint for 2D)

Adapts `EpisodeBlueprint` schema for 2D engine — unused fields omitted/defaulted.

### Required Top-Level Fields
- `title`, `set_id` (indian_street_view), `style`/`visual_style` (deadlock_2d), `visual_render_mode` (2d_vector), `fps` (30), `total_frames` (1800), `aspect` (9:16), `cast[]`, `shots[]`, `director_score{}`

### Cast (2D Cutouts)
```json
[{"id":"narrator","name":"Dadi","role":"narrator","outfit_style":"kurta","outfit_color":"#FF8C42","accent_color":"#FFB800","hair_style":"bun","hair_color":"#2b2229","accessories":["glasses"],"voice_id":"","scale":1.0},{"id":"protagonist","name":"Rohan","role":"protagonist","outfit_style":"tshirt","outfit_color":"#4CAF50","accent_color":"#FFF8E7","hair_style":"messy","hair_color":"#2b2229","accessories":[],"voice_id":"","scale":1.0}]
```

### Shots (Each beat → one shot)
Key fields: `id`, `trigger_word_index`, `start_sec`/`end_sec`, `set_id`, `visual_style`, `light` (golden), `camera_preset`, `layers[{id,asset,parallax_depth,x_drift}]`, `actors[{cast_id,layer,expression,action,facing}]`, `on_screen_text`, `text_animation` (bold_bounce), `text_position` (top), `caption_style{font_family,font_weight,font_size_px,color,stroke_color,stroke_width,animation}`.

### 2D-Specific Fields
| Field | Type | Description |
|---|---|---|
| `layers` | Array | Parallax: `id`, `asset`, `parallax_depth` (0-1), `x_drift` (px/sec) |
| `caption_style` | Object | Kinetic caption styling |
| `visual_render_mode` | String | `"2d_vector"` (engine switch) |

### Key Mapping Rules
| Source | Target |
|---|---|
| `script.json.beats[i].text` | `shots[i].on_screen_text` |
| `words.json` timestamps | `start_sec`, `end_sec`, `trigger_word_index` |
| `tokens.json` palette | `shots[i].light`, `caption_style.color`, layer assets |
| `script.json.beats[i].visual` | `beat_note` + `camera_preset`, `layers`

### Director Score (2D)
```json
{"light":"Warm golden hour, soft chai-stall glow","texture":"Hand-drawn paper grain, ink bleed, watercolor edges","depth":"Parallax layers: bg slow, mid medium, fg fast — 2.5D","motion":"Ease-in-out parallax, char bob on talk, whip pan cuts","effects":"Dust motes, chai steam, vignette","sound":"Street ambience + chai pour + sitar loop"}
```

## Validation Gate

```powershell
cd engines/remotion-2d-chaipter; npx tsc --noEmit
```
Must pass with zero errors.

## Usage

```text
Orchestrator: "Generate render_props.json for 2d-chaipter ep01"
Agent: Reads script.json + words.json + tokens.json → writes render_props.json (2D schema) → runs npx tsc --noEmit → reports pass/fail
```