---
name: animation-director
description: Directs any animation Claude makes so it comes out deep and cinematic instead of flat. Asks for an inspiration first, writes a one-page score of six cues (LIGHT, TEXTURE, DEPTH, MOTION, EFFECTS, SOUND), shows stills before animating, animates with the twelve principles of animation, puts sound on the actions and reviews the result before delivery. When 3D is wanted it proposes Blender and falls back to three.js or 2D code when Blender is missing. Use it whenever the user asks to make, animate, improve or fix an animation, motion graphic, animated scene, 3D scene, Blender animation, logo animation, explainer shot or reel visual, or says an animation looks flat, cheap, boring, stiff or "like AI" and wants it deeper, more cinematic, more professional or more alive, even when they never say the word "direct". Also when they mention the score, the six cues or the conductor.
---

# Animation Director

The same idea made with the same tool can look like a student test or like a film. The difference is direction. Left alone, an animation made by code comes out flat for six reasons, and each one is a decision nobody took:

| Flat because | The cue that fixes it | The decision |
|---|---|---|
| light comes from everywhere | **LIGHT** | where the light comes from, its colour, what stays in shadow |
| every surface is one clean fill | **TEXTURE** | what each surface is made of |
| everything sits on one plane | **DEPTH** | what is near, what is far, what the air does between them |
| things slide at constant speed | **MOTION** | how the camera and the subject move, and with what weight |
| the air is empty | **EFFECTS** | what lives in the air and on the lens |
| it is silent, or the sound ignores the picture | **SOUND** | what is heard, and on which frame |

Your job with this skill is to be the director: take those six decisions on purpose, write them down as a **score**, get them approved, then build and check them. The tool (Blender, three.js, a 2D canvas) only plays the score.

Speak to the user in plain words and show pictures, not code. Many people who use this skill are not programmers.

## The workflow

Work in a project folder the user can open, never inside this skill's folder:

```
<project>/
  score.md        the direction, approved before any build
  reference/      what the user gives before the build (best filled, never required)
    inspiration/    videos, screenshots, links.txt: animations they love
    brand/          logo, colours, brand guide, product pictures
    fonts/          the font files to use (.ttf / .otf)
    study/          what you measured from the inspiration
  src/            the scene (page, Blender script)
  stills/         one key frame per shot
  renders/        drafts and the final
  sound/          effects, the mix
    music/          the user's own track, if they have one
```

### 1. Open the folders, then brief and inspiration

**First, open the folders and suggest filling them.** Before any question, create the project folder with `reference/inspiration/`, `reference/brand/`, `reference/fonts/` and `sound/music/`, and open your first message with the suggestion and the folder's full path:

> "I opened a folder for this animation: `<path>`. The result is best when you fill it before I start: animations you love in `reference/inspiration`, your logo and colours in `reference/brand`, your font files in `reference/fonts`, your music in `sound/music`. If you have nothing to put there, no problem, I will carry on and choose for you."

It is a suggestion, never a gate. Make it once, do not wait for the folders and do not ask again. When the user answers, look inside them (files dropped there count as answers to questions 4, 5 and 6):

- **inspiration** has files: study them as `references/inspiration.md` says.
- **brand** has files: look at the logo and any guide, take the exact colours (measure them from the logo when no hex codes are given), and write them in the score's palette. The brand's colours replace the reference's palette; the reference still gives the light, depth and motion.
- **fonts** has files: load those files for every piece of text (`@font-face` in a page, `bpy.data.fonts.load` in Blender). Never swap in a look-alike for a font the user supplied.
- **music** has a file: it is the track; measure its hits in step 6.
- **empty**: carry on. Choose a palette from the look that was picked and a clean font that is free to use, and say in one line what you chose so they can change it. When you show the score, add one line that the folders are still open if they want to add something later.

**Then the brief, in that same message.** Ask once (use a question tool if the session has one). Skip whatever the user already told you.

1. **What is it?** The subject and what happens, in one sentence.
2. **Where will it be watched?** Vertical 9:16 for phones, square, or wide 16:9, and roughly how long.
3. **2D or 3D?** Or "you choose".
4. **Inspiration.** "Is there an animation you love and want this to feel like? Send a link, a video file, screenshots, or just the name of a film, a studio or a style. If you have none, I will offer three looks to pick from."
5. **Sound.** Music, effects, both, or silent. Do they have their own music file?
6. **Brand.** Colours, a logo or a font that must be used.

Always ask question 4, even when the user is in a hurry. A reference is the fastest way to agree on taste, and taste is the one thing you cannot guess. Then read `references/inspiration.md`: it explains how to study a reference (with `scripts/study_reference.py`), what to take from it and what never to copy, and gives the looks to offer when the user has no reference.

If the user says "just make it", still offer the three looks in one short message, name your pick, and go on with it unless they choose another.

### 2. Choose the route

| The user wants | Route | Read |
|---|---|---|
| 3D, and Blender is installed | **Blender** (propose it) | `references/blender.md` |
| 3D, no Blender | **three.js** in a web page, rendered to MP4 | `references/web.md` |
| 2D, or no preference | **2D in code** (canvas), rendered to MP4 | `references/web.md` |
| the animation already exists | the tool it was made in; see "Upgrading" below | |

**When 3D is asked, propose Blender, and say why in one sentence:** real light and shadow, depth of field, real materials, and a file the user can open and keep editing. Blender is free. Check whether it is installed before promising it (`references/blender.md` lists where to look). If it is not there, say so plainly and offer the choice: build the 3D now in three.js (works at once, a lighter look), or the user installs Blender from blender.org and you continue there. Do not download or install it for them unless they ask. If they do not answer, continue in three.js.

When the user did not ask for 3D, do not push it. A 2D animation directed with all six cues beats an undirected 3D one. Depth in 2D comes from layers, parallax, atmosphere and blur.

Whatever the route, the direction is the same. The route only changes how a cue is built.

### 3. Write the score

Copy `assets/score_template.md` to `<project>/score.md` and fill it: one line of story, the reference and what is taken from it, the palette, the six cues, and the shot list. `references/score.md` explains every cue: the questions to answer, how it looks when it is missing, and how to build it on each route.

Keep the score to one page. Show it to the user in plain words and get a yes before building. Changing a line of the score costs nothing; changing a rendered animation costs minutes each time.

### 4. Stills first

Build the scene and render **one key frame per shot** before animating anything (each route's reference explains how). Then:

1. Look at every still yourself at full size.
2. Score each still on the first five cues with the still check in `references/review.md`. Fix what fails.
3. Show the stills to the user and ask for approval or notes.

A still shows light, texture, depth, effects and composition, which is most of what makes an animation look deep. Problems found here are fixed in seconds.

### 5. Animate

Read `references/principles.md` before writing any motion. It turns the twelve principles of animation into numbers and code: easing, anticipation, overshoot and settle, squash and stretch, follow-through, arcs, staging, timing.

The rules that matter most:

- **Nothing moves at constant speed.** Every move eases in and out. Linear motion is the clearest sign of an undirected animation.
- **Every important action has three parts:** a preparation, the action, and a settle. Without the preparation the eye misses the action.
- **The camera is a character.** It moves for a reason, eases, and never reverses inside a shot. For a new view, cut.
- **One main thing per shot.** The eye can follow one subject. Everything else moves less.
- **No dead air.** A stretch where nothing moves and nothing is said gets cut or gets an event.

Render a low-resolution draft first, watch its frames, then the final.

### 6. Sound

Read `references/sound.md`. Sound is half of the depth. The rule: **sound lands on the action, to the frame.** Each route writes a hits file, the frames where the main actions land. `scripts/sound_kit.py` builds an effects track from that file in code (whoosh, impact, tick, riser, shimmer, room tone), so the animation is never silent and nothing has to be downloaded. When the user gives music, `scripts/music_hits.py` measures where the track's real hits are, and you move the actions onto them.

Never download music, sounds, models or images without asking the user first, and say where a file comes from and what its licence is.

### 7. Review before delivery

Read `references/review.md` and do all of it:

1. Run `python scripts/check_animation.py <video>`: it finds black, white and frozen frames, flashes, dead air and silence, lists the cuts, and makes a contact sheet.
2. Look at the contact sheet, then at the key frames at full size. A number cannot tell you a face is wrong or a text is cut off.
3. Score the six cues again on the finished animation.
4. Fix what fails and render again.

### 8. Deliver

Give the user the video, the project folder, and three short things: what you made, the choices you took for them (so they can change them), and **what you could not check** (you cannot hear the mix or watch it in real time, so say so). Then ask what to change.

## Upgrading an animation that already exists

When the user brings an animation that looks flat (a file, a page, a Blender file, or code):

1. Look at it first: run `scripts/check_animation.py` on the video, or render three stills from the code.
2. Do the **flat audit**: score each of the six cues 0 (missing), 1 (present but weak) or 2 (directed), with one sentence of evidence each. Show the table to the user.
3. Still ask for an inspiration (step 1, question 4): it tells you how far to push.
4. Fix in the order LIGHT, TEXTURE, DEPTH, MOTION, EFFECTS, SOUND. Light first because texture and depth are invisible without it.
5. Keep what the user did not ask to change: the content, the timing, the colours of their brand. Back up the original and never overwrite it.
6. Show a before and after of the same frame.

## Rules that hold on every route

- **Clear before beautiful.** The subject must read in one second on a phone. Check every still at small size. If depth or effects make it harder to read, reduce them.
- **Calm.** Depth does not mean busy. One light idea, one camera move, one main action per shot.
- **Motivated.** Every light has a source the viewer could name (sun, window, lamp, screen). Every camera move has a reason (reveal, follow, emphasise).
- **Nothing is perfectly clean.** Every surface gets variation: grain, gradient, wear, a soft shadow.
- **Readable text.** A word stays on screen long enough to read twice, and the camera does not pass over writing faster than the eye can follow.
- **Deterministic.** A frame depends only on its number, so any frame can be rendered again alone.
- **Look before you say it is done.** Never deliver something you have not looked at frame by frame.
- **The user's taste wins.** The cues are tools. If the reference is flat on purpose (a flat poster style, pixel art), keep that style and direct inside it: flat design still has light logic, layers and directed motion.

## What is in this skill

| File | Use |
|---|---|
| `references/inspiration.md` | asking for and studying a reference; looks to offer |
| `references/score.md` | the six cues in depth, composition, colour, the shot list |
| `references/principles.md` | the twelve principles as numbers and code |
| `references/blender.md` | the Blender route |
| `references/web.md` | the three.js and 2D routes, rendering a page to MP4 |
| `references/sound.md` | sound on the actions, the effects kit, music hits, the mix |
| `references/review.md` | the still check, the final check, what to report |
| `assets/score_template.md` | the score to fill |
| `assets/blender_directed_scene.py` | a complete directed Blender scene to copy and rewrite |
| `assets/template_3d.html`, `assets/template_2d.html` | complete directed scenes in three.js and canvas |
| `scripts/render_page.mjs` | renders a page to stills or MP4 |
| `scripts/study_reference.py` | studies a reference video: shots, pace, palette, contact sheet |
| `scripts/check_animation.py` | checks a finished animation |
| `scripts/sound_kit.py` | builds an effects track from the hits |
| `scripts/music_hits.py` | finds a music track's real hits and compares them with the actions |

The scripts need Python 3 with numpy and Pillow, ffmpeg, and for the web route Node with Playwright. If one is missing, tell the user in one line what is missing and what you can still do without it.
