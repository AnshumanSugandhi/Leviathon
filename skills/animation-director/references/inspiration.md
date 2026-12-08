# Inspiration

A reference settles taste in one step. Without it you build your own default look, and the user discovers at the end that it is not what they pictured. So ask every time, and study what you get before writing the score.

## Asking

"Is there an animation you love and want this to feel like? Send a link, a video file, screenshots, or just a name: a film, a studio, an artist, a style. If you have none, I will offer three looks to pick from."

Create `reference/inspiration/`, `reference/brand/` and `reference/fonts/` in the project first and suggest, in the same message, that the user fills them (videos and screenshots, logo and colours, font files): the result is best that way. It is only a suggestion. If they have nothing, carry on without it and never ask twice.

Accept anything:

| The user gives | What you do |
|---|---|
| a video file | run `scripts/study_reference.py` on it, then look at its contact sheet |
| screenshots or images | look at them; run the script on the folder for the palette |
| a link | open the page with whatever browsing tool the session has and watch or read what you can. Saving a video from a link is a download: ask the user first, or ask them to drop the file or a few screenshots in `reference/inspiration/` |
| a name ("like a Ghibli landscape", "like Apple product films") | describe that style back in the six cues and ask "is this what you mean?" |
| several references | ask what they like in each one: one for the light, one for the motion is a normal answer |
| nothing | offer three looks from the list below, with your pick first |

Then ask the one follow-up that matters: **"What exactly do you like in it?"** People often love one thing in a reference (the light, the pace, the camera) and do not care about the rest.

## Studying a reference

```
python scripts/study_reference.py reference/inspiration/clip.mp4 --out reference/study
python scripts/study_reference.py reference/inspiration --out reference/study
```

It writes `study.json` (size, fps, the cuts, each shot's length, how much it moves, its brightness, contrast, saturation and main colours, and the hits in the audio when there is audio) and `sheet.jpg` (one frame per shot with its number and colours). Read the numbers, then **look at the sheet**: the numbers describe, the picture decides.

Read the reference cue by cue and write this in `score.md` under "Inspiration":

| Cue | Look for |
|---|---|
| LIGHT | Where is the key light, high or low, left or right? Warm or cool? How dark are the shadows (contrast number)? Is there a rim of light around the subject? |
| TEXTURE | Clean vector, paper, clay, film grain, painted? What do the edges look like: sharp, soft, wobbly? |
| DEPTH | How many layers? Is the background blurred or pale? Is there something in front of the subject, near the lens? |
| MOTION | Shot length (the pace). Does the camera move, and how fast? Snappy or floaty? Does the subject squash, overshoot, hold? |
| EFFECTS | Dust, rain, glow, light rays, lens flares, vignette, grain? How strong? |
| SOUND | Music or not, how dense the effects are, whether cuts and actions land on the music's hits |

Useful numbers from the study:

- **Average shot length.** Under 1.5 s is a fast edit, 2 to 4 s is normal, over 5 s is calm and needs a moving camera or a living scene to hold it.
- **Motion per shot.** Low motion with a long shot means the reference relies on light and texture, so yours must too.
- **Contrast.** A wide tonal range means directional light; a narrow one means soft or flat light on purpose.
- **Saturation and the main colours.** Take the logic (one dominant, one accent, warm light against cool shadow), then build the palette from the user's own colours.

## What to take and what never to copy

Take the **craft**: the direction of the light, the pace, the type of camera move, the texture idea, how much is in the air. These are techniques, and they are free.

Do not copy the **work**: its characters, its logo or brand, its exact compositions shot by shot, its music. If the user asks for a recreation of a specific existing work, make an original piece with the same craft, and say so.

When the user says "like the reference", match its structure closely (layout, sizes, pace, how elements enter) and change the content and the colours to theirs. Loose "inspired by" versions disappoint people who had a precise picture in mind.

## Looks to offer when there is no reference

Offer three, each as one line the user can picture, and name your pick. Choose the three that fit the subject. Each look is a full set of cue decisions:

| Look | LIGHT | TEXTURE | DEPTH | MOTION | EFFECTS |
|---|---|---|---|---|---|
| **Golden hour storybook** | low warm sun from one side, long soft shadows, cool blue shade | painted paper grain, soft edges | misty far hills, leaves near the lens | slow push-in, gentle squash and settle | drifting dust, soft glow on the sun side |
| **Night neon** | dark scene, two coloured lights (magenta and cyan), strong rim light | wet reflective ground, glossy surfaces | fog between layers, blurred signs behind | steady glide, snappy accents | rain, light halos, bloom |
| **Paper theatre** | one lamp from above left, visible cast shadows between layers | cut paper with fibres and slightly rough edges | flat layers at different distances with parallax | layers slide and bounce, a little wobble | paper dust, a soft vignette |
| **Clay stop-motion** | soft studio key with a warm bounce | fingerprints, small dents, matte clay | shallow focus, tabletop set | animated on twos (12 steps a second), strong squash | none or a little dust; light grain |
| **Clean product studio** | large soft key, a thin rim light, dark gradient floor | fine noise on plastic or metal, soft reflections | shallow focus, background falls to dark | slow orbit or push-in, precise eases | faint haze, small light sweeps |
| **Ink and wash** | light as paper white, shadow as wash | brush strokes, bleeding edges, paper tooth | pale far washes, dark near strokes | drawn-on strokes, calm drifts | ink bloom, floating specks |
| **Toy diorama** | bright daylight with a clear sun direction | painted plastic and felt, tiny scratches | strong tilt-shift blur front and back | bouncy, toy-like, quick settles | tiny sparkles, soft bloom |
| **Moody cinematic** | one hard source through a window, deep shadows | dust, worn wood or concrete, film grain | haze with light rays, dark foreground frame | very slow push-in, weight in every move | floating motes, vignette, grain |

If the user cannot choose from words, render one small still of each of the two best looks and let them point.
