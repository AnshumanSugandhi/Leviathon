---
name: style-cel-anime
description: Defines the dark, high-contrast 2D cel-shaded graphic-novel thriller visual grammar and render_props.json contract for engines/remotion-cel (1080x1920, bold ink outlines, rim lighting, impact cuts, shared words.json kinetic caption structure).
---

# Style: Cel-Anime (Chitraverse Dark)

**Trigger**: Invoked by `lab-5layer-orchestrator` at L3 for `chitraverse` channel episodes using the Cel-Anime style. Reads `script.json` + `words.json` + `lab/styles/cel-anime/tokens.json` → writes `render_props.json`.

**Negative triggers**: Do NOT use for 3D ChupChaap or 2D Chaipter styles — use `style-remotion-3d` or `style-2d-chaipter` instead. Do NOT modify `engines/remotion-cel/` or `backend/`.

## Engine & Composition

- Engine: `remotion-cel` (experimental, in `engines/remotion-cel/`)
- Composition: `CelAnimeShort`
- Resolution: 1080×1920 (9:16)
- FPS: 30 (24 for cinematic feel, interpolated)
- Visual Style: `pov_toon_3d` / custom cel shader

## Visual Grammar (Dark Graphic-Novel Thriller)

| Element | Spec |
|---|---|
| **Art Style** | 1980s/90s cel anime: bold ink outlines (2-3px), cel shading, rim lighting |
| **Contrast** | High: deep blacks `#0A0A0A`, harsh key lights, dramatic shadows |
| **Palette** | Midnight `#0D1117`, Blood `#C83E3B`, Neon Cyan `#00FFFF`, Gold `#FACC15`, Steel `#4A5568` |
| **Line Work** | Thick outlines (2-3px), variable weight, speed lines on impact |
| **Typography** | Gothic / Bangla-style Latin (e.g., "Orbitron", "Rajdhani Bold"), kinetic, glitch on impact |
| **Caption Zone** | Center-weighted, animation: `glitch` / `hype_pop` / `bold_bounce`, stroke outline |
| **Characters** | Cel-shaded, dramatic expressions (shocked, deadpan, determined), minimal frames |
| **Camera** | Impact cuts, dramatic push-ins, dutch angles, freeze frames on climax |
| **Mood** | Thriller, noir, psychological, high stakes |

## render_props.json Contract (EpisodeBlueprint for Cel)

Adapts `EpisodeBlueprint` schema for cel engine — uses 3D engine with cel shader pass.

### Required Top-Level Fields
- `title`, `set_id` (dark_apartment), `style`/`visual_style` (pov_toon_3d), `visual_render_mode` (cel_shaded), `fps` (30), `total_frames` (1800), `aspect` (9:16), `cast[]`, `shots[]`, `director_score{}`

### Cast (Cel-Shaded)
```json
[{"id":"protagonist","name":"Arjun","role":"protagonist","outfit_style":"coat","outfit_color":"#1A1A2E","accent_color":"#C83E3B","hair_style":"messy","hair_color":"#0D0D0D","accessories":[],"voice_id":"","scale":1.0},{"id":"antagonist","name":"The Voice","role":"radio","outfit_style":"coat","outfit_color":"#0A0A0A","accent_color":"#00FFFF","hair_style":"slick","hair_color":"#0D0D0D","accessories":["headphones"],"voice_id":"","scale":1.0}]
```

### Shots (Each beat → one shot)
Key fields: `id`, `trigger_word_index`, `start_sec`/`end_sec`, `set_id`, `visual_style`, `light` (dramatic_dim), `camera_preset`, `camera_roll_deg`, `dof_blur_px`, `flash_at_start` (true), `impact_kick` (true), `actors[{cast_id,anchor,expression,action,actions,facing,pov_action}]`, `props[]`, `on_screen_text`, `text_animation` (glitch), `text_position` (center), `caption_style{font_family,font_weight,font_size_px,color,stroke_color,stroke_width,animation,glitch_intensity}`, `lighting_mode` (dramatic_dim), `hero_prop{type,title,value,accent}` (from HERO_PROP_TYPES).

### Cel-Specific Fields
| Field | Type | Description |
|---|---|---|
| `lighting_mode` | String | `normal`\|`dim_amber`\|`blackout_flashlight`\|`red_alert` |
| `pov_action` | String | `none`\|`hold_flashlight`\|`hold_phone`\|`hold_radio`\|`grab_handle`\|`reach_out` |
| `caption_style.glitch_intensity` | Number | 0.0–1.0 |
| `flash_at_start` | Boolean | White flash on cut |
| `impact_kick` | Boolean | Camera shake on impact |
| `visual_render_mode` | String | `"cel_shaded"` (ink + cel shader pass) |

### Key Mapping Rules
| Source | Target |
|---|---|
| `script.json.beats[i].text` | `shots[i].on_screen_text` |
| `words.json` timestamps | `start_sec`, `end_sec`, `trigger_word_index` |
| `tokens.json` palette/mood | `shots[i].light`, `lighting_mode`, `caption_style` colors |
| `script.json.beats[i].visual` | `beat_note` + `camera_preset`, `expression`, `pov_action`

### Director Score (Cel)
```json
{"light":"Harsh single-source key, deep crush blacks, neon cyan rim","texture":"Cel shading: flat base + 1-tone shadow, thick ink outlines (2-3px)","depth":"FG char pop, BG bokeh, dutch angle tension","motion":"Pose-to-pose, hold frames on impact, speed lines, freeze frames","effects":"Glitch text, screen shake, chromatic aberration, film grain","sound":"Low hum + heartbeat + sudden silence + impact booms"}
```

## Validation Gate

```powershell
cd engines/remotion-cel; npx tsc --noEmit
```
Must pass with zero errors.

## Usage

```text
Orchestrator: "Generate render_props.json for cel-anime ep01"
Agent: Reads script.json + words.json + tokens.json → writes render_props.json (cel schema) → runs npx tsc --noEmit → reports pass/fail
```