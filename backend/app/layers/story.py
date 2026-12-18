"""Layer 1: Viral Hooks & Structured Storyboard Generator with Multi-Skill Composition."""
from __future__ import annotations

import re
from typing import Any

from ..core.config import ACTIVE_CHANNEL_CTX
from ..core.llm import call_json_llm
from ..skills.registry import compose_layer_instructions
from .laws_of_power import format_law_constraint, get_law_full
from .script_quality import (
    HOOK_FORMULAS,
    SCRIPT_STYLES,
    format_channel_ban_prompt,
    generate_scored_hooks,
    humanize_script,
    humanize_text,
    load_channel_memory,
    normalize_script_style,
    parse_episode_number,
    resolve_cta_template,
    resolve_series_cta,
    score_hook,
    score_script_humanity,
)


def _lang_label(lang: str) -> str:
    l = (lang or "en").strip().lower()
    if l in ("hi-en", "hinglish"):
        return "Hinglish (natural spoken Romanized Hinglish in Latin script, e.g. 'Bunty ne boss ki galti sudhaar di')"
    if l == "hi":
        return "Hindi (Devanagari)"
    return "English"


CHUPCHAAP_SPEECH_FORMAT_RULE = (
    "ChupChaap scripts: write spoken dialogue in natural spoken Romanized Hinglish (Latin script), "
    "keeping natural corporate/modern English words (like promotion, credit, salary, manager, deadline) "
    "in English Latin script so TTS reads them naturally without clutter. "
    "Layer 01 output stays Romanized Hinglish; Devanagari conversion happens only in the Layer 02 TTS export."
)

CHUPCHAAP_DOPAMINE_LOOP_PROMPT = (
    "CHUPCHAAP 4-STEP DOPAMINE LOOP (2 CASCADING LOOPS) - HARD STRUCTURE RULES:\n"
    "Every ChupChaap Layer 01 script must follow Hooks + the 4-Step Dopamine Loop "
    "(2 Cascading Loops) in 8-10 tight spoken lines (one tight voiceover per scene;\n"
    "with the default 8 scenes this is exactly 8 tight lines).\n"
    "Shot 1 - Stakes: sentence 1 must root the character for a personally relevant risk\n"
    "and carry urgency/ticking-clock pressure. Never open with a flat summary.\n"
    "Shot 2 - Big Question: plant one concrete binary question in the viewer's head plus a\n"
    "callback detail (a file, timer, message) that pays off later.\n"
    "Shot 3 - Head Fake #1: lead the viewer to expect A, snap to contrasting B (contrast creates retention).\n"
    "Shots 4-6 - Re-Hook -> Loop 2 -> Head Fake #2: immediately deal the second hand with a hidden\n"
    "detail/twist, escalate urgency, and flip the power dynamic on the climax beat.\n"
    "Shots 7-8 - Law Payoff + Open-Loop CTA: reveal the Law crisply in dark void and end with a\n"
    "comment trigger + curiosity tease for the next episode's Law.\n"
)

SCRIPT_STYLE_PROMPT_RULES: dict[str, str] = {
    "witty": (
        "WITTY (deadpan setups + punchy comebacks): enforce deadpan setups followed by punchy comebacks. "
        "Every escalation must be answered by an ice-calm deadpan setup line, then a short punchy comeback (<= 8 words) in the very next beat. "
        "Dialogue-first banter, dry humour, zero melodrama; the final payoff lands as a witty one-liner reframe of Scene 1."
    ),
    "closed_loop": (
        "CLOSED LOOP: the final beat MUST callback Beat #1 / Scene 1 — mirror the same concrete object, phrase or trap from Beat #1 with flipped meaning. "
        "Plant a specific callback object/phrase in Beat #1 and pay it off explicitly in the last scene (callback Beat #1 in the final beat); no dangling threads, every loop closes."
    ),
    "open_loop": (
        "OPEN LOOP: Beat #1 / Scene 1 MUST open a specific unresolved question — name the exact unanswered question in Scene 1. "
        "The ending must sharpen that unresolved question as a cliffhanger (never fully answer it), driving comments and the next episode. "
        "Final line ends on the unresolved question, not a resolution."
    ),
    "dark_thriller": (
        "DARK THRILLER: ominous, tense, morally grey dark thriller tone. Short whispered or threatening lines, betrayal with real stakes, dread rising beat by beat, "
        "and a chilling final twist or cliffhanger. No comedy punchlines, no cosy resolutions — end cold and unsettling."
    ),
}


def script_style_prompt_block(script_style: str | None = None, channel_id: str | None = None) -> str:
    """Return the concrete structural-rule block for a script style (prompt injection)."""
    style = normalize_script_style(script_style, channel_id=channel_id)
    return f'SCRIPT STYLE (script_style="{style}") — HARD STRUCTURAL RULES:\n{SCRIPT_STYLE_PROMPT_RULES[style]}'


format_script_style_block = script_style_prompt_block

_ANCHOR_LABEL_RE = re.compile(r"\b(law|day|ep|episode)\b\s*#?\s*(\d{1,4})", flags=re.I)


def _episode_anchor_label(*texts: Any) -> str | None:
    joined = " ".join(str(t or "") for t in texts)
    m = _ANCHOR_LABEL_RE.search(joined)
    if not m:
        return None
    label = m.group(1).title()
    if label == "Ep":
        label = "Ep"
    return f"{label} {m.group(2)}"


def _anchor_present(text: str, episode_number: int | None) -> bool:
    if episode_number is None:
        return True
    low = (text or "").lower()
    forms = (
        f"law {episode_number}", f"day {episode_number}", f"ep {episode_number}",
        f"episode {episode_number}", f"लॉ {episode_number}", f"दिन {episode_number}",
        f"एपिसोड {episode_number}",
    )
    return any(form in low for form in forms)


def enforce_series_cta(
    scenes: list[dict[str, Any]],
    *,
    topic: str = "",
    title: str = "",
    chosen_hook: str = "",
    cta_template: str | None = None,
    channel_id: str | None = None,
    script_style: str | None = None,
) -> dict[str, Any]:
    """Deterministically enforce the Series Law anchor payoff + resolved CTA on the final scene."""
    info = resolve_series_cta(topic, title, cta_template, channel_id=channel_id, extra_texts=[chosen_hook])
    info["script_style"] = normalize_script_style(script_style, channel_id=channel_id)
    episode_number = info.get("episode_number")
    resolved_cta = str(info.get("resolved_cta") or "")
    usable_cc = scenes and episode_number is not None and resolved_cta and "{next_num}" not in resolved_cta
    if usable_cc:
        anchor_label = _episode_anchor_label(topic, title, chosen_hook) or f"Law {episode_number}"
        final = scenes[-1]
        vo = str(final.get("voiceover") or "").strip()
        final_speaker = str(final.get("speaker") or "").strip().lower()
        # Only attach CTA to narrator or bunty (protagonist), never to boss (antagonist)
        allowed_speakers = {"narrator", "bunty"}
        suffix_parts: list[str] = []
        if vo and not _anchor_present(vo, episode_number):
            suffix_parts.append(f"{anchor_label} ka yahi sach hai.")
        # Check if resolved CTA is already fully present (avoid double-append)
        cta_already_present = resolved_cta.lower() in vo.lower()
        # Also check for any unresolved {next_num} placeholder leakage
        has_raw_placeholder = "{next_num}" in vo
        if not cta_already_present and not has_raw_placeholder and final_speaker in allowed_speakers:
            suffix_parts.append(resolved_cta)
        if suffix_parts:
            final["voiceover"] = (vo + " " if vo else "") + " ".join(suffix_parts)
            final["duration"] = estimate_shot_duration(str(final["voiceover"]))
    return info


apply_series_cta = enforce_series_cta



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
    out = sanitize_romanized_line(out)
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


_BRACE_PLACEHOLDER_RE = re.compile(r"\{[^}]*\}")
_SPEAKER_MARKUP_RE = re.compile(
    r"^(?:\[[^\]]+\]\s*|<[^>]+>\s*|[A-Za-z][A-Za-z0-9_ ]{0,24}:\s*)",
    flags=re.I,
)
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")


def sanitize_romanized_line(text: str) -> str:
    """Strip unresolved ``{...}`` placeholders, speaker/markup prefixes and stray Devanagari.

    The result is safe Romanized-Hinglish (Latin script) text for Layer 01 storyboards and
    on-screen Romanized captions. Never returns a literal ``{next_num}`` or any brace token.
    """
    if not text:
        return ""
    out = str(text)
    # (a) unresolved { ... } placeholders
    out = _BRACE_PLACEHOLDER_RE.sub("", out)
    # (b) ALL speaker/markup prefixes: Name:, [Boss], <Speaker1>, <Scene> (repeat to catch nesting)
    for _ in range(5):
        m = _SPEAKER_MARKUP_RE.match(out)
        if not m:
            break
        out = out[m.end():]
    # (c) stray Devanagari characters
    out = _DEVANAGARI_RE.sub("", out)
    out = re.sub(r"\s+([,.!?])", r"\1", out)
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
    channel_id: str | None = None,
    recent_jobs: list[dict[str, Any]] | None = None,
    ban_memory: dict[str, Any] | None = None,
    script_style: str | None = None,
    cta_template: str | None = None,
) -> dict[str, Any]:
    cid = channel_id or ACTIVE_CHANNEL_CTX.get()
    memory = ban_memory or load_channel_memory(cid, jobs=recent_jobs)
    skill_block = compose_layer_instructions(skill_ids or ["cartoon_3d_short", "hook_writer", "ig_reel"], layer="story")
    style_block = script_style_prompt_block(script_style, channel_id=cid)
    cta_info = resolve_series_cta(topic, cta_template=cta_template, channel_id=cid)
    prompt = f"""You are a short-form retention scriptwriter.
Generate {count} scroll-stopping opening hooks for a {aspect} vertical short in {_lang_label(lang)}.
Topic: {topic}
Creator notes: {notes}

{format_channel_ban_prompt(memory)}

{style_block}
ROMANIZED HINGLISH RULE: Layer 01 writes natural spoken Romanized Hinglish (Latin script, e.g. "nahi", "kya", "hisaab", "mein", "toh") — Devanagari conversion happens only in Layer 02 TTS export.
SERIES CTA TEMPLATE: {cta_info['cta_template']} (resolved: {cta_info['resolved_cta']})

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
    return {"hooks": hooks, "model": model, "provider": provider, "tokens": tokens, "ban_list": memory.get("ban_list") or [], "channel_memory": memory, "script_style": normalize_script_style(script_style, channel_id=cid), "cta_template": cta_info["cta_template"], "resolved_cta": cta_info["resolved_cta"], "episode_number": cta_info["episode_number"], "next_number": cta_info["next_number"]}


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
    channel_id: str | None = None,
    recent_jobs: list[dict[str, Any]] | None = None,
    ban_memory: dict[str, Any] | None = None,
    script_style: str | None = None,
    cta_template: str | None = None,
) -> tuple[dict[str, Any], str, str, int]:
    cid = channel_id or ACTIVE_CHANNEL_CTX.get()
    memory = ban_memory or load_channel_memory(cid, jobs=recent_jobs)
    ban_block = format_channel_ban_prompt(memory)
    resolved_style = normalize_script_style(script_style, channel_id=cid)
    style_block = script_style_prompt_block(resolved_style, channel_id=cid)
    cta_info = resolve_series_cta(topic, cta_template=cta_template, channel_id=cid, extra_texts=[chosen_hook])
    anchor_label = _episode_anchor_label(topic, chosen_hook)
    
    # Build law constraint if episode number detected
    law_constraint = ""
    if cta_info["episode_number"] is not None:
        law_constraint = format_law_constraint(cta_info["episode_number"])
    
    if cta_info["episode_number"] is not None:
        anchor_text = anchor_label or ("Law " + str(cta_info["episode_number"]))
        series_block = (
            "SERIES LAW ANCHOR & CTA — HARD CONSTRAINTS:\n"
            f"- Episode anchor parsed from the topic: {anchor_text} (episode_number={cta_info['episode_number']}). "
            f'The final-scene PAYOFF must explicitly name "{anchor_text}" verbatim.\n'
            f"- The FINAL scene voiceover MUST end with this exact resolved CTA line: \"{cta_info['resolved_cta']}\" (next episode {cta_info['next_number']})."
        )
    else:
        series_block = (
            "SERIES LAW ANCHOR & CTA:\n"
            f"- No Law/Day/Ep number was parsed from the topic. CTA template for this channel: \"{cta_info['resolved_cta']}\". "
            "Do NOT print any unresolved placeholder in any spoken line."
        )
    skill_block = compose_layer_instructions(skill_ids or ["cartoon_3d_short", "hook_writer", "ig_reel"], layer="story")
    cast_lines = ""
    if cast:
        cast_lines = "CAST ROSTER:\n" + "\n".join(
            f"- {c.get('id')}: {c.get('name', c.get('id'))} (color={c.get('color', '#3b5b9a')}, hat={c.get('hat', 'none')})"
            for c in cast
        )

    dopamine_block = CHUPCHAAP_DOPAMINE_LOOP_PROMPT
    prompt = f"""Write a sharp, omniscient-narrated ChupChaap / 48-Laws-of-Power style {aspect} vertical short script targeting ~{duration}s across {scenes} punchy scenes.
The story is told by KABIR (speaker="narrator"), the channel's third-person omniscient storyteller.
Language for title, description, hashtags, and voiceover: {_lang_label(lang)}.
Write prompt & image_prompt in crisp English.
Topic: {topic}
Opening Hook (use in scene 1): {chosen_hook or "(create the strongest hook)"}
Creator Notes: {notes}
{style_block}
{series_block}
{law_constraint}
{ban_block}
{dopamine_block}
{cast_lines}

ACTIVE SKILLS:
{skill_block}

STRICT CRAFT RULES:
1. OMNISCIENT KABIR NARRATION (~85% NARRATION + 1-2 DIALOGUE PUNCHES): About 85% of scenes are spoken by KABIR (`speaker: "narrator"`) in third-person omniscient Romanized Hinglish. KABIR sees everything: expose the characters' HIDDEN THOUGHTS AND MOTIVES for dramatic irony ("Bunty muskura raha tha, par uska asli trap abhi baaki tha. Boss ko lagta hai game uske haath mein hai. Use abhi andaza bhi nahi."). At most 1-2 SHORT QUOTED DIALOGUE PUNCHES per episode: those scenes use `speaker: "bunty"` / `"boss"` / `"coworker"` with ONE crisp spoken line (<= 10 words) as the voiceover. Everything else stays omniscient narration — never a wall of pure summary either: every narration beat must carry motive, stakes or irony.
2. CONCRETE SPECIFICS: NEVER use vague placeholders like "secret cards", "magic trick", "data", or "things". Ground every beat in relatable Indian office/street details (Excel sheet, appraisal mail, 11 PM Slack ping, credit-stealing colleague, chai tapri, client call, PPT deck, CC'd HR email).
3. STRICT 8-SHOT DOPAMINE LOOP ARC (scale seamlessly if {scenes} differs; keep the beat_role
   taxonomy intact so downstream layers can classify each scene):
   - Shot 1 - `sensory_cold_open` + Stakes: Immediate hook + planted visual/prop. Sentence 1
     roots the character for a personally relevant risk and carries urgency/ticking-clock
     pressure. Never open with a flat summary.
   - Shot 2 - `personal_cost` + Big Question: Stakes / squeeze (fear of firing, rent, EMI,
     deadline, lost credit) AND plant one concrete binary question in the viewer's head plus a
     callback detail (a file, timer, message) that pays off later.
   - Shot 3 - Head Fake #1: The escalating confrontation (`sparring`) where the viewer is led
     to expect A and snaps to contrasting B (contrast creates retention).
   - Shots 4-6 - Re-Hook -> Loop 2 -> Head Fake #2: hidden detail/twist, escalated urgency,
     power dynamic flip on the climax beat (`sparring` / `planted_receipt` beats).
   - Shots 7-8 - Law Payoff + Open-Loop CTA: `payoff_law` (Law Payoff in dark void) and
     `closed_loop_cta` (comment trigger + curiosity tease for the next episode's Law).
4. TIGHT PACING: Every scene's `voiceover` MUST be 8-14 words max (~3.5-5.5s), natural Mumbai/Delhi corporate Hinglish in Romanized Latin script (no stiff textbook Hindi, never translated-English phrasing like "koi cheat nahi", no AI clichés, no em-dashes). Emit 8-10 tight spoken lines total (one tight voiceover per scene; with {scenes} scenes, each scene's voiceover must be a tight line).
5. CAST & ACTING ALIGNMENT: Every scene MUST pick the exact `speaker` (`narrator` = KABIR's omniscient voiceover | `bunty` | `boss` | `coworker` for the 1-2 dialogue punches), matching `expr` (`smug`, `angry`, `worried`, `deadpan`, `shocked`, `proud`), and `action` (`talk`, `point`, `idle`, `wave`), plus a concrete English `prompt` stating who is talking to whom and where. NEVER start `voiceover` with `Boss:` or `Bunty:` — the `speaker` field already tracks who speaks.
6. IRONIC REVERSAL / TRAP: The story MUST have a genuine ironic reversal or trap (never a mundane "I already sent the email" resolution).
7. HOOK HONOR: The `chosen_hook` provided MUST appear verbatim (or with minimal natural variation) in Scene 1's `voiceover`. Do NOT write a different hook.
8. SINGLE OMNISCIENT POV: One perspective for the whole story — KABIR's omniscient third-person view (Romanized Hinglish). Do NOT switch into a character's first-person internal voice or switch POV mid-story; the only first-person lines allowed are the 1-2 quoted dialogue punches.
9. STORY DEPTH: Every beat must have emotional stakes — show WHY it matters to the characters (fear of firing, pride, revenge, validation). No flat "A happened then B happened" sequences.
10. DYNAMIC BEAT NAMES: Beat/chapter labels MUST be specific to THIS story's events — NEVER generic templates like "Scene 1 Hook", "Scene 2 Escalation". Use unique, concrete labels like "Monday Screen-Share Blunder", "Boss Explodes on Client Call", "Bunty's Deadpan Trap", "Rahul Exposed by CC'd Mail", "Why the Trap Worked", "Law 3 Payoff: Conceal Intentions".
11. CHUPCHAAP SPEECH FORMATTING: {CHUPCHAAP_SPEECH_FORMAT_RULE}

GOLD-STANDARD CHUPCHAAP OMNISCIENT KABIR HINGLISH TONE REFERENCE:
- Cold open (speaker="narrator", expr="deadpan"): "Monday subah Bunty ne galat Excel sheet screen-share kar di. Use abhi andaza bhi nahi tha kya hone wala hai."
- Hidden motive (speaker="narrator", expr="smug"): "Bunty ne file badal di thi. Par uska asli nichod abhi baaki tha."
- Dialogue punch (speaker="boss", expr="angry"): "Bunty! Ye kya bakwaas hai?!"
- Reversal (speaker="narrator", expr="proud"): "Boss ko laga trap uska tha. Par receipt pehle se taiyar thi."

Return ONE JSON object:
{{
  "title": "...",
  "description": "...",
  "hashtags": ["..."],
  "thumbnail_prompt": "...",
  "thumbnail_text": "3-5 UPPERCASE PUNCHY WORDS",
  "scenes": [
    {{
      "chapter": "SCENE 1 HOOK",
      "prompt": "15-25 word English visual action naming who is talking to whom",
      "image_prompt": "15-25 word English key art",
      "voiceover": "8-14 word spoken line (no em-dashes)",
      "speaker": "narrator|bunty|boss|coworker",
      "expr": "smug|angry|worried|deadpan|shocked|proud",
      "action": "talk|point|idle|wave",
      "light": "day|golden|night",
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
      "light": "day|golden|night",
      "duration": 5.0
    }}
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
            + f"Return ALL {scenes} distinct scenes covering the full Dopamine Loop arc (8-10 tight spoken lines)."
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
            + f"Return ALL {scenes} distinct scenes covering the full Dopamine Loop arc (8-10 tight spoken lines)."
        )
        try:
            out3, model3, provider3, tokens3 = call_json_llm(
                "story",
                fallback_prompt,
                temperature=0.5,
                max_tokens=4096,
                provider_override="gemini",
                model_override="gemini-3.5-flash-lite",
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
            sc["duration"] = estimate_shot_duration(str(sc["voiceover"]))
    enforced = enforce_series_cta(
        [sc for sc in (out.get("scenes") or []) if isinstance(sc, dict)],
        topic=topic,
        title=str(out.get("title") or ""),
        chosen_hook=chosen_hook,
        cta_template=cta_template,
        channel_id=cid,
        script_style=resolved_style,
    )
    _attach_director_warnings(out)
    if isinstance(out, dict):
        # Assign deterministic 6-beat roles to every scene (legacy / LLM scripts
        # may not carry explicit beat_role metadata).
        scenes_out = out.get("scenes") if isinstance(out.get("scenes"), list) else []
        infer_beat_roles(scenes_out)
        out["script_style"] = enforced["script_style"]
        out["cta_template"] = enforced["cta_template"]
        out["resolved_cta"] = enforced["resolved_cta"]
        out["episode_number"] = enforced["episode_number"]
        out["next_number"] = enforced["next_number"]
        out["ban_list"] = memory.get("ban_list") or []
        out["channel_memory"] = memory
    return out, model, provider, tokens


_HEADER_META_RE = re.compile(r"^(title|channel|set|topic|style|aspect|duration|law|format|cast|visual|characters)\s*:\s*(.*)$", flags=re.I)
_BEAT_HEADER_RE = re.compile(r"^\[\s*\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}\s*\]\s*BEAT\s+\d+.*$", flags=re.I)
_SPEAKER_BRACKET_RE = re.compile(
    r"^\[([A-Za-z][A-Za-z0-9 _.-]{1,22})\]\s*(.*)$",
    flags=re.I,
)
_SPEAKER_COLON_RE = re.compile(
    r"^([A-Za-z][A-Za-z0-9_]{1,18})\s*:\s*(.*)$",
    flags=re.I,
)

_VISUAL_INSERT_RE = re.compile(
    r"^\s*Visual Insert\s*:\s*(.+)$",
    flags=re.I,
)
_SCENE_DIRECTION_RE = re.compile(
    r"^\s*(?:Visual\s*/\s*)?3D\s*Scene\s*Direction\s*:\s*(.+)$",
    flags=re.I,
)

# MP4: canonical ChupChaap narrator identity is KABIR. Every narrator alias (rahul / viraj /
# narrator / kabir) resolves to the narrator role with the KABIR display name so Day 8 and all
# future episodes never show RAHUL on narrator / Law payoff / outro shots.
_SPEAKER_MAP: dict[str, tuple[str, str | None]] = {
    "rahul": ("narrator", "Kabir"),
    "viraj": ("narrator", "Kabir"),
    "narrator": ("narrator", "Kabir"),
    "kabir": ("narrator", "Kabir"),
    "coworker": ("coworker", "Coworker"),
    "colleague": ("coworker", "Coworker"),
    "rohan": ("coworker", "Rohan"),
    "bunty": ("bunty", "Bunty"),
    "boss": ("boss", "Boss"),
    "manager": ("boss", "Boss"),
    "female": ("female", "Female"),
}


def _map_speaker_name(raw_label: str) -> tuple[str, str]:
    clean_lbl = re.sub(r"\s+", " ", (raw_label or "").strip())
    # Strip parenthesized aliases: "Narrator (Kabir)" -> "Narrator" / "Kabir (narrator voice)" -> "Kabir"
    paren_alias = ""
    if "(" in clean_lbl and clean_lbl.endswith(")"):
        base_part, _, paren_part = clean_lbl.partition("(")
        paren_alias = paren_part.rstrip(")").strip()
        clean_lbl = base_part.strip() or paren_alias
    key = re.sub(r"[^a-z]", "", clean_lbl.lower())
    if key in _SPEAKER_MAP:
        role_id, fixed_name = _SPEAKER_MAP[key]
        display = fixed_name or clean_lbl.title()
        if paren_alias and role_id == "narrator" and re.sub(r"[^a-z]", "", paren_alias.lower()) in ("kabir", "rahul", "viraj", "narrator"):
            display = "Kabir"
        return role_id, display
    # Any named colleague/side speaker (e.g. Rohan, Amit, Priya) maps to coworker keeping its exact name.
    return "coworker", clean_lbl.title() or "Coworker"


def _clean_turn_text(text: str) -> str:
    """Trim whitespace and wrapping quotes while preserving 100% of spoken words verbatim."""
    out = re.sub(r"\s+", " ", (text or "").strip())
    out = out.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    for _ in range(2):
        if len(out) >= 2 and out[0] == out[-1] and out[0] in ('"', "'"):
            out = out[1:-1].strip()
    return out


WORDS_PER_SECOND = 2.6
MIN_SHOT_DURATION_SEC = 1.8
MAX_SHOT_DURATION_SEC = 10.0
MAX_BEAT_WORDS = 28
MIN_FRAGMENT_WORDS = 4
_SENTENCE_TERMINATORS = "।.!?"


def estimate_duration_sec(word_count: int) -> float:
    """Word-based shot duration: ``words / 2.6`` clamped to ``[1.8s, 10.0s]``.

    Whitespace-delimited word count is used instead of raw character count
    because Devanagari combining marks (matras) inflate ``len(text)`` and
    would otherwise over-estimate durations and slice sentences mid-way.
    """
    return round(min(MAX_SHOT_DURATION_SEC, max(MIN_SHOT_DURATION_SEC, int(word_count) / WORDS_PER_SECOND)), 2)


def estimate_shot_duration(text: Any = "", word_count: int | None = None) -> float:
    """Estimate a beat's duration from its spoken text (or an explicit word count)."""
    if word_count is None:
        word_count = len(str(text or "").split())
    return estimate_duration_sec(word_count)


# Private alias kept for internal callers.
_estimate_duration = estimate_duration_sec


_BEAT_ROLE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "sensory_cold_open": ("hook", "opening", "cold", "screen-share", "screen share", "monday", "first", "beat 1"),
    "personal_cost": ("salary", "hike", "fired", "rent", "emi", "deadline", "stakes", "squeeze", "fear", "credit", "lost", "promotion", "bonus", "appraisal", "fire", "job"),
    "sparring": ("bunty", "boss", "coworker", "reply", "sorry sir", "reply", "argument", "banter", "trap", "deadpan"),
    "planted_receipt": ("email", "mail", "chat", "whatsapp", "message", "offer", "letter", "receipt", "appraisal", "record", "proof", "timestamp", "cc'd", "cc", "shared drive", "excel"),
    "payoff_law": ("law", "principle", "twist", "reveal", "power", "conceal", "intentions", "respect", "lesson", "48 laws", "why it worked"),
    "closed_loop_cta": ("follow", "subscribe", "comment", "share", "save", "part 2", "callback", "loop", "cta"),
}

_RECEIPT_WORDS = ("email", "mail", "chat", "whatsapp", "message", "offer", "letter", "receipt", "appraisal", "record", "proof", "timestamp", "cc'd", "cc", "shared drive", "excel", "sheet")
_LAW_WORDS = ("law", "principle", "twist", "reveal", "power", "conceal", "intentions", "respect", "lesson", "48 laws", "why it worked")


def infer_beat_roles(scenes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deterministically assign ``beat_role`` tags to scenes lacking explicit metadata.

    Uses a hybrid of positional anchors (first scene = cold open, last scene =
    closed loop CTA) and content keyword matching so even pasted / legacy
    scripts without explicit ``beat_role`` get clean 6-beat cinematic tags:

    1. ``sensory_cold_open`` — immediate hook + planted visual/prop
    2. ``personal_cost`` — stakes / squeeze
    3. ``sparring`` — 1–3 escalating dialogue rounds
    4. ``planted_receipt`` — turning-point proof (email/chat/offer letter/record)
    5. ``payoff_law`` — principle / twist reveal
    6. ``closed_loop_cta`` — callback to opening beat + follow CTA

    Scenes that already carry a ``beat_role`` are left untouched. The list is
    mutated in place and also returned for convenience.
    """
    n = len(scenes)
    if n == 0:
        return scenes
    last_idx = n - 1

    for i, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            continue
        existing = str(sc.get("beat_role") or "").strip()
        if existing:
            continue

        text = " ".join(
            str(sc.get(k) or "") for k in ("chapter", "voiceover", "prompt", "image_prompt", "beat_note")
        ).strip().lower()

        # Positional anchors: first and last scenes are fixed.
        if i == 0:
            role = "sensory_cold_open"
        elif i == last_idx:
            role = "closed_loop_cta"
        # Content-driven classification for middle scenes.
        # Law/payoff checked first (specific), then personal cost (stakes), then receipt.
        elif any(k in text for k in _LAW_WORDS):
            role = "payoff_law"
        elif any(k in text for k in ("salary", "hike", "fired", "rent", "emi", "deadline", "stakes", "squeeze", "fear", "credit", "lost", "promotion", "bonus", "fire", "job")):
            role = "personal_cost"
        elif any(k in text for k in _RECEIPT_WORDS):
            role = "planted_receipt"
        else:
            role = "sparring"

        sc["beat_role"] = role

    return scenes


def _split_sentences(text: str) -> list[str]:
    """Split text only at full sentence boundaries (``।``, ``?``, ``!``, ``.``).

    Commas, em/en-dashes and other intra-sentence punctuation never split.
    A terminator only counts when it ends the text or is followed by
    whitespace, so decimals such as ``5.0`` stay intact.
    """
    clean = (text or "").strip()
    if not clean:
        return []
    parts: list[str] = []
    start = 0
    for idx, ch in enumerate(clean):
        if ch in _SENTENCE_TERMINATORS and (idx + 1 == len(clean) or clean[idx + 1].isspace()):
            sentence = clean[start : idx + 1].strip()
            if sentence:
                parts.append(sentence)
            start = idx + 1
    tail = clean[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _split_text_into_beats(text: str, min_words: int = 10, max_words: int = 17) -> list[str]:
    """Split a speaker paragraph into beats without ever cutting mid-sentence.

    1-to-1 preservation: a paragraph is kept as a single beat unless it
    exceeds 10.0s (word-based) or 28 words. Oversized paragraphs are packed
    only at full sentence boundaries (``।``, ``?``, ``!``, ``.``), and no
    dangling fragment under 4 words is ever left behind. A single over-long
    sentence is returned whole rather than sliced mid-sentence.

    ``min_words``/``max_words`` are accepted for backwards compatibility and
    ignored: splitting is governed by the duration/word-count limits above.
    """
    clean = _clean_turn_text(text)
    if not clean:
        return []
    word_count = len(clean.split())
    if word_count <= MAX_BEAT_WORDS and word_count / WORDS_PER_SECOND <= MAX_SHOT_DURATION_SEC:
        return [clean]

    sentences = _split_sentences(clean)
    if len(sentences) <= 1:
        return [clean]

    pack_limit = min(MAX_BEAT_WORDS, int(MAX_SHOT_DURATION_SEC * WORDS_PER_SECOND))  # 26 words ~= 10.0s

    def _wc(s: str) -> int:
        return len(s.split())

    beats: list[str] = []
    cur = ""
    for sent in sentences:
        if not cur:
            cur = sent
        elif _wc(sent) < MIN_FRAGMENT_WORDS or _wc(cur) < MIN_FRAGMENT_WORDS or _wc(cur) + _wc(sent) <= pack_limit:
            cur = f"{cur} {sent}"
        else:
            beats.append(cur)
            cur = sent
    if cur:
        beats.append(cur)

    merged: list[str] = []
    for beat in beats:
        if merged and _wc(beat) < MIN_FRAGMENT_WORDS:
            merged[-1] = f"{merged[-1]} {beat}"
        elif merged and _wc(merged[-1]) < MIN_FRAGMENT_WORDS:
            merged[-1] = f"{merged[-1]} {beat}"
        else:
            merged.append(beat)
    return merged or [clean]


split_text_into_beats = _split_text_into_beats
split_sentences = _split_sentences


def _attach_director_warnings(payload: dict[str, Any]) -> dict[str, Any]:
    """Run the deterministic director lint on a storyboard payload (in place)."""
    try:
        from ..engines.remotion_3d.schema import lint_and_repair_storyboard

        return lint_and_repair_storyboard(payload)
    except Exception:
        payload.setdefault("director_warnings", [])
        return payload


def _split_raw_script_deterministic(
    raw_clean: str,
    hook_clean: str = "",
) -> tuple[list[dict[str, Any]], dict[str, str], dict[str, str], list[dict[str, Any]], list[dict[str, Any]]]:
    """Deterministically parse raw script headers, speaker turns, Visual Inserts, and 3D Scene Directions."""
    meta: dict[str, str] = {}
    speaker_names: dict[str, str] = {}
    turns: list[tuple[str, list[str]]] = []
    visual_inserts: list[dict[str, Any]] = []
    scene_directions: list[dict[str, Any]] = []
    current_speaker = "narrator"
    buffer: list[str] = []

    EXPLICIT_METADATA_KEYS = {"title", "format", "cast", "scene", "visual", "characters", "channel", "law"}

    def _flush() -> None:
        nonlocal buffer
        if buffer:
            turns.append((current_speaker, list(buffer)))
            buffer = []

    for raw_line in raw_clean.splitlines():
        line = raw_line.strip()
        if not line:
            _flush()
            continue

        # Skip beat headers like [0:00-0:07] BEAT 1: ...
        if _BEAT_HEADER_RE.match(line):
            continue

        hm = _HEADER_META_RE.match(line)
        if hm:
            key = hm.group(1).lower()
            if key in EXPLICIT_METADATA_KEYS:
                meta[key] = hm.group(2).strip()
                continue

        vi_match = _VISUAL_INSERT_RE.match(line)
        if vi_match:
            _flush()
            vi_content = vi_match.group(1).strip()
            visual_inserts.append(_parse_visual_insert(vi_content))
            continue

        sd_match = _SCENE_DIRECTION_RE.match(line)
        if sd_match:
            _flush()
            sd_content = sd_match.group(1).strip()
            scene_directions.append(_parse_scene_direction(sd_content))
            continue

        bm = _SPEAKER_BRACKET_RE.match(line)
        if bm:
            _flush()
            sp_id, disp_name = _map_speaker_name(bm.group(1))
            current_speaker = sp_id
            if sp_id not in speaker_names or speaker_names[sp_id] in ("Coworker", "Narrator"):
                speaker_names[sp_id] = disp_name
            rest = bm.group(2).strip()
            if rest:
                buffer.append(rest)
            continue

        cm = _SPEAKER_COLON_RE.match(line)
        if cm:
            _flush()
            sp_id, disp_name = _map_speaker_name(cm.group(1))
            current_speaker = sp_id
            if sp_id not in speaker_names or speaker_names[sp_id] in ("Coworker", "Narrator"):
                speaker_names[sp_id] = disp_name
            rest = cm.group(2).strip()
            if rest:
                buffer.append(rest)
            continue

        buffer.append(line)

    _flush()

    locked_beats: list[dict[str, Any]] = []
    for sp, lines in turns:
        para = " ".join(lines)
        # 1-to-1 beat preservation: each [SPEAKER] paragraph stays a single
        # scene unless it exceeds 10.0s / 28 words, in which case it is only
        # split at full sentence boundaries (never mid-sentence).
        for beat_text in _split_text_into_beats(para):
            wc = len(beat_text.split())
            if wc == 0:
                continue
            locked_beats.append({
                "index": len(locked_beats),
                "speaker": sp,
                "voiceover": beat_text,
                "duration": estimate_duration_sec(wc),
            })

    if hook_clean:
        first_vo = locked_beats[0]["voiceover"].lower() if locked_beats else ""
        hook_words = re.findall(r"\w+", hook_clean.lower())
        first_words_joined = " ".join(re.findall(r"\w+", first_vo))
        first_five = " ".join(hook_words[:5]) if len(hook_words) >= 5 else " ".join(hook_words)
        already_in_first = bool(hook_clean.lower() in first_vo or (first_five and first_five in first_words_joined))
        if not already_in_first:
            locked_beats.insert(0, {
                "index": 0,
                "speaker": "narrator",
                "voiceover": hook_clean,
                "duration": estimate_duration_sec(len(hook_clean.split())),
            })
            for idx, b in enumerate(locked_beats):
                b["index"] = idx

    return locked_beats, meta, speaker_names, visual_inserts, scene_directions


def _parse_visual_insert(content: str) -> dict[str, Any]:
    """Parse a Visual Insert line into structured data.
    Format: Type: title | sender: Name | lines: line1 / line2 / line3 | start: 2.5 | dur: 3.0
    Example: WhatsApp Chat: Management Group | sender: Rohan | lines: ✅ Server live / ✅ Zero downtime / ✅ Client deck ready | start: 5.0 | dur: 4.0
    """
    result = {
        "type": "whatsapp_chat",
        "title": "",
        "sender": "",
        "lines": [],
        "start_offset_s": 0.0,
        "duration_s": 3.0,
    }
    # Split by | for fields
    parts = [p.strip() for p in content.split("|")]
    for part in parts:
        if part.lower().startswith("type:"):
            type_val = part[5:].strip().lower().replace(" ", "_")
            if type_val in ("whatsapp_chat", "notification", "checklist_card", "law_card"):
                result["type"] = type_val
        elif part.lower().startswith("title:"):
            result["title"] = part[6:].strip()
        elif part.lower().startswith("sender:"):
            result["sender"] = part[7:].strip()
        elif part.lower().startswith("lines:"):
            lines_str = part[6:].strip()
            result["lines"] = [l.strip() for l in lines_str.split("/") if l.strip()]
        elif part.lower().startswith("start:"):
            try:
                result["start_offset_s"] = float(part[6:].strip())
            except ValueError:
                pass
        elif part.lower().startswith("dur:") or part.lower().startswith("duration:"):
            key = "dur:" if part.lower().startswith("dur:") else "duration:"
            try:
                result["duration_s"] = float(part[len(key):].strip())
            except ValueError:
                pass
    # If no explicit type, infer from title/content
    if not result["title"] and parts:
        first = parts[0].strip()
        if "whatsapp" in first.lower() or "chat" in first.lower():
            result["type"] = "whatsapp_chat"
            result["title"] = first
        elif "notification" in first.lower() or "toast" in first.lower():
            result["type"] = "notification"
            result["title"] = first
        elif "checklist" in first.lower() or "card" in first.lower():
            result["type"] = "checklist_card"
            result["title"] = first
        elif "law" in first.lower():
            result["type"] = "law_card"
            result["title"] = first
        else:
            result["title"] = first
    return result


def _parse_scene_direction(content: str) -> dict[str, Any]:
    """Parse a Visual / 3D Scene line into structured data.
    Format: set: boardroom | props: coffee_cup,phone,laptop | lighting: spotlight | blocking: foreground_bg_blur | pose: bunty=leaning,boss=presenting | expr: bunty=smirk,boss=stressed
    """
    result: dict[str, Any] = {}
    parts = [p.strip() for p in content.split("|")]
    for part in parts:
        if part.lower().startswith("set:"):
            result["set"] = part[4:].strip()
        elif part.lower().startswith("props:"):
            props_str = part[6:].strip()
            result["props"] = [p.strip().lower().replace(" ", "_") for p in props_str.split(",") if p.strip()]
        elif part.lower().startswith("lighting:"):
            light_val = part[9:].strip().lower()
            if light_val in ("normal", "spotlight", "dramatic_dim", "golden", "night"):
                result["lighting"] = light_val
        elif part.lower().startswith("blocking:"):
            block_val = part[9:].strip().lower()
            if block_val in ("two_shot", "solo_focus", "foreground_bg_blur"):
                result["blocking"] = block_val
        elif part.lower().startswith("pose:"):
            poses_str = part[5:].strip()
            result["character_poses"] = {}
            for pose_pair in poses_str.split(","):
                if "=" in pose_pair:
                    cid, pose = pose_pair.split("=", 1)
                    cid = cid.strip().lower()
                    pose = pose.strip()
                    if cid and pose:
                        result["character_poses"][cid] = {"pose": pose}
        elif part.lower().startswith("expr:"):
            exprs_str = part[5:].strip()
            if "character_poses" not in result:
                result["character_poses"] = {}
            for expr_pair in exprs_str.split(","):
                if "=" in expr_pair:
                    cid, expr = expr_pair.split("=", 1)
                    cid = cid.strip().lower()
                    expr = expr.strip()
                    if cid and expr:
                        if cid not in result["character_poses"]:
                            result["character_poses"][cid] = {}
                        result["character_poses"][cid]["expression"] = expr
    return result


def parse_raw_script_to_storyboard(
    raw_script: str,
    verbal_hook: str = "",
    text_hook: str = "",
    lang: str = "hinglish",
    aspect: str = "9:16",
    target_scenes: int = 0,
    cast: list[dict[str, Any]] | None = None,
    skill_ids: list[str] | None = None,
    channel_id: str | None = None,
    script_style: str | None = None,
    cta_template: str | None = None,
) -> tuple[dict[str, Any], str, str, int]:
    """Break a user-pasted refined script into structured storyboard scenes while guaranteeing 100% verbatim lines."""
    raw_clean = (raw_script or "").strip()
    if not raw_clean:
        raise ValueError("Paste your script first.")

    skill_block = compose_layer_instructions(skill_ids or ["cartoon_3d_short", "hook_writer", "ig_reel"], layer="story")
    cast_lines = ""
    if cast:
        cast_lines = "CAST ROSTER:\n" + "\n".join(
            f"- {c.get('id')}: {c.get('name', c.get('id'))}" for c in cast
        )

    hook_clean = _clean_turn_text(verbal_hook)
    text_hook_clean = strip_ai_slop(text_hook)
    locked_beats, header_meta, speaker_names, visual_inserts, scene_directions = _split_raw_script_deterministic(raw_clean, hook_clean=hook_clean)
    if not locked_beats:
        raise ValueError("No spoken dialogue lines found in the pasted script.")

    beats_summary = "\n".join(
        f"Beat {b['index']} [{b['speaker']}]: {b['voiceover']}" for b in locked_beats
    )
    
    visual_inserts_summary = ""
    if visual_inserts:
        visual_inserts_summary = "\nVISUAL INSERTS (parsed verbatim - include in output as visual_insert):\n" + "\n".join(
            f"  Beat ~{vi.get('start_offset_s', 0)}s: {vi['type'].upper()} - {vi['title']} - {vi['lines']}" for vi in visual_inserts
        )
    
    scene_directions_summary = ""
    if scene_directions:
        scene_directions_summary = "\n3D SCENE DIRECTIONS (parsed verbatim - include in output as scene_direction):\n" + "\n".join(
            f"  {sd}" for sd in scene_directions
        )

    meta_hint = ""
    if header_meta:
        meta_hint = "SCRIPT HEADERS: " + ", ".join(f"{k}={v}" for k, v in header_meta.items() if v) + "\n"

    prompt = f"""You are a storyboard visual director for a {aspect} vertical animated short in {_lang_label(lang)}.
LAYER 01 RULE: locked beats below are verbatim Romanized Hinglish — do NOT rewrite them or convert script.
{script_style_prompt_block(script_style, channel_id=channel_id)}
I have ALREADY split the user's pasted script into {len(locked_beats)} numbered verbatim beats below.
Do NOT rewrite, merge, skip, or modify any spoken words — ONLY supply visual metadata for EVERY index 0..{len(locked_beats) - 1}.

For each index i in 0..{len(locked_beats) - 1}, return:
- "index": integer matching the beat index
- "chapter": 2-3 UPPERCASE WORDS
- "expr": one of ["neutral", "smug", "proud", "shocked", "angry", "deadpan", "worried"]
- "action": one of ["talk", "point", "idle", "wave", "walk"]
- "light": "day", "golden", or "night"
- "prompt": 12-22 word English visual staging prompt describing who is talking to whom
- "image_prompt": 12-20 word English key art prompt
- "visual_insert": optional object with type (whatsapp_chat|notification|checklist_card|law_card), title, sender, lines[], start_offset_s, duration_s
- "scene_direction": optional object with set, props[], lighting (normal|spotlight|dramatic_dim), blocking (two_shot|solo_focus|foreground_bg_blur), character_poses{{id: {{pose, expression}}}}

{meta_hint}{cast_lines}
{visual_inserts_summary}
{scene_directions_summary}
ACTIVE SKILLS:
{skill_block}

{f'TEXT HOOK: "{text_hook_clean}"' if text_hook_clean else ''}

LOCKED SPOKEN BEATS (DO NOT REWRITE):
{beats_summary}

Return ONE JSON object:
{{
  "title": "{header_meta.get('title') or text_hook_clean or 'short catchy episode title'}",
  "description": "1-2 line summary",
  "hashtags": ["..."],
  "thumbnail_prompt": "English key art prompt",
  "thumbnail_text": "{text_hook_clean or '2-5 UPPERCASE WORDS'}",
  "hook_text": "{text_hook_clean or '2-5 UPPERCASE WORDS'}",
  "visuals": [
    {{
      "index": 0,
      "chapter": "HOOK",
      "expr": "neutral",
      "action": "talk",
      "light": "day",
      "prompt": "...",
      "image_prompt": "..."
    }}
  ]
}}
"""
    model, provider, tokens = "deterministic", "local", 0
    out: dict[str, Any] = {}
    try:
        out, model, provider, tokens = call_json_llm("story", prompt, temperature=0.25, max_tokens=4096)
    except Exception:
        out = {}

    raw_visuals = (
        out.get("visuals")
        if isinstance(out.get("visuals"), list)
        else out.get("scenes")
        if isinstance(out.get("scenes"), list)
        else []
    )
    by_idx: dict[int, dict[str, Any]] = {}
    for pos, v in enumerate(raw_visuals):
        if not isinstance(v, dict):
            continue
        try:
            idx_val = int(v["index"]) if v.get("index") is not None else pos
        except (TypeError, ValueError):
            idx_val = pos
        if 0 <= idx_val < len(locked_beats) and idx_val not in by_idx:
            by_idx[idx_val] = v

    merged_scenes: list[dict[str, Any]] = []
    for beat in locked_beats:
        i = beat["index"]
        vis = by_idx.get(i) or {}
        sp = beat["speaker"]
        default_prompt = f"{sp.title()} speaks expressively inside {header_meta.get('set') or 'studio set'}."
        scene = {
            "chapter": str(vis.get("chapter") or f"BEAT {i + 1}").strip()[:32],
            "prompt": str(vis.get("prompt") or default_prompt).strip()[:240],
            "image_prompt": str(vis.get("image_prompt") or vis.get("prompt") or default_prompt).strip()[:240],
            "voiceover": beat["voiceover"],
            "speaker": sp,
            "expr": str(vis.get("expr") or "neutral").strip().lower(),
            "action": str(vis.get("action") or "talk").strip().lower(),
            "light": str(vis.get("light") or "day").strip().lower(),
            "duration": beat["duration"],
        }
        if vis.get("visual_insert"):
            scene["visual_insert"] = vis["visual_insert"]
        if vis.get("scene_direction"):
            scene["scene_direction"] = vis["scene_direction"]
        merged_scenes.append(scene)

    # Assign deterministic 6-beat roles to pasted / legacy scripts that lack
    # explicit beat_role metadata.
    infer_beat_roles(merged_scenes)

    default_cast_specs = [
        {"id": "bunty", "name": speaker_names.get("bunty") or "Bunty", "role": "protagonist", "outfit_color": "#E05A36", "hat": "curly", "scale": 1.0},
        {"id": "boss", "name": speaker_names.get("boss") or "Boss", "role": "authority", "outfit_color": "#2B4C7E", "hat": "short", "scale": 1.06},
        {"id": "coworker", "name": speaker_names.get("coworker") or "Coworker", "role": "coworker", "outfit_color": "#2E8B57", "hat": "short", "scale": 0.98},
        {"id": "narrator", "name": speaker_names.get("narrator") or "Kabir", "role": "storyteller", "outfit_color": "#D97706", "hat": "short", "scale": 1.0},
    ]
    cast_by_id: dict[str, dict[str, Any]] = {c["id"]: dict(c) for c in default_cast_specs}
    for c in (cast or []):
        if isinstance(c, dict) and c.get("id"):
            cid = str(c["id"]).strip().lower()
            merged_c = {**cast_by_id.get(cid, {}), **c, "id": cid}
            if speaker_names.get(cid) and not c.get("name"):
                merged_c["name"] = speaker_names[cid]
            cast_by_id[cid] = merged_c

    result: dict[str, Any] = {
        "title": str(out.get("title") or header_meta.get("title") or text_hook_clean or merged_scenes[0]["voiceover"][:60]).strip()[:100],
        "description": str(out.get("description") or "").strip()[:300],
        "hashtags": list(out.get("hashtags") or [])[:8],
        "thumbnail_prompt": str(out.get("thumbnail_prompt") or "").strip()[:240],
        "thumbnail_text": text_hook_clean or str(out.get("thumbnail_text") or "").strip()[:40],
        "hook_text": text_hook_clean or str(out.get("hook_text") or out.get("thumbnail_text") or "").strip()[:40],
        "cast": list(cast_by_id.values()),
        "scenes": merged_scenes,
    }
    if visual_inserts:
        result["visual_inserts"] = visual_inserts
    if scene_directions:
        result["scene_directions"] = scene_directions
    if header_meta.get("set"):
        result["set_id"] = header_meta["set"].strip()
    if header_meta.get("channel"):
        result["channel_hint"] = header_meta["channel"].strip()
    _cta_info = resolve_series_cta(
        header_meta.get("title") or text_hook_clean,
        result.get("title") or "",
        cta_template,
        channel_id=channel_id,
    )
    result["script_style"] = normalize_script_style(script_style, channel_id=channel_id)
    result["cta_template"] = _cta_info["cta_template"]
    result["resolved_cta"] = _cta_info["resolved_cta"]
    result["episode_number"] = _cta_info["episode_number"]
    result["next_number"] = _cta_info["next_number"]

    _attach_director_warnings(result)
    return result, model, provider, tokens
