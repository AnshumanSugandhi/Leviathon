---
id: toonshorts
name: ToonShorts Comedy Engine
category: animation
badge: Setup • escalation • deadpan
desc: Cartoon comedy structure: mundane setup, three escalating violations, deadpan reaction, and a callback that reframes the setup.
layers: [story, director, publish]
visual_engine: remotion_3d
visual_style: roundfolk_3d
voice_style: comic
captions: true
hook_banner: false
---

## Story
- Setup must be boring on purpose (a normal office instruction), so the escalation reads as absurd.
- Escalate three times, each violation bigger than the last, with the same character bearing the cost.
- The reaction line is deadpan and short (max 5 words). Never explain the joke.
- Close with a callback that reframes the setup rather than adding a new idea.

## Director
- Render in `roundfolk_3d` (3D sculpted Roundfolk characters with unlit white sticker heads, 3D tube arms, and floating 2D emotion pops). Frame 0 (`shot_01`) starts immediately in a crisp hook pose with zero fade-in.
- Setup: `establishing_wide`, neutral expression, calm light.
- Escalation: progressively tighter framing (`medium_two_shot` -> `closeup_eyes`) and more extreme expressions (`worried` -> `panicked` -> `shock`).
- Deadpan reaction: hold a flat `deadpan` close-up with zero camera flourish — the stillness is the punchline.
- Use `impact_kick` only on the second and third escalation, never on the deadpan.

## Publish
- Caption line 1 = the deadpan reaction, quoted.
- Ask viewers to name the escalation they have lived through; that is the comment engine.
- 3 hashtags, at least one office/workplace specific.
