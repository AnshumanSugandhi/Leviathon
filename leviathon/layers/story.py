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
                    "speaker": {"type": "STRING"},
                    "expr": {"type": "STRING"},
                    "action": {"type": "STRING"},
                    "light": {"type": "STRING"},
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
                   notes: str = ""):
    """Layer 1A: Brainstorm 10 scroll-stopping, cliché-free viral opening hooks scored 1-100."""
    topic = str(topic or "").strip()[:500]
    if not topic:
        raise ValueError("Enter a topic or story idea first.")
    n = max(3, min(15, int(count or 10)))
    fmt = "short-form vertical video (Shorts/Reels/TikTok)" if aspect != "16:9" else "long-form YouTube video"
    from .. import skills
    sk = skills.get_skill(video_skill)
    style_desc = STYLE_GUIDES.get(visual_style or "3d_animation", STYLE_GUIDES["3d_animation"])
    skill_line = f"\n{sk['story_prompt']}\n" if sk and sk.get("story_prompt") else ""
    notes_line = f'Creator Direction / Tone / Audience: {brain._safe(notes, 300)}\n' if str(notes or "").strip() else ""
    prompt = f"""You are a top-1% viral YouTube & Shorts retention scriptwriter.
Brainstorm {n} distinct, scroll-stopping opening hooks for a {fmt} in language "{_lang_label(lang)}" about:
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
            "angle": brain._text(h.get("angle"), 40),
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


def _strip_slop(text: str) -> str:
    """Strip em/en dashes, curly quotes, and AI clichés from text."""
    if not text:
        return text
    d = text
    d = d.replace("\u2014", ", ").replace("\u2013", ", ")  # em dash, en dash
    d = d.replace("\u201c", "\"").replace("\u201d", "\"").replace("\u2018", "'").replace("\u2019", "'")  # curly quotes
    cliches = [
        "game changer", "revolutionize", "unlock the power", "secret to",
        "never before", "mind-blowing", "delve", "robust", "testament to",
        "in today's fast-paced world", "stop scrolling", "let's dive in",
        "in today's video",
    ]
    for c in cliches:
        d = re.sub(r"\b" + re.escape(c) + r"\b", "", d, flags=re.IGNORECASE)
    d = re.sub(r"\s+", " ", d).strip()
    return d


def _lang_label(lang: str) -> str:
    """Map language code to human-readable language label for prompt context."""
    l = (lang or "").strip().lower()
    if l in ("hi-en", "hinglish", "hinglish-english", "english-hindi"):
        return "Hinglish (natural spoken Hindi written in Roman/Latin script, e.g. 'Bunty ne boss ki galti sudhaar di' — DO NOT write pure English)"
    if l == "hi":
        return "Hindi (Devanagari)"
    if l == "en":
        return "English"
    return lang  # fallback: return raw code


def generate_storyboard(topic: str, duration=None, scenes=None, lang: str = "en",
                        aspect: str = "9:16", chosen_hook: str = "", visual_style: str = "3d_animation",
                        model_override: str = "", video_skill: str = "", notes: str = "",
                        cast: list = None):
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

    # Build cast specification for multi-character consistency
    cast_lines = ""
    cast_ids = []
    if cast:
        cast_ids = [c.get("id", f"char_{i}") for i, c in enumerate(cast) if c.get("id")]
        cast_lines = "\nCAST ROSTER:\n"
        for c in cast:
            cast_lines += f"- {c.get('id', 'unknown')}: {c.get('name', c.get('id', 'character'))} (voice: {c.get('voice', 'default')}, color: {c.get('color', '#3b5b9a')}, hat: {c.get('hat', 'none')})\n"
        cast_lines += f"\nCast order cycle: {', '.join(cast_ids)}\n"
        cast_lines += "Assign scenes to cast members in round-robin order following the cast ID order above. Each scene must have a 'speaker' field matching one of the cast IDs.\n"
        cast_lines += "Alternate speakers across the provided cast (e.g., Narrator -> Bunty -> Boss -> Narrator).\n"
        cast_lines += "Each scene must also specify: expr (neutral, proud, shocked, angry, deadpan, worried, smug) and action (talk, march, point, fall, idle).\n"
        cast_lines += "Vary sentence lengths sharply: mix 3-5 word punch lines with 10-12 word lines for high burstiness.\n"
        cast_lines += "NEVER use em dashes (—), en dashes (–), or AI clichés.\n"
    else:
        cast_lines = "Write scenes with a single narrator voice.\n"

    prompt = f"""You write high-retention {format_label} scripts ({aspect}), targeting ~{dur} seconds across {n} scenes.
Visual Aesthetic: {style_desc}
{style_note}{cast_lines}{skill_block}{notes_line}{hook_line}Language for `title`, `description`, `hashtags`, `thumbnail_text`, and spoken `voiceover`: {_lang_label(lang)}.
Write `prompt`, `image_prompt`, `thumbnail_prompt`, and `chapter` in crisp English so visual engines render accurately and concisely.
Topic: {brain._safe(topic, 480)}

RETENTION & CRAFT RULES (MANDATORY):
- Spoken Voiceover Only: Write natural human speech with contractions, varied sentence lengths (3-5 word punch lines mixed with 10-12 word lines for high burstiness), and vivid active verbs. NEVER write essay transitions ("Furthermore", "Moreover", "In conclusion", "Let's dive in").
- NEVER use em dashes (—), en dashes (–), or AI clichés like "game changer", "revolutionize", "unlock the power", "secret to", "never before", "mind-blowing", "delve", "robust", "testament to", "in today's fast-paced world", "stop scrolling", "let's dive in", "in today's video".
- Retention Chain: Every scene except the last must resolve a micro-curiosity AND open the next question so viewers stay hooked through the cut. Final scene delivers an unforgettable payoff or callback to scene 1.
- Pacing: Keep each scene's `voiceover` tightly sized (under 90 characters / 14 words per scene). NEVER write 2 giant scenes; write 5 to 7 short punchy scenes.
- Power-Word Chapters: Each scene `chapter` must be 2-3 UPPERCASE words ending on the power word (e.g. "THE HIDDEN FLAW", "ZERO LATENCY", "PLOT TWIST").
- Concrete Visuals: `prompt` and `image_prompt` must be concise (15-28 English words) describing specific subjects, camera framing (wide shot, close-up, overhead, dark UI card), lighting, and motion matching the Visual Aesthetic—no embedded text inside `image_prompt`.

Return ONE JSON object containing ALL keys below, including a non-empty `scenes` array of {n} items:
- title: high-CTR clickable YouTube title in {_lang_label(lang)} (max 70 characters, curiosity-driven, truthful).
- description: 2 natural SEO sentences in {_lang_label(lang)} summarizing the payoff for viewers.
- hashtags: 6 relevant tags without the # sign.
- thumbnail_prompt: concise 15-25 word English High-CTR thumbnail scene description (strong focal subject, dramatic rim lighting/reaction, zero embedded words/text).
- thumbnail_text: ultra-punchy 2-4 word headline in {_lang_label(lang)} for the thumbnail.
- scenes: REQUIRED array of exactly {n} scene objects. Each scene:
  - chapter: 2-3 UPPERCASE words ending on the power word.
  - prompt: concise 15-28 word English visual/motion generation prompt matching the Visual Aesthetic.
  - image_prompt: concise 15-25 word English still-frame key-art prompt (zero embedded text).
  - voiceover: exact spoken narration in {_lang_label(lang)} (~{words_per_scene} words).
  - speaker: cast member ID from the cast roster (required when cast is provided).
  - expr: emotion expression (neutral, proud, shocked, angry, deadpan, worried, smug).
  - action: physical action (talk, march, point, fall, idle).
  - light: lighting preset (day, golden).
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
        dialogue = _strip_slop(s.get("voiceover", ""))
        stage = _strip_slop(s.get("stage", s.get("prompt", "")))
        scene = {
            "chapter": brain._text(s.get("chapter"), 60),
            "prompt": brain._text(s.get("prompt"), 500),
            "image_prompt": brain._text(s.get("image_prompt"), 500),
            "voiceover": dialogue,
            "speaker": brain._text(s.get("speaker", ""), 60),
            "expr": brain._text(s.get("expr", "neutral"), 30),
            "action": brain._text(s.get("action", "talk"), 30),
            "light": brain._text(s.get("light", "day"), 20),
            "duration": max(2.0, min(60.0, float(s.get("duration") or 5))),
        }
        tidy.append(scene)

    # Auto-split scenes whose voiceover is >110 chars into multiple scenes
    final = []
    for s in tidy:
        vo = s.get("voiceover", "")
        dur = float(s.get("duration", 5))
        if len(vo) > 110 and any(ch in vo for ch in ".!?"):
            # Split at sentence boundary
            parts = re.split(r"(?<=[.!?])\s+", vo)
            if len(parts) > 1:
                mid = len(parts) // 2
                v1 = " ".join(parts[:mid]).strip()
                v2 = " ".join(parts[mid:]).strip()
                d1 = max(2.0, round(dur * len(v1) / len(vo), 1))
                d2 = max(2.0, round(dur * len(v2) / len(vo), 1))
                final.append({**s, "voiceover": v1, "stage": s.get("prompt", ""), "duration": d1})
                final.append({**s, "voiceover": v2, "stage": s.get("prompt", ""), "duration": d2})
                continue
        final.append(s)
    tidy = final

    if not tidy:
        tidy = [{"chapter": "", "prompt": "", "image_prompt": "", "voiceover": "", "speaker": "", "expr": "neutral", "action": "talk", "light": "day", "duration": float(target)}]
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
        "description": _strip_slop(brain._text(out.get("description", ""), 600)),
        "hashtags": [re.sub(r"^#+", "", brain._text(h, 30)) for h in (out.get("hashtags") or []) if h][:10],
        "thumbnail_prompt": brain._text(out.get("thumbnail_prompt") or tidy[0].get("image_prompt") or tidy[0].get("prompt") or title, 400),
        "thumbnail_text": t_txt,
        "scenes": tidy,
    }