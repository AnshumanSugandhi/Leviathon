"""Layer 01 script quality gates: channel anti-repetition memory, scored hooks, humanize/de-slop."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from ..core.config import ACTIVE_CHANNEL_CTX, settings
from ..core.jobs import normalize_channel_id
from ..core.llm import call_json_llm as _ORIGINAL_CALL_JSON_LLM

call_json_llm = _ORIGINAL_CALL_JSON_LLM

FRESH_ARENAS = (
    "salary negotiation",
    "client pitch",
    "toxic manager trap",
    "startup equity",
    "friend-group leverage",
    "appraisal mail",
    "11 PM Slack escalation",
)

HOOK_FORMULAS: tuple[dict[str, str], ...] = (
    {"id": "pattern_interrupt", "label": "Pattern Interrupt", "hint": "shocking visual or statement in the first frame"},
    {"id": "callout_mistake", "label": "Call-Out / Mistake", "hint": "direct hit on a common mistake the viewer makes"},
    {"id": "high_stakes_story", "label": "High-Stakes Story", "hint": "mid-action conflict in one sentence"},
    {"id": "contrarian_truth", "label": "Contrarian Truth", "hint": "flips common advice on its head"},
    {"id": "curiosity_gap", "label": "Curiosity Gap", "hint": "open loop that forces watch-through"},
)

_FORMULA_BY_KEY: dict[str, dict[str, str]] = {}
for _f in HOOK_FORMULAS:
    _FORMULA_BY_KEY[re.sub(r"[^a-z0-9]", "", _f["id"].lower())] = _f
    _FORMULA_BY_KEY[re.sub(r"[^a-z0-9]", "", _f["label"].lower())] = _f
_FORMULA_BY_KEY["calloutmistake"] = HOOK_FORMULAS[1]
_FORMULA_BY_KEY["callout"] = HOOK_FORMULAS[1]
_FORMULA_BY_KEY["mistake"] = HOOK_FORMULAS[1]
_FORMULA_BY_KEY["patterninterrupt"] = HOOK_FORMULAS[0]
_FORMULA_BY_KEY["highstakesstory"] = HOOK_FORMULAS[2]
_FORMULA_BY_KEY["contrariantruth"] = HOOK_FORMULAS[3]
_FORMULA_BY_KEY["curiositygap"] = HOOK_FORMULAS[4]


def _resolve_llm_caller() -> Any:
    current = globals().get("call_json_llm")
    if current is not None and current is not _ORIGINAL_CALL_JSON_LLM:
        return current
    try:
        from . import story as _story_mod

        story_llm = getattr(_story_mod, "call_json_llm", None)
        if story_llm is not None and story_llm is not _ORIGINAL_CALL_JSON_LLM:
            return story_llm
    except Exception:
        pass
    return current or _ORIGINAL_CALL_JSON_LLM


def _clamp_int(value: Any, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(round(float(value)))))
    except (TypeError, ValueError):
        return lo


def _word_count(text: str) -> int:
    return len([tok for tok in str(text or "").split() if any(ch.isalnum() for ch in tok)])


_LOCAL_SLOP_PHRASES = (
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


def _strip_local_slop(text: str) -> str:
    out = (text or "").replace("\u2014", ", ").replace("\u2013", ", ").replace(" -- ", ", ")
    out = out.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    for phrase in _LOCAL_SLOP_PHRASES:
        out = re.sub(r"\b" + re.escape(phrase) + r"\b", "", out, flags=re.I)
    out = re.sub(r"\s+([,.!?])", r"\1", out)
    out = re.sub(r",\s*,+", ", ", out)
    out = re.sub(r"\s+", " ", out).strip(" ,")
    if len(out) >= 2 and out[0] == out[-1] and out[0] in ('"', "'"):
        out = out[1:-1].strip()
    return out


def _tags_from_value(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, str) and value.strip():
        return [t.strip() for t in re.split(r"[,;|]", value) if t.strip()]
    return []


def _extract_law_and_hashtags(*texts: Any) -> tuple[list[str], list[str]]:
    joined = " ".join(str(t or "") for t in texts)
    laws: list[str] = []
    for m in re.finditer(r"(?:law\s*\d+[^,.;|)]*|48\s*laws?\s*of\s*power[^,.;|)]*)", joined, flags=re.I):
        laws.append(m.group(0).strip(" -:"))
    tags = re.findall(r"#(\w+)", joined)
    return list(dict.fromkeys(laws)), list(dict.fromkeys(t.lower() for t in tags))


def _memory_item(raw: Any, seq: int) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    script = raw.get("script") if isinstance(raw.get("script"), dict) else {}
    options = raw.get("options") if isinstance(raw.get("options"), dict) else {}
    title = str(raw.get("title") or script.get("title") or options.get("topic") or "").strip()
    premise = str(
        raw.get("premise")
        or raw.get("description")
        or script.get("description")
        or (options.get("topic") if str(options.get("topic") or "").strip() != title else "")
        or raw.get("topic")
        or ""
    ).strip()
    if not premise and isinstance(script.get("scenes"), list) and script["scenes"]:
        first = script["scenes"][0]
        if isinstance(first, dict):
            premise = str(first.get("voiceover") or "").strip()[:160]
    if not premise and isinstance(raw.get("script_text"), str):
        premise = raw["script_text"].strip().splitlines()[0][:160] if raw["script_text"].strip() else ""
    tags: list[str] = []
    for src in (
        raw.get("tags"),
        raw.get("law"),
        raw.get("topic_tags"),
        options.get("tags"),
        options.get("law"),
        options.get("hashtags"),
        script.get("hashtags"),
        raw.get("hashtags"),
    ):
        tags.extend(_tags_from_value(src))
    laws, hash_tags = _extract_law_and_hashtags(title, premise, options.get("topic"), raw.get("law"))
    for law in laws:
        if law not in tags:
            tags.append(law)
    for tag in hash_tags:
        if tag not in tags:
            tags.append(tag)
    if isinstance(raw.get("law"), str) and raw["law"].strip() and raw["law"].strip() not in tags:
        tags.append(raw["law"].strip())
    if not title and not premise:
        return None
    try:
        created = float(raw.get("created") or raw.get("created_at") or 0.0)
    except (TypeError, ValueError):
        created = 0.0
    return {
        "job_id": str(raw.get("id") or raw.get("job_id") or raw.get("episode_id") or ""),
        "title": title[:160],
        "premise": premise[:240],
        "topic": str(options.get("topic") or raw.get("topic") or title).strip()[:200],
        "law": str(raw.get("law") or options.get("law") or (laws[0] if laws else "")).strip(),
        "tags": list(dict.fromkeys(tags))[:12],
        "created": created,
        "_seq": seq,
    }


def _load_job_dicts_from_disk(channel_id: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    cid = channel_id
    candidates: list[Path] = []
    try:
        candidates.extend(sorted((settings.outputs_dir / cid).glob("*/job.json")))
        candidates.extend(sorted(settings.outputs_dir.glob("*/job.json")))
        candidates.extend(sorted(settings.jobs_dir.glob("*/job.json")))
    except Exception:
        return found
    for path in candidates:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        jid = str(data.get("id") or "")
        if jid and jid in seen_ids:
            continue
        if jid:
            seen_ids.add(jid)
        if jid:
            script_file = path.parent / "script.json"
            if script_file.is_file() and not isinstance(data.get("script"), dict):
                try:
                    data["script"] = json.loads(script_file.read_text(encoding="utf-8"))
                except Exception:
                    pass
        found.append(data)
    return found


def load_channel_memory(
    channel_id: str | None = None,
    limit: int = 10,
    jobs: list[dict[str, Any]] | None = None,
    series_episodes: list[dict[str, Any]] | None = None,
    include_filesystem: bool = True,
    exclude_job_id: str | None = None,
) -> dict[str, Any]:
    cid = normalize_channel_id(channel_id or ACTIVE_CHANNEL_CTX.get())
    raw_items: list[dict[str, Any]] = []
    if jobs is not None:
        raw_items.extend(jobs)
    elif include_filesystem:
        try:
            from ..core.jobs import job_store

            raw_items.extend(job_store.list_all(channel_id=cid))
        except Exception:
            pass
        raw_items.extend(_load_job_dicts_from_disk(cid))
    if series_episodes is not None:
        raw_items.extend(series_episodes)
    elif include_filesystem:
        series_file = settings.data_dir / "channels" / cid / "series.json"
        if series_file.is_file():
            try:
                data = json.loads(series_file.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("episodes"), list):
                    raw_items.extend(data["episodes"])
            except Exception:
                pass
    items: list[dict[str, Any]] = []
    for seq, raw in enumerate(raw_items):
        if not isinstance(raw, dict):
            continue
        raw_cid = normalize_channel_id(raw.get("channel_id") or (raw.get("options") or {}).get("channel_id") or cid) if isinstance(raw.get("options"), dict) or raw.get("channel_id") else cid
        item = _memory_item(raw, seq)
        if not item:
            continue
        if exclude_job_id and item["job_id"] == str(exclude_job_id):
            continue
        if jobs is None and include_filesystem and raw_cid != cid and raw.get("channel_id"):
            continue
        items.append(item)
    items.sort(key=lambda it: (float(it.get("created") or 0.0), int(it.get("_seq") or 0)), reverse=True)
    deduped: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for item in items:
        key = (item["title"] or item["premise"]).strip().lower()
        if not key or key in seen_keys:
            continue
        seen_keys.add(key)
        deduped.append(item)
    capped = deduped[: max(1, int(limit or 10))]
    for item in capped:
        item.pop("_seq", None)
    ban_list: list[str] = []
    all_tags: list[str] = []
    for item in capped:
        parts = [p for p in [item["title"], item["premise"]] if p]
        line = " — ".join(parts) if parts else item["topic"]
        if item.get("law"):
            line += f" [{item['law']}]"
        elif item.get("tags"):
            line += f" [{', '.join(item['tags'][:4])}]"
        if line:
            ban_list.append(line)
        for tag in item.get("tags") or []:
            if tag not in all_tags:
                all_tags.append(tag)
    memory = {
        "channel_id": cid,
        "count": len(capped),
        "items": capped,
        "titles": [it["title"] for it in capped if it["title"]],
        "premises": [it["premise"] for it in capped if it["premise"]],
        "tags": all_tags,
        "ban_list": ban_list,
    }
    memory["ban_text"] = format_channel_ban_prompt(memory)
    return memory


get_channel_memory = load_channel_memory
load_recent_channel_memory = load_channel_memory


def format_channel_ban_prompt(memory: dict[str, Any]) -> str:
    items = memory.get("items") or []
    lines = [
        "CHANNEL ANTI-REPETITION MEMORY — HARD BAN LIST (highest priority):",
        "Do NOT repeat the same conflict, setting, or trope as any recent episode below. "
        "If the last 3 episodes share a trope (for example repeated credit stealing in a meeting), "
        "force a fresh arena instead, such as salary negotiation, client pitch, toxic manager trap, "
        "startup equity, or friend-group leverage.",
    ]
    if items:
        lines.append("BANNED recent titles / premises / law-topic tags (never reuse these conflicts, settings, or twists):")
        for idx, item in enumerate(items, 1):
            title = str(item.get("title") or "").strip()
            premise = str(item.get("premise") or "").strip()
            tags = ", ".join(str(t) for t in (item.get("tags") or [])[:6])
            bits = [f"{idx}. {title}".strip()]
            if premise and premise != title:
                bits.append(f"premise: {premise}")
            if tags:
                bits.append(f"law/topic tags: {tags}")
            lines.append(" | ".join(b for b in bits if b))
    else:
        lines.append("No recent episodes found for this channel yet; still avoid generic repeated tropes and pick a concrete fresh arena.")
    if memory.get("tags"):
        lines.append("Banned tags aggregate: " + ", ".join(str(t) for t in memory["tags"][:20]))
    lines.append("Fresh arena ideas if banned tropes collide: " + ", ".join(FRESH_ARENAS) + ".")
    return "\n".join(lines)


def build_ban_list(memory: dict[str, Any]) -> list[str]:
    return list(memory.get("ban_list") or [])


_SHOCK_WORDS = {
    "trap", "galat", "galti", "wrong", "scam", "phans", "phans gaya", "beizzati", "fired", "salary",
    "credit", "boss", "client", "meeting", "freeze", "shock", "secret", "leak", "expose", "caught",
    "pakda", "chor", "dhokha", "appraisal", "deadline", "promotion", " equity", "paise", "lakh",
}
_VAGUE_HOOK_WORDS = {"something", "things", "stuff", "everything", "everyone", "somehow", "somewhere", "various", "anything"}
_SPOKEN_HOOK_MARKERS = {"na", "toh", "yaar", "sir", "matlab", "dekho", "suno", "arre", "bhai", "tum", "tu", "aap", "you", "your", "ना", "तो", "मतलब", "देखो", "सुनो", "सर", "यार"}


def score_hook(hook: str, formula_id: str = "") -> dict[str, int]:
    text = _strip_local_slop(str(hook or ""))
    lower = text.lower()
    words = [tok.strip(",.!?;:\"'()[]") for tok in lower.split() if tok.strip(",.!?;:\"'()[]")]
    words = [w for w in words if any(ch.isalnum() for ch in w)]
    wc = len(words)
    if wc == 0:
        return {"scroll_stop": 0, "three_second_clarity": 0, "clarity_3s": 0, "spoken_punch": 0, "score": 0, "total": 0}
    sentences = [s for s in re.split(r"[.!?।]+", text) if s.strip()]
    scroll = 1.0
    if 6 <= wc <= 14:
        scroll += 1.2
    elif 15 <= wc <= 18 or 4 <= wc <= 5:
        scroll += 0.6
    elif wc > 22:
        scroll -= 0.8
    if re.search(r"\d|₹|%|\b(lakh|crore|pm|am|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", lower):
        scroll += 1.0
    if "?" in text or "!" in text:
        scroll += 0.7
    hits = sum(1 for w in _SHOCK_WORDS if w.strip() in lower)
    scroll += min(1.2, hits * 0.4)
    if any(w in words for w in _SPOKEN_HOOK_MARKERS) or "you" in words:
        scroll += 0.4
    if "\u2014" in str(hook or "") or any(p in lower for p in _LOCAL_SLOP_PHRASES):
        scroll -= 0.8
    romanized_hook_hits = sum(1 for tok in _TOKEN_RE.findall(text) if tok.lower() in ROMANIZED_HINDI_STOPWORDS)
    if romanized_hook_hits:
        scroll -= min(1.0, romanized_hook_hits * 0.3)
    clarity = 0.0
    if 5 <= wc <= 12 and len(sentences) <= 1:
        clarity = 3.0
    elif 13 <= wc <= 16 and len(sentences) <= 2:
        clarity = 2.0
    elif wc <= 20:
        clarity = 1.0
    vague = sum(1 for w in words if w in _VAGUE_HOOK_WORDS)
    clarity -= min(1.0, vague * 0.4)
    if len(sentences) > 2:
        clarity -= 0.5
    spoken = 1.2
    if "?" in text or "!" in text:
        spoken += 0.8
    if any(w in words for w in _SPOKEN_HOOK_MARKERS):
        spoken += 0.6
    long_words = [w for w in words if len(w) >= 9]
    if words and len(long_words) / max(1, len(words)) > 0.35:
        spoken -= 0.8
    if "\u2014" in str(hook or ""):
        spoken -= 0.7
    if romanized_hook_hits:
        spoken -= min(1.0, romanized_hook_hits * 0.3)
    avg_len = sum(len(w) for w in words) / max(1, wc)
    if avg_len <= 6:
        spoken += 0.4
    scroll_i = _clamp_int(scroll, 0, 4)
    clarity_i = _clamp_int(clarity, 0, 3)
    spoken_i = _clamp_int(spoken, 0, 3)
    return {
        "scroll_stop": scroll_i,
        "three_second_clarity": clarity_i,
        "clarity_3s": clarity_i,
        "spoken_punch": spoken_i,
        "score": scroll_i + clarity_i + spoken_i,
        "total": scroll_i + clarity_i + spoken_i,
    }


def _core_snippet(source: str, max_words: int = 7) -> str:
    cleaned = _strip_local_slop(str(source or ""))
    cleaned = re.sub(r"^\[[^\]]+\]\s*", "", cleaned)
    cleaned = re.sub(r"^[A-Za-z][\w ]{0,24}:\s*", "", cleaned)
    cleaned = cleaned.strip(" .!?।")
    if not cleaned:
        return "yeh wala office scene"
    words = cleaned.split()
    return " ".join(words[:max_words]) if len(words) > max_words else cleaned


def _fallback_hooks(source: str, lang: str = "hinglish") -> list[dict[str, Any]]:
    core = _core_snippet(source)
    if str(lang or "").lower() == "en":
        templates = [
            f"Stop scrolling, your boss just froze on a live client call because of this: {core}!",
            f"You are making this exact mistake at work, and {core} is how everyone gets caught!",
            f"Client is live, boss is watching, and {core} happens in one second. Now what?",
            f"Everyone says speak up in meetings, but {core} proves silence wins. Here is the truth!",
            f"Nobody saw this coming in {core}, and the ending flips everything. Watch till the end!",
        ]
    else:
        templates = [
            f"स्क्रीन शेयर खुला और पूरी मीटिंग फ्रीज़ हो गई, {core}!",
            f"यह गलती तुम भी कर रहे हो, {core} वाला ट्रैप दोबारा मत गिरना!",
            f"बॉस खड़ा था, क्लाइंट लाइव था, और {core}। अब क्या होगा?",
            f"सब चिल्लाएंगे पर जीतेगा वही जो चुप रहा, {core} का सच यही है!",
            f"{core} के पीछे जो हुआ वह किसी को समझ नहीं आया, एंड तक रुको!",
        ]
    out: list[dict[str, Any]] = []
    for formula, text in zip(HOOK_FORMULAS, templates):
        hook_text = _strip_local_slop(text)
        scored = score_hook(hook_text, formula["id"])
        out.append({
            "hook": hook_text,
            "text": hook_text,
            "formula": formula["label"],
            "formula_id": formula["id"],
            "angle": formula["label"],
            "visual_hook": f"Opening frame freezes on the conflict behind: {core}",
            "why_it_works": formula["hint"],
            "score": scored["score"],
            "score_out_of_10": scored["score"],
            "total_score": scored["score"],
            "scroll_stop": scored["scroll_stop"],
            "three_second_clarity": scored["three_second_clarity"],
            "spoken_punch": scored["spoken_punch"],
            "scores": {
                "scroll_stop": scored["scroll_stop"],
                "three_second_clarity": scored["three_second_clarity"],
                "clarity_3s": scored["clarity_3s"],
                "spoken_punch": scored["spoken_punch"],
            },
        })
    return out


def _match_formula(raw: Any, fallback_index: int, used: set[str]) -> dict[str, str]:
    key_src = ""
    if isinstance(raw, dict):
        key_src = str(raw.get("formula_id") or raw.get("formula") or raw.get("angle") or raw.get("type") or "")
    key = re.sub(r"[^a-z0-9]", "", key_src.lower())
    if key in _FORMULA_BY_KEY and _FORMULA_BY_KEY[key]["id"] not in used:
        return _FORMULA_BY_KEY[key]
    if 0 <= fallback_index < len(HOOK_FORMULAS) and HOOK_FORMULAS[fallback_index]["id"] not in used:
        return HOOK_FORMULAS[fallback_index]
    for formula in HOOK_FORMULAS:
        if formula["id"] not in used:
            return formula
    return HOOK_FORMULAS[fallback_index % len(HOOK_FORMULAS)]


def _normalize_scored_hook(raw: Any, index: int, used: set[str]) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    hook_text = _strip_local_slop(str(raw.get("hook") or raw.get("text") or raw.get("line") or ""))
    if not hook_text:
        return None
    formula = _match_formula(raw, index, used)
    used.add(formula["id"])
    det = score_hook(hook_text, formula["id"])
    raw_scores = raw.get("scores") if isinstance(raw.get("scores"), dict) else {}
    scroll = raw_scores.get("scroll_stop", raw.get("scroll_stop"))
    clarity = raw_scores.get("three_second_clarity", raw_scores.get("clarity_3s", raw_scores.get("clarity", raw.get("three_second_clarity"))))
    spoken = raw_scores.get("spoken_punch", raw.get("spoken_punch"))
    if scroll is None or clarity is None or spoken is None:
        scroll_i, clarity_i, spoken_i = det["scroll_stop"], det["three_second_clarity"], det["spoken_punch"]
        total_raw = raw.get("score", raw.get("score_out_of_10", raw.get("total_score")))
        if total_raw is not None:
            try:
                tval = float(total_raw)
                total_i = _clamp_int(tval / 10 if tval > 10 else tval, 0, 10)
            except (TypeError, ValueError):
                total_i = scroll_i + clarity_i + spoken_i
            diff = total_i - (scroll_i + clarity_i + spoken_i)
            if diff > 0:
                room = [(4 - scroll_i, "scroll"), (3 - clarity_i, "clarity"), (3 - spoken_i, "spoken")]
                for cap, which in room:
                    add = min(cap, diff)
                    if which == "scroll":
                        scroll_i += add
                    elif which == "clarity":
                        clarity_i += add
                    else:
                        spoken_i += add
                    diff -= add
                    if diff <= 0:
                        break
            elif diff < 0:
                for which in ("spoken", "clarity", "scroll"):
                    cur = {"scroll": scroll_i, "clarity": clarity_i, "spoken": spoken_i}[which]
                    sub = min(cur, -diff)
                    if which == "scroll":
                        scroll_i -= sub
                    elif which == "clarity":
                        clarity_i -= sub
                    else:
                        spoken_i -= sub
                    diff += sub
                    if diff >= 0:
                        break
    else:
        scroll_i = _clamp_int(scroll, 0, 4)
        clarity_i = _clamp_int(clarity, 0, 3)
        spoken_i = _clamp_int(spoken, 0, 3)
    total = scroll_i + clarity_i + spoken_i
    return {
        "hook": hook_text,
        "text": hook_text,
        "formula": formula["label"],
        "formula_id": formula["id"],
        "angle": formula["label"],
        "visual_hook": _strip_local_slop(str(raw.get("visual_hook") or raw.get("visual") or "")),
        "why_it_works": str(raw.get("why_it_works") or raw.get("why") or formula["hint"]).strip(),
        "score": total,
        "score_out_of_10": total,
        "total_score": total,
        "scroll_stop": scroll_i,
        "three_second_clarity": clarity_i,
        "spoken_punch": spoken_i,
        "scores": {
            "scroll_stop": scroll_i,
            "three_second_clarity": clarity_i,
            "clarity_3s": clarity_i,
            "spoken_punch": spoken_i,
        },
    }


def generate_scored_hooks(
    topic: str = "",
    draft: str = "",
    channel_id: str | None = None,
    lang: str = "hinglish",
    skill_ids: list[str] | None = None,
    notes: str = "",
    ban_memory: dict[str, Any] | None = None,
    jobs: list[dict[str, Any]] | None = None,
    use_llm: bool = True,
    source_text: str = "",
    script_style: str | None = None,
    cta_template: str | None = None,
) -> dict[str, Any]:
    source = str(source_text or draft or topic or "").strip()
    if not source:
        raise ValueError("Provide a topic or draft to generate hooks from.")
    memory = ban_memory or load_channel_memory(channel_id, jobs=jobs)
    cid = str(memory.get("channel_id") or normalize_channel_id(channel_id or ACTIVE_CHANNEL_CTX.get()))
    model, provider, tokens = "deterministic", "local", 0
    hooks: list[dict[str, Any]] = []
    if use_llm:
        formula_lines = "\n".join(
            f"{i + 1}. formula_id={f['id']} label=\"{f['label']}\" — {f['hint']}" for i, f in enumerate(HOOK_FORMULAS)
        )
        lang_label = "Devanagari Hinglish ONLY — spoken Hindi in Devanagari script (नहीं, क्या, हिसाब, में, तो), natural English words in Latin script; NEVER Romanized Hindi (nahi, kya, hisaab, mein, toh)" if str(lang).lower() not in ("en", "english") else "English"
        style_block = ""
        if script_style or cta_template:
            style_block = f"\nScript style: {normalize_script_style(script_style, channel_id=cid)}. CTA template: {resolve_cta_template(cta_template, channel_id=cid)}."
        prompt = f"""You are a short-form retention hook writer.
Generate exactly 5 DISTINCT opening hooks for a vertical short from the topic/draft below.
Use each formula exactly once, in Hinglish ({lang_label}), <= 15 spoken words per hook, no em-dashes, no AI cliches.
DEVANAGARI RULE (default ON): every spoken Hindi word MUST be in Devanagari script; natural English words may stay in Latin script. NEVER output Romanized Hindi like nahi, kya, hisaab, mein, toh.{style_block}
Topic/Draft: {source}
Creator notes: {notes}

{format_channel_ban_prompt(memory)}

FORMULAS (one hook per formula):
{formula_lines}

Score every hook out of 10 as three integers: scroll_stop (0-4), three_second_clarity (0-3), spoken_punch (0-3). score = sum of the three.
Return ONE JSON object: {{"hooks": [{{"hook": "...", "formula_id": "pattern_interrupt", "formula": "Pattern Interrupt", "visual_hook": "...", "why_it_works": "...", "scores": {{"scroll_stop": 3, "three_second_clarity": 3, "spoken_punch": 2}}, "score": 8}}]}}
Include all 5 formula_id values exactly once."""
        try:
            data, model, provider, tokens = _resolve_llm_caller()("hooks", prompt, temperature=0.8, max_tokens=2000)
            raw_hooks = data.get("hooks") if isinstance(data, dict) and isinstance(data.get("hooks"), list) else []
            used: set[str] = set()
            seen_texts: set[str] = set()
            for idx, raw in enumerate(raw_hooks):
                normalized = _normalize_scored_hook(raw, idx, used)
                if not normalized:
                    continue
                low = normalized["hook"].lower()
                if low in seen_texts:
                    continue
                seen_texts.add(low)
                hooks.append(normalized)
                if len(hooks) >= 5:
                    break
        except Exception:
            hooks = []
            model, provider, tokens = "deterministic", "local", 0
    if len(hooks) < 5:
        have_formulas = {h["formula_id"] for h in hooks}
        fallbacks = _fallback_hooks(source, lang=lang)
        for fb in fallbacks:
            if fb["formula_id"] in have_formulas:
                continue
            if any(h["hook"].lower() == fb["hook"].lower() for h in hooks):
                continue
            hooks.append(fb)
            have_formulas.add(fb["formula_id"])
            if len(hooks) >= 5:
                break
    hooks = hooks[:5]
    hooks.sort(key=lambda h: (-int(h.get("score") or 0), -int(h.get("scroll_stop") or 0), -int(h.get("three_second_clarity") or 0)))
    return {
        "hooks": hooks,
        "channel_id": cid,
        "ban_list": memory.get("ban_list") or [],
        "channel_memory": memory,
        "model": model,
        "provider": provider,
        "tokens": tokens,
    }


_BOOKISH_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    (r"इसके\s+अतिरिक्त", "उसके ऊपर से"),
    (r"इसके\s+अलावा", "उसके ऊपर से"),
    (r"फलस्वरूप", "इसीलिए"),
    (r"परिणामस्वरूप", "इसीलिए"),
    (r"उपरोक्त", "ऊपर वाला"),
    (r"कृपया\s+ध्यान\s+दें", "ध्यान दो"),
    (r"ध्यान\s+दें", "ध्यान दो"),
    (r"महत्वपूर्ण\s+है\s+कि", "ज़रूरी है कि"),
    (r"अत्यंत", "बहुत"),
    (r"अत्यधिक", "बहुत"),
    (r"यद्यपि", "पर"),
    (r"तथापि", "फिर भी"),
    (r"चूंकि", "क्योंकि"),
    (r"अतः", "तो"),
    (r"इस\s+प्रकार", "इसी तरह"),
    (r"साथ\s+ही\s+साथ", "aur"),
    (r"के\s+संबंध\s+में", "के बारे में"),
    (r"के\s+माध्यम\s+से", "से"),
    (r"\bकृपया\b", ""),
    (r"\bin\s+order\s+to\b", "ताकि"),
    (r"\bdue\s+to\s+the\s+fact\s+that\b", "क्योंकि"),
    (r"\bit\s+is\s+important\s+to\s+note\s+that\b", "ध्यान दो,"),
    (r"\bin\s+today's\s+fast-paced\s+world\b", ""),
    (r"\bin\s+conclusion\b", ""),
    (r"\bfurthermore\b", "उसके ऊपर से"),
    (r"\bmoreover\b", "उसके ऊपर से"),
    (r"\bconsequently\b", "इसीलिए"),
    (r"\btherefore\b", "इसीलिए"),
    (r"\bthus\b", "तो"),
    (r"\badditionally\b", "और भी"),
    (r"\bnevertheless\b", "फिर भी"),
    (r"\bnonetheless\b", "फिर भी"),
    (r"\bsubsequently\b", "फिर"),
    (r"\bprior\s+to\b", "पहले"),
    (r"\ba\s+wide\s+range\s+of\b", "बहुत सारे"),
    (r"\butilize\b", "इस्तेमाल करो"),
    (r"\butilise\b", "इस्तेमाल करो"),
)

BOOKISH_PHRASES: tuple[str, ...] = (
    "इसके अतिरिक्त", "इसके अलावा", "फलस्वरूप", "परिणामस्वरूप", "उपरोक्त", "उक्त घटना",
    "यद्यपि", "तथापि", "चूंकि", "अतः", "कृपया ध्यान दें", "अत्यंत महत्वपूर्ण", "महत्वपूर्ण है कि",
    "इस प्रकार", "साथ ही साथ", "के संबंध में", "के माध्यम से", "ध्यान दें",
    "furthermore", "moreover", "consequently", "therefore", "nevertheless", "nonetheless",
    "in conclusion", "it is important to note", "in order to", "due to the fact that",
    "additionally", "subsequently", "prior to", "utilize", "utilise",
)

SLOP_PHRASES: tuple[str, ...] = _LOCAL_SLOP_PHRASES + (
    "little did he know",
    "little did she know",
    "little did they know",
    "you won't believe",
    "you wont believe",
    "what happened next",
    "shocked everyone",
    "in a shocking turn",
    "the tension was palpable",
    "tension was palpable",
    "heart racing",
    "heart was racing",
    "silence fell",
    "nobody expected",
    "as the sun set",
    "in a world where",
    "things took a dramatic turn",
)

THRILLER_FILLER = SLOP_PHRASES

_VAGUE_WORDS = (
    "something", "things", "stuff", "everything", "everyone", "everybody", "somewhere",
    "somehow", "various", "anything", "anyone", "secret cards", "magic trick",
    "कुछ भी", "सब कुछ",
)

_CONCRETE_WORDS = (
    "excel", "slack", "ppt", "email", "mail", "hr", "client", "salary", "appraisal",
    "deadline", "meeting", "boss", "office", "whatsapp", "screenshot", "timestamp",
    "file", "sheet", "calendar", "interview", "promotion", "laptop", "phone",
    "chai", "बॉस", "ऑफिस", "मीटिंग", "सैलरी", "मेल", "फाइल", "शीट", "प्रोमोशन",
)

_SPOKEN_MARKERS = (
    "yaar", "toh", "na", "sir", "matlab", "dekho", "suno", "actually", "wala", "wali",
    "bhai", "arre", "oye", "scene", "यार", "तो", "ना", "मतलब", "देखो", "सुनो", "सर",
)

_FORMAL_LONG_WORDS = {
    "consequently", "furthermore", "nevertheless", "nonetheless", "additionally",
    "subsequently", "important", "therefore", "organization", "organisation",
}

# --- Devanagari-first quality gates: Romanized Hindi detection, script styles, Series Law CTA ---

ROMANIZED_HINDI_STOPWORDS: frozenset[str] = frozenset({
    "nahi", "nahiin", "kya", "hisaab", "mein", "toh", "hai", "hain", "aur", "ka", "ki", "ke",
    "ko", "se", "ne", "naam", "mera", "meri", "mere", "tera", "teri", "us ka", "iska", "iski",
    "uska", "uski", "tum", "aap", "yeh", "ye", "woh", "vo", "yahan", "wahan", "yahi", "wahi",
    "kab", "kaise", "kaisa", "kaisi", "kyun", "kyu", "kyunki", "kyuki", "hoga", "hogi", "honge",
    "hua", "hui", "hue", "gaya", "gayi", "gaye", "aaya", "aayi", "aaye", "raha", "rahi", "rahe",
    "tha", "thi", "bahut", "bohot", "zyada", "bhi", "matlab", "dekho", "suno", "yaar", "arre",
    "bhai", "wala", "wali", "wale", "hota", "hoti", "hote", "kar", "karke", "kiya", "kiye",
    "diya", "liya", "lega", "legi", "dena", "lena", "chahiye", "sakta", "sakti", "sakte",
    "isiliye", "isliye", "phir", "fir", "abhi", "tab", "jab", "kabhi", "hamesha", "aksar",
    "thoda", "thodi", "pura", "puri", "purana", "purani", "naya", "nayi", "andar", "bahar",
    "upar", "neeche", "peeche", "aage", "pehle", "baad", "saath", "bina", "liye", "par",
    "lekin", "magar", "kyunki", "isliye", "usse", "isse", "unhe", "inhe", "hum", "humne",
    "maine", "tune", "usne", "isne", "kuch", "kuchh", "koi", "sab", "sabse", "kabhi",
    "kahan", "kidhar", "udhar", "idhar", "raat", "subah", "shaam", "aaj", "kal", "abhi",
})

_TOKEN_RE = re.compile(r"[a-z]+(?:'[a-z]+)?", flags=re.I)


def find_romanized_hindi_words(text: str) -> list[str]:
    """Return the distinct Romanized Hindi stopwords found in *text* (lowercased, in order)."""
    found: list[str] = []
    for tok in _TOKEN_RE.findall(str(text or "")):
        word = tok.lower()
        if word in ROMANIZED_HINDI_STOPWORDS and word not in found:
            found.append(word)
    return found


def contains_romanized_hindi(text: str) -> bool:
    return bool(find_romanized_hindi_words(text))


romanized_hindi_in_line = contains_romanized_hindi
detect_romanized_hindi = find_romanized_hindi_words

SCRIPT_STYLES: tuple[str, ...] = ("witty", "closed_loop", "open_loop", "dark_thriller")
SCRIPT_STYLE_LABELS: dict[str, str] = {
    "witty": "Witty",
    "closed_loop": "Closed Loop",
    "open_loop": "Open Loop",
    "dark_thriller": "Dark Thriller",
}

DEFAULT_SCRIPT_STYLE_BY_CHANNEL: dict[str, str] = {
    "chupchaap": "witty",
    "chitraverse": "dark_thriller",
    "deadlock": "dark_thriller",
    "clipper": "witty",
}

DEFAULT_CTA_TEMPLATE_BY_CHANNEL: dict[str, str] = {
    "chupchaap": "लॉ {next_num} के लिए फॉलो करो... चुपचाप!",
    "chitraverse": "Part {next_num} के लिए फॉलो करो!",
    "deadlock": "Part {next_num} के लिए फॉलो करो!",
    "clipper": "Part {next_num} के लिए फॉलो करो!",
}
DEFAULT_CTA_TEMPLATES = DEFAULT_CTA_TEMPLATE_BY_CHANNEL
DEFAULT_SCRIPT_STYLES = DEFAULT_SCRIPT_STYLE_BY_CHANNEL

_GENERIC_CTA_TEMPLATE = "Part {next_num} के लिए फॉलो करो!"

_SCRIPT_STYLE_ALIASES: dict[str, str] = {
    "closedloop": "closed_loop",
    "openloop": "open_loop",
    "darkthriller": "dark_thriller",
    "thriller": "dark_thriller",
    "dark": "dark_thriller",
}


def normalize_script_style(value: Any = None, channel_id: str | None = None) -> str:
    """Normalize a ``script_style`` value, falling back to the channel default."""
    cid = normalize_channel_id(channel_id) if channel_id else ""
    fallback = DEFAULT_SCRIPT_STYLE_BY_CHANNEL.get(cid, "witty")
    raw = str(value or "").strip().lower()
    if not raw:
        return fallback
    key = re.sub(r"[\s\-]+", "_", raw).strip("_")
    if key in SCRIPT_STYLES:
        return key
    squashed = re.sub(r"[^a-z]", "", key)
    if squashed in _SCRIPT_STYLE_ALIASES:
        return _SCRIPT_STYLE_ALIASES[squashed]
    if key in _SCRIPT_STYLE_ALIASES:
        return _SCRIPT_STYLE_ALIASES[key]
    return fallback


resolve_script_style = normalize_script_style


def default_script_style_for_channel(channel_id: str | None = None) -> str:
    return DEFAULT_SCRIPT_STYLE_BY_CHANNEL.get(normalize_channel_id(channel_id), "witty")


def default_cta_template_for_channel(channel_id: str | None = None) -> str:
    return DEFAULT_CTA_TEMPLATE_BY_CHANNEL.get(normalize_channel_id(channel_id), _GENERIC_CTA_TEMPLATE)


def resolve_cta_template(cta_template: Any = None, channel_id: str | None = None) -> str:
    custom = str(cta_template or "").strip()
    if custom:
        return custom
    return default_cta_template_for_channel(channel_id)


_EPISODE_NUMBER_RE = re.compile(
    r"(?:\b(?:law|day|ep|episode)\b|लॉ|एपिसोड|दिन)\s*#?\s*(\d{1,4})",
    flags=re.I,
)


def parse_episode_number(*texts: Any) -> int | None:
    """Extract the first ``Law N`` / ``Day N`` / ``Ep N`` (or लॉ/दिन/एपिसोड N) number from texts."""
    joined = " ".join(str(t or "") for t in texts)
    m = _EPISODE_NUMBER_RE.search(joined)
    if not m:
        return None
    try:
        num = int(m.group(1))
    except (TypeError, ValueError):
        return None
    return num if num > 0 else None


def extract_episode_number(*texts: Any) -> int | None:
    return parse_episode_number(*texts)


def resolve_series_cta(
    topic: str | None = None,
    title: str | None = None,
    cta_template: str | None = None,
    channel_id: str | None = None,
    *,
    extra_texts: list[Any] | tuple[Any, ...] | None = None,
) -> dict[str, Any]:
    """Resolve the Series Law anchor + CTA for an episode.

    Parses ``Law N`` / ``Day N`` / ``Ep N`` from the topic/title, resolves the
    channel/custom ``cta_template`` and substitutes ``{next_num} = N + 1``.
    """
    episode_number = parse_episode_number(topic, title, *(extra_texts or []))
    template = resolve_cta_template(cta_template, channel_id=channel_id)
    next_number = episode_number + 1 if episode_number is not None else None
    resolved = template.replace("{next_num}", str(next_number)) if next_number is not None else template
    return {
        "cta_template": template,
        "resolved_cta": resolved,
        "episode_number": episode_number,
        "episode_num": episode_number,
        "next_number": next_number,
        "next_num": next_number,
    }


resolve_cta = resolve_series_cta



def _script_lines(text: str) -> list[str]:
    return [ln.strip() for ln in str(text or "").replace("\r\n", "\n").splitlines() if ln.strip()]


def _find_phrases(text_lower: str, phrases: tuple[str, ...]) -> list[str]:
    found: list[str] = []
    for phrase in phrases:
        if phrase.lower() in text_lower and phrase not in found:
            found.append(phrase)
    return found


def _line_flag_reasons(line: str, seen_lower: set[str]) -> list[str]:
    reasons: list[str] = []
    low = line.replace("\u2019", "'").replace("\u2018", "'").lower()
    if _find_phrases(low, BOOKISH_PHRASES):
        reasons.append("bookishness")
    if find_romanized_hindi_words(line):
        reasons.append("romanized_hindi")
    if "\u2014" in line or "\u2013" in line or " -- " in line:
        reasons.append("ai_punctuation")
    if _find_phrases(low, SLOP_PHRASES):
        reasons.append("ai_punctuation")
    wc = _word_count(line)
    if wc > 20 or line.count(",") > 3:
        reasons.append("rhythm")
    vague_hits = sum(1 for w in _VAGUE_WORDS if w in low)
    concrete_hits = sum(1 for w in _CONCRETE_WORDS if w in low) + (1 if re.search(r"\d", line) else 0)
    if wc >= 6 and vague_hits > 0 and concrete_hits == 0:
        reasons.append("vague")
    cleaned = re.sub(r"^\[[^\]]+\]\s*|^[A-Za-z][\w ]{0,24}:\s*", "", line).strip().lower()
    if cleaned and cleaned in seen_lower:
        reasons.append("repetition")
    return reasons


def score_script_humanity(text: str) -> dict[str, Any]:
    original = str(text or "")
    lines = _script_lines(original)
    full_lower = original.replace("\u2019", "'").replace("\u2018", "'").lower()
    total_words = sum(_word_count(ln) for ln in lines)
    bookish_found = _find_phrases(full_lower, BOOKISH_PHRASES)
    bookish_count = sum(full_lower.count(p.lower()) for p in BOOKISH_PHRASES)
    spoken_hits = sum(full_lower.count(m) for m in _SPOKEN_MARKERS)
    formal_long = sum(1 for w in re.findall(r"\w+", full_lower) if w in _FORMAL_LONG_WORDS)
    bookish_score = 20.0 - min(13.0, bookish_count * 2.5) - min(3.0, formal_long * 0.7)
    if bookish_count == 0 and spoken_hits > 0:
        bookish_score = 20.0
    elif bookish_count == 0:
        bookish_score = 18.0
    bookish_score_i = _clamp_int(bookish_score, 0, 20)
    bookish_findings: list[str] = []
    if bookish_found:
        bookish_findings.append("Bookish/formal phrases found: " + ", ".join(bookish_found[:6]))
    romanized_found = find_romanized_hindi_words(original)
    romanized_count = sum(1 for tok in _TOKEN_RE.findall(original) if tok.lower() in ROMANIZED_HINDI_STOPWORDS)
    if romanized_count:
        bookish_score_i = _clamp_int(bookish_score_i - min(10.0, romanized_count * 0.8), 0, 20)
        bookish_findings.append(
            f"Romanized Hindi detected ({romanized_count} word(s): {', '.join(romanized_found[:8])}) — spoken Hindi must be written in Devanagari."
        )
    if spoken_hits:
        bookish_findings.append(f"Spoken Hinglish markers present ({spoken_hits}).")
    if not bookish_findings:
        bookish_findings.append("No textbook phrases detected.")

    em_dash_count = original.count("\u2014") + original.count("\u2013") + original.count(" -- ")
    slop_found = _find_phrases(full_lower, SLOP_PHRASES)
    slop_count = sum(full_lower.count(p.lower()) for p in SLOP_PHRASES)
    first_words = [re.sub(r"[^a-z]", "", ln.lower().split()[0]) if ln.split() else "" for ln in lines]
    repeated_starts = sum(1 for w, c in Counter(first_words).items() if w and c >= 3)
    slop_score = 20.0 - min(9.0, em_dash_count * 3.0) - min(8.0, slop_count * 2.0) - min(3.0, repeated_starts * 1.0)
    if em_dash_count == 0 and slop_count == 0:
        slop_score = 19.0 if repeated_starts == 0 else 18.0
    slop_score_i = _clamp_int(slop_score, 0, 20)
    slop_findings: list[str] = []
    if em_dash_count:
        slop_findings.append(f"Em-dash spam detected ({em_dash_count}).")
    if slop_found:
        slop_findings.append("AI slop / thriller filler: " + ", ".join(slop_found[:5]))
    if repeated_starts:
        slop_findings.append("Repetitive line starts / cadence.")
    if not slop_findings:
        slop_findings.append("No em-dash spam or AI cliches detected.")

    if lines:
        rhythm_penalty = 0.0
        for ln in lines:
            wc = _word_count(ln)
            if wc > 24:
                rhythm_penalty += 3.0 + min(6.0, (wc - 24) * 0.35)
            elif wc > 18:
                rhythm_penalty += 1.5 + (wc - 18) * 0.2
            if ln.count(",") > 3:
                rhythm_penalty += 1.0
        avg_words = total_words / max(1, len(lines))
        if avg_words < 3:
            rhythm_penalty += 2.0
        rhythm_score_i = _clamp_int(20.0 - min(14.0, rhythm_penalty), 0, 20)
        if rhythm_penalty == 0 and lines:
            rhythm_score_i = 19 if all(4 <= _word_count(ln) <= 17 for ln in lines) else 18
    else:
        rhythm_score_i = 0
    rhythm_findings = []
    long_lines = [ln for ln in lines if _word_count(ln) > 20]
    if long_lines:
        rhythm_findings.append(f"{len(long_lines)} run-on line(s) over 20 words.")
    if not rhythm_findings:
        rhythm_findings.append("Lines are short and breathable for speech.")

    concrete_hits = sum(len(re.findall(r"\d+", original)) for _ in [0]) + sum(full_lower.count(w) for w in _CONCRETE_WORDS)
    digit_hits = len(re.findall(r"\d+", original))
    money_time_hits = len(re.findall(r"(₹|\b(lakh|crore|pm|am)\b|\b\d{1,2}(:\d{2})?\s*(pm|am)?\b)", full_lower))
    vague_hits = sum(full_lower.count(w) for w in _VAGUE_WORDS)
    concrete_score = 7.0 + min(11.0, concrete_hits * 1.1) + min(2.0, money_time_hits * 0.5) - min(8.0, vague_hits * 1.6)
    if total_words and concrete_hits / max(1, total_words) * 100 >= 12 and vague_hits <= 1:
        concrete_score = max(concrete_score, 18.0)
    concrete_score_i = _clamp_int(concrete_score, 0, 20)
    concrete_findings: list[str] = []
    if concrete_hits:
        concrete_findings.append(f"Concrete specifics found ({concrete_hits} hits, {digit_hits} numbers).")
    if vague_hits:
        concrete_findings.append(f"Vague filler detected ({vague_hits} hits).")
    if not concrete_findings:
        concrete_findings.append("Add sharp numbers, names, or real actions for specificity.")

    retention_score = 9.0
    retention_findings: list[str] = []
    if lines:
        first = lines[0]
        first_wc = _word_count(first)
        first_concrete = bool(re.search(r"\d", first)) or any(w in first.lower() for w in _CONCRETE_WORDS)
        if first_wc <= 15 and ("?" in first or "!" in first or first_concrete or any(w in first.lower() for w in _SHOCK_WORDS)):
            retention_score += 4.0
            retention_findings.append("Opening earns the next beat.")
        elif first_wc <= 15:
            retention_score += 2.0
        last = lines[-1].lower()
        payoff_words = ("law", "matlab", "isiliye", "toh", "jeeta", "trap", "sach", "reveal", "payoff", "इसलिए", "मतलब", "तो", "सच")
        if any(w in last for w in payoff_words):
            retention_score += 2.0
            retention_findings.append("Final line lands a payoff.")
        middle = lines[1:-1] if len(lines) > 2 else []
        sag = sum(1 for ln in middle if _word_count(ln) > 20 or sum(1 for w in _VAGUE_WORDS if w in ln.lower()) >= 1)
        retention_score -= min(6.0, sag * 2.0)
        if sag:
            retention_findings.append(f"Mid-video sag risk in {sag} middle line(s).")
        cleaned_lines = [re.sub(r"^\[[^\]]+\]\s*|^[A-Za-z][\w ]{0,24}:\s*", "", ln).strip().lower() for ln in lines]
        dupes = len(cleaned_lines) - len(set(cleaned_lines))
        if dupes:
            retention_score -= min(4.0, dupes * 2.0)
            retention_findings.append("Repeated line(s) stall flow.")
        if len(lines) >= 5 and any(("?" in ln or "!" in ln) for ln in lines):
            retention_score += 2.0
    else:
        retention_findings.append("No lines to score.")
    retention_score_i = _clamp_int(retention_score, 0, 20)
    if not retention_findings:
        retention_findings.append("Beat flow is steady.")

    checks = [
        {"id": "bookishness", "key": "bookishness", "name": "Bookishness / Spoken Hinglish", "label": "Bookishness / Spoken Hinglish", "score": bookish_score_i, "max_score": 20, "findings": bookish_findings},
        {"id": "ai_punctuation_slop", "key": "ai_punctuation_slop", "name": "AI Punctuation & Slop Tells", "label": "AI Punctuation & Slop Tells", "score": slop_score_i, "max_score": 20, "findings": slop_findings},
        {"id": "sentence_punch_rhythm", "key": "sentence_punch_rhythm", "name": "Sentence Punch & Rhythm", "label": "Sentence Punch & Rhythm", "score": rhythm_score_i, "max_score": 20, "findings": rhythm_findings},
        {"id": "concrete_specifics", "key": "concrete_specifics", "name": "Concrete Specifics", "label": "Concrete Specifics", "score": concrete_score_i, "max_score": 20, "findings": concrete_findings},
        {"id": "retention_flow", "key": "retention_flow", "name": "Retention Flow", "label": "Retention Flow", "score": retention_score_i, "max_score": 20, "findings": retention_findings},
    ]
    total_score = sum(int(c["score"]) for c in checks)
    flagged_lines: list[str] = []
    flagged_details: list[dict[str, Any]] = []
    seen_lower: set[str] = set()
    for idx, ln in enumerate(lines):
        reasons = _line_flag_reasons(ln, seen_lower)
        cleaned_key = re.sub(r"^\[[^\]]+\]\s*|^[A-Za-z][\w ]{0,24}:\s*", "", ln).strip().lower()
        if cleaned_key:
            seen_lower.add(cleaned_key)
        if reasons:
            flagged_lines.append(ln)
            flagged_details.append({"line_index": idx, "index": idx, "line": idx + 1, "text": ln, "issues": reasons, "checks": reasons})
    return {
        "score": total_score,
        "checks": checks,
        "flagged_lines": flagged_lines,
        "flagged_details": flagged_details,
        "line_count": len(lines),
        "word_count": total_words,
        "romanized_hindi_words": romanized_found,
    }


score_humanize = score_script_humanity
humanize_score = score_script_humanity


def _split_run_on(body: str, max_words: int = 18) -> list[str]:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?।])\s+", body) if s.strip()]
    chunks: list[str] = []
    conjunctions = {"aur", "lekin", "par", "phir", "kyunki", "because", "and", "but"}
    for sent in sentences:
        cur = sent
        while _word_count(cur) > max_words:
            words = cur.split()
            candidates: list[int] = []
            for idx in range(8, max(8, len(words) - 4)):
                token = words[idx].strip(",.").lower()
                if token in conjunctions or words[idx - 1].endswith(","):
                    candidates.append(idx)
            split_at: int | None = None
            within = [c for c in candidates if c <= max_words]
            if within:
                split_at = max(within)
            elif candidates:
                split_at = min(candidates)
            else:
                split_at = min(max_words, len(words) - 5)
            head = " ".join(words[:split_at]).strip(" ,")
            tail = " ".join(words[split_at:]).strip(" ,")
            tail = re.sub(r"^(aur|lekin|par|phir|and|but|kyunki|because)\b\s*", "", tail, flags=re.I).strip(" ,")
            if not tail:
                break
            if head and head[-1] not in ".!?।":
                head += "."
            chunks.append(head)
            cur = tail
        chunks.append(cur)
    return [c.strip() for c in chunks if c.strip()]


_SPEAKER_PREFIX_RE = re.compile(r"^(\[[^\]]+\]\s*|[A-Za-z][A-Za-z0-9_ ]{0,24}:\s*)")


def humanize_text(text: str) -> str:
    out_lines: list[str] = []
    for raw_line in str(text or "").replace("\r\n", "\n").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        prefix = ""
        body = line
        m = _SPEAKER_PREFIX_RE.match(line)
        if m and (line[:1] == "[" or ":" in m.group(1)):
            candidate_word = m.group(1).strip().strip("[]:").lower()
            if line[:1] == "[" or candidate_word in {"narrator", "boss", "bunty", "coworker", "rahul", "rohan", "viraj", "kabir", "manager", "colleague", "character"} or len(candidate_word.split()) <= 2:
                prefix = m.group(1).strip()
                if not prefix.endswith(":") and not prefix.endswith("]"):
                    prefix = prefix + ":"
                elif prefix.endswith("]"):
                    prefix = prefix + " "
                else:
                    prefix = prefix + " "
                body = line[m.end():].strip()
        cleaned = body.replace("\u2019", "'").replace("\u2018", "'").replace("\u2014", ", ").replace("\u2013", ", ").replace(" -- ", ", ")
        for pattern, replacement in _BOOKISH_REPLACEMENTS:
            cleaned = re.sub(pattern, replacement, cleaned, flags=re.I)
        for phrase in SLOP_PHRASES:
            cleaned = re.sub(r"\b" + re.escape(phrase) + r"\b", "", cleaned, flags=re.I)
        cleaned = re.sub(r"\b(somehow|somewhere|various)\b,?\s*", "", cleaned, flags=re.I)
        cleaned = re.sub(r"\s+([,.!?])", r"\1", cleaned)
        cleaned = re.sub(r",\s*,+", ", ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,")
        if not cleaned:
            continue
        chunks = _split_run_on(cleaned) if _word_count(cleaned) > 18 or cleaned.count(",") > 3 else [cleaned]
        for ci, chunk in enumerate(chunks):
            chunk = re.sub(r"\s+", " ", chunk).strip(" ,")
            if not chunk:
                continue
            out_lines.append(f"{prefix}{chunk}" if ci == 0 and prefix else chunk)
    return "\n".join(out_lines)


humanize_script_text = humanize_text


def humanize_script(text: str, channel_id: str | None = None, lang: str = "hinglish") -> dict[str, Any]:
    source = str(text or "")
    if not source.strip():
        raise ValueError("Provide a draft script to humanize.")
    scored = score_script_humanity(source)
    humanized = humanize_text(source)
    return {
        "score": scored["score"],
        "checks": scored["checks"],
        "flagged_lines": scored["flagged_lines"],
        "flagged_details": scored["flagged_details"],
        "humanized_script": humanized,
        "romanized_hindi_words": scored.get("romanized_hindi_words") or [],
        "channel_id": normalize_channel_id(channel_id or ACTIVE_CHANNEL_CTX.get()),
        "lang": lang,
        "line_count": scored["line_count"],
        "word_count": scored["word_count"],
    }


analyze_humanize = humanize_script
