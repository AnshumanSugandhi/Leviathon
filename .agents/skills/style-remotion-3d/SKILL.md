---
name: style-remotion-3d
description: Wraps production engines/remotion-3d (Cartoon3DShort) without modifying it. Documents how to map script.json + words.json into a valid render_props.json matching backend/app/engines/remotion_3d/schema.py EpisodeBlueprint and ChupChaap MP1–MP4 standards: omniscient Kabir narrator in charcoal hoodie, office_evening mood default, non-spoiler TopCard (<=6 words, strictly from spoken text — zero 3D/CGI/HD visual jargon), and trio-only hero props.
---

# Style: Remotion 3D (ChupChaap)

**Trigger**: Invoked by `lab-5layer-orchestrator` at L3 for `chupchaap` channel episodes. Reads `script.json` + `words.json` + `lab/styles/chupchaap/tokens.json` → writes `render_props.json`.

**Negative triggers**: Do NOT use for 2D Chaipter or Cel-anime styles — use `style-2d-chaipter` or `style-cel-anime` instead. Do NOT modify `engines/remotion-3d/` or `backend/`.

## Engine & Composition

- Engine: `remotion-3d`
- Composition: `Cartoon3DShort`
- Resolution: 1080×1920 (9:16)
- FPS: 30
- Visual Style: `roundfolk_3d`

## ChupChaap Canonical Standards (MP1–MP4)

| Rule | Spec |
|---|---|
| **Narrator** | Omniscient **Kabir** (canonical ID: `narrator`; aliases `viraj`, `rahul` resolve to Kabir) |
| **Outfit** | Charcoal hoodie (`outfit_style: "hoodie"`, `outfit_color: "#2b2229"`) |
| **Default Stage** | `office_interior` with `palette: "office"`, `mood: "evening"` (lamp-lit 48 Laws look) |
| **TopCard Receipts** | Non-spoiler, **≤6 words**, **strictly from spoken text** — zero `3D`/`CGI`/`HD`/engine jargon |
| **Hero Props** | Trio-only: **max 3 per shot** from `HERO_PROP_TYPES` = `smartphone`, `document_slab`, `impact_blocks`, `clock_pie`, `cash_tube` |
| **Regular Props** | Max 3 per shot from `BUILTIN_PROPS` (road, car, scooter, auto_rickshaw, laptop, smartphone, chai_cup, coffee_mug, briefcase, stack_of_files) |

## render_props.json Contract (EpisodeBlueprint Schema)

Reference: `backend/app/engines/remotion_3d/schema.py` → `EPISODE_BLUEPRINT_JSON_SCHEMA`

### Required Top-Level Fields
- `title`, `set_id` (office_interior), `style`/`visual_style` (roundfolk_3d), `fps` (30), `total_frames` (1800), `aspect` (9:16), `office_mood` (evening), `cast[]`, `shots[]`, `director_score{}`

### Cast (Kabir Narrator)
```json
{"id":"narrator","name":"Kabir","role":"narrator","outfit_style":"hoodie","outfit_color":"#2b2229","accent_color":"#FACC15","hair_style":"messy","hair_color":"#2b2229","hat":"curly","accessories":[],"voice_id":"","scale":1.0}
```

### Shots (Each beat → one shot)
Key fields: `id`, `trigger_word_index`, `start_sec`/`end_sec` (from words.json), `set_id`, `visual_style`, `light`, `camera_preset`, `camera_move`, `actors[{cast_id,anchor,expression,action,facing}]`, `props[]` (max 3 from BUILTIN_PROPS), `hero_prop{type,title,value,accent}` (from HERO_PROP_TYPES, max 1/shot), `stage_config{archetype,palette,mood}`, `on_screen_text` (Romanized, ≤120), `text_animation` (bold_bounce), `text_position` (top), `ui_card` (variant: law, body ≤6 words from spoken).

See `schema.py` for full `EPISODE_BLUEPRINT_JSON_SCHEMA`.

### Key Mapping Rules
| Source | Target |
|---|---|
| `script.json.beats[i].text` | `shots[i].on_screen_text` |
| `script.json.beats[i].visual` | `beat_note` + `camera_preset`/`camera_move` |
| `words.json` timestamps | `start_sec`, `end_sec`, `trigger_word_index` |
| `tokens.json` palette/mood | `stage_config.{palette,mood}`, `shots[i].light` |
| `script.json.top_card_receipts` | `shots[i].ui_card` (variant: law)

### TopCard Rules
- Variant: `law`; Title: "Law N"; Body: **≤6 words from spoken text only**; Badge: law name; Accent: `#FACC15`
- **Ban**: `3D`, `CGI`, `HD`, `render`, `engine`, `animation`, `cartoon`, `visual`

### Hero Prop Rules
- Max 1/shot (trio/ep); Type: `smartphone`\|`document_slab`\|`impact_blocks`\|`clock_pie`\|`cash_tube`
- Title/Value/Subtitle ≤48 chars; Progress 0–1; Count 1–8; Scale 0.4–2.5

### Director Score (Optional)
See `DEFAULT_DIRECTOR_SCORE` in `schema.py` — 6 keys: light, texture, depth, motion, effects, sound.

## Validation Gate (Run Before L4)

```powershell
cd engines/remotion-3d; npx tsc --noEmit
```
Must pass with zero errors.

## Usage

```text
Orchestrator: "Generate render_props.json for chupchaap ep01"
Agent: Reads script.json + words.json + tokens.json → writes render_props.json → runs npx tsc --noEmit → reports pass/fail
```