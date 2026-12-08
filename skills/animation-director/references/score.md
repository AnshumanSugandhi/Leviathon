# The score: the six cues in depth

Contents: 1 LIGHT · 2 TEXTURE · 3 DEPTH · 4 MOTION · 5 EFFECTS · 6 SOUND · 7 Colour · 8 Composition · 9 The shot list · 10 Order of work

For each cue: the questions to answer in the score, how the frame looks when the cue is missing, how to build it on each route, and how to check it in a still.

## 1. LIGHT

Light tells the viewer where they are, what time it is and where to look. It is first because texture and depth cannot be seen without it.

**Decide:** What is the source (sun, window, lamp, screen, fire)? Where is it: which side, how high? What colour is it, and what colour is the shadow? What stays dark?

**Missing looks like:** every side of every object equally bright, no cast shadows, a single-colour background, the subject no brighter than anything else.

**Build:**
- Three roles, one idea. A **key** light from one side (30 to 60 degrees off the camera, never from the camera). A **fill** much weaker (a quarter of the key or less) so shadows keep detail but stay shadows. A **rim** from behind that draws a bright edge and separates the subject from the background.
- **Warm against cool.** Warm light gives cool shadows, cool light gives warm shadows. This one choice makes a frame look painted instead of rendered.
- The **sky or background agrees** with the light: brighter and warmer toward the source.
- **Shadows on the ground.** A cast shadow glues the subject to the world. A contact shadow (dark and tight where it touches) even more.
- Put the **brightest and most contrasted area on the subject**. Darken the corners.

| Route | How |
|---|---|
| Blender | sun or area light as key with soft shadows, a weak area fill, a rim behind; world colour or sky that matches; exposure through the colour management view |
| three.js | `DirectionalLight` with a shadow map as key, `HemisphereLight` as fill with a sky colour and a ground colour, a second directional light from behind as rim; tone mapping on |
| 2D | choose a light vector once and use it everywhere: lit side and shadow side on every shape (two tones or a gradient along the vector), cast shadows drawn as skewed dark shapes away from the light, a sky gradient, a soft glow on the light side |

**Check in a still:** Can you point to where the light is? Does every object agree? Is the subject the most contrasted thing? Squint: three clear values (light, mid, dark) or one grey soup?

## 2. TEXTURE

Texture says what things are made of. The eye reads a perfectly clean fill as "computer".

**Decide:** For each main surface, the material: paper, clay, painted metal, skin, cloth, stone, water. How rough is it? How old?

**Missing looks like:** flat fills, perfect gradients, edges like a ruler, the same smoothness everywhere.

**Build:**
- **Variation at three sizes:** large (a slow change of tone across the surface), medium (stains, strokes, wear, panels), fine (grain).
- **Break the edges** where the style allows: a slightly wobbly outline, a chipped corner, a soft edge on far things.
- **Roughness varies too.** A surface whose shine changes from place to place looks real; uniform shine looks plastic.
- Keep texture **under the light**: it should modulate the lit and shadow tones, not replace them. If texture hurts readability, lower its contrast before removing it.
- One fine **grain over the whole frame** at the end unifies everything.

| Route | How |
|---|---|
| Blender | procedural nodes: noise into colour variation, into roughness and into bump; a different scale for each; no object left with the default material |
| three.js | draw colour, roughness and bump maps on canvases in code (seeded noise) and use `MeshStandardMaterial`; never the unlit basic material for a lit scene |
| 2D | seeded noise and paper grain drawn once to an offscreen canvas and multiplied over shapes; hatching or soft gradient shading; outlines with a little wobble |

**Check in a still:** Zoom to 100%. Is any area a single flat colour? Could you say what each surface is made of?

## 3. DEPTH

Depth turns a picture into a place.

**Decide:** What is in the foreground, near the lens? What is the subject plane? What is far? Where is the focus? What does the air do with distance?

**Missing looks like:** everything equally sharp and equally saturated, nothing overlapping the subject, a background that is a wall.

**Build:**
- **Three layers at least:** foreground, subject, background. Let them **overlap**: overlap is the strongest depth cue there is.
- **Atmosphere.** Far things are paler, lower in contrast and shifted toward the sky colour. Near things are darker and more saturated.
- **Focus.** The subject is sharp; the foreground and the far background are soft. A blurred shape near the lens (a leaf, a rail, a shoulder) frames the subject and adds depth for almost no work.
- **Scale and parallax.** Things shrink with distance, and when the camera moves, near layers move more than far ones.
- **A ground plane** with perspective, so the subject stands somewhere.

| Route | How |
|---|---|
| Blender | camera depth of field with the focus on the subject, mist pass or a volume for haze, an object close to the lens, a far backdrop |
| three.js | `Fog` in the sky colour, layers placed at real distances, a foreground mesh near the camera, a narrow field of view (30 to 45 degrees) so depth compresses nicely |
| 2D | each layer has a depth value: scale, parallax, blur, paleness and blue shift all follow it; draw the foreground blurred and darker |

**Check in a still:** Count the layers. Does something overlap the subject or sit in front of it? Is the far background paler than the near one?

## 4. MOTION

Two things move: the camera and the subject. Both need weight. The details are in `principles.md`.

**Decide:** Per shot, the one camera move and why. The subject's key action and its three parts (preparation, action, settle). Heavy or light? Fast or calm? Which secondary parts follow?

**Missing looks like:** constant speed, everything starting and stopping at the same frame, a locked camera on a still scene or a camera that wanders back and forth, moves with no preparation.

**Build:**
- **Ease everything.** Camera moves use a smooth ease in and out across the whole shot.
- **A camera move per shot at most**, in one direction: push-in (focus, tension), pull-out (reveal), slow orbit (show a form), follow (energy), crane up (opening). It never reverses; for another view, cut.
- **Stagger.** Parts start a few frames apart and end a few frames apart.
- **Hold.** After an action lands, hold the pose a moment with something small still alive (breathing, a drifting particle, the camera's slow push).
- **Motion blur** on fast moves when the route supports it.

**Check:** on the draft, step through the frames around each action. Is there a preparation? Does anything overshoot and settle? Is any move linear?

## 5. EFFECTS

Effects are the air and the lens. They make the place feel inhabited. Keep them subtle: if a viewer notices the effect before the subject, it is too much.

**Decide:** What is in the air (dust, mist, rain, snow, sparks, pollen, bubbles)? What does the lens add (glow on bright things, a vignette, grain, a slight colour shift)? Which actions get a burst (a landing puff, a spark, a ripple)?

**Missing looks like:** a vacuum. Clean, sterile, dead.

**Build:**
- **Ambient particles** at several depths, slow, catching the key light. Few and readable beats many and noisy.
- **Light effects:** a soft glow around the brightest areas, visible rays when there is haze and a strong source.
- **Reaction effects** tied to actions: dust when something lands, a ripple when something touches water. These land on the hit frames and get a sound.
- **The lens pass,** always last and always light: vignette, a filmic contrast curve, fine grain.

| Route | How |
|---|---|
| Blender | small emissive or lit particles placed by a seeded script, a volume for haze, compositor glare and vignette, filmic or AgX view transform |
| three.js | `Points` or instanced quads with seeded positions animated by frame number; glow as additive sprites; vignette and grain on a 2D canvas over the WebGL canvas |
| 2D | seeded particles per layer, additive radial gradients for glow, wedge gradients for rays, a vignette and a grain layer on top |

**Check in a still:** Hide the effects in your mind: does the frame die? Good. Now look only at them: do they pull the eye from the subject? Reduce.

## 6. SOUND

See `sound.md`. In the score, decide: the room tone (the sound of the place), the effect for each main action and its frame, music or none, and where the loudest moment is. Write the hit frames in the shot list: they are what ties sound to picture.

## 7. Colour

- **A small palette:** one dominant colour for most of the frame, its shadow version, its light version, and **one accent** for the thing the eye must find. Put the accent only on that.
- **Value first.** Convert a still to grey: if the subject disappears, fix brightness before touching hue.
- **Saturation is a budget.** Spend it on the subject and the accent; keep backgrounds calmer.
- With a brand, the brand colours take the dominant and accent roles; the light and shadow tints are built around them.

## 8. Composition

- **One subject per frame,** placed on a third or dead centre on purpose, with room in the direction it faces or moves.
- **Clear silhouette:** fill the subject with black in your mind. Is the pose still readable?
- **Lead the eye:** lines, light and the foreground frame all point at the subject.
- **Phone-safe:** on a vertical video keep the subject and all text inside the middle 80% of the width and away from the top 12% and bottom 20%, where apps put their buttons.
- **Shot sizes:** wide (where we are), medium (what is happening), close (what matters). Change size when you cut; cutting between two similar sizes looks like a mistake.

## 9. The shot list

- **One idea per shot.** If a shot needs "and then", it is two shots.
- **Length:** 1.5 to 4 seconds for most shots. A short piece (under 8 seconds) can be one shot with one camera move.
- **Cut on action or on a hit,** not in a pause.
- **Start late, end early:** begin a shot when the action is about to happen, leave when it has landed and held a beat.
- **The first second must read.** Open on the subject, lit, already alive. No slow fade from black.
- For each shot write the key frame (the still to render) and the hit frames.

## 10. Order of work

Score, then stills (light, texture, depth, effects), then motion, then sound, then review. Do not polish motion on a scene whose light is not approved: a change of light changes everything else.
