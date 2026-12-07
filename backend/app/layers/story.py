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

    prompt = f"""Write a sharp, dialogue-driven ChupChaap / 48-Laws-of-Power style {aspect} vertical short script targeting ~{duration}s across {scenes} punchy scenes.
Language for title, description, hashtags, and voiceover: {_lang_label(lang)}.
Write prompt & image_prompt in crisp English.
Topic: {topic}
Opening Hook (use in scene 1): {chosen_hook or "(create the strongest hook)"}
Creator Notes: {notes}
{cast_lines}

ACTIVE SKILLS:
{skill_block}

STRICT CRAFT RULES:
1. REAL CHARACTER BANTER (NOT PURE SUMMARY): At least 50% of scenes MUST be direct spoken dialogue between `bunty`, `boss`, and `coworker` (first/second person banter like "Sir, woh Excel sheet maine..." or "Bunty, ye kya bakwaas hai?!"), NOT third-person narration summarizing what happened.
2. CONCRETE SPECIFICS: NEVER use vague placeholders like "secret cards", "magic trick", "data", or "things". Ground every beat in relatable Indian office/street details (Excel sheet, appraisal mail, 11 PM Slack ping, credit-stealing colleague, chai tapri, client call, PPT deck, CC'd HR email).
3. STRICT 8-BEAT DRAMATIC ARC (for ~40-55s Shorts; scale seamlessly if {scenes} differs):
   - Scene 1 (0-4s): MID-ACTION HOOK — drop straight into an absurd, risky, or tense office/street move.
   - Scenes 2-3: PUBLIC ESCALATION — Boss or Coworker reacts publicly with anger, ego, or panic.
   - Scene 4: DEADPAN BAIT — Bunty stays ice-calm and drops a subtle verbal trap.
   - Scene 5: THE EXPOSE / SHOCK — The rival or boss gets caught off-guard in front of everyone.
   - Scene 6: THE RECEIPT / PROOF — Concrete proof (a timestamped mail, Excel formula, or client CC) flips the room.
   - Scene 7: WHY IT WORKED — 1 crisp psychological line from `narrator` explaining the power dynamic.
   - Scene 8: SAVAGE LAW PAYOFF — 1-sentence twist reframing Scene 1 with fresh wording. NEVER copy-paste or repeat Scene 1's voiceover verbatim.
4. TIGHT PACING: Every scene's `voiceover` MUST be 8-14 words max (~3.5-5.5s), natural spoken Hinglish (no stiff textbook Hindi, no AI clichés, no em-dashes).
5. CAST & ACTING ALIGNMENT: Every scene MUST pick the exact `speaker` (`narrator` | `bunty` | `boss` | `coworker`), matching `expr` (`smug`, `angry`, `worried`, `deadpan`, `shocked`, `proud`), and `action` (`talk`, `point`, `idle`, `wave`), plus a concrete English `prompt` stating who is talking to whom and where.

Return ONE JSON object:
{{
  "title": "...",
  "description": "...",
  "hashtags": ["..."],
  "thumbnail_prompt": "...",
  "thumbnail_text": "3-5 UPPERCASE PUNCHY WORDS",
  "scenes": [
    /* REQUIRED: EXACTLY {scenes} scene objects (Scene 1 through Scene {scenes}) — NEVER return only 1 scene */
    {{
      "chapter": "SCENE 1 HOOK",
      "prompt": "15-25 word English visual action naming who is talking to whom",
      "image_prompt": "15-25 word English key art",
      "voiceover": "8-14 word spoken line (no em-dashes)",
      "speaker": "narrator|bunty|boss|coworker",
      "expr": "smug|angry|worried|deadpan|shocked|proud",
      "action": "talk|point|idle|wave",
      "light": "day|golden",
      "duration": 5.0
    }},
    {{
      "chapter": "SCENE 2 ESCALATION",
      "prompt": "15-25 word English visual action naming who is talking to whom",
      "image_prompt": "15-25 word English key art",
      "voiceover": "8-14 word spoken line (no em-dashes)",
      "speaker": "boss|bunty|coworker|narrator",
      "expr": "angry|worried|shocked|smug|deadpan|proud",
      "action": "talk|point|idle|wave",
      "light": "day|golden",
      "duration": 5.0
    }}
    /* ... continue with Scene 3 through Scene {scenes} so scenes[] has ALL {scenes} objects */
  ]
}}
"""
    min_scenes = max(4, scenes - 1)
    out, model, provider, tokens = call_json_llm("story", prompt, temperature=0.5, max_tokens=4096)

    cur_scenes = out.get("scenes") if isinstance(out.get("scenes"), list) else []
    if len(cur_scenes) < min_scenes:
        correction_prompt = (
            prompt
            + f"\n\nCORRECTION: Your previous JSON only had {len(cur_scenes)} scene(s). "
            + f"Return ALL {scenes} distinct scenes covering the full 8-beat arc."
        )
        try:
            out2, model2, provider2, tokens2 = call_json_llm("story", correction_prompt, temperature=0.5, max_tokens=4096)
            tokens += tokens2
            s2 = out2.get("scenes") if isinstance(out2.get("scenes"), list) else []
            if len(s2) >= len(cur_scenes):
                out, model, provider = out2, model2, provider2
                cur_scenes = s2
        except Exception:
            pass

    if len(cur_scenes) < min_scenes:
        fallback_prompt = (
            prompt
            + f"\n\nCORRECTION: Your previous JSON only had {len(cur_scenes)} scene(s). "
            + f"Return ALL {scenes} distinct scenes covering the full 8-beat arc."
        )
        try:
            out3, model3, provider3, tokens3 = call_json_llm(
                "story",
                fallback_prompt,
                temperature=0.5,
                max_tokens=4096,
                provider_override="gemini",
                model_override="gemini-2.5-flash",
            )
            tokens += tokens3
            s3 = out3.get("scenes") if isinstance(out3.get("scenes"), list) else []
            if len(s3) >= len(cur_scenes):
                out, model, provider = out3, model3, provider3
        except Exception:
            pass

    for sc in out.get("scenes") or []:
        if isinstance(sc, dict) and sc.get("voiceover"):
            sc["voiceover"] = strip_ai_slop(str(sc["voiceover"]))
    return out, model, provider, tokens
