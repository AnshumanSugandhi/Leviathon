# The twelve principles of animation, as numbers and code

The twelve principles come from classic hand-drawn animation. They are the difference between a thing that changes position and a thing that is alive. All frame counts below are at 30 fps.

Contents: the helpers · the twelve principles · timing table · camera · text and graphics · a checklist

## The helpers

Every route needs the same three tools: easing functions, keyed values, and a spring for settling.

```js
// easing: t goes 0..1
const ease = {
  linear: t => t,                                         // almost never
  inOut:  t => t < .5 ? 4*t*t*t : 1 - Math.pow(-2*t + 2, 3) / 2,   // camera moves, calm slides
  out:    t => 1 - Math.pow(1 - t, 3),                    // things arriving: fast then gentle
  in:     t => t * t * t,                                 // things leaving or falling: slow then fast
  outBack: t => { const c = 1.70158; return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2) },  // overshoot once
  inBack:  t => { const c = 1.70158; return (c + 1) * t * t * t - c * t * t },                             // anticipation built in
};
// keyed value: key(frame, [[f0, v0], [f1, v1, 'out'], [f2, v2, 'inOut']])  the ease belongs to the segment that ENDS at that key
function key(n, ks) {
  if (n <= ks[0][0]) return ks[0][1];
  for (let i = 1; i < ks.length; i++) if (n <= ks[i][0]) {
    const [f0, v0] = ks[i - 1], [f1, v1, e = 'inOut'] = ks[i];
    return v0 + (v1 - v0) * ease[e]((n - f0) / (f1 - f0));
  }
  return ks[ks.length - 1][1];
}
// damped spring from 1 to 0, for overshoot and settle: multiply an offset by it
const settle = (t, freq = 3, damp = 5) => Math.exp(-damp * t) * Math.cos(2 * Math.PI * freq * t);   // t in seconds since the landing
```

In Blender the same ideas are keyframes with Bezier interpolation, the easing type on each keyframe (`BACK`, `ELASTIC`, `BOUNCE`, `CUBIC` with `EASE_IN`, `EASE_OUT`, `EASE_IN_OUT`), or values computed per frame in a script and keyed on every frame when the motion is procedural.

Because each frame is computed from its number, springs and follow-through are written as closed formulas of time since an event (as `settle` above), never as accumulated state.

## The twelve principles

**1. Squash and stretch.** A body deforms with force and keeps its volume: wider when it is shorter. On a landing: scale Y to 0.75 and X to 1.15 for 2 to 3 frames, then spring back through 1.05 to 1. In a fast fall or jump: stretch along the direction of travel, up to 1.2. Rigid things (a metal box) squash 3 to 5% at most, soft things 20 to 30%. `sy = 1 - a; sx = 1 / Math.sqrt(sy)` keeps the volume in 3D; `sx = 1 / sy` in 2D.

**2. Anticipation.** Before every important action, a small move the other way: crouch before a jump, pull back before a throw, a tiny shrink before a pop. Size 10 to 20% of the main move, length 4 to 8 frames, eased in. The bigger and faster the action, the longer the preparation. Without it the action looks like a glitch; with it the viewer's eye is already there when it happens.

**3. Staging.** One idea at a time, shown as clearly as possible. The subject is the brightest, sharpest, most contrasted, and the only thing doing a big move. While the main action plays, everything else slows down. Check the silhouette. Staging is where direction and animation meet: a perfect move nobody can read is wasted.

**4. Straight ahead and pose to pose.** Plan the key poses first (the start, the anticipation, the extreme, the settle) with their frame numbers, then fill in between. That is pose to pose, and it is how to write keyed animation in code. Use straight-ahead (simulate frame after frame) only for things like particles, and even then make them a function of the frame number.

**5. Follow-through and overlapping action.** Parts do not stop together. When the body stops, loose parts (hair, ears, a scarf, an antenna, a cable, a flag) keep going, pass the rest pose and swing back. Give each secondary part the main motion **delayed by 2 to 5 frames** and a damped swing when the body stops (`settle`, 2 to 3 Hz, lasting 10 to 20 frames). Also offset the parts of one body: the hips lead, the chest follows 2 frames later, the head 2 after that.

**6. Slow in and slow out.** Things need time to gain and lose speed. Use `inOut` for a move that starts and ends at rest, `out` for something arriving, `in` for something leaving. Mechanical things can be sharper, living things softer. The only honest uses of linear motion: a constant drift (clouds, a conveyor, ambient particles) and rotation of a spinning thing.

**7. Arcs.** Living things move on curves. A hand, a head turn, a jump, a thrown ball: none travels in a straight line. Move X with one ease and Y with another, or add a sine bump to the path: `y -= arcHeight * Math.sin(Math.PI * t)`. A head turning dips slightly in the middle of the turn. Straight paths belong to machines.

**8. Secondary action.** A smaller action that supports the main one: a blink during a look, dust at a footstep, a tail flick, a light flicker when a switch is hit. It must never compete: smaller, and usually a few frames after the main action.

**9. Timing.** The number of frames decides weight and mood. Fewer frames: light, fast, snappy. More frames: heavy, calm, serious. The same 200-pixel move in 6 frames is a flick, in 18 a slide, in 40 a drift. Vary timing inside a piece: fast actions between calm holds. Even rhythm is boring.

**10. Exaggeration.** Push every pose, squash and reaction further than feels correct in code: what looks right as numbers looks timid on screen. Push it until it is too much, then pull back a third. Keep the design, exaggerate the motion.

**11. Solid drawing.** Forms have volume and weight and stay consistent as they turn. In 3D this is free; make sure the light shows the form. In 2D it means shading that follows the form, a consistent light side, overlap between parts, and poses that are not mirror-symmetric (avoid "twins": both arms doing exactly the same thing at the same time).

**12. Appeal.** The subject is pleasant to look at: clear simple shapes, a readable silhouette, one or two characteristic details, proportions with contrast (big against small). For a character: eyes that look at something, and a blink (2 frames closed, every 2 to 4 seconds, irregular).

## Timing table (frames at 30 fps)

| Action | Preparation | Action | Settle |
|---|---|---|---|
| small pop-in (icon, word) | 0 to 2 | 6 to 8, `outBack` | 6 to 10 |
| object slides in | 0 | 12 to 18, `out` | 6 |
| jump | 6 to 8 crouch | 12 to 16 in the air on an arc | 3 squash + 8 to 12 spring |
| heavy landing | | 2 to 3 squash | 12 to 20, slow |
| head turn | 2 to 3 opposite | 6 to 10 | 4 |
| blink | | 2 closed | |
| hit or impact | 4 to 6 wind-up | 1 to 2 | hold 2 to 4, then recoil 8 |
| camera push-in | | the whole shot, `inOut` | |
| hold after an action | | 12 to 24 before the next thing | |
| text on screen | | at least 12 frames per word, minimum 30 | |

**Stagger:** when several things enter, offset them by 2 to 4 frames each. More than 6 looks slow.

**On twos:** for a hand-made feel (clay, cut paper), change the subject's pose only every second frame (`n2 = Math.floor(n / 2) * 2`) while the camera keeps moving on every frame.

## Camera

- One move per shot, eased with `inOut` over the whole shot, never reversing. Typical sizes: push-in 5 to 12% over 3 seconds; orbit 8 to 20 degrees; a follow keeps the subject slightly behind centre in its direction of travel.
- A real camera has mass: start the move 4 to 6 frames after the cut is fine, and let it still be drifting at the cut out. A camera that reaches its end pose and stops inside the shot feels dead; keep 1 to 2% of drift.
- A tiny handheld float (seeded smooth noise, under 0.3% of the frame, under 1 Hz) helps realistic scenes. Skip it for graphic ones.
- A camera bump on an impact: 2 to 3 frames, 0.5 to 1.5% of the frame, then `settle`.
- Passing over text or small detail: slow enough to read. As a guide, under about 16 pixels per frame on a 1080-wide video.
- For a new view, cut. Never pull back the way you came.

## Text and graphics

Graphic elements follow the same principles: a number counts up with `out` and overshoots, a line draws on with `inOut`, a card lands with a 3% squash and a shadow that tightens as it lands. Words enter with a small `outBack` or a short slide (8 to 12 pixels, 8 frames). Avoid spinning, bouncing-letter and typewriter effects unless the reference uses them.

## A checklist before rendering

- Is any move linear that should not be?
- Does every key action have preparation, action and settle?
- Do loose parts follow late and overlap?
- Do parts start and stop on different frames?
- Are there arcs, or straight lines?
- Is anything exaggerated enough to read at phone size?
- Is there a stretch with nothing moving? Add life or cut it.
- Does the camera reverse or stop dead? Fix it.
