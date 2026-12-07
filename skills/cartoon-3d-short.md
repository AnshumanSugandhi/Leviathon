---
id: cartoon_3d_short
name: Cartoon 3D World Studio
category: animation
badge: 3D Roundfolk · 30fps · 4x MSAA
desc: Episode 4 3D Roundfolk visual engine with sculpted 3D rigs, unlit white sticker heads, floating emotion pops, sunlit 4-band toon shading, and burned-in captions.
layers: [story, director, publish]
visual_engine: remotion_3d
visual_style: roundfolk_3d
voice_style: storyteller
captions: true
hook_banner: false
---

## Story
- Target 40-55s across an 8-beat ChupChaap / 48-Laws-of-Power arc:
  1. Mid-Action Hook (0-4s)
  2-3. Public Escalation (boss/coworker anger or panic)
  4. Deadpan Bait (Bunty drops the trap calmly)
  5. The Expose / Shock
  6. The Receipt / Proof (Excel sheet, appraisal mail, 11 PM Slack ping, chai tapri, client call)
  7. Why It Worked (1-line psychology)
  8. Savage Law Payoff (fresh callback twist — never copy Scene 1 verbatim)
- At least 50% of scenes must be direct spoken banter (`bunty`, `boss`, `coworker`), 8-14 words per scene, natural spoken Hinglish with zero AI clichés or em-dashes.

## Director
- Default style is `roundfolk_3d` (3D sculpted Roundfolk bodies, unlit white sticker heads, 3D tube arms + mitten hands, floating emotion pops). Frame 0 (`shot_01`) starts immediately in a strong hook pose with zero fade-in so `0:00` works directly as the cover.
- Preserve each Layer 1 scene's exact `speaker` and `expr` on screen: when `speaker` is `boss`, `boss` must be the talking actor; when `bunty` replies to `boss`, use `medium_two_shot` with `bunty` screen-left (`facing: "right"`) and `boss` screen-right (`facing: "left"`).
- Pick the best matching 3D set: `office_interior` (for corporate/Bunty/boss stories), `indian_street_view` (for street, chai stall, commute, or city stories), `town_river`, `city_street`, `park_hill`, `lab_interior`, or `stage_plaza`.
- Put `flash_at_start: true` on shot 2 right after the opening hook, alternate camera presets (`establishing_wide` -> `medium_two_shot` -> `closeup_eyes` -> `tracking_side` -> `low_hero`), and trigger `impact_kick: true` on reveals.
- Keep motion smooth at 30fps and snap cuts to `trigger_word_index`. Burned-in synced captions are always rendered.

## Publish
- Keep the publish pack honest: state the promise the episode actually delivers, then one CTA.
