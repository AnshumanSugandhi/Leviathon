# Sound

A silent animation looks unfinished however good the picture is, and a sound that lands two frames late makes the picture feel wrong. The whole cue is one rule: **sound lands on the action, to the frame.**

## Decide in the score

1. **Room tone.** The sound of the place: wind, a room's hum, the sea, night. Very quiet, all the way through. It removes digital silence.
2. **An effect for each main action,** on its hit frame: a whoosh on a fast move, an impact on a landing, a tick on a small pop, a shimmer on a reveal, a riser into the biggest moment.
3. **Music or none.** With the user's own track, the actions move onto the music's hits. Without music, effects and room tone are enough for a short piece.
4. **The loudest moment.** One. Everything before it leaves room for it.

## The hits file

Every route writes the frames where actions land:

```json
{"fps": 30, "frames": 150, "hits": [{"frame": 42, "name": "land"}, {"frame": 96, "name": "whoosh pass"}]}
```

(the web templates expose `window.HITS`; the Blender template writes `hits.json`). Keep this file true: when a keyframe moves, its hit moves.

## Effects made in code

`scripts/sound_kit.py` builds a whole effects track from the hits file, with nothing downloaded:

```
python scripts/sound_kit.py --hits src/hits.json --out sound/sfx.wav [--tone wind|room|night|none] [--seed 7]
python scripts/sound_kit.py --list            # the sounds and the words that choose them
python scripts/sound_kit.py --one impact --out sound/impact.wav
```

Each hit's name chooses its sound by keyword (`land`, `hit`, `impact`, `drop` give the impact; `whoosh`, `pass`, `move`, `swing` the whoosh; `pop`, `tick`, `tap`, `click` the tick; `reveal`, `shine`, `sparkle` the shimmer; `rise`, `build` the riser, which ends on its frame; `splash`, `water` the splash). A hit may also carry `"sound": "impact"` and `"gain": -6` (dB) to choose directly. The whoosh is placed so its peak, not its start, is on the frame; the riser so its end is.

These synthesized sounds are simple and clean. They carry a short piece well. For a richer mix the user can add their own recordings or a library they have a licence for.

## The user's music

When the user gives a track, measure it before placing anything:

```
python scripts/music_hits.py sound/music.mp3 --fps 30                 # the track's real hits, in frames
python scripts/music_hits.py sound/music.mp3 --fps 30 --actions src/hits.json --offset 0   # each action against its nearest hit
```

- **Measure, do not count beats.** A bass line is often syncopated: its hits fall between the beats of the nominal tempo. Actions placed on a computed beat grid land a few frames after the boom, and the viewer feels "the hits do not match" without knowing why.
- **Move the picture to the music,** not the music to the picture: change the keyframes so each visible accent (a cut, a landing, a bump, a gesture) is within one frame of a real hit. Cutting the music to fit is a last resort.
- **The biggest action takes the loudest hit** (the script marks it).
- With a voice: a shouted key word goes with its **vowel** on the hit, not its first consonant. The consonant comes before.
- Start the music at frame 0. A second of silence before the music reads as a mistake.

Never download music or sounds without asking the user. Say the source and the licence when you propose one.

## The mix

Levels, as a start: voice loudest; effects 6 to 10 dB under the voice; music 12 to 18 dB under the voice while someone speaks and up to 6 dB under at the moments with no voice; room tone 25 to 30 dB under. Everything gets a short fade in and out (5 to 10 ms) so nothing clicks.

Put it under the picture:

```
ffmpeg -i renders/final_silent.mp4 -i sound/sfx.wav -i sound/music.wav \
  -filter_complex "[2:a]volume=-12dB[m];[1:a][m]amix=inputs=2:normalize=0,alimiter=limit=0.9[a]" \
  -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -shortest renders/final.mp4
```

Without music: `ffmpeg -i final_silent.mp4 -i sfx.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -shortest final.mp4`.

Aim for about −14 LUFS overall with peaks under −1 dB (`ffmpeg -i final.mp4 -af ebur128 -f null -` prints the loudness; `check_animation.py` reports it too).

## Check

- Each effect's peak against its frame: `python scripts/music_hits.py renders/final.mp4 --fps 30 --actions src/hits.json --band full` lists the offsets. Within one frame is right. A whoosh is the exception: it peaks on its frame, so its attack is found several frames earlier, and a riser's attack is at its start; judge those two by where they peak and end.
- No clipping, no silent stretch at the start or the end.
- You cannot hear it. Say so when you deliver: "I checked the timing and the levels by measurement; I have not listened to the mix."
