"""Layer 1: Story Idea, 10 Viral Hooks Generator & Structured Storyboard Writer."""
import re

from studio import brain

from .. import config, router

HOOKS_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "hooks": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "hook": {"type": "STRING"},
                    "angle": {"type": "STRING"},
                    "score": {"type": "INTEGER"},
                    "why_it_works": {"type": "STRING"},
                },
                "required": ["hook", "angle", "score", "why_it_works"],
            },
        },
    },
    "required": ["hooks"],
}

STORYBOARD_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "title": {"type": "STRING"},
        "description": {"type": "STRING"},
        "hashtags": {"type": "ARRAY", "items": {"type": "STRING"}},
        "thumbnail_prompt": {"type": "STRING"},
        "thumbnail_text": {"type": "STRING"},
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

STYLE_GUIDES = {
    "3d_animation": "Stylized Pixar/Blender 3D CGI animation scenes with expressive characters, volumetric rim lighting, vivid colors, and smooth camera motion.",
    "cinematic": "Photorealistic cinematic film scenes, dramatic chiaroscuro lighting, 35mm depth of field, rich color grading.",
    "anime": "High-budget modern anime cinematography, crisp ink work, expressive lighting, dynamic framing.",
    "motion_graphics": "Sleek minimalist dark studio 3D motion graphics with bold focal objects and clean depth.",
    "none": "Rich cinematic visual scenes matched to the story.",
}


def generate_hooks(topic: str, aspect: str = "9:16", count: int = 10, lang: str = "en") -> dict:
    """Layer 1A: Brainstorm 10 viral opening hooks scored 1-100 using the smartest Story model."""
    topic = str(topic or "").strip()[:500]
    if not topic:
        raise ValueError("Enter a topic or story idea first.")
    n = max(3, min(15, int(count or 10)))
    fmt = "short-form vertical video (Shorts/Reels/TikTok)" if aspect != "16:9" else "long-form YouTube video"
    prompt = f"""You are an elite viral YouTube/Shorts retention strategist.
Brainstorm {n} distinct, scroll-stopping opening hooks for a {fmt} in language "{brain._safe(lang, 20)}" about:
Topic: {brain._safe(topic, 480)}

Use diverse psychological angles: Curiosity Gap, Contrarian Shock, High-Stakes Warning, Secret Reveal, Micro-Story, Quantified Result, Time/Money Framing, Myth-Busting, Visual Mystery, Urgent Question.

Return ONE JSON object with `hooks` (array of {n} items, sorted best-first):
- hook: exact punchy first 1-2 spoken/on-screen words/sentence (max 110 characters).
- angle: 2-3 word label for the hook style (e.g. "Curiosity Gap").
- score: predicted retention score 70-99.
- why_it_works: one concise sentence on why viewers keep watching.
"""
    out, model, prov, tokens = router.call_layer_text("hooks", prompt, HOOKS_SCHEMA, usage_label="Layer 1 · Hooks", temperature=0.7)
    raw = out.get("hooks") if isinstance(out.get("hooks"), list) else []
    hooks = []
    for h in raw[:n]:
        if not isinstance(h, dict):
            continue
        ht = brain._text(h.get("hook"), 140)
        if not ht:
            continue
        hooks.append({
            "hook": ht,
            "angle": brain._text(h.get("angle") or "Viral Hook", 40),
            "score": max(50, min(99, int(h.get("score") or 85))),
            "why_it_works": brain._text(h.get("why_it_works"), 200),
        })
    hooks.sort(key=lambda x: -x["score"])
    if not hooks:
        hooks = [{"hook": brain._text(topic, 100), "angle": "Direct Opening", "score": 82, "why_it_works": "Opens directly on the core premise."}]
    return {"hooks": hooks, "model": model, "provider": prov, "tokens": tokens}


def generate_storyboard(topic: str, duration=None, scenes=None, lang: str = "en",
                        aspect: str = "9:16", chosen_hook: str = "", visual_style: str = "3d_animation"):
    """Layer 1B: Build complete title, chapters, scene prompts, narration, and High-CTR thumbnail brief."""
    aspect = aspect if aspect in ("9:16", "16:9", "1:1") else "9:16"
    dur = max(10, min(1800, int(duration or config.DEFAULT_DURATION)))
    default_scenes = max(3, min(30, round(dur / (12 if dur >= 120 else 7))))
    n = max(1, min(int(scenes or default_scenes), 40))
    if aspect == "16:9" or dur >= 120:
        format_label = "long-form widescreen YouTube video" if aspect == "16:9" else "extended vertical video"
        style_note = "Open immediately with the chosen hook in scene 1, then unfold a clear engaging narrative with chapter labels."
    else:
        format_label = "short-form vertical video (YouTube Shorts, Reels, TikTok)"
        style_note = "Deliver the chosen hook in scene 1, keep every beat crisp, and end with a strong payoff."
    style_desc = STYLE_GUIDES.get(visual_style or "3d_animation", STYLE_GUIDES["3d_animation"])
    words_per_scene = max(8, min(65, round((dur / n) * 2.4)))
    hook_line = f'Required Opening Hook (use verbatim or naturally in scene 1 voiceover): "{brain._safe(chosen_hook, 160)}"\n' if chosen_hook else ""
    prompt = f"""You write high-retention {format_label} scripts ({aspect}), targeting ~{dur} seconds across {n} scenes.
Visual Aesthetic: {style_desc}
{style_note}
{hook_line}Language for narration, title, thumbnail text, and description: {brain._safe(lang, 20)}.
Topic: {brain._safe(topic, 480)}

Return ONE JSON object:
- title: compelling clickable YouTube title (max 85 characters).
- description: 2-3 natural sentences summarizing the video for viewers.
- hashtags: 6 relevant tags without the # sign.
- thumbnail_prompt: vivid, uncluttered High-CTR thumbnail scene description (strong focal subject, expressive lighting/reaction, zero embedded words/text).
- thumbnail_text: ultra-punchy 2-4 uppercase word headline for the thumbnail (e.g. "99% MISS THIS", "NO WAY OUT").
- scenes: array of {n} scenes. Each scene:
  - chapter: short 2-4 word label for this beat/chapter.
  - prompt: detailed visual generation prompt matching the Visual Aesthetic above (no embedded text).
  - image_prompt: clean still-frame key-art version of the same scene.
  - voiceover: exact spoken narration (~{words_per_scene} words).
  - duration: seconds for this scene (3-15s for video scenes, or up to 45s for long slides). Total ~{dur}s.
"""
    out, model, prov, spent = router.call_layer_text("story", prompt, STORYBOARD_SCHEMA, usage_label="Layer 1 · Storyboard", temperature=0.45)
    script = tidy_script(out, target_duration=dur)
    script["lang"] = lang
    script["aspect"] = aspect
    script["topic"] = brain._text(topic, 200)
    script["chosen_hook"] = brain._text(chosen_hook, 160)
    script["visual_style"] = visual_style
    script["provider"] = prov
    return script, model, spent


def tidy_script(out: dict, target_duration=None) -> dict:
    """Normalize storyboard JSON into Leviathon's strict schema."""
    scenes = out.get("scenes") if isinstance(out.get("scenes"), list) else []
    target = max(10, min(1800, int(target_duration or config.DEFAULT_DURATION)))
    tidy = []
    for s in scenes:
        if not isinstance(s, dict):
            continue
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
    title = brain._text(out.get("title", ""), 100)
    t_txt = brain._text(out.get("thumbnail_text") or "", 40)
    if not t_txt and title:
        t_txt = " ".join(title.split()[:4]).upper()
    return {
        "title": title,
        "description": brain._text(out.get("description", ""), 600),
        "hashtags": [re.sub(r"^#+", "", brain._text(h, 30)) for h in (out.get("hashtags") or []) if h][:10],
        "thumbnail_prompt": brain._text(out.get("thumbnail_prompt") or tidy[0].get("image_prompt") or tidy[0].get("prompt") or title, 400),
        "thumbnail_text": t_txt,
        "scenes": tidy,
    }
