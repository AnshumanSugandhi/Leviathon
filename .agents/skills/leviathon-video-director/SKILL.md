---
name: leviathon-video-director
description: Produce high-retention Leviathon videos using repeatable Skill Templates that pair Story Blueprint, Voice Delivery Style, Animation Style, and Caption treatment. Use when generating, refining, or critiquing a Leviathon short or explainer video.
---

Process for turning any raw idea into an audience-ready video in Leviathon instead of relying on unguided model prompts.

## Steps

1. Pick one Director Skill (`leviathon/skills.py`):
   - `ai_explainer_hud`: Tech/workflow/educational breakdowns -> `explainer_hud` visuals + `hype_shorts` voice style + built-in top step timeline (no white top banner).
   - `cartoon_story`: Narrative/anecdote/history Shorts -> `cartoon_2d` flat-shaded visuals + `storyteller` voice style + full-bleed clean bottom captions.
   - `cosmic_documentary`: Space/philosophy/mythology -> `motion_graphics` 24fps cosmic/yantra shaders + `documentary` voice style.
   - `viral_fast_cuts`: Lists & myth-busters -> `kinetic_typography` + `hype_shorts` voice style.

2. Write the Layer 01 Storyboard (`layers/story.py`) with concrete constraints:
   - Hook in scene 1 (under 15 words, open tension or contradiction).
   - Power-word `chapter` label per scene (`<= 3` words, final word carries emphasis for tilted badges).
   - Spoken `voiceover` sized to `duration * 2.3` words for clean breathing room.

3. Match Layer 02 Voice (`layers/voice.py` + `voiceover.py`):
   - Set `voice` actor matching target audience accent (`en-IN-PrabhatNeural` / `hi-IN-MadhurNeural` / `en-US-AndrewNeural` / `en-US-SteffanNeural`).
   - Set `voice_style` explicitly (`storyteller`, `hype_shorts`, `documentary`, `suspense`, `comic`, `conversational`).
   - Audition a sample line via `/api/voices/sample/{voice}?voice_style=...` before full synthesis when tuning tone.

4. Match Layer 03 Animation Style (`layers/visuals.py` + `motionfx.py`):
   - Ensure `style_preset` aligns with the chosen Director Skill (`explainer_hud`, `cartoon_2d`, `motion_graphics`, `kinetic_typography`, `3d_animation`, `anime`, `comic_noir`, `cinematic`).
   - Verify no consecutive duplicate motifs and confirm `hook_banner` is off when the animation style already renders a top title card.

5. Render and visually audit (`ffmpeg` frame sample + `read_file`):
   - Extract at least 3 frames (`intro`, `middle`, `climax`) plus `clips/final.jpg`.
   - Confirm zero colliding overlays (chapter header, hook box, captions, thumbnail headline all sit inside safe margins).

## Completion Criterion

A generated video passes when audio duration, word-synced captions, distinct scene animations, and thumbnail safe zones all verify cleanly on inspected frames.
