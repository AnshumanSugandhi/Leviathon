# Blender route (3D)

Use this when the user asks for 3D. Start from `assets/blender_directed_scene.py`: copy it into the
user's project, replace the subject, then tune one cue at a time. The template builds its own scene
from code (no assets, no add-ons, no downloads) and already shows all six cues, so every change is a
change to something that works.

## 1. Find Blender

Try in this order and stop at the first hit:

1. `blender --version` (PATH), or `which blender` / `where blender`.
2. Windows: `C:/Program Files/Blender Foundation/Blender */blender.exe` (take the highest version).
3. macOS: `/Applications/Blender.app/Contents/MacOS/Blender`.
4. Linux: `/usr/bin/blender`, `/snap/bin/blender`, or an unpacked folder the user names.

Need 4.2 or newer. If nothing is found, say so and ask for the path. Do not download or install it.

## 2. Connector or headless

- **Headless (default).** Run the script with `blender -b -P`. Repeatable, does not touch anything the
  user has open, and works without a display. All renders in this guide were made this way.
- **A Blender connector is available** (tools that run Python inside the user's open Blender, read
  the scene, take a viewport screenshot). Use it for look development the user wants to watch:
  run the build and the cue functions in the live session, screenshot, adjust one cue, repeat.
  Before you do: `new_scene()` in the template **removes every other scene and all objects in the
  session**. That is right headless and destructive in a live session with the user's work open.
  In a live session ask first, or work in a new empty file, or change `new_scene()` to create a
  scene and leave the others alone. Still render finals headless so the user's Blender is not blocked.
  (The connector route was not exercised while testing this template.)

## 3. Run the template

```
blender -b -P blender_directed_scene.py -- --out <dir> [--stills 1,60,120] [--anim]
    [--res 1080x1920] [--scale 50] [--frames 120] [--fps 30] [--engine eevee|cycles] [--samples N]
```

- Plain `-b -P` only. **Never add `--factory-startup`**: on some machines it removes the Python
  wheels of installed extensions. The template does not need it, because it makes a new scene and
  clears what the startup file loaded.
- Everything after `--` belongs to the script. Quote paths that contain spaces.
- It prints `WROTE <path>` for every file: `still_0001.png` ..., `anim.mp4`, `hits.json`.
- With neither `--stills` nor `--anim` it renders the first, middle and last frame.
- Render into a scratch or project output folder, never into the skill folder.

## 4. Stills first, then the animation

1. Three stills at `--scale 50`: first frame, the main action, last frame. Take the action frames
   from `hits.json` instead of guessing (default shot: 33 crouch, 40 take-off, 64 landing).
2. **Open every still and look at it.** Check: subject readable at phone size and not cut off,
   nothing in front of it, clear light direction, no blown highlights, focus on the subject,
   no default grey, corners not crushed.
3. Fix one cue, render again. Only when the stills are right, render `--anim`.
4. After `--anim`, count frames with `ffprobe` and pull two or three frames from the video to look at
   (`ffmpeg -i anim.mp4 -vf "select=eq(n\,32)" -frames:v 1 f32.png`).
5. When a still looks fine small, also look at a 100 % crop of the subject once. Texture and bump
   problems only show there.

## 5. One recipe per cue

Each cue is one function. Change that function and nothing else.

| Cue | Function | What to change |
|---|---|---|
| LIGHT | `cue_light()` | Sun position = direction of the key (keep it low and to one side; a key near the camera is flat). `angle` = shadow softness. Sun energy against fill energy and world strength = contrast: keep fill and world low. Rim sits behind the subject, opposite the key. The off-screen window boxes shape the light patch; move or delete them for another motivation (door, lamp, open sky). World ramp colours must agree with the key colour. |
| TEXTURE | `cue_texture()` + `proc_mat()` | One `proc_mat` per surface, mapped by object-name prefix (longest prefix wins). `scale` = grain size, `stretch` = direction (wood), `bump` = relief, `rough` = shine, `hue_var` = each object its own hue, `emit` = glow. A mesh with no matching prefix prints a WARNING and would render grey. |
| DEPTH | `cue_depth()` | Camera position and lens, `Camera.Aim` (frame centre), focus object, `aperture_fstop` (lower = more blur), the foreground object, haze `Density`. Keep three layers: something soft in front, the subject sharp, a background that fades. |
| MOTION | `cue_motion()` | Camera: two keys only, so the push-in cannot reverse. Subject: the `T_*` times (fractions of the shot) and the key lists: scale = squash and stretch, location = arc, rotation = lean, turn, follow-through. `key(..., interp, ease)` sets the curve after that key. |
| EFFECTS | `cue_effects()` | Mote count, size and glow; bloom threshold and strength; vignette strength; colour look. Keep all of it subtle. |
| SOUND | `cue_sound()` | Nothing to tune. `cue_motion()` returns the hit list; keep it in step with the animation. `hits.json` holds `fps` and, per hit, `name`, `frame`, `time_s`. Place sound hits on those times. |

Replacing the subject: rewrite `build_subject()` (and `build_set()` if the place changes). Keep one
root empty on the ground that carries the motion, and separate pivots for secondary parts, so
squash, arcs and follow-through still have something to act on. Then update the names looked up in
`cue_depth()` (focus), `cue_motion()` and the prefixes in `cue_texture()`.

## 6. Drafts and finals

| Purpose | Flags |
|---|---|
| Look stills | `--scale 50` (540x960, EEVEE, 64 samples) |
| Motion check | `--anim --scale 50`, or `--scale 25` when in a hurry |
| Final | `--anim --scale 100 --samples 128` |
| Cycles (optional final) | `--engine cycles --scale 100 --samples 128` or more |

A 60-frame draft took about 2 seconds a frame on a desktop GPU with Blender 5.2 (EEVEE). Finals at full size were not timed:
render ten frames first and multiply.

The first frame of a run is slower (shaders compile); do not judge speed by it. `--frames` rescales
the whole shot, because all timing is written as fractions and mapped by `fr()`.

## 7. Pitfalls met while testing (Blender 5.2), with the fix

API:

- The EEVEE engine id is `BLENDER_EEVEE` in 5.x and `BLENDER_EEVEE_NEXT` in 4.2-4.5. The wrong one
  raises `TypeError`. Try one, fall back to the other.
- `scene.node_tree` does not exist in 5.x. The compositor is a node group:
  `bpy.data.node_groups.new(name, "CompositorNodeTree")`, an output socket added with
  `interface.new_socket(...)`, a `NodeGroupOutput` node, then `scene.compositing_node_group = group`.
  `CompositorNodeComposite` and `CompositorNodeMixRGB` are undefined; use `NodeGroupOutput` and `ShaderNodeMix`.
- In 5.x compositor nodes keep their options on input sockets, and menu sockets take the UI label:
  `glare.inputs["Type"].default_value = "Bloom"` works, `"BLOOM"` fails.
- The Ellipse Mask `Size` is in units of the image **width** on both axes. `(0.95, 0.95)` on a
  vertical frame is a circle that darkens the whole top and bottom. Use `(s, s * height / width)`.
- `Action.fcurves` is gone in 5.x. Get the curves from the channelbag:
  `bpy_extras.anim_utils.action_get_channelbag_for_slot(action, animation_data.action_slot).fcurves`.
- `image_settings.file_format = "FFMPEG"` fails in 5.x until `image_settings.media_type = "VIDEO"` is set.
  With `filepath` ending in `anim.mp4` the file is written under exactly that name.
- `use_nodes` on materials, worlds and scenes prints a deprecation warning in 5.2 (removal announced
  for 6.0). A new material or world already has a node tree in 5.x; only set it when `node_tree` is empty.
- The Bump node `Distance` default is 0.001 in 5.2. Set `Distance` explicitly, in scene units.
- Reading the enum list of `view_transform` or `look` from Python returns only `NONE`. Set the value
  inside try/except instead (`AgX` + `AgX - Medium High Contrast` are valid in 5.2).
- A new scene has no world, and removing the startup objects leaves the startup materials and world
  behind. Clear those data blocks too and assign your own world.
- The 4.2-4.5 branches in the template (engine id, compositor, `action.fcurves`) are written from
  the API of those versions and were **not run**; only 5.2 was tested. If one fails, the compositor
  part prints a WARNING and the render continues without bloom and vignette.

Look:

- A key light near the camera axis, a strong fill, a bright world and thick haze together gave a flat,
  washed frame. Fix: sun to the side, fill 9 W against a sun of 9, world strength 0.2, haze density 0.05.
- An area light inside the haze volume glows in the air and washes that corner. Give fill lights
  `volume_factor = 0`.
- A foreground object close to the lens is blurred to a very wide smear and slides outward fast
  during a push-in: it covered the subject on the first frame and crossed it mid-move. Place it
  farther from the lens, at the frame edge on the side the subject is not, and check first, middle
  and last frame.
- Fine noise with high detail driving the bump showed as a grid pattern at half resolution. Lower
  the noise detail and scale and keep bump strength small on painted surfaces.
- Ninety bright motes read as snow. About forty-five tiny ones with a weak glow read as dust.
- A subject in almost the same colour as the surface it stands on does not separate. Darken the
  surface or shift the subject's hue.
- A subject that stops moving well before the end leaves a frozen tail. Add a small last beat
  (here a head tilt) or shorten the shot.
