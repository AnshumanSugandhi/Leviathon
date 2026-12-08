---
id: reference_style_replicator
name: Reference Style Replicator
category: animation
badge: Vision Breakdown · Style Preset
desc: Turns any reference video breakdown (palette, lighting, camera pacing, caption style, hook structure, audio vibe) into a reusable Leviathon .md skill, captionConfig, and 3D set_id preset.
layers: [story, director, publish]
visual_engine: remotion_3d
visual_style: roundfolk_3d
voice_style: storyteller
captions: true
hook_banner: true
---

## Story
- Reverse-engineer the reference Short/Reel's first 3 seconds: mirror its exact hook pattern (mid-action interruption, bold claim, or contrarian reveal) without copying its script verbatim.
- Match the reference beat cadence: crisp 8-14 word lines, natural conversational flow, high tension turnaround in the middle third, and a sharp callback payoff in the final 4 seconds.
- Preserve clear visual contrast between speaker turns so every cut justifies a camera change or expression pop.

## Director
- Replicate the reference visual palette, lighting mood (`day` crisp sunlight vs `golden` warm sunset), and primary environment (`set_id`: `office_interior`, `indian_street_view`, `town_river`, `city_street`, `park_hill`, `lab_interior`, or `stage_plaza`).
- Match the reference shot rhythm and framing progression (`establishing_wide` -> `medium_two_shot` -> `closeup_eyes` -> `low_hero` / `tracking_side`) with `impact_kick: true` on punchline beats.
- Keep `captionConfig` synced to the reference look (`style`, `fontFamily`, `highlightColor`, `position`, `wordsPerLine`, `outlineWidth`) while keeping upper-third HUD callouts and bottom-third captions unobstructed.

## Publish
- Match the reference hook-to-title angle: pair a curiosity-gap title/first line with clean high-contrast framing on frame `0:00` and one focused CTA.
