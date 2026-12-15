"""Layer 02 on-demand Devanagari TTS export.

Layer 01 storyboards are Romanized Hinglish. This helper converts those saved
lines into Devanagari Hindi + natural English words strictly for copy-pasting
into Google AI Studio / ElevenLabs — it never mutates the saved storyboard or
the on-screen Romanized Hinglish subtitles. Conversion uses the project LLM
provider with a deterministic word-map fallback, and the result can be cached
in the job folder keyed by a hash of the storyboard lines.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from ..core.jobs import normalize_channel_id
from ..core.llm import call_json_llm
from .script_quality import (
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
    "convert_hinglish_to_devanagari",
    "deterministic_convert_line",
    "normalize_numbers_to_hindi_words",
    "normalize_number_words",
    "number_to_hindi_words",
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


def _strip_tts_line(text: Any) -> str:
    """Strip brackets/markdown/stage notes and speaker tags (no conversion yet)."""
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
    out = re.sub(r"\s+", " ", out).strip()
    if len(out) >= 2 and out[0] == out[-1] and out[0] in ('"', "'"):
        out = out[1:-1].strip()
    return out.strip(" ,")


def _tidy_line(out: str) -> str:
    out = re.sub(r"\s+([,.!?।])", r"\1", out)
    out = re.sub(r",\s*,+", ", ", out)
    out = re.sub(r"\s+", " ", out).strip(" ,\"'")
    if len(out) >= 2 and out[0] == out[-1] and out[0] in ('"', "'"):
        out = out[1:-1].strip()
    return out.strip(" ,")


def clean_tts_line(text: Any) -> str:
    """Strip brackets/markdown/stage notes and speaker tags; normalize numbers to Hindi words."""
    return _tidy_line(normalize_numbers_to_hindi_words(_strip_tts_line(text)))


# --- Hinglish (Romanized) -> Devanagari conversion (Layer 02 only; never mutates Layer 01) ---

_KEEP_LATIN_WORDS: frozenset[str] = frozenset({
    "ai", "hr", "salary", "offer", "control", "message", "excel", "email", "internet",
    "online", "app", "apps", "laptop", "computer", "software", "website", "deadline",
    "promotion", "credit", "budget", "target", "project", "designation", "increment",
    "startup", "brand", "product", "marketing", "sales", "team", "staff",
})

_ROMAN_TO_DEVANAGARI: dict[str, str] = {
    "main": "मैं", "mujhe": "मुझे", "mera": "मेरा", "meri": "मेरी", "mere": "मेरे",
    "tum": "तुम", "tumhe": "तुम्हें", "tumhara": "तुम्हारा", "tumhari": "तुम्हारी",
    "aap": "आप", "aapko": "आपको", "aapka": "आपका", "aapki": "आपकी",
    "yeh": "यह", "ye": "यह", "woh": "वह", "vo": "वह", "isko": "इसको", "usko": "उसको",
    "iska": "इसका", "iski": "इसकी", "uska": "उसका", "uski": "उसकी", "unka": "उनका", "unki": "उनकी",
    "hum": "हम", "humein": "हमें", "humne": "हमने", "maine": "मैंने", "tune": "तूने",
    "usne": "उसने", "isne": "इसने", "unhe": "उन्हें", "inhe": "इन्हें", "usse": "उससे", "isse": "इससे",
    "koi": "कोई", "koi": "कोई", "kuch": "कुछ", "kuchh": "कुछ", "sab": "सब", "sabse": "सबसे",
    "kaun": "कौन", "kya": "क्या", "kyun": "क्यों", "kyu": "क्यों", "kyunki": "क्योंकि", "kyuki": "क्योंकि",
    "kab": "कब", "kahan": "कहाँ", "kaise": "कैसे", "kaisa": "कैसा", "kaisi": "कैसी", "kidhar": "किधर",
    "yahan": "यहाँ", "wahan": "वहाँ", "yahi": "यही", "wahi": "वही", "idhar": "इधर", "udhar": "उधर",
    "ne": "ने", "ka": "का", "ki": "की", "ke": "के", "ko": "को", "se": "से", "mein": "में",
    "par": "पर", "pe": "पे", "tak": "तक", "aur": "और", "ya": "या", "lekin": "लेकिन", "magar": "मगर",
    "toh": "तो", "to": "तो", "bhi": "भी", "hi": "ही", "bina": "बिना", "liye": "लिए",
    "saath": "साथ", "baad": "बाद", "pehle": "पहले", "andar": "अंदर", "bahar": "बाहर",
    "upar": "ऊपर", "neeche": "नीचे", "peeche": "पीछे", "aage": "आगे", "peeche": "पीछे",
    "hai": "है", "hain": "हैं", "hoon": "हूँ", "ho": "हो", "tha": "था", "thi": "थी", "the": "थे",
    "hoga": "होगा", "hogi": "होगी", "honge": "होंगे", "hua": "हुआ", "hui": "हुई", "hue": "हुए",
    "gaya": "गया", "gayi": "गई", "gaye": "गए", "aaya": "आया", "aayi": "आई", "aaye": "आए",
    "raha": "रहा", "rahi": "रही", "rahe": "रहे", "kar": "कर", "karke": "करके",
    "karta": "करता", "karti": "करती", "karte": "करते", "kiya": "किया", "kiye": "किए",
    "diya": "दिया", "diyi": "दी", "liya": "लिया", "lega": "लेगा", "legi": "लेगी",
    "bola": "बोला", "boli": "बोली", "bole": "बोले", "kaha": "कहा", "suna": "सुना",
    "dekha": "देखा", "dekho": "देखो", "suno": "सुनो", "samajh": "समझ", "samjha": "समझा",
    "jaana": "जाना", "jaanta": "जानता", "jaanti": "जानती", "jaante": "जानते",
    "lagta": "लगता", "lagti": "लगती", "banta": "बनता", "banti": "बनती",
    "hota": "होता", "hoti": "होती", "hote": "होते", "sakta": "सकता", "sakti": "सकती", "sakte": "सकते",
    "chahiye": "चाहिए", "nahi": "नहीं", "nahin": "नहीं", "mat": "मत",
    "kabhi": "कभी", "hamesha": "हमेशा", "aksar": "अक्सर", "abhi": "अभी", "ab": "अब",
    "tab": "तब", "jab": "जब", "phir": "फिर", "fir": "फिर", "isliye": "इसलिए", "isiliye": "इसीलिए",
    "taaki": "ताकि", "matlab": "मतलब", "hisaab": "हिसाब", "achanak": "अचानक",
    "galti": "गलती", "galat": "गलत", "sahi": "सही", "theek": "ठीक", "achha": "अच्छा", "accha": "अच्छा",
    "bura": "बुरा", "bada": "बड़ा", "chota": "छोटा", "naya": "नया", "nayi": "नई",
    "purana": "पुराना", "purani": "पुरानी", "pura": "पूरा", "puri": "पूरी", "aadha": "आधा",
    "zyada": "ज़्यादा", "bahut": "बहुत", "bohot": "बहुत", "thoda": "थोड़ा", "thodi": "थोड़ी",
    "jaldi": "जल्दी", "dheere": "धीरे", "aaj": "आज", "kal": "कल", "subah": "सुबह", "shaam": "शाम",
    "raat": "रात", "din": "दिन", "monday": "सोमवार", "tuesday": "मंगलवार", "wednesday": "बुधवार",
    "thursday": "गुरुवार", "friday": "शुक्रवार", "saturday": "शनिवार", "sunday": "रविवार",
    "boss": "बॉस", "sir": "सर", "madam": "मैडम", "yaar": "यार", "bhai": "भाई", "behen": "बहन",
    "dost": "दोस्त", "log": "लोग", "aadmi": "आदमी", "aurat": "औरत", "baccha": "बच्चा",
    "manager": "मैनेजर", "client": "क्लाइंट", "meeting": "मीटिंग", "office": "ऑफिस",
    "file": "फाइल", "sheet": "शीट", "report": "रिपोर्ट", "call": "कॉल", "phone": "फोन",
    "video": "वीडियो", "photo": "फोटो", "hike": "हाइक",
    "bunty": "बंटी", "rahul": "राहुल", "rohan": "रोहन", "kabir": "कबीर", "viraj": "विराज",
    "khada": "खड़ा", "khadi": "खड़ी", "phans": "फँस", "phansa": "फँसा", "phansi": "फँसी",
    "jeeta": "जीता", "jeetega": "जीतेगा", "chillayenge": "चिल्लाएंगे", "girna": "गिरना", "gir": "गिर",
    "khul": "खुल", "khula": "खुला", "kholi": "खोली", "khol": "खोल", "sudhaar": "सुधार", "sudhaaro": "सुधारो",
    "beizzati": "बेइज्जती", "bakwaas": "बकवास", "trap": "ट्रैप", "sach": "सच", "jhooth": "झूठ", "jhootta": "झूठा",
    "paisa": "पैसा", "paise": "पैसे", "rupaye": "रुपये", "hazar": "हज़ार", "hazaar": "हज़ार",
    "nuksaan": "नुकसान", "nuksan": "नुकसान", "fayda": "फायदा", "kaam": "काम", "beijjati": "बेइज्जती",
    "lakh": "लाख", "crore": "करोड़", "arab": "अरब", "freeze": "फ्रीज़",
    "sorry": "सॉरी", "please": "प्लीज़", "arre": "अरे", "wah": "वाह", "haan": "हाँ", "ha": "हाँ",
    "okay": "ओके", "ok": "ओके", "ruko": "रुको", "dobara": "दोबारा", "baar": "बार", "scene": "सीन",
}

_WORD_TOKEN_RE = re.compile(r"[A-Za-z]+|\d[\d,]*(?:\.\d+)?%?|\S")


def _deterministic_convert_token(tok: str) -> str:
    if not tok or tok[0].isdigit() or not tok[0].isalpha():
        return tok
    low = tok.lower()
    if low in _KEEP_LATIN_WORDS:
        return tok
    return _ROMAN_TO_DEVANAGARI.get(low, tok)


def _deterministic_convert_line(text: Any) -> str:
    converted = _WORD_TOKEN_RE.sub(lambda m: _deterministic_convert_token(m.group(0)), str(text or ""))
    return _tidy_line(normalize_numbers_to_hindi_words(converted))


deterministic_convert_line = _deterministic_convert_line


_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")


def _has_devanagari(text: str) -> bool:
    return bool(_DEVANAGARI_RE.search(str(text or "")))


def convert_hinglish_to_devanagari(lines: list[str], *, use_llm: bool = True) -> tuple[list[str], dict[str, Any]]:
    """Convert Romanized Hinglish lines to Devanagari Hindi + natural English words.

    Returns ``(converted_lines, info)`` where ``info`` carries ``used_fallback`` and
    ``conversion_error``. Uses the project LLM provider when enabled, with a clean
    deterministic word-map fallback (no key configured / LLM failure / unit tests).

    The LLM is asked for ``{"lines": [...]}`` but also accepts ``{"scenes": [...]}`` or a
    bare ``list[str]``. Every returned line must contain real Devanagari script
    (not just converted digits) — otherwise the result is treated as a failed
    conversion and the deterministic fallback is used.
    """
    raw = [str(x or "") for x in (lines or [])]
    info: dict[str, Any] = {"used_fallback": False, "conversion_error": None}
    if use_llm and raw:
        try:
            numbered = "\n".join(f"{i + 1}. {line}" for i, line in enumerate(raw))
            prompt = (
                "Convert each numbered Romanized Hinglish (Latin script) TTS line into spoken Devanagari Hindi "
                "plus natural English words, ready to paste into Google AI Studio / ElevenLabs TTS.\n"
                "Rules:\n"
                "- Spoken Hindi words in Devanagari script (nahi -> नहीं, kya -> क्या, hisaab -> हिसाब, mein -> में, toh -> तो).\n"
                "- Keep natural English words (AI, HR, salary, offer, control, message, Excel, email, client, meeting) in Latin script.\n"
                "- Convert standalone numbers and percentages to spoken Hindi words (40% -> चालीस परसेंट, 48 -> अड़तालीस, 1000000000 -> एक अरब, 1,000,000,000 -> एक अरब).\n"
                "- No speaker tags, no brackets, no markdown, no stage notes. Preserve meaning, order and punctuation flow.\n"
                f"LINES:\n{numbered}\n"
                'Return ONE JSON object: {"lines": ["<converted line 1>", "<converted line 2>"]} with exactly '
                f"{len(raw)} line(s), same order."
            )
            data, _model, _provider, _tokens = call_json_llm("story", prompt, temperature=0.2, max_tokens=4096)
            out: Any = None
            if isinstance(data, dict):
                out = data.get("lines")
                if out is None:
                    out = data.get("scenes")
            if isinstance(out, list) and len(out) == len(raw) and all(str(x).strip() for x in out):
                tidied = [_tidy_line(normalize_numbers_to_hindi_words(str(x))) for x in out]
                # Verify real Devanagari script is present — not just converted digits or pass-through Latin.
                if all(_has_devanagari(ln) for ln in tidied):
                    return tidied, info
                raise ValueError("LLM output contains no Devanagari script (conversion did not produce Hindi).")
            raise ValueError(
                f"LLM did not return exactly {len(raw)} lines (got {type(out).__name__}"
                f"{' of length ' + str(len(out)) if isinstance(out, list) else ''})."
            )
        except Exception as exc:
            info["used_fallback"] = True
            info["conversion_error"] = str(exc)
    return [_deterministic_convert_line(line) for line in raw], info


TTS_SCRIPT_CACHE_FILENAME = "tts_script_cache.json"


def _storyboard_fingerprint(prepared: list[tuple[int, str, str, str]], style: str, channel_id: str) -> str:
    material = json.dumps(
        {"lines": [[spk, raw] for _idx, spk, _disp, raw in prepared], "script_style": style, "channel_id": channel_id},
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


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
        "Google AI Studio TTS style prompt: read the Devanagari+English TTS script below aloud in a natural, conversational Hindi delivery.",
        "Language: spoken Hindi in Devanagari script (नहीं, क्या, हिसाब, में, तो); keep natural English words (AI, HR, salary, offer, control, message, Excel) in Latin script.",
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


# Two-speaker (AI Studio) mode: collapse 3+ speakers into Speaker 1 / Speaker 2.
# Narrator/Protagonist family -> Speaker 1, Antagonist family -> Speaker 2.
_TWO_SPEAKER_GROUPS: dict[str, frozenset[str]] = {
    "speaker_1": frozenset({
        "narrator", "rahul", "viraj", "kabir", "bunty", "coworker", "colleague", "female",
    }),
    "speaker_2": frozenset({
        "boss", "manager",
    }),
}


def _two_speaker_label(speaker_id: str) -> str:
    sid = str(speaker_id or "narrator").strip().lower()
    if sid in _TWO_SPEAKER_GROUPS["speaker_2"]:
        return "Speaker 2"
    return "Speaker 1"


def build_tts_export(
    script_or_scenes: Any = None,
    *,
    script: Any = None,
    scenes: list[Any] | None = None,
    script_style: str | None = None,
    channel_id: str | None = None,
    cta_template: str | None = None,
    job_id: str | None = None,
    use_llm: bool = True,
    job_dir: Any = None,
    refresh: bool = False,
    max_speakers: int | None = None,
) -> dict[str, Any]:
    """Build the Layer 02 Devanagari TTS export from a Romanized Hinglish storyboard.

    Converts the saved Layer 01 lines on demand (LLM with deterministic
    fallback) and never mutates the storyboard. When ``job_dir`` is given the
    converted payload is cached in ``tts_script_cache.json`` keyed by a hash
    of the storyboard lines: repeat calls return ``cached=True`` until the
    lines change or ``refresh=True`` forces reconversion.

    Returns ``single_speaker_text`` (no speaker tags), ``multi_speaker_text``
    (``SpeakerName: <line>`` blocks), a ``style_prompt`` tailored to the job's
    ``script_style``/speakers, and ``cached``. When ``max_speakers == 2`` the
    payload also includes ``two_speaker_text`` collapsing 3+ speakers into
    Speaker 1 (narrator/protagonist) and Speaker 2 (antagonist), plus
    ``used_fallback`` / ``conversion_error`` when the LLM conversion failed.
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

    prepared: list[tuple[int, str, str, str]] = []
    speakers: list[dict[str, str]] = []
    for idx, scene in enumerate(scene_list):
        raw_text, speaker_id = _scene_text(scene)
        stripped = _strip_tts_line(raw_text)
        if not stripped:
            continue
        display = _display_speaker(scene, speaker_id, cast_by_id, speaker_names)
        prepared.append((idx, str(speaker_id).strip().lower(), display, stripped))
        if not any(s["name"] == display for s in speakers):
            speakers.append({"id": str(speaker_id).strip().lower(), "name": display})

    cache_path = Path(job_dir) / TTS_SCRIPT_CACHE_FILENAME if job_dir else None
    fingerprint = _storyboard_fingerprint(prepared, style, cid)
    if cache_path is not None and not refresh and cache_path.is_file():
        try:
            stored = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(stored, dict) and stored.get("hash") == fingerprint and isinstance(stored.get("payload"), dict):
                payload = dict(stored["payload"])
                payload["cached"] = True
                return payload
        except Exception:
            pass

    converted, conv_info = convert_hinglish_to_devanagari([raw for _i, _s, _d, raw in prepared], use_llm=use_llm)
    lines: list[dict[str, Any]] = []
    for (idx, speaker_id, display, _raw), text in zip(prepared, converted):
        if not str(text).strip():
            continue
        lines.append({
            "index": idx,
            "scene_index": idx,
            "speaker": speaker_id,
            "speaker_name": display,
            "text": str(text).strip(),
        })

    single_speaker_text = "\n".join(ln["text"] for ln in lines)
    multi_speaker_text = "\n".join(f"{ln['speaker_name']}: {ln['text']}" for ln in lines)

    two_speaker_text = ""
    if max_speakers == 2 and lines:
        two_speaker_text = "\n".join(
            f"{_two_speaker_label(ln['speaker'])}: {ln['text']}" for ln in lines
        )

    payload = {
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
        "two_speaker_text": two_speaker_text,
        "max_speakers": max_speakers,
        "style_prompt": build_style_prompt(style, speakers=speakers, channel_id=cid),
        "cached": False,
        "used_fallback": bool(conv_info.get("used_fallback")),
        "conversion_error": conv_info.get("conversion_error"),
        "lines": lines,
    }
    if cache_path is not None and not conv_info.get("used_fallback"):
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(
                json.dumps({"hash": fingerprint, "payload": payload}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass
    return payload


build_tts_script = build_tts_export
export_tts_script = build_tts_export
get_tts_export = build_tts_export
build_devanagari_tts_export = build_tts_export
