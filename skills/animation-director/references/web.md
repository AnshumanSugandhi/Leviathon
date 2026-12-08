# The web routes: 2D canvas and three.js

Use these when the user did not ask for 3D (2D canvas), or asked for 3D and has no Blender (three.js). The animation is a web page that draws any frame on request; `scripts/render_page.mjs` turns it into stills or an MP4.

## Which one

| Choose | When |
|---|---|
| **2D canvas** (`assets/template_2d.html`) | illustration, cut paper, flat or painted styles, graphics and text, anything the reference shows as 2D. Fastest to render (about 0.3 s a frame). No library, no network. |
| **three.js** (`assets/template_3d.html`) | real objects that turn, real cast shadows, a camera that moves through space. About 1.2 s a frame in headless Chromium. Needs three.js (a local copy or the CDN). |

A layered 2D scene with parallax, haze and blur gives a lot of depth. Do not move to three.js only to get depth.

## The frame contract

Both templates and the renderer share it:

```js
window.SCENE = { width: 1080, height: 1920, fps: 30, frames: 150 };
window.renderFrame = n => { /* draw frame n completely, from n alone */ return Promise.resolve(); };
window.HITS = [{ frame: 84, name: 'rocket lands (impact)' }];
```

- **A frame depends only on its number.** No `Date.now()`, no `performance.now()` inside the drawing, no `Math.random()` (use the seeded generator in the templates), no state carried from the previous frame. Springs and follow-through are formulas of "frames since the event". This is what lets you render frame 84 alone, render a range again after a fix, and get the same picture twice.
- Opened in a browser the page plays itself in a loop with a scrub bar: give the user that file to watch before any render.
- With `?frame=N` it draws only that frame at full size. The renderer opens it that way.

## Working from a template

1. Copy the template into `<project>/src/scene.html`. For three.js with no network, also copy `three.module.js` **and** `three.core.js` into `src/lib/`.
2. Keep the contract, the helpers (`seeded`, `ease`, `key`, `settle`) and the six cue functions. Rewrite what each cue draws for the new subject, one cue at a time, in the order light, texture, depth, effects, then motion.
3. Stills first:
   ```
   node scripts/render_page.mjs src/scene.html --stills 0,45,90 --dir stills/
   ```
   Look at them, run the still check in `review.md`, show them.
4. Then the clip, small first:
   ```
   node scripts/render_page.mjs src/scene.html --out renders/draft_01.mp4 --scale 0.5
   node scripts/render_page.mjs src/scene.html --out renders/final_silent.mp4
   node scripts/render_page.mjs src/scene.html --out renders/patch.mp4 --start 60 --end 95     # one range again
   ```
   Next to the MP4 it writes `<name>.hits.json` from `window.HITS`: give that to `sound_kit.py`.
5. Several shots: one page per shot, or one page whose `renderFrame` switches on the frame number. Join clips with `ffmpeg -f concat`.

The renderer needs Node, Playwright with Chromium, and ffmpeg. It looks for Playwright near the page, near the script, in the working folder and in `NODE_PATH`. If it is missing it says so and exits with code 2: `npm i playwright && npx playwright install chromium` (ask the user before installing). Any page error or console error stops the render with the message, so a broken frame never ends up in the video silently. It refuses to overwrite an output unless `--force`.

## A recipe per cue

| Cue | 2D canvas | three.js |
|---|---|---|
| LIGHT | `cueLight` returns the light's direction and colours; every shape is shaded with them (lit side, shadow side, cast shadow), and the sky gradient is brightest toward the source | a low warm `DirectionalLight` with a soft shadow map as key, a `HemisphereLight` as cool fill, a second directional light from behind as rim, a gradient background that agrees; ACES tone mapping |
| TEXTURE | noise, grain and hatching painted once on offscreen canvases, then laid over shapes with `multiply` or `overlay` | `cueTexture` paints colour, bump and roughness maps on canvases from seeded noise for `MeshStandardMaterial`; set `colorSpace = SRGBColorSpace` on colour maps only |
| DEPTH | every layer has a depth number that drives its parallax, haze (paler and bluer when far) and blur; paint blurred layers once, not per frame | `Fog` in a sky colour, far shapes, the subject, dark shapes near the lens; a narrow field of view (30 to 40 degrees) |
| MOTION | `cueMotion(n)` returns the camera and the subject's pose from keys; the camera is one eased move over the shot | the same function; squash on a group whose origin is at the feet, loose parts on their own pivots |
| EFFECTS | seeded particles per layer, additive gradients for glow and rays, vignette and grain last | `Points` and additive sprites placed from the frame number; vignette and grain on a 2D canvas laid over the WebGL canvas |
| SOUND | `cueSound` returns the hit list from the same beat table the motion uses | the same |

## Pitfalls met while building the templates, with the fix

- **Blur is slow.** `ctx.filter = 'blur()'` on every frame multiplies render time. Paint a blurred layer once to an offscreen canvas and move that.
- **Edges show when the camera moves.** Paint every layer wider than the frame (the 2D template bleeds 160 px each side) and check the first and last frame's corners.
- **A new random number per frame makes textures boil.** Seed particles and noise once; only grain may change per frame, and then seed it with the frame number.
- **three.js needs two files locally.** `three.module.js` imports `three.core.js`; with only the first the page fails to load.
- **The WebGL canvas must be created with `preserveDrawingBuffer: true`,** or screenshots can come out black.
- **Set `renderer.setPixelRatio(1)`** and size the canvas from `SCENE`, or the output size follows the machine's screen.
- **The subject left the frame at the top of its jump.** After any change to motion, render the extreme frame of every action, not only the first and last frame.
- **A flat disc placed on a curved body flickers in stripes** (the two surfaces fight). Move it a little off the surface.
- **Glow adds up fast:** an emissive window plus an additive sprite blew out to white. Keep emissive intensity near 1 and the sprite's opacity under 0.4, and check the brightest frame.
- **There is no depth of field in three.js without a post-processing pass.** Fog, overlap, scale and a dark foreground carry the depth; if real focus blur matters, that is a reason to propose Blender.
- **Text:** draw it on the 2D canvas (or the overlay canvas in three.js) so it stays sharp, and keep it inside the phone-safe area.
