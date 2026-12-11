---
name: aansh-cel-anime
description: 1980s Japanese cel-anime music video (people call it "Ghibli" style). Hand-painted cels over gouache backgrounds, soft bloom and halation, film grain, Muse makes every clip from STYLE + NEVER locked prompts (character sheets, places, per-scene master prompts), then Claude Code cuts the clips on the beat with yellow Rock Salt hand-lettered lyrics, word by word, placed in empty parts of the frame. Also covers the Ghibli Ramayan version (Ram, Sita, Lakshman, Hanuman, scenes R1–R7) and the 4:5 carousel. Use when the user runs /aansh-cel-anime, says "80s cel anime", "Ghibli Ramayan", "anime love story music video", or drops a folder of Muse clips + a song for this look.
---

# aansh-cel-anime — 1980s cel-anime music videos

First made for a 3:58 love-song music video (70 Muse clips). Reuse the look as is.

## 1. The look (never change these)

STYLE lock (put at the top of every Muse prompt; for a non-Ramayan story swap only the "ancient India…" part for the story's place):

```
1980s Japanese theatrical cel animation, hand-painted on acetate cels over hand-painted gouache backgrounds. Characters: flat cel colours with hard-edged shadow shapes and one hard highlight, thin coloured line art (warm brown on skin, deep purple on hair, never pure black), long egg-shaped faces with soft chins, almond eyes with layered irises and two catchlights, long thin brows, hair in overlapping sharp locks with one shine band. Backgrounds: soft airbrushed sky gradients, painted clouds with lit undersides, <PLACE>. Light glows through the frame (<LIGHT SOURCES>) with soft bloom and warm red-orange halation. Gentle film grain. Characters stay hand-drawn 2D anime in every frame.
```

NEVER list (put at the end of every prompt):

```
photorealistic, live action, real person, realistic skin texture, 3D render, CGI, Pixar or Disney 3D look, glossy modern digital anime, chibi, giant moe eyes, hatched blush, AI-smooth airbrushed faces, depth-of-field blur on faces, text, letters, numbers, signs with words, logos, watermarks, subtitles, extra fingers, deformed hands, changing outfits, changing faces, lip-syncing.
```

Video prompt opener: "Animate this exact frame as 1980s hand-drawn cel animation: characters move on twos like drawn frames, the painted background stays a painted layer, light glows and sparkles softly." Then the motion, the camera ("slow and steady"), the emotion ("show it in the eyes, the breath and the hands"), "Keep the same faces, outfits and 2D cel look in every frame."

Ramayan version, ready to paste: `ramayan-prompts.json` (STYLE, NEVER, CH for Ram/Sita/Lakshman/Hanuman, 4 character sheets, 7 scenes R1–R7 with image + video prompts, 10 carousel slides with cover + background prompts, edit prompt). Public page: https://priyaanshai.vercel.app/ghibli-ramayan.

## 2. Prompt book (what to hand the user)

1. Story first: map the song (MMS_FA on demucs vocals) into sections, then scenes. Instrumental gaps carry the plot (a parting, years passing); the last music-only part carries the finale. No lyrics there.
2. Character sheets CH (front / 3/4 / side / face close-up on cream), from the client's photo when there is one. Anime, never realistic.
3. Places L (background paintings, no people).
4. Per scene ONE master prompt for image and ONE for video (the user wants "all assets for a scene at once"): storyboard sheet of all panels + one continuous clip with timed shots and hard cuts. 
5. Each shot: framing, action, motion, emotion. Era colour: now (warm night), then (golden, nostalgic), apart (cool blue).
6. Artifact with Copy buttons; every copy already includes STYLE + NEVER.

## 3. The edit (scripts/)

Python: a Python venv with torch, torchaudio, demucs, librosa, pillow, numpy. Font: `fonts/RockSalt-Regular.ttf`.

| Step | Script | What |
|---|---|---|
| Inventory | (ask Claude) | Unzip Muse downloads into `raw/`, read STATUS/HANDOFF notes, prefer remakes, write `work/clips.json` (id, path, dur). |
| Look | `thumbs.py` | Contact sheet per clip (frames at 0.3, 1.5, 3, 4.5, 6, 7.5, 9.5 s). Look at every one. Skip burned-in text, 3D faces, wrong openings. |
| Lyrics timing | `fa_song.py` | demucs vocals → MMS_FA global alignment in 30 s emission chunks → `work/words.json` {l,i,w,s,e}. Romanize lyrics only (no native script on screen). |
| Shot list | `shots.py` | (id, song start, source window a, b, lyric zone (cx,cy,'s' stacked / 'r' rows) or None, grade). Pick zones so text never covers a face. |
| Build | `build.py` | Beats (librosa) → cuts snap to a beat within ±0.26 s; setpts stretch 0.62–1.35x, minterpolate if slowed >1.12x; lanczos to 1920x1080 30 fps; era grades; PIL lyric sprites (yellow #FFE048, brown stroke, blurred dark halo), word fades + 14 px rise at the sung time; grain; 1.2 s fade in, 3 s fade out. |

Render: `build.py --preview a b` for a check, then `--chunk k 5` for k=0..4 in parallel (run_in_background), concat with `-c copy`, mux the song ONCE (avoids AAC clicks). Make a crf 21 share copy.

Rules the user set:
- Clip audio always muted; the song is the only sound.
- Lyrics in-frame in safe empty areas, never as bottom subtitles; romanized ("hinglish") only.
- Yellow hand-lettered caps, one word per row, like the reference (stacked "MENE / MAULA / SE…").
- Characters stay anime; if a clip drifts realistic, skip it or ask for a re-run, don't filter it.

## 4. Carousel (4:5, English)

Slide 1 is always a moving cover (Muse image at 4:5 with an empty sky for the title, then animate 8 s loop). Every other slide: one line + 2–4 chips + one visual over a painted background (background prompt = STYLE + place + "top half calm and darker, empty for text" + NEVER + no people). Last slide = "Comment <KEYWORD>". Build each slide as HTML and screenshot it at 1080x1350.
