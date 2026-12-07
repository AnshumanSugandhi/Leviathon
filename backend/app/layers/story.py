"""Layer 1: Viral Hooks & Structured Storyboard Generator with Multi-Skill Composition."""
from __future__ import annotations

import re
from typing import Any

from ..core.llm import call_json_llm
from ..skills.registry import compose_layer_instructions


def _lang_label(lang: str) -> str:
    l = (lang or "en").strip().lower()
    if l in ("hi-en", "hinglish"):
        return "Hinglish (natural spoken Hindi in Roman/Latin script, e.g. 'Bunty ne boss ki galti sudhaar di')"
    if l == "hi":
        return "Hindi (Devanagari)"
    return "English"


def strip_ai_slop(text: str) -> str:
    if not text:
        return text
    out = text.replace("\u2014", ", ").replace("\u2013", ", ")
    out = out.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    for cliche in ("game changer", "delve", "let's dive in", "in today's fast-paced world", "stop scrolling"):
        out = re.sub(r"\b" + re.escape(cliche) + r"\b", "", out, flags=re.I)
    return re.sub(r"\s+", " ", out).strip()


def generate_hooks(
    topic: str,
    lang: str = "hinglish",
    aspect: str = "9:16",
    skill_ids: list[str] | None = None,
    count: int = 8,
    notes: str = "",
) -> dict[str, Any]:
    skill_block = compose_layer_instructions(skill_ids or ["cartoon_3d_short", "hook_writer"], layer="story")
    prompt = f"""You are a short-form retention scriptwriter.
Generate {count} scroll-stopping opening hooks for a {aspect} vertical short in {_lang_label(lang)}.
Topic: {topic}
Creator notes: {notes}

ACTIVE SKILLS:
{skill_block}

Rules:
- Zero AI clichés, zero em-dashes, <= 15 words per hook, written for the ear.
- Return ONE JSON object: {{"hooks": [{{"hook": "...", "angle": "...", "visual_hook": "...", "score": 92, "why_it_works": "..."}}]}}
"""
    data, model, provider, tokens = call_json_llm("hooks", prompt, temperature=0.8, max_tokens=2000)
    hooks = data.get("hooks") if isinstance(data.get("hooks"), list) else []
    for h in hooks:
        if isinstance(h, dict) and h.get("hook"):
            h["hook"] = strip_ai_slop(str(h["hook"]))
    return {"hooks": hooks, "model": model, "provider": provider, "tokens": tokens}


def generate_storyboard(
    topic: str,
    duration: int = 60,
    scenes: int = 8,
    lang: str = "hinglish",
    aspect: str = "9:16",
    chosen_hook: str = "",
    skill_ids: list[str] | None = None,
    cast: list[dict[str, Any]] | None = None,
    notes: str = "",
) -> tuple[dict[str, Any], str, str, int]:
    skill_block = compose_layer_instructions(skill_ids or ["cartoon_3d_short"], layer="story")
    cast_lines = ""
    if cast:
        cast_lines = "CAST ROSTER:\n" + "\n".join(
            f"- {c.get('id')}: {c.get('name', c.get('id'))} (color={c.get('color', '#3b5b9a')}, hat={c.get('hat', 'none')})"
            for c in cast
        )

    prompt = f"""Write a high-retention {aspect} vertical short script targeting ~{duration}s across {scenes} punchy scenes.
Language for title, description, hashtags, and voiceover: {_lang_label(lang)}.
Write prompt & image_prompt in crisp English.
Topic: {topic}
Opening Hook (use in scene 1): {chosen_hook or "(create the strongest hook)"}
Creator Notes: {notes}
{cast_lines}

ACTIVE SKILLS:
{skill_block}

STORYTELLING RULES:
- CALLBACK TWIST RULE: The final scene's voiceover must reframe or twist the opening Scene 1 hook with fresh wording and a punchy payoff. NEVER copy-paste or repeat Scene 1's voiceover verbatim.

Return ONE JSON object:
{{
  "title": "...",
  "description": "...",
  "hashtags": ["..."],
  "thumbnail_prompt": "...",
  "thumbnail_text": "...",
  "scenes": [
    {{
      "chapter": "2-3 UPPERCASE WORDS",
      "prompt": "15-25 word English visual action",
      "image_prompt": "15-25 word English key art",
      "voiceover": "spoken line (<16 words, no em-dashes)",
      "speaker": "narrator or cast id",
      "expr": "neutral|proud|shocked|angry|deadpan|worried|smug",
      "action": "talk|march|walk|point|fall|idle|sit|wave",
      "light": "day|golden",
      "duration": 6.5
    }}
  ]
}}
"""
    out, model, provider, tokens = call_json_llm("story", prompt, temperature=0.5, max_tokens=4096)
    for sc in out.get("scenes") or []:
        if isinstance(sc, dict) and sc.get("voiceover"):
            sc["voiceover"] = strip_ai_slop(str(sc["voiceover"]))
    return out, model, provider, tokens
