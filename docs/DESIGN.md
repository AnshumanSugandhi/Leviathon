# Creative & Product Design — Leviathon Lab

## 1. The 5-Layer Human-in-the-Loop Workflow

```text
[L1: Story + Devanagari TTS] ──▶ (HUMAN PAUSE: copy tts_devanagari.txt, drop voice.mp3)
                                       │
                                       ▼
[L2: VO Clean + Whisper Align] ──▶ [L3: AI Shot Director] ──▶ [L4: Colab T4 Render + QA] ──▶ [L5: Publish Pack + Metrics]
```

- **L1 Pause Contract**: L1 writes `script.json` and `tts_devanagari.txt` and halts cleanly. The creator copies `tts_devanagari.txt` into their chosen TTS/voice workflow, generates `voice.mp3`, and places it in `lab/episodes/<style>/<ep_id>/voice.mp3` before triggering L2.
- **L2 Alignment**: Replicates `backend/app/layers/voice.py` polish (`silenceremove` + `loudnorm=I=-14:TP=-1.5:LRA=11`) into `voice_clean.mp3` and aligns words via Groq Whisper into `words.json`.
- **L3 Directing**: Maps beats + word timestamps into `render_props.json` using the target style's `tokens.json` and `STYLE_BIBLE.md`.
- **L4 Render & QA**: Dispatches `render_props.json` + `voice_clean.mp3` (plus optional frames) to the Colab T4 worker with zero-flicker flags, downloads `final.mp4`, and runs 5-band tile-flicker QA.
- **L5 Publish & Metrics**: Outputs `publish_pack.md` and records post-publish retention metrics (`stayed_pct`, `avg_view_pct`) into `meta.json`.

## 2. Channel Specifications

### ChupChaap (`remotion-3d` / Omniscient 3D)
- **Narrator**: Omniscient **Kabir** (canonical narrator ID; aliases `narrator`, `viraj`, `rahul` resolve to Kabir) in charcoal hoodie.
- **Default Lighting/Stage**: Moody `office_evening` (`palette="office"`, `mood="evening"` in `schema.py`).
- **TopCard Receipts**: Non-spoiler, `<= 6` words per receipt. Never leak visual prompts or engine jargon (`3D`, `CGI`, `HD`) into receipt facts.
- **Hero Props**: Trio-only hero props (`max_props=3` per shot from `HERO_PROP_TYPES` / `BUILTIN_PROPS`).

### Chitraverse (`2d-chaipter` / `cel-anime`)
- Experimental 2D and 1980s cel-anime short formats incubated in `lab/styles/` before any Factory integration.
- Driven by 3-clip style reverse-engineering rather than hardcoded 3D rigs.

## 3. 3-Clip Style Reverse-Engineering Pipeline

To onboard a new visual style into the Lab:

1. Collect 3 reference clips in `lab/styles/<style>/refs/*.mp4`.
2. Run `extract_style_pack.py` to generate:
   - `contact_sheet.png` — Visual frame grid for `Gemini 4 Hydrogen` vision analysis.
   - `style_metrics.json` — Cut cadence, shot durations, aspect/palette stats, motion density.
3. Synthesize `STYLE_BIBLE.md` (creative rules, framing, typography, pacing) and `tokens.json` (machine-readable L3 director parameters).
