"""Turns a topic, script idea or prompt into a short or long-form video script.

The AI (any chat provider from studio/ai.py) writes a title, a description,
hashtags, and a scene breakdown. Each scene holds:
- "prompt": what the image/video generator should make for this scene
- "image_prompt": a still-image version for image/slideshow fallback
- "voiceover": the words spoken over this scene
- "duration": how long the scene runs, in seconds
- "chapter": optional section title (helpful for longer 16:9 videos)
"""
import re

from . import ai, brain, config


SCENE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "title": {"type": "STRING"},
        "description": {"type": "STRING"},
        "hashtags": {"type": "ARRAY", "items": {"type": "STRING"}},
        "scenes": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "chapter": {"type": "STRING"},
                    "prompt": {"type": "STRING"},
                    "image_prompt": {"type": "STRING"},
                    "voiceover": {"type": "STRING"},
                    "duration": {"type": "NUMBER"},
                },
                "required": ["prompt", "voiceover", "duration"],
            },
        },
    },
    "required": ["title", "scenes"],
}


SCRIPT_HEAD = """You write {format_label} video scripts ({aspect}), about {duration} seconds long across {n} scenes.
{style_note}
Language for spoken voiceover, title, and description: {lang}.
Topic: {topic}

Return ONE JSON object:
- title: a compelling, clickable title (at most 80 characters).
- description: two to three natural sentences describing the video for YouTube / social posts.
- hashtags: 5 relevant tags without the # sign.
- scenes: an array of {n} scenes. Each scene:
  - chapter: short 2-4 word label for this beat or section (optional).
  - prompt: a detailed visual prompt for an AI image or video generator (subject, setting, style, lighting, camera angle/motion).
  - image_prompt: a crisp still-image version of the same scene.
  - voiceover: the exact natural spoken narration for this scene (~{words_per_scene} words so it fits the scene duration smoothly).
  - duration: seconds this scene runs (number). All scene durations should add up to about {duration} seconds.

Keep visuals clean and cinematic: one clear subject and composition per scene, no embedded text or watermarks in the generated image/video.
"""


def _tidy(text, limit=200):
    s = re.sub(r"\s{2,}", " ", str(text or "")).strip()
    return s[:limit]


def generate_script(topic, duration=None, scenes=None, lang="en", aspect="9:16"):
    """Ask the AI for a script + scene breakdown from a topic.

    Returns (script_dict, model_used, tokens). Raises when the AI can't be reached.
    `duration`: target seconds (15-1800); `scenes`: how many scenes; `aspect`: "9:16", "16:9", or "1:1".
    """
    if not ai.ready():
        raise RuntimeError("The AI is not set up on this server.")
    aspect = aspect if aspect in ("9:16", "16:9", "1:1") else "9:16"
    dur = max(10, min(1800, int(duration or config.VIDEO_DEFAULT_DURATION)))
    default_scenes = max(3, min(30, round(dur / (12 if dur >= 120 else 7))))
    n = max(1, min(int(scenes or default_scenes), 40))
    if aspect == "16:9" or dur >= 120:
        format_label = "long-form YouTube widescreen" if aspect == "16:9" else "extended vertical"
        style_note = ("Start with a strong 5-second hook, then build a well-paced, informative narrative "
                      "with clear visual transitions between chapters.")
    else:
        format_label = "short-form (YouTube Shorts, Reels, TikTok)"
        style_note = "Hook the viewer in the very first scene, keep every line punchy, and end cleanly."
    words_per_scene = max(8, min(65, round((dur / n) * 2.4)))
    prompt = SCRIPT_HEAD.format(
        format_label=format_label,
        aspect=aspect,
        duration=dur,
        n=n,
        style_note=style_note,
        lang=brain._safe(lang, 20),
        topic=brain._safe(topic, 450),
        words_per_scene=words_per_scene,
    )
    out, model, spent = ai.call(ai.models()[0], prompt, SCENE_SCHEMA)
    script = _tidy_script(out, target_duration=dur)
    script["lang"] = lang
    script["aspect"] = aspect
    script["topic"] = brain._text(topic, 200)
    return script, model, spent


def _tidy_script(out, target_duration=None):
    """Whatever the AI answered, only this shape ever leaves here."""
    scenes = out.get("scenes") if isinstance(out.get("scenes"), list) else []
    target = max(10, min(1800, int(target_duration or config.VIDEO_DEFAULT_DURATION)))
    tidy = []
    for s in scenes:
        tidy.append({
            "chapter": brain._text(s.get("chapter"), 60),
            "prompt": brain._text(s.get("prompt"), 500),
            "image_prompt": brain._text(s.get("image_prompt"), 500),
            "voiceover": brain._text(s.get("voiceover"), 600),
            "duration": max(2.0, min(60.0, float(s.get("duration") or 5))),
        })
    if not tidy:
        tidy = [{"chapter": "", "prompt": "", "image_prompt": "", "voiceover": "", "duration": float(target)}]
    total = sum(s["duration"] for s in tidy)
    if total:
        for s in tidy:
            s["duration"] = max(2.0, round(s["duration"] / total * target, 1))
    return {
        "title": brain._text(out.get("title", ""), 100),
        "description": brain._text(out.get("description", ""), 600),
        "hashtags": [brain._text(h, 30) for h in (out.get("hashtags") or []) if h][:8],
        "scenes": tidy,
    }


def preview_script(script):
    """A one-line summary of the script for the review screen."""
    return f"{script.get('title') or 'Untitled'} · {len(script.get('scenes', []))} scenes"
