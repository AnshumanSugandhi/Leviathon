"""Layer 02 Devanagari TTS export helper.

Builds a clean Google AI Studio / ElevenLabs-ready export directly from a
job's saved storyboard: standalone numbers and percentages are spoken as
Hindi words, brackets/markdown/stage notes are stripped, and any lines that
still contain Romanized Hindi are flagged.
"""
from __future__ import annotations

import re
from typing import Any

from ..core.jobs import normalize_channel_id
from .script_quality import (
    find_romanized_hindi_words,
    normalize_script_style,
    resolve_series_cta,
)

__all__ = [
    "build_tts_export",
    "build_tts_script",
    "export_tts_script",
    "get_tts_export",
    "build_devanagari_tts_export",
    "build_style_prompt",
    "clean_tts_line",
    "normalize_numbers_to_hindi_words",
    "normalize_number_words",
    "number_to_hindi_words",
    "find_romanized_hindi_words",
]

_HINDI_ONES: tuple[str, ...] = (
    "शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ",
    "दस", "ग्यारह", "बारह", "तेरह", "चौदह", "पंद्रह", "सोलह", "सत्रह", "अठारह", "उन्नीस",
    "बीस", "इक्कीस", "बाईस", "तेईस", "चौबीस", "पच्चीस", "छब्बीस", "सत्ताईस", "अट्ठाइस", "उनतीस",
    "तीस", "इकतीस", "बत्तीस", "तैंतीस", "चौंतीस", "पैंतीस", "छत्तीस", "सैंतीस", "अड़तीस", "उनचालीस",
    "चालीस", "इकतालीस", "बयालीस", "तैंतालीस", "चौवालीस", "पैंतालीस", "छियालीस", "सैंतालीस", "अड़तालीस", "उनचास",
    "पचास", "इक्यावन", "बावन", "तिरपन", "चौवन", "पचपन", "छप्पन", "सत्तावन", "अठावन", "उनसठ",
    "साठ", "इकसठ", "बासठ", "तिरेसठ", "चौंसठ", "पैंसठ", "छियासठ", "सड़सठ", "अड़सठ", "उनहत्तर",
    "सत्तर", "इकहत्तर", "बहत्तर", "तिहत्तर", "चौहत्तर", "पचहत्तर", "छिहत्तर", "सतहत्तर", "अठहत्तर", "उनासी",
    "अस्सी", "इक्यासी", "बयासी", "तिरासी", "चौरासी", "पचासी", "छियासी", "सत्तासी", "अठासी", "नवासी",
    "नब्बे", "इक्यानवे", "बानवे", "तिरानवे", "चौरानवे", "पचानवे", "छियानवे", "सत्तानवे", "अठानवे", "निन्यानवे",
)

_SCALES: tuple[tuple[int, str], ...] = (
    (10**11, "खरब"),
    (10**9, "अरब"),
    (10**7, "करोड़"),
    (10**5, "लाख"),
    (10**3, "हज़ार"),
)

_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_NUM = r"\d[\d,]*(?:\.\d+)?"


def _under_100(n: int) -> str:
    return _HINDI_ONES[n]


def _under_1000(n: int) -> str:
    if n < 100:
        return _under_100(n)
    hundreds, rem = divmod(n, 100)
    head = _HINDI_ONES[hundreds] + " सौ" if hundreds > 1 else "सौ"
    return f"{head} {_under_100(rem)}" if rem else head


def _indian_words(n: int) -> str:
    if n < 0:
        return "माइनस " + _indian_words(-n)
    if n < 1000:
        return _under_1000(n)
    for scale, label in _SCALES:
        if n >= scale:
            high, rem = divmod(n, scale)
            head = f"{_under_1000(high)} {label}" if high >= 100 else f"{_under_100(high)} {label}"
            return f"{head} {_indian_words(rem)}" if rem else head
    return _under_1000(n)


def number_to_hindi_words(value: Any) -> str:
    """Convert an integer (or integer string with commas) to spoken Hindi words (Indian system)."""
    if isinstance(value, str):
        cleaned = value.translate(_DEV_DIGITS).replace(",", "").strip()
        try:
            value = int(cleaned)
        except ValueError:
            return value
    return _indian_words(int(value))


def _decimal_to_hindi(num_str: str) -> str:
    cleaned = num_str.translate(_DEV_DIGITS).replace(",", "")
    if "." not in cleaned:
        return _indian_words(int(cleaned))
    whole, frac = cleaned.split(".", 1)
    whole_words = _indian_words(int(whole)) if whole.strip() not in ("", "-") else "शून्य"
    if not frac:
        return whole_words
    frac_words = " ".join(_HINDI_ONES[int(ch)] for ch in frac)
    if whole.lstrip().startswith("-"):
        whole_words = "माइनस " + whole_words
    return f"{whole_words} दशमलव {frac_words}"


def normalize_numbers_to_hindi_words(text: str) -> str:
    """Normalize standalone numbers/percentages/times in *text* to spoken Hindi/Hinglish words."""
    out = str(text or "").translate(_DEV_DIGITS)
    placeholders: dict[str, str] = {}

    def _stash(words: str) -> str:
        key = "\ue000" + chr(0xE100 + len(placeholders)) + "\ue001"
        placeholders[key] = words
        return key

    def _time_repl(m: re.Match[str]) -> str:
        hour = int(m.group(1))
        minute = int(m.group(2))
        if hour == 0:
            hour12 = 12
        elif hour > 12:
            hour12 = hour - 12
        else:
            hour12 = hour
        base = _indian_words(hour12)
        if minute:
            return _stash(f"{base} बजकर {_indian_words(minute)} मिनट")
        return _stash(f"{base} बजे")

    out = re.sub(r"\b(\d{1,2}):([0-5]\d)\s*(?:बजे|am|pm|AM|PM)?\b", _time_repl, out)
    out = re.sub(rf"\b({_NUM})\s*[-–]\s*({_NUM})(?![\d,])", lambda m: f"{_decimal_to_hindi(m.group(1))} से {_decimal_to_hindi(m.group(2))}", out)
    out = re.sub(rf"\b({_NUM})\s*(?:%|प्रतिशत|percent\b)", lambda m: f"{_decimal_to_hindi(m.group(1))} परसेंट", out, flags=re.I)
    out = re.sub(rf"₹\s*({_NUM})", lambda m: f"{_decimal_to_hindi(m.group(1))} रुपये", out)
    out = re.sub(rf"\b({_NUM})\b", lambda m: _decimal_to_hindi(m.group(1)), out)
    for key, words in placeholders.items():
        out = out.replace(key, words)
    out = out.replace("\ue000", " ").replace("\ue001", " ")
    return re.sub(r"\s+", " ", out).strip()


normalize_number_words = normalize_numbers_to_hindi_words

_SPEAKER_PREFIX_RE = re.compile(
    r"^(?:\[[^\]]+\]\s*|[A-Za-z][A-Za-z0-9_ .'-]{0,24}:\s*|[\u0900-\u097f][\u0900-\u097f .]{0,24}:\s*)"
)


def clean_tts_line(text: Any) -> str:
    """Strip brackets/markdown/stage notes and speaker tags; normalize numbers to Hindi words."""
    out = str(text or "")
    out = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", out)
    out = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", out)
    out = out.replace("`", " ")
    out = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", out)
    out = re.sub(r"(?m)^\s*>\s?", "", out)
    out = re.sub(r"\[[^\]]*\]", " ", out)
    out = re.sub(r"\([^()]*\)", " ", out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"\1", out)
    out = re.sub(r"__([^_]+)__", r"\1", out)
    out = re.sub(r"\*([^*]+)\*", r"\1", out)
    for _ in range(2):
        stripped = _SPEAKER_PREFIX_RE.sub("", out.strip(), count=1)
        if stripped == out.strip():
            break
        out = stripped
    out = out.replace("\u2014", ", ").replace("\u2013", ", ").replace(" -- ", ", ")
    out = out.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    out = re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F]", "", out)
    out = re.sub(r"\.\.\.+", ", ", out)
    out = normalize_numbers_to_hindi_words(out)
    out = re.sub(r"\s+([,.!?।])", r"\1", out)
    out = re.sub(r",\s*,+", ", ", out)
    out = re.sub(r"\s+", " ", out).strip(" ,\"'")
    if len(out) >= 2 and out[0] == out[-1] and out[0] in ('"', "'"):
        out = out[1:-1].strip()
    return out.strip(" ,")


_SPEAKER_DESCRIPTIONS: dict[str, str] = {
    "narrator": "calm, measured narrator voice",
    "rahul": "calm, measured narrator voice",
    "viraj": "calm, measured narrator voice",
    "kabir": "calm, measured narrator voice",
    "bunty": "young, energetic, witty deadpan voice",
    "boss": "stern, deep, authoritative boss voice",
    "manager": "stern, deep, authoritative boss voice",
    "coworker": "casual, expressive coworker voice",
    "colleague": "casual, expressive coworker voice",
    "female": "clear female voice",
}

_STYLE_PERFORMANCE: dict[str, str] = {
    "witty": (
        "Performance: witty and deadpan — ice-calm deadpan setups landing into short punchy comebacks, "
        "dry comic timing, a brief beat of silence before every punchline, never over-excited or melodramatic."
    ),
    "closed_loop": (
        "Performance: steady build toward a callback payoff — mirror the opening beat's object, phrase and energy in the final line "
        "so the loop closes audibly; pause briefly before the callback and land it with satisfied finality."
    ),
    "open_loop": (
        "Performance: curious, suspenseful delivery built around an unresolved question — end on that specific unresolved question with a longer pause "
        "and let it hang as an open-loop cliffhanger; never sound resolved."
    ),
    "dark_thriller": (
        "Performance: dark thriller — low, ominous, tense delivery, slow pacing, long pauses between lines, near-whisper on threats and the final twist; "
        "cold, unsettling ending with no warmth or comedy."
    ),
}


def build_style_prompt(script_style: str | None = None, speakers: list[Any] | None = None, channel_id: str | None = None) -> str:
    """Auto-generate a Google AI Studio voice/pacing/pause style prompt for this script."""
    style = normalize_script_style(script_style, channel_id=channel_id)
    lines = [
        "Google AI Studio TTS style prompt: read the Devanagari Hinglish script below aloud in a natural, conversational Hindi delivery.",
        "Language: spoken Hindi strictly in Devanagari script (नहीं, क्या, हिसाब, में, तो); keep natural English words (Excel, client, deadline, salary) in Latin script. Never Romanize Hindi words.",
        _STYLE_PERFORMANCE.get(style, _STYLE_PERFORMANCE["witty"]),
    ]
    voice_bits: list[str] = []
    for sp in speakers or []:
        if isinstance(sp, dict):
            name = str(sp.get("name") or sp.get("speaker") or "").strip()
            sid = str(sp.get("id") or sp.get("speaker") or "").strip().lower()
        else:
            name = str(sp or "").strip()
            sid = name.lower()
        if not name:
            continue
        desc = _SPEAKER_DESCRIPTIONS.get(sid) or _SPEAKER_DESCRIPTIONS.get(name.lower()) or "distinct natural Hindi voice"
        voice_bits.append(f"{name} — {desc}")
    if voice_bits:
        lines.append("Voices: " + "; ".join(dict.fromkeys(voice_bits)) + ".")
    lines.append(
        "Pacing & pauses: crystal-clear diction, pause about 300ms between lines and about 600ms before punchlines/payoffs; "
        "speak only the script words — no added words, no stage directions, no spelling out of symbols."
    )
    return "\n".join(lines)


def _scene_text(scene: Any) -> tuple[str, str]:
    if isinstance(scene, str):
        return scene, "narrator"
    if not isinstance(scene, dict):
        return "", "narrator"
    text = ""
    for key in ("voiceover", "text", "dialogue", "line", "script", "spoken"):
        val = scene.get(key)
        if val is not None and str(val).strip():
            text = str(val)
            break
    speaker = str(scene.get("speaker") or scene.get("speaker_id") or "narrator").strip() or "narrator"
    return text, speaker


def _display_speaker(scene: Any, speaker_id: str, cast_by_id: dict[str, dict[str, Any]], speaker_names: dict[str, Any]) -> str:
    if isinstance(scene, dict):
        for key in ("speaker_name", "name", "character_name"):
            val = str(scene.get(key) or "").strip()
            if val:
                return val
    sid = str(speaker_id or "narrator").strip().lower()
    cast_entry = cast_by_id.get(sid)
    if cast_entry and str(cast_entry.get("name") or "").strip():
        return str(cast_entry["name"]).strip()
    named = speaker_names.get(sid) if isinstance(speaker_names, dict) else None
    if named and str(named).strip():
        return str(named).strip()
    return {
        "narrator": "Narrator",
        "bunty": "Bunty",
        "boss": "Boss",
        "manager": "Boss",
        "coworker": "Coworker",
        "colleague": "Coworker",
        "female": "Female",
    }.get(sid, sid.replace("_", " ").title() or "Narrator")


def build_tts_export(
    script_or_scenes: Any = None,
    *,
    script: Any = None,
    scenes: list[Any] | None = None,
    script_style: str | None = None,
    channel_id: str | None = None,
    cta_template: str | None = None,
    job_id: str | None = None,
) -> dict[str, Any]:
    """Build the Devanagari TTS export from a storyboard dict or a scenes list.

    Returns ``single_speaker_text`` (no speaker tags), ``multi_speaker_text``
    (``SpeakerName: <line>`` blocks), a ``style_prompt`` tailored to the job's
    ``script_style``/speakers, and ``romanized_warnings`` lines.
    """
    data = script if script is not None else script_or_scenes
    script_dict: dict[str, Any] = {}
    cast_list: list[Any] = []
    speaker_names: dict[str, Any] = {}
    scene_list: list[Any] = []
    if isinstance(data, dict):
        script_dict = data
        scene_list = list(data.get("scenes") or [])
        cast_list = list(data.get("cast") or [])
        if isinstance(data.get("speaker_names"), dict):
            speaker_names = dict(data["speaker_names"])
    elif isinstance(data, list):
        scene_list = list(data)
    if scenes is not None:
        scene_list = list(scenes)

    cid = normalize_channel_id(channel_id or script_dict.get("channel_id") or script_dict.get("channel_hint"))
    style = normalize_script_style(script_style or script_dict.get("script_style"), channel_id=cid)
    cta_info = resolve_series_cta(
        str(script_dict.get("topic") or ""),
        str(script_dict.get("title") or ""),
        cta_template or script_dict.get("cta_template"),
        channel_id=cid,
    )

    cast_by_id: dict[str, dict[str, Any]] = {}
    for entry in cast_list:
        if isinstance(entry, dict) and entry.get("id"):
            cast_by_id[str(entry["id"]).strip().lower()] = entry

    lines: list[dict[str, Any]] = []
    romanized_warnings: list[str] = []
    speakers: list[dict[str, str]] = []
    for idx, scene in enumerate(scene_list):
        raw_text, speaker_id = _scene_text(scene)
        cleaned = clean_tts_line(raw_text)
        if not cleaned:
            continue
        display = _display_speaker(scene, speaker_id, cast_by_id, speaker_names)
        roman_words = find_romanized_hindi_words(cleaned)
        if roman_words:
            romanized_warnings.append(cleaned)
        entry = {
            "index": idx,
            "scene_index": idx,
            "speaker": str(speaker_id).strip().lower(),
            "speaker_name": display,
            "text": cleaned,
            "romanized_words": roman_words,
        }
        lines.append(entry)
        if not any(s["name"] == display for s in speakers):
            speakers.append({"id": entry["speaker"], "name": display})

    single_speaker_text = "\n".join(ln["text"] for ln in lines)
    multi_speaker_text = "\n".join(f"{ln['speaker_name']}: {ln['text']}" for ln in lines)

    return {
        "job_id": str(job_id or script_dict.get("job_id") or script_dict.get("id") or ""),
        "channel_id": cid,
        "title": str(script_dict.get("title") or ""),
        "script_style": style,
        "cta_template": cta_info["cta_template"],
        "resolved_cta": cta_info["resolved_cta"],
        "episode_number": cta_info["episode_number"],
        "next_number": cta_info["next_number"],
        "scene_count": len(scene_list),
        "speakers": speakers,
        "single_speaker_text": single_speaker_text,
        "multi_speaker_text": multi_speaker_text,
        "style_prompt": build_style_prompt(style, speakers=speakers, channel_id=cid),
        "romanized_warnings": romanized_warnings,
        "lines": lines,
    }


build_tts_script = build_tts_export
export_tts_script = build_tts_export
get_tts_export = build_tts_export
build_devanagari_tts_export = build_tts_export
