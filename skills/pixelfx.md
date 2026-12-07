---
id: pixelfx
name: PixelFX Impact Animation
category: animation
badge: Wind-up • hit-stop • recovery
desc: Game-feel animation principles applied to shorts: anticipation (wind-up), hit-stop on impact, follow-through and recovery on every action beat.
layers: [story, director, publish]
visual_engine: remotion_3d
visual_style: cartoon_3d
voice_style: energetic
captions: true
hook_banner: false
---

## Story
- Structure action beats as wind-up -> impact -> hold -> recovery. Write the line for the wind-up, and let one short word land the impact.
- Impact moments get 1-3 words, never a full sentence.
- After every impact, give the story a recovery beat: a line that shows the consequence.

## Director
- Wind-up = `impact_kick: false`, actor action `point`/`march`, wider framing building energy.
- Impact = `impact_kick: true` + `flash_at_start: true`, tight `dramatic_push` or `closeup_eyes`.
- Hit-stop = hold the impact pose for 2-4 frames by keeping the next shot's cut late rather than adding a freeze.
- Recovery = `medium_two_shot` with a changed expression (`relieved`, `awkward`, `defeated`) so the beat resolves.
- Add `sfx` cues on impacts only (`impact_boom`, `metal_snap`, `flash_hit`); never stack three cues on one cut.

## Publish
- Name the effect in the caption ("wind-up, hit-stop, recovery") to attract animation-curious viewers, then explain it in one clause.
- Ask which moment hit hardest; specific questions beat "thoughts?".
