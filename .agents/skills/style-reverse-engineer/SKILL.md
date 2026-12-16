---
name: style-reverse-engineer
description: Onboards a new visual style by reverse-engineering up to 3 reference .mp4 clips dropped into lab/styles/<name>/refs/. Step 1: Runs extract_style_pack.py to generate style_metrics.json + contact_sheet.png. Step 2: Warns that all BYOM models are text-only — instructs switching to Gemini 4 Hydrogen to inspect contact_sheet.png + style_metrics.json. Step 3: Outputs STYLE_BIBLE.md (palette, cut rhythm, camera/layer motion, caption zone, typography), tokens.json (machine-readable L3 director params), and a starter style-<name> skill spec.
---

# Style Reverse-Engineer

**Trigger**: User drops up to 3 reference `.mp4` clips into `lab/styles/<name>/refs/` and says "reverse engineer style" or "onboard style <name>".

**Negative triggers**: Do NOT use for generating episodes, rendering, or publishing — use `lab-5layer-orchestrator`, `gpu-render-bridge`, or `insta-hook-lab` instead.

## Prerequisites

User must place 1–3 reference clips at:
```
lab/styles/<style-name>/refs/clip1.mp4
lab/styles/<style-name>/refs/clip2.mp4
lab/styles/<style-name>/refs/clip3.mp4
```

## Step 1 — Extract Style Pack (CLI Only)

Run the black-box CLI — **do not read Python source**:
```powershell
$env:PYTHONUTF8="1"; uv run python lab/scripts/extract_style_pack.py --style-dir lab/styles/<style-name>
```

Outputs:
- `lab/styles/<style-name>/style_metrics.json` — cut cadence, shot durations, aspect/palette stats, motion density
- `lab/styles/<style-name>/contact_sheet.png` — visual frame grid for vision analysis

## Step 2 — Vision Analysis (Model Switch Required)

> [!WARNING]
> **All BYOM models are text-only.** You MUST switch to **Gemini 4 Hydrogen** (the only model with vision) to analyze `contact_sheet.png` + `style_metrics.json`.

Prompt for Gemini 4 Hydrogen:
```
Analyze this contact sheet and metrics for a vertical 9:16 short-form style.
Extract: color palette (hex), cut rhythm (avg shot duration, std dev), camera/layer motion patterns, caption safe zone, typography style (font weight, animation, position), character treatment, lighting mood, prop language.
Output as structured markdown for STYLE_BIBLE.md.
```

## Step 3 — Synthesize Outputs

Create three files in `lab/styles/<style-name>/`:

### 1. STYLE_BIBLE.md
```markdown
# <Style-Name> Style Bible

## Palette
- Primary: #HEX
- Accent: #HEX
- Background: #HEX
- Text: #HEX

## Cut Rhythm
- Avg shot duration: X.Xs
- Std dev: X.Xs
- Min/Max: X.Xs / X.Xs

## Camera / Layer Motion
- [e.g., parallax layers, static cuts, slow zoom, whip pans]

## Caption Zone
- Safe area: top X% / bottom Y%
- Animation: [typewriter | bold_bounce | hype_pop | glitch | fade_slide | none]
- Position: [top | center]

## Typography
- Font family: [e.g., Inter, Poppins, Rajdhani]
- Weight: [e.g., 700 bold]
- Size ratio: [e.g., 4.5% of frame height]

## Character Treatment
- [e.g., roundfolk 3D, flat vector cutout, cel-shaded ink]

## Lighting Mood
- [e.g., office_evening, golden hour, dark_thriller]

## Prop Language
- [e.g., smartphone, document_slab, impact_blocks, chai_cup]
```

### 2. tokens.json (Machine-Readable L3 Director Params)
```json
{
  "palette": ["#HEX1", "#HEX2", "#HEX3"],
  "avg_shot_duration": 1.8,
  "shot_duration_std": 0.4,
  "camera_moves": ["static", "parallax_track"],
  "caption_animation": "bold_bounce",
  "caption_position": "top",
  "safe_zone_top_pct": 15,
  "safe_zone_bottom_pct": 20,
  "visual_style": "roundfolk_3d",
  "default_set": "office_interior",
  "hero_props": ["smartphone", "document_slab"],
  "stage_archetype": "reskinnable_room",
  "stage_palette": "office",
  "office_mood": "evening"
}
```

### 3. Starter Skill Spec: `style-<style-name>.md`
```markdown
---
name: style-<style-name>
description: Defines <style-name> visual grammar and render_props.json contract for engines/remotion-<engine>.
---

# Style: <Style-Name>
- Engine: remotion-3d | remotion-2d-chaipter | remotion-cel
- Resolution: 1080x1920 (9:16)
- Visual Style ID: <visual_style from tokens.json>
- Default Set: <default_set from tokens.json>
- Stage Archetype: <stage_archetype>
- Stage Palette: <stage_palette>
- Office Mood: <office_mood>

## render_props.json Contract
[Document required EpisodeBlueprint fields specific to this style, referencing backend/app/engines/remotion_3d/schema.py]
```

## Verification

After creation, verify:
```powershell
ls lab/styles/<style-name>/
# Should show: refs/, style_metrics.json, contact_sheet.png, STYLE_BIBLE.md, tokens.json
```