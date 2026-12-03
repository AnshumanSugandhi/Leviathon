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
                    "visual_hook": {"type": "STRING"},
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
    "claymation": "Stop-motion physical tabletop plasticine claymation: hand-sculpted clay figures, subtle fingerprint ridges, warm 4000K key light, tactile miniature sets.",
    "anime": "Japanese 2D anime film: fine dark-brown ink outlines, crisp two-tone cel shading, painterly gouache backgrounds, expressive summer or dramatic lighting.",
    "pixel_art": "16-bit retro pixel art: aliased square pixel grid, 1-pixel sprite outlines, stepped dithering, vibrant synthwave night lighting.",
    "flat_vector": "Lineless 2D flat vector illustration: razor-sharp geometric shapes, smooth solid color fills, minimal flat shadow planes, clean modern color-blocked studio.",
    "comic_book": "Vintage American pop-art comic book print: variable black India-ink outlines, spot-blacks, ink crosshatching, Ben-Day halftone dot shading.",
    "3d_animation": "Theatrical Pixar-grade 3D CGI animation: smooth stylized 3D forms, subsurface-scattered skin, woven fabric shaders, rich PBR lighting and depth.",
    "cartoon": "Vibrant Western 2D TV cartoon: bold uniform black outlines, simplified rounded shapes, saturated flat cel fills, expressive characters.",
    "retro_low_poly": "Retro low-poly 3D: crisp lineless flat-shaded triangular and quad polygon facets, hard geometric edges, angular blocky volumes, clean directional light.",
    "storybook": "Hand-painted storybook illustration: delicate warm-sepia ink and colored-pencil outlines, translucent watercolor washes, cold-press paper grain.",
    "toy_bricks": "Miniature toy-bricks construction: glossy interlocking ABS plastic bricks, studded plates, articulated plastic minifigure proportions, macro depth of field.",
    "cartoon_2d": "Vibrant Western 2D TV cartoon: bold uniform black outlines, simplified rounded shapes, saturated flat cel fills.",
    "explainer_hud": "Lineless 2D flat vector explainer: razor-sharp geometric diagrams, solid color fills, clean visual cards.",
    "motion_graphics": "Theatrical 3D CGI motion design with bold focal subjects and rich lighting.",
    "kinetic_typography": "Lineless 2D flat vector editorial graphics with bold geometric focal panels.",
    "comic_noir": "Vintage comic-book illustration: bold India-ink outlines, spot-blacks, crosshatching, halftone dots.",
    "cinematic": "Theatrical 3D CGI film look with dramatic lighting and shallow depth of field.",
    "none": "Rich visual scenes matched to the story.",
}


def generate_hooks(topic: str, aspect: str = "9:16", count: int = 10, lang: str = "en",
                   model_override: str = "", video_skill: str = "", visual_style: str = "3d_animation",
                   notes: str = "") -> dict:
    """Layer 1A: Brainstorm 10 scroll-stopping, cliché-free viral opening hooks scored 1-100."""
    topic = str(topic or "").strip()[:500]
    if not topic:
        raise ValueError("Enter a topic or story idea first.")
    n = max(3, min(15, int(count or 10)))
    fmt = "short-form vertical video (Shorts/Reels/TikTok)" if aspect != "16:9" else "long-form YouTube video"
    from .. import skills
    sk = skills.get_skill(video_skill)
    style_desc = STYLE_GUIDES.get(visual_style or "3d_animation", STYLE_GUIDES["3d_animation"])
    skill_line = f'Production Blueprint: {sk["name"]} — {sk["desc"]}\n' if sk else ""
    notes_line = f'Creator Direction / Tone / Audience: {brain._safe(notes, 300)}\n' if str(notes or "").strip() else ""
    prompt = f"""You are a top-1% viral YouTube & Shorts retention scriptwriter.
Brainstorm {n} distinct, scroll-stopping opening hooks for a {fmt} in language "{brain._safe(lang, 20)}" about:
Topic: {brain._safe(topic, 480)}
Visual Aesthetic: {style_desc}
{skill_line}{notes_line}
STRICT COPYWRITING RULES:
- ZERO AI clichés: NEVER use "Did you know", "Have you ever wondered", "In today's fast-paced world", "Let's dive in", "Wait until the end", or "Here are X facts".
- Write for the EAR, not the page: natural spoken rhythm, contractions, simple vivid words, <= 15 words per hook.
- Start directly inside tension, contradiction, concrete action, a surprising number, or a secret reveal so the viewer is hooked in under 2 seconds.
- Use 10 diverse psychological angles: Curiosity Gap, Contrarian Shock, High-Stakes Warning, Secret Mechanism, Mid-Action Story, Quantified Proof, Cost/Time Framing, Myth-Busting, Sensory Mystery, Urgent Question.

Return ONE JSON object with `hooks` (array of {n} items, sorted best-first):
- hook: exact punchy spoken opening line (max 110 characters, natural speech).
- angle: 2-3 word label for the psychological angle (e.g. "Contrarian Shock").
- visual_hook: exact concrete visual hitting the screen in seconds 0.0-2.0 matching the Visual Aesthetic (max 120 characters).
- score: predicted retention score 72-99.
- why_it_works: one concise sentence explaining the curiosity loop created.
"""
    out, model, prov, tokens = router.call_layer_text(
        "hooks", prompt, HOOKS_SCHEMA,
        usage_label="Layer 1 · Hooks", temperature=0.8, max_tokens=1800, model_override=model_override,
    )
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
            "visual_hook": brain._text(h.get("visual_hook"), 140),
            "score": max(50, min(99, int(h.get("score") or 85))),
            "why_it_works": brain._text(h.get("why_it_works"), 200),
        })
    hooks.sort(key=lambda x: -x["score"])
    if not hooks:
        hooks = [{"hook": brain._text(topic, 100), "angle": "Direct Opening", "visual_hook": "", "score": 82, "why_it_works": "Opens directly on the core premise."}]
    return {"hooks": hooks, "model": model, "provider": prov, "tokens": tokens}


def _has_valid_scenes(out: dict) -> bool:
    if not isinstance(out, dict):
        return False
    raw = out.get("scenes") or out.get("storyboard") or out.get("segments") or out.get("beats") or []
    return isinstance(raw, list) and any(
        isinstance(s, dict) and (str(s.get("voiceover") or "").strip() or str(s.get("prompt") or "").strip())
        for s in raw
    )


def generate_storyboard(topic: str, duration=None, scenes=None, lang: str = "en",
                        aspect: str = "9:16", chosen_hook: str = "", visual_style: str = "3d_animation",
                        model_override: str = "", video_skill: str = "", notes: str = ""):
    """Layer 1B: Build complete high-retention title, chapters, concrete scene prompts, spoken narration, and High-CTR thumbnail brief."""
    aspect = aspect if aspect in ("9:16", "16:9", "1:1") else "9:16"
    dur = max(10, min(1800, int(duration or config.DEFAULT_DURATION)))
    default_scenes = max(3, min(30, round(dur / (12 if dur >= 120 else 7))))
    n = max(1, min(int(scenes or default_scenes), 40))
    if aspect == "16:9" or dur >= 120:
        format_label = "long-form widescreen YouTube video" if aspect == "16:9" else "extended vertical video"
        style_note = "Open immediately with the hook in scene 1 (zero intro fluff), then escalate across clear story beats with open loops into every next chapter."
    else:
        format_label = "short-form vertical video (YouTube Shorts, Reels, TikTok)"
        style_note = "Deliver the hook in the first 3 seconds of scene 1, chain each beat with forward momentum ('but here's the catch...'), and land a sharp final twist or payoff."
    style_desc = STYLE_GUIDES.get(visual_style or "3d_animation", STYLE_GUIDES["3d_animation"])
    words_per_scene = max(8, min(65, round((dur / n) * 2.3)))
    from .. import skills
    sk = skills.get_skill(video_skill)
    skill_block = f"\n{sk['story_prompt']}\n" if sk and sk.get("story_prompt") else ""
    notes_line = f'Creator Direction / Tone / Audience: {brain._safe(notes, 300)}\n' if str(notes or "").strip() else ""
    hook_line = f'Required Opening Hook (deliver verbatim or seamlessly as the very first line of scene 1 voiceover): "{brain._safe(chosen_hook, 160)}"\n' if chosen_hook else ""
    prompt = f"""You write high-retention {format_label} scripts ({aspect}), targeting ~{dur} seconds across {n} scenes.
Visual Aesthetic: {style_desc}
{style_note}
{skill_block}{notes_line}{hook_line}Language for `title`, `description`, `hashtags`, `thumbnail_text`, and spoken `voiceover`: {brain._safe(lang, 20)}.
Write `prompt`, `image_prompt`, `thumbnail_prompt`, and `chapter` in crisp English so visual engines render accurately and concisely.
Topic: {brain._safe(topic, 480)}

RETENTION & CRAFT RULES (MANDATORY):
- Spoken Voiceover Only: Write natural human speech with contractions, varied sentence lengths (6-14 words), and vivid active verbs. NEVER write essay transitions ("Furthermore", "Moreover", "In conclusion", "Let's dive in").
- Retention Chain: Every scene except the last must resolve a micro-curiosity AND open the next question so viewers stay hooked through the cut. Final scene delivers an unforgettable payoff or callback to scene 1.
- Pacing: Keep each scene's `voiceover` tightly sized to ~{words_per_scene} words (~2.3 words/sec) so narration breathes cleanly without rushing.
- Power-Word Chapters: Each scene `chapter` must be 2-3 punchy UPPERCASE English words where the LAST word carries the emphasis (e.g. "THE HIDDEN FLAW", "ZERO LATENCY", "PLOT TWIST").
- Concrete Visuals: `prompt` and `image_prompt` must be concise (15-28 English words) describing specific subjects, camera framing (wide shot, close-up, overhead, dark UI card), lighting, and motion matching the Visual Aesthetic—no embedded text inside `image_prompt`.

Return ONE JSON object containing ALL keys below, including a non-empty `scenes` array of {n} items:
- title: high-CTR clickable YouTube title in {brain._safe(lang, 20)} (max 70 characters, curiosity-driven, truthful).
- description: 2 natural SEO sentences in {brain._safe(lang, 20)} summarizing the payoff for viewers.
- hashtags: 6 relevant tags without the # sign.
- thumbnail_prompt: concise 15-25 word English High-CTR thumbnail scene description (strong focal subject, dramatic rim lighting/reaction, zero embedded words/text).
- thumbnail_text: ultra-punchy 2-4 word headline in {brain._safe(lang, 20)} for the thumbnail.
- scenes: REQUIRED array of exactly {n} scene objects. Each scene:
  - chapter: 2-3 UPPERCASE words ending on the power word.
  - prompt: concise 15-28 word English visual/motion generation prompt matching the Visual Aesthetic.
  - image_prompt: concise 15-25 word English still-frame key-art prompt (zero embedded text).
  - voiceover: exact spoken narration in {brain._safe(lang, 20)} (~{words_per_scene} words).
  - duration: seconds for this scene (3-15s for Shorts scenes, or up to 45s for long segments). Total ~{dur}s.
"""
    sb_tokens = min(6500, max(2000, 700 + n * 240))
    out, model, prov, spent = router.call_layer_text(
        "story", prompt, STORYBOARD_SCHEMA,
        usage_label="Layer 1 · Storyboard", temperature=0.55, max_tokens=sb_tokens,
        model_override=model_override, validator=_has_valid_scenes,
    )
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
    scenes = (
        out.get("scenes")
        or out.get("storyboard")
        or out.get("segments")
        or out.get("beats")
        or []
    )
    if not isinstance(scenes, list):
        scenes = []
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
