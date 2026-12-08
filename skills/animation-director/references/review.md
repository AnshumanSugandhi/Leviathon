# Review

Looking is part of making. An animation that was never looked at frame by frame usually has one thing visibly wrong, and the user finds it in the first second.

## The still check (after step 4, on every key frame)

Open each still at full size, then answer honestly. Score 0 (missing), 1 (weak), 2 (directed).

| Cue | Question | A 2 looks like |
|---|---|---|
| LIGHT | Can I point to the light? Three clear values? | lit side, shadow side and cast shadow agree on every object; the subject holds the strongest contrast |
| TEXTURE | Is anything a single flat fill at 100% zoom? | I could name the material of each surface |
| DEPTH | How many layers, and do they overlap? | foreground, subject, background; far things paler; focus on the subject |
| EFFECTS | Is the air alive, and quiet? | something in the air, a soft lens look, nothing pulling the eye from the subject |
| CLARITY | Shrink the still to a quarter. Does the subject still read in one second? | yes, and the eye lands on it first |

Also check, because numbers never catch them: text cut off or unreadable, a subject cropped by the frame, objects passing through each other, something floating above the ground, a face or hand that looks wrong, the same element repeated in an obvious pattern, important things under a phone app's buttons (top 12%, bottom 20%).

Anything below 2 on LIGHT or CLARITY is fixed before the user sees it. Show the stills with one line each on what the user is looking at.

## The final check (step 7)

```
python scripts/check_animation.py renders/final.mp4 --out renders/check [--hits src/hits.json]
```

It reports and writes `report.txt`, `report.json` and `sheet.jpg`:

| Finding | Meaning | What to do |
|---|---|---|
| black, white or blank frames | a failed render or a missing layer | find the frame, fix, render that range again |
| a flash (one frame unlike its neighbours) | a pop, a one-frame glitch, a wrong layer for one frame | look at the frame and its neighbours |
| frozen stretch | nothing changes at all | dead air: add life or cut it |
| low-motion stretch | almost nothing changes | fine for a hold of under a second; longer needs a drifting camera or particles |
| cuts | where the shots change | compare with the shot list; an unexpected cut is a jump or a glitch |
| tonal range, detail | hints for LIGHT and TEXTURE | a narrow range or very low detail on every frame deserves a second look; they are hints, not verdicts |
| audio: none, silent start, clipping, loudness | the sound cue | see `sound.md` |
| hits | each action against the nearest sound peak | more than one frame apart: move one of them |

The script exits with code 1 on hard failures (blank frames, frozen video, wrong size). A clean report does not mean a good animation. It means nothing is broken.

Then look:

1. **The contact sheet,** for the whole piece at a glance: does the look hold from start to end?
2. **The frames around every action** at full size: step through preparation, action, settle. Extract them with `ffmpeg -i final.mp4 -vf "select='between(n,40,60)'" -vsync 0 check/f_%03d.png`.
3. **The frames on each side of every cut.**
4. **The first and the last frame.** The first is the thumbnail; the last is what stays on screen.
5. **Edges and corners** at 100%: half-drawn shapes, seams, the end of a background.
6. Run the checklist at the end of `principles.md`.

Score the six cues once more on the finished piece. The motion and sound cues can only be judged now.

## Fixing

Fix the cause in the scene, render only the affected range again when the route allows it, and run the check again. Keep earlier renders; give each new one a new name (`draft_02.mp4`) so the user can go back.

When the user gives notes, fix what they named and nothing else, then show the same frames before and after.

## What to tell the user

Three short parts:

1. **What it is:** the file, its length and size.
2. **The choices you made for them:** the look, the camera, the sounds. One line each, so they can change any.
3. **What you did not check.** Be exact. Typical: "I looked at every key frame and the frames around each action, but I cannot watch it in real time or hear the sound, so please play it once and tell me if a move feels too fast or a sound too loud."

Never write "done" over something you have not looked at.
