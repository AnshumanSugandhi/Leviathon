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


_SPEAKER_PREFIX_RE = re.compile(
    r"^(?:narrator|boss|bunty|coworker|manager|colleague|character\s*\d+)\s*:\s*",
    flags=re.I,
)


def _extract_speaker_prefix(text: str) -> tuple[str | None, str]:
    """Return `(speaker_id_if_found, cleaned_text)` without speaker prefix or wrapping quotes."""
    raw = (text or "").strip()
    detected: str | None = None
    for _ in range(3):
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ('"', "'", "\u201c", "\u2018"):
            raw = raw[1:-1].strip()
        m = _SPEAKER_PREFIX_RE.match(raw)
        if m:
            label = m.group(0).split(":", 1)[0].strip().lower()
            if label in ("manager",):
                detected = detected or "boss"
            elif label in ("colleague",):
                detected = detected or "coworker"
            elif label in ("narrator", "boss", "bunty", "coworker"):
                detected = detected or label
            raw = raw[m.end():].strip()
            continue
        break
    return detected, raw


def _clean_voiceover(text: str) -> str:
    if not text:
        return ""
    out = strip_ai_slop(text)
    _, out = _extract_speaker_prefix(out)
    out = strip_ai_slop(out)
    if len(out) >= 2 and out[0] == out[-1] and out[0] in ('"', "'"):
        out = out[1:-1].strip()
    return out


_AI_SLOP_PHRASES = (
    "game changer",
    "game-changer",
    "let's dive in",
    "dive into",
    "in today's fast-paced world",
    "stop scrolling",
    "buckle up",
    "embark on",
    "delve",
    "unleash",
    "unlock the",
    "tapestry",
    "testament",
    "symphony",
    "elevate your",
    "in conclusion",
    "stay tuned",
)


def strip_ai_slop(text: str) -> str:
    if not text:
        return text
    out = text.replace("\u2014", ", ").replace("\u2013", ", ").replace(" -- ", ", ")
    out = out.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    _, out = _extract_speaker_prefix(out)
    for cliche in _AI_SLOP_PHRASES:
        out = re.sub(r"\b" + re.escape(cliche) + r"\b", "", out, flags=re.I)
    out = re.sub(r"\s+([,.!?])", r"\1", out)
    out = re.sub(r",\s*,+", ", ", out)
    out = re.sub(r"\s+", " ", out).strip(" ,")
    if len(out) >= 2 and out[0] == out[-1] and out[0] in ('"', "'"):
        out = out[1:-1].strip()
    return out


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
4. TIGHT PACING: Every scene's `voiceover` MUST be 8-14 words max (~3.5-5.5s), natural Mumbai/Delhi corporate Hinglish (no stiff textbook Hindi, never translated-English phrasing like "koi cheat nahi", no AI clichés, no em-dashes).
5. CAST & ACTING ALIGNMENT: Every scene MUST pick the exact `speaker` (`narrator` | `bunty` | `boss` | `coworker`), matching `expr` (`smug`, `angry`, `worried`, `deadpan`, `shocked`, `proud`), and `action` (`talk`, `point`, `idle`, `wave`), plus a concrete English `prompt` stating who is talking to whom and where. NEVER start `voiceover` with `Boss:` or `Bunty:` — the `speaker` field already tracks who speaks.
6. IRONIC REVERSAL / TRAP: The story MUST have a genuine ironic reversal or trap (never a mundane "I already sent the email" resolution).

GOLD-STANDARD CHUPCHAAP HINGLISH TONE REFERENCE:
- Hook (speaker="narrator", expr="deadpan"): "Monday subah Bunty ne galat Excel sheet screen-share kar di."
- Escalation (speaker="boss", expr="angry"): "Bunty! Pure client call pe meri beizzati karwa raha hai kya?!"
- Bait (speaker="bunty", expr="smug"): "Sorry sir, lagta hai Rahul wali file khul gayi."
- Reversal (speaker="narrator", expr="proud"): "Boss ko laga Bunty phans gaya... par trap Rahul ke liye tha."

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
            detected, cleaned = _extract_speaker_prefix(str(sc["voiceover"]))
            if detected and not str(sc.get("speaker") or "").strip():
                sc["speaker"] = detected
            sc["voiceover"] = _clean_voiceover(cleaned)
    return out, model, provider, tokens


def parse_raw_script_to_storyboard(
    raw_script: str,
    verbal_hook: str = "",
    text_hook: str = "",
    lang: str = "hinglish",
    aspect: str = "9:16",
    target_scenes: int = 0,
    cast: list[dict[str, Any]] | None = None,
    skill_ids: list[str] | None = None,
) -> tuple[dict[str, Any], str, str, int]:
    """Break a user-pasted refined script into structured storyboard scenes while keeping spoken lines verbatim."""
    raw_clean = (raw_script or "").strip()
    if not raw_clean:
        raise ValueError("Paste your script first.")

    skill_block = compose_layer_instructions(skill_ids or ["cartoon_3d_short"], layer="story")
    cast_lines = ""
    if cast:
        cast_lines = "CAST ROSTER:\n" + "\n".join(
            f"- {c.get('id')}: {c.get('name', c.get('id'))}" for c in cast
        )

    hook_clean = _clean_voiceover(verbal_hook)
    text_hook_clean = strip_ai_slop(text_hook)
    scene_hint = (
        f"Target roughly {target_scenes} scenes."
        if target_scenes and target_scenes > 0
        else "Break naturally into 3-6 second beats (roughly 1 sentence or dialogue turn per scene)."
    )

    prompt = f"""You are a storyboard parser for a {aspect} vertical animated short in {_lang_label(lang)}.
Break the user's pasted script into structured storyboard scenes.

STRICT VERBATIM RULE:
1. Do NOT rewrite, summarize, paraphrase, or alter the user's spoken words. Keep every spoken line 100% VERBATIM in `voiceover`!
2. If a line starts with a speaker label like `Boss:`, `Bunty:`, `Narrator:`, or `Coworker:`, strip that prefix from `voiceover` and put the lowercase speaker id into the `speaker` field (`narrator` | `bunty` | `boss` | `coworker`). Strip any wrapping quotes around `voiceover`.
3. {f'VERBAL HOOK RULE: Place this opening verbal hook verbatim as Scene 1 voiceover unless the pasted script already starts with it: "{hook_clean}"' if hook_clean else "Preserve the script's opening line as Scene 1."}
4. {f'TEXT HOOK RULE: Set "thumbnail_text" and "hook_text" to: "{text_hook_clean}"' if text_hook_clean else 'Create a punchy 2-5 word uppercase "thumbnail_text" / "hook_text" matching the script.'}
5. {scene_hint}
6. For each scene, choose matching `expr` (`neutral`|`smug`|`proud`|`shocked`|`angry`|`deadpan`|`worried`), `action` (`talk`|`point`|`idle`|`wave`|`walk`), `light` (`day`|`golden`), a concise English visual `prompt` describing who is speaking to whom, and realistic `duration` (~word_count / 2.6, clamped between 2.5 and 8.0 seconds).

{cast_lines}
ACTIVE SKILLS:
{skill_block}

VERBAL HOOK (optional):
{hook_clean or "(none)"}

ON-SCREEN TEXT HOOK (optional):
{text_hook_clean or "(none)"}

PASTED USER SCRIPT:
\"\"\"
{raw_clean}
\"\"\"

Return ONE JSON object:
{{
  "title": "short catchy episode title",
  "description": "1-2 line summary",
  "hashtags": ["..."],
  "thumbnail_prompt": "English key art prompt",
  "thumbnail_text": "{text_hook_clean or '2-5 UPPERCASE WORDS'}",
  "hook_text": "{text_hook_clean or '2-5 UPPERCASE WORDS'}",
  "scenes": [
    {{
      "chapter": "2-3 UPPERCASE WORDS",
      "prompt": "15-25 word English visual action naming who is talking to whom",
      "image_prompt": "15-25 word English key art",
      "voiceover": "exact verbatim line without speaker prefix or wrapping quotes",
      "speaker": "narrator|bunty|boss|coworker",
      "expr": "neutral|smug|proud|shocked|angry|deadpan|worried",
      "action": "talk|point|idle|wave|walk",
      "light": "day|golden",
      "duration": 4.2
    }}
  ]
}}
"""
    out, model, provider, tokens = call_json_llm("story", prompt, temperature=0.2, max_tokens=4096)

    raw_scenes = out.get("scenes") if isinstance(out.get("scenes"), list) else []
    cleaned_scenes: list[dict[str, Any]] = []
    for sc in raw_scenes:
        if not isinstance(sc, dict):
            continue
        vo_raw = str(sc.get("voiceover") or "")
        detected, cleaned = _extract_speaker_prefix(vo_raw)
        vo = _clean_voiceover(cleaned)
        if not vo:
            continue
        sp = str(sc.get("speaker") or "").strip().lower()
        if detected and (not sp or sp == "narrator"):
            sp = detected
        if sp not in ("narrator", "bunty", "boss", "coworker", "female"):
            sp = detected or "narrator"
        wc = len(vo.split())
        default_dur = round(min(8.0, max(2.5, wc / 2.6)), 1)
        try:
            dur = float(sc.get("duration") or default_dur)
        except (TypeError, ValueError):
            dur = default_dur
        dur = round(min(8.0, max(2.5, dur)), 1)
        cleaned_scenes.append({
            "chapter": str(sc.get("chapter") or f"BEAT {len(cleaned_scenes) + 1}")[:32],
            "prompt": str(sc.get("prompt") or "")[:240],
            "image_prompt": str(sc.get("image_prompt") or sc.get("prompt") or "")[:240],
            "voiceover": vo,
            "speaker": sp,
            "expr": str(sc.get("expr") or "neutral").strip().lower(),
            "action": str(sc.get("action") or "talk").strip().lower(),
            "light": str(sc.get("light") or "day").strip().lower(),
            "duration": dur,
        })

    if hook_clean:
        first_vo = cleaned_scenes[0]["voiceover"].lower() if cleaned_scenes else ""
        if hook_clean.lower() not in first_vo:
            cleaned_scenes.insert(0, {
                "chapter": "HOOK",
                "prompt": "Opening hook character delivers the line straight to camera in crisp medium shot",
                "image_prompt": "Opening hook vertical 3D cartoon shot",
                "voiceover": hook_clean,
                "speaker": "narrator",
                "expr": "deadpan",
                "action": "talk",
                "light": "day",
                "duration": round(min(8.0, max(2.5, len(hook_clean.split()) / 2.6)), 1),
            })

    out["scenes"] = cleaned_scenes
    if text_hook_clean:
        out["thumbnail_text"] = text_hook_clean
        out["hook_text"] = text_hook_clean
    else:
        out.setdefault("hook_text", out.get("thumbnail_text") or "")

    return out, model, provider, tokens
