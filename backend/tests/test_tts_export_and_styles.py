"""Layer 01/02 Devanagari QC: script styles, Series Law CTA, Romanized-Hindi detection, TTS export."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.layers import script_quality, story, tts_export


def _fake_story_llm(captured: dict):
    def fake_llm(layer, prompt, temperature=0.5, max_tokens=4096, **kw):
        captured["prompt"] = prompt
        scenes = [
            {"chapter": f"SCENE {i + 1}", "prompt": "Bunty talks to boss in office", "image_prompt": "office art", "voiceover": "सोमवार सुबह बंटी ने गलत एक्सेल शीट खोल दी।", "speaker": "narrator", "expr": "deadpan", "action": "talk", "light": "day", "duration": 5.0}
            for i in range(4)
        ]
        return {"title": "Fresh Punchy Office Trap", "description": "d", "hashtags": [], "thumbnail_prompt": "p", "thumbnail_text": "TRAP", "scenes": scenes}, "m", "p", 10

    return fake_llm


def _generate(topic="Bunty salary negotiation office trap", style=None, channel="chupchaap", cta=None):
    captured: dict = {}
    with patch.object(story, "call_json_llm", side_effect=_fake_story_llm(captured)):
        out, _model, _prov, _tokens = story.generate_storyboard(
            topic=topic,
            duration=40,
            scenes=4,
            channel_id=channel,
            script_style=style,
            cta_template=cta,
            recent_jobs=[],
        )
    return out, captured["prompt"]


# ------------------------------------------------------------------ 1. script_style prompt injection

def test_script_style_prompt_injection_all_styles():
    expectations = {
        "witty": ["witty", "deadpan", "punchy comeback"],
        "closed_loop": ["closed_loop", "callback", "Beat #1"],
        "open_loop": ["open_loop", "unresolved question", "Beat #1"],
        "dark_thriller": ["dark_thriller", "dark thriller", "ominous"],
    }
    for style, needles in expectations.items():
        block = story.script_style_prompt_block(style, channel_id="chupchaap")
        for needle in needles:
            assert needle.lower() in block.lower(), (style, needle)

        out, prompt = _generate(style=style)
        assert f'script_style="{style}"' in prompt
        for needle in needles:
            assert needle.lower() in prompt.lower(), (style, needle, prompt[:800])
        assert out["script_style"] == style


def test_script_style_channel_defaults():
    _out, prompt = _generate(style=None, channel="chupchaap")
    assert 'script_style="witty"' in prompt
    _out2, prompt2 = _generate(style=None, channel="chitraverse")
    assert 'script_style="dark_thriller"' in prompt2
    assert script_quality.normalize_script_style(None, channel_id="chupchaap") == "witty"
    assert script_quality.normalize_script_style(None, channel_id="chitraverse") == "dark_thriller"
    assert script_quality.normalize_script_style("Dark Thriller") == "dark_thriller"
    assert script_quality.normalize_script_style("closed-loop") == "closed_loop"


def test_storyboard_prompt_forces_devanagari():
    _out, prompt = _generate(style="witty")
    assert "DEVANAGARI" in prompt
    assert "Romanized Hindi" in prompt
    assert "nahi" in prompt and "hisaab" in prompt
    assert story._lang_label("hinglish").startswith("Hinglish in DEVANAGARI")


# ------------------------------------------------------------------ 2. Law N extraction + CTA resolution

def test_law8_topic_resolves_next_num_9():
    info = script_quality.resolve_series_cta("Law 8: Never outshine the master at work", channel_id="chupchaap")
    assert info["episode_number"] == 8
    assert info["next_number"] == 9
    assert info["resolved_cta"] == "लॉ 9 के लिए फॉलो करो... चुपचाप!"
    assert "{next_num}" not in info["resolved_cta"]

    custom = script_quality.resolve_series_cta(
        "Law 8 office trap", cta_template="Part {next_num} के लिए फॉलो करो!", channel_id="chupchaap"
    )
    assert custom["resolved_cta"] == "Part 9 के लिए फॉलो करो!"

    chitra = script_quality.resolve_series_cta("Law 8 office trap", channel_id="chitraverse")
    assert chitra["resolved_cta"] == "Part 9 के लिए फॉलो करो!"

    assert script_quality.parse_episode_number("Day 12 of the challenge") == 12
    assert script_quality.parse_episode_number("Ep 5: the ending") == 5
    assert script_quality.parse_episode_number("no number here") is None
    assert script_quality.parse_episode_number("लॉ 8 वाला एपिसोड") == 8


def test_storyboard_enforces_law_anchor_and_cta_on_final_scene():
    out, prompt = _generate(topic="Law 8: Bunty never outshines the boss in the Monday meeting", channel="chupchaap")
    assert "Law 8" in prompt
    assert "लॉ 9 के लिए फॉलो करो... चुपचाप!" in prompt
    assert out["episode_number"] == 8
    assert out["next_number"] == 9
    assert out["resolved_cta"] == "लॉ 9 के लिए फॉलो करो... चुपचाप!"
    final_vo = out["scenes"][-1]["voiceover"]
    assert "लॉ 9 के लिए फॉलो करो... चुपचाप!" in final_vo
    assert "Law 8" in final_vo


def test_storyboard_custom_cta_template_enforced():
    out, _prompt = _generate(topic="Day 3 office trap", channel="chitraverse", cta="Part {next_num} के लिए फॉलो करो!")
    assert out["episode_number"] == 3
    assert out["resolved_cta"] == "Part 4 के लिए फॉलो करो!"
    assert out["scenes"][-1]["voiceover"].endswith("Part 4 के लिए फॉलो करो!")


# ------------------------------------------------------------------ 3. Romanized Hindi detection

def test_romanized_hindi_detection_helpers():
    found = script_quality.find_romanized_hindi_words("यह nahi hoga, kya hisaab mein toh? Excel theek hai.")
    for word in ("nahi", "kya", "hisaab", "mein", "toh"):
        assert word in found
    assert script_quality.find_romanized_hindi_words("यह नहीं होगा, क्या हिसाब में तो?") == []
    assert script_quality.contains_romanized_hindi("yeh galat hai") is True
    assert script_quality.contains_romanized_hindi("यह गलत है।") is False


def test_romanized_hindi_flagged_and_penalized_in_humanize():
    roman = "यह nahi hoga toh kya hisaab mein galat hai.\nBoss bola client call pe beizzati ho gayi.\nमतलब ट्रैप राहुल के लिए था।"
    result = script_quality.score_script_humanity(roman)
    assert result["flagged_lines"]
    assert any("romanized_hindi" in d["issues"] for d in result["flagged_details"])
    assert "nahi" in result["romanized_hindi_words"]

    devanagari = "यह नहीं होगा तो क्या हिसाब में गलत है।\nबॉस बोला क्लाइंट कॉल पर बेइज्जती हो गई।\nमतलब ट्रैप राहुल के लिए था।"
    clean = script_quality.score_script_humanity(devanagari)
    assert all("romanized_hindi" not in d["issues"] for d in clean["flagged_details"])
    assert clean["score"] > result["score"]

    humanized = script_quality.humanize_script(devanagari)
    assert "मतलब ट्रैप राहुल के लिए था" in humanized["humanized_script"]


def test_humanize_preserves_devanagari_replacements():
    humanized = script_quality.humanize_text("Furthermore, thus utilize this in conclusion.")
    assert "Furthermore" not in humanized
    assert "पर" in humanized or "तो" in humanized
    assert " toh " not in f" {humanized.lower()} "


# ------------------------------------------------------------------ 4. TTS export helper

def test_number_to_hindi_words():
    assert tts_export.number_to_hindi_words(48) == "अड़तालीस"
    assert tts_export.number_to_hindi_words(40) == "चालीस"
    assert tts_export.number_to_hindi_words(1_000_000_000) == "एक अरब"
    assert tts_export.number_to_hindi_words(100000) == "एक लाख"
    assert tts_export.number_to_hindi_words(2024) == "दो हज़ार चौबीस"
    assert tts_export.normalize_numbers_to_hindi_words("40% लोग आए") == "चालीस परसेंट लोग आए"
    assert "बारह दशमलव पाँच परसेंट" in tts_export.normalize_numbers_to_hindi_words("12.5% ग्रोथ")
    assert "ग्यारह बजकर तीस मिनट" in tts_export.normalize_numbers_to_hindi_words("कल 11:30 pm पर")


def _sample_script():
    return {
        "title": "Law 8 Office Trap",
        "script_style": "witty",
        "scenes": [
            {"speaker": "narrator", "voiceover": "[whispers] **40%** लोग nahi jaante (pause) कि 48 लोग क्यों आए।"},
            {"speaker": "boss", "voiceover": "Boss: यह hisaab toh galat hai — ₹1,000,000,000 का नुकसान हुआ!"},
            {"speaker": "bunty", "voiceover": "सॉरी सर, एक्सेल शीट में सब हिसाब साफ है।"},
        ],
    }


def test_tts_export_single_and_multi_speaker_cleanliness():
    result = tts_export.build_tts_export(_sample_script(), channel_id="chupchaap")
    single = result["single_speaker_text"]
    multi = result["multi_speaker_text"]

    assert "चालीस परसेंट" in single
    assert "अड़तालीस" in single
    assert "एक अरब" in single
    assert "%" not in single and "40" not in single and "1,000,000,000" not in single
    assert "[" not in single and "**" not in single and "pause" not in single and "whispers" not in single
    assert "Boss:" not in single
    assert "Narrator:" not in single

    assert "Narrator:" in multi
    assert "Boss:" in multi
    assert "Bunty:" in multi
    assert "चालीस परसेंट" in multi
    assert "[" not in multi and "%" not in multi

    assert "deadpan" in result["style_prompt"].lower()
    assert result["script_style"] == "witty"
    assert result["romanized_warnings"]
    assert any("nahi" in line for line in result["romanized_warnings"])
    assert any("hisaab" in line for line in result["romanized_warnings"])


def test_tts_export_style_prompt_per_style():
    witty = tts_export.build_tts_export(_sample_script(), script_style="witty")
    assert "deadpan" in witty["style_prompt"].lower() and "punchline" in witty["style_prompt"].lower()

    dark = tts_export.build_tts_export(_sample_script(), script_style="dark_thriller", channel_id="chitraverse")
    assert "dark thriller" in dark["style_prompt"].lower()
    assert "ominous" in dark["style_prompt"].lower()
    assert dark["script_style"] == "dark_thriller"

    closed = tts_export.build_tts_export(_sample_script(), script_style="closed_loop")
    assert "callback" in closed["style_prompt"].lower()

    open_loop = tts_export.build_tts_export(_sample_script(), script_style="open_loop")
    assert "unresolved question" in open_loop["style_prompt"].lower()


def test_tts_export_clean_script_has_no_romanized_warnings():
    clean_script = {
        "title": "Clean",
        "scenes": [
            {"speaker": "narrator", "voiceover": "सोमवार सुबह बंटी ने गलत एक्सेल शीट खोल दी।"},
            {"speaker": "boss", "voiceover": "बंटी, यह क्या बकवास है?! रिपोर्ट कहाँ है?"},
        ],
    }
    result = tts_export.build_tts_export(clean_script)
    assert result["romanized_warnings"] == []
    assert "बंटी, यह क्या बकवास है?!" in result["single_speaker_text"]


# ------------------------------------------------------------------ 5. Studio endpoint

def test_studio_tts_script_endpoint():
    from fastapi.testclient import TestClient

    from backend.app.core.jobs import job_store
    from backend.app.main import app

    job = job_store.create(
        {"topic": "Law 8 office trap", "channel_id": "chupchaap", "script_style": "dark_thriller"},
        status="draft",
        stage="Draft",
        channel_id="chupchaap",
    )
    try:
        jdir = Path(job["dir"])
        script = _sample_script()
        script["script_style"] = "dark_thriller"
        (jdir / "script.json").write_text(json.dumps(script, ensure_ascii=False), encoding="utf-8")
        job["script"] = script
        job_store.save(job)

        client = TestClient(app, raise_server_exceptions=False)
        r = client.get(f"/api/studio/jobs/{job['id']}/tts-script")
        assert r.status_code == 200, r.text[:500]
        data = r.json()
        assert data["job_id"] == job["id"]
        assert data["script_style"] == "dark_thriller"
        assert "चालीस परसेंट" in data["single_speaker_text"]
        assert "एक अरब" in data["single_speaker_text"]
        assert "Boss:" not in data["single_speaker_text"]
        assert "Boss:" in data["multi_speaker_text"]
        assert "Bunty:" in data["multi_speaker_text"]
        assert "ominous" in data["style_prompt"].lower()
        assert data["romanized_warnings"]
        assert "%" not in data["single_speaker_text"]

        r_local = client.get(f"/api/jobs/{job['id']}/tts-script")
        assert r_local.status_code == 200

        missing = client.get("/api/studio/jobs/does-not-exist-tts/tts-script")
        assert missing.status_code == 404
    finally:
        job_store.delete(job["id"])
