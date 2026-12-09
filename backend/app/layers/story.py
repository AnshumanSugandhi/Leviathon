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
    skill_block = compose_layer_instructions(skill_ids or ["cartoon_3d_short", "hook_writer", "ig_reel"], layer="story")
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
    skill_block = compose_layer_instructions(skill_ids or ["cartoon_3d_short", "hook_writer", "ig_reel"], layer="story")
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
    return out, model, provider, tokens


_HEADER_META_RE = re.compile(r"^(title|channel|set|topic|style|aspect|duration)\s*:\s*(.*)$", flags=re.I)
_SPEAKER_BRACKET_RE = re.compile(
    r"^\[([A-Za-z][A-Za-z0-9 _.-]{1,22})\]\s*(.*)$",
    flags=re.I,
)
_SPEAKER_COLON_RE = re.compile(
    r"^([A-Za-z][A-Za-z0-9_]{1,18})\s*:\s*(.*)$",
    flags=re.I,
)

_SPEAKER_MAP: dict[str, tuple[str, str | None]] = {
    "rahul": ("narrator", None),
    "viraj": ("narrator", None),
    "narrator": ("narrator", "Rahul"),
    "coworker": ("coworker", "Coworker"),
    "colleague": ("coworker", "Coworker"),
    "bunty": ("bunty", "Bunty"),
    "boss": ("boss", "Boss"),
    "manager": ("boss", "Boss"),
    "female": ("female", "Female"),
}


def _map_speaker_name(raw_label: str) -> tuple[str, str]:
    clean_lbl = re.sub(r"\s+", " ", (raw_label or "").strip())
    key = re.sub(r"[^a-z]", "", clean_lbl.lower())
    if key in _SPEAKER_MAP:
        role_id, fixed_name = _SPEAKER_MAP[key]
        return role_id, fixed_name or clean_lbl.title()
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


def _split_text_into_beats(text: str, min_words: int = 10, max_words: int = 17) -> list[str]:
    """Split a speaker paragraph into 1-2 sentence beats (~10-17 words each, <=6.5s) without dropping words."""
    clean = _clean_turn_text(text)
    if not clean:
        return []
    words_all = clean.split()
    if len(words_all) <= max_words:
        return [clean]

    sentences = [s.strip() for s in re.split(r"(?<=[.!?।])\s+", clean) if s.strip()]
    units: list[str] = []
    for sent in sentences:
        sw = sent.split()
        if len(sw) <= max_words:
            units.append(sent)
        else:
            # Long single sentence -> split cleanly at ~15 words (<= 6.5s).
            chunk_sz = max(min_words, 15)
            for idx in range(0, len(sw), chunk_sz):
                units.append(" ".join(sw[idx : idx + chunk_sz]))

    beats: list[str] = []
    cur = ""
    for unit in units:
        if not cur:
            cur = unit
        elif len(cur.split()) < min_words and len(cur.split()) + len(unit.split()) <= max_words:
            cur = f"{cur} {unit}"
        else:
            beats.append(cur)
            cur = unit
    if cur:
        beats.append(cur)
    return beats


def _split_raw_script_deterministic(
    raw_clean: str,
    hook_clean: str = "",
) -> tuple[list[dict[str, Any]], dict[str, str], dict[str, str]]:
    """Deterministically parse raw script headers, speaker turns, and 10-20 word beats preserving every word."""
    meta: dict[str, str] = {}
    speaker_names: dict[str, str] = {}
    turns: list[tuple[str, list[str]]] = []
    current_speaker = "narrator"
    buffer: list[str] = []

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

        hm = _HEADER_META_RE.match(line)
        if hm:
            meta[hm.group(1).lower()] = hm.group(2).strip()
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
        for beat_text in _split_text_into_beats(para, min_words=10, max_words=17):
            wc = len(beat_text.split())
            if wc == 0:
                continue
            locked_beats.append({
                "index": len(locked_beats),
                "speaker": sp,
                "voiceover": beat_text,
                "duration": round(min(7.0, max(2.5, wc / 2.6)), 1),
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
                "duration": round(min(7.0, max(2.5, len(hook_clean.split()) / 2.6)), 1),
            })
            for idx, b in enumerate(locked_beats):
                b["index"] = idx

    return locked_beats, meta, speaker_names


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
    locked_beats, header_meta, speaker_names = _split_raw_script_deterministic(raw_clean, hook_clean=hook_clean)
    if not locked_beats:
        raise ValueError("No spoken dialogue lines found in the pasted script.")

    beats_summary = "\n".join(
        f"Beat {b['index']} [{b['speaker']}]: {b['voiceover']}" for b in locked_beats
    )
    meta_hint = ""
    if header_meta:
        meta_hint = "SCRIPT HEADERS: " + ", ".join(f"{k}={v}" for k, v in header_meta.items() if v) + "\n"

    prompt = f"""You are a storyboard visual director for a {aspect} vertical animated short in {_lang_label(lang)}.
I have ALREADY split the user's pasted script into {len(locked_beats)} numbered verbatim beats below.
Do NOT rewrite, merge, skip, or modify any spoken words — ONLY supply visual metadata for EVERY index 0..{len(locked_beats) - 1}.

For each index i in 0..{len(locked_beats) - 1}, return:
- "index": integer matching the beat index
- "chapter": 2-3 UPPERCASE WORDS
- "expr": one of ["neutral", "smug", "proud", "shocked", "angry", "deadpan", "worried"]
- "action": one of ["talk", "point", "idle", "wave", "walk"]
- "light": "day" or "golden"
- "prompt": 12-22 word English visual staging prompt describing who is talking to whom
- "image_prompt": 12-20 word English key art prompt

{meta_hint}{cast_lines}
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
        merged_scenes.append({
            "chapter": str(vis.get("chapter") or f"BEAT {i + 1}").strip()[:32],
            "prompt": str(vis.get("prompt") or default_prompt).strip()[:240],
            "image_prompt": str(vis.get("image_prompt") or vis.get("prompt") or default_prompt).strip()[:240],
            "voiceover": beat["voiceover"],
            "speaker": sp,
            "expr": str(vis.get("expr") or "neutral").strip().lower(),
            "action": str(vis.get("action") or "talk").strip().lower(),
            "light": str(vis.get("light") or "day").strip().lower(),
            "duration": beat["duration"],
        })

    default_cast_specs = [
        {"id": "bunty", "name": speaker_names.get("bunty") or "Bunty", "role": "protagonist", "outfit_color": "#E05A36", "hat": "curly", "scale": 1.0},
        {"id": "boss", "name": speaker_names.get("boss") or "Boss", "role": "authority", "outfit_color": "#2B4C7E", "hat": "short", "scale": 1.06},
        {"id": "coworker", "name": speaker_names.get("coworker") or "Coworker", "role": "coworker", "outfit_color": "#2E8B57", "hat": "short", "scale": 0.98},
        {"id": "narrator", "name": speaker_names.get("narrator") or "Rahul", "role": "storyteller", "outfit_color": "#D97706", "hat": "short", "scale": 1.0},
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
    if header_meta.get("set"):
        result["set_id"] = header_meta["set"].strip()
    if header_meta.get("channel"):
        result["channel_hint"] = header_meta["channel"].strip()

    return result, model, provider, tokens
