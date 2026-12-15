"""Layer 01 = Romanized Hinglish (scripts/hooks/CTAs/subtitles); Layer 02 card only converts to Devanagari."""
from __future__ import annotations

import copy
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
            {"chapter": f"SCENE {i + 1}", "prompt": "Bunty talks to boss in office", "image_prompt": "office art", "voiceover": "Monday subah Bunty ne galat Excel sheet khol di.", "speaker": "narrator", "expr": "deadpan", "action": "talk", "light": "day", "duration": 5.0}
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


# ------------------------------------------------------------------ 1. script_style prompt injection (Romanized Hinglish Layer 01)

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


def test_storyboard_prompt_uses_romanized_hinglish():
    _out, prompt = _generate(style="witty")
    assert "Romanized Hinglish" in prompt
    assert "DEVANAGARI RULE" not in prompt
    assert story._lang_label("hinglish").startswith("Hinglish (natural spoken Romanized Hinglish")
    assert "Monday subah Bunty ne galat Excel sheet screen-share kar di." in prompt


# ------------------------------------------------------------------ 2. Law N extraction + Roman CTA resolution

def test_law8_topic_resolves_next_num_9():
    info = script_quality.resolve_series_cta("Law 8: Never outshine the master at work", channel_id="chupchaap")
    assert info["episode_number"] == 8
    assert info["next_number"] == 9
    assert info["resolved_cta"] == "Law 9 ke liye follow karo... chupchaap!"
    assert "{next_num}" not in info["resolved_cta"]

    custom = script_quality.resolve_series_cta(
        "Law 8 office trap", cta_template="Part {next_num} ke liye follow karo!", channel_id="chupchaap"
    )
    assert custom["resolved_cta"] == "Part 9 ke liye follow karo!"

    chitra = script_quality.resolve_series_cta("Law 8 office trap", channel_id="chitraverse")
    assert chitra["resolved_cta"] == "Part 9 ke liye follow karo!"

    assert script_quality.parse_episode_number("Day 12 of the challenge") == 12
    assert script_quality.parse_episode_number("Ep 5: the ending") == 5
    assert script_quality.parse_episode_number("no number here") is None


def test_storyboard_enforces_law_anchor_and_roman_cta_on_final_scene():
    out, prompt = _generate(topic="Law 8: Bunty never outshines the boss in the Monday meeting", channel="chupchaap")
    assert "Law 8" in prompt
    assert "Law 9 ke liye follow karo... chupchaap!" in prompt
    assert out["episode_number"] == 8
    assert out["next_number"] == 9
    assert out["resolved_cta"] == "Law 9 ke liye follow karo... chupchaap!"
    final_vo = out["scenes"][-1]["voiceover"]
    assert "Law 9 ke liye follow karo... chupchaap!" in final_vo
    assert "Law 8" in final_vo


def test_storyboard_custom_cta_template_enforced():
    out, _prompt = _generate(topic="Day 3 office trap", channel="chitraverse", cta="Part {next_num} ke liye follow karo!")
    assert out["episode_number"] == 3
    assert out["resolved_cta"] == "Part 4 ke liye follow karo!"
    assert out["scenes"][-1]["voiceover"].endswith("Part 4 ke liye follow karo!")


# ------------------------------------------------------------------ 3. Layer 01 Romanized Hinglish: no penalty, crisp humanizer

CLEAN_ROMAN = (
    "Monday subah Bunty ne galat Excel sheet screen-share kar di.\n"
    "Boss bola client call pe meri beizzati ho gayi.\n"
    "Bunty bola sorry sir Rahul wali file khul gayi.\n"
    "Boss ko laga Bunty phans gaya par trap Rahul ke liye tha."
)


def test_romanized_hinglish_not_penalized_in_layer01():
    result = script_quality.score_script_humanity(CLEAN_ROMAN)
    assert result["score"] >= 80
    assert result["flagged_lines"] == []
    assert all("romanized" not in issue for d in result["flagged_details"] for issue in d["issues"])
    assert "romanized_hindi_words" not in result

    humanized = script_quality.humanize_script(CLEAN_ROMAN)
    assert humanized["humanized_script"] == CLEAN_ROMAN


def test_humanize_outputs_spoken_romanized_hinglish():
    humanized = script_quality.humanize_text("Furthermore, thus utilize this in conclusion.")
    assert "Furthermore" not in humanized
    assert "uske upar se" in humanized
    assert "toh" in humanized
    assert "उसके" not in humanized

    dev = script_quality.humanize_script("यह पुस्तक अत्यंत महत्वपूर्ण है, तथापि पढ़ें।\nयह अत्यंत रोचक है।")
    assert "अत्यंत" not in dev["humanized_script"]
    assert "तथापि" not in dev["humanized_script"]


def test_romanized_word_finder_still_available_for_converter():
    found = script_quality.find_romanized_hindi_words("yeh nahi hoga, kya hisaab mein toh?")
    for word in ("nahi", "kya", "hisaab", "mein", "toh"):
        assert word in found


# ------------------------------------------------------------------ 4. Layer 02 converter (LLM + fallback) + cache

def test_number_to_hindi_words():
    assert tts_export.number_to_hindi_words(48) == "अड़तालीस"
    assert tts_export.number_to_hindi_words(40) == "चालीस"
    assert tts_export.number_to_hindi_words(1_000_000_000) == "एक अरब"
    assert tts_export.number_to_hindi_words(100000) == "एक लाख"
    assert tts_export.number_to_hindi_words(2024) == "दो हज़ार चौबीस"
    assert tts_export.normalize_numbers_to_hindi_words("40% log aaye") == "चालीस परसेंट log aaye"
    assert "बारह दशमलव पाँच परसेंट" in tts_export.normalize_numbers_to_hindi_words("12.5% growth")
    assert "ग्यारह बजकर तीस मिनट" in tts_export.normalize_numbers_to_hindi_words("kal 11:30 pm par")


def _sample_script():
    return {
        "title": "Law 8 Office Trap",
        "script_style": "witty",
        "scenes": [
            {"speaker": "narrator", "voiceover": "[whispers] 40% log nahi jaante (pause) ki 48 log kyun aaye."},
            {"speaker": "boss", "voiceover": "Boss: yeh hisaab toh galat hai — 1,000,000,000 ka nuksaan hua!"},
            {"speaker": "bunty", "voiceover": "Sorry sir, Excel sheet mein sab hisaab saaf hai."},
        ],
    }


def test_tts_export_converts_roman_hinglish_to_devanagari_without_mutating_storyboard():
    script = _sample_script()
    before = copy.deepcopy(script)
    result = tts_export.build_tts_export(script, channel_id="chupchaap", use_llm=False)
    single = result["single_speaker_text"]
    multi = result["multi_speaker_text"]

    assert script == before
    assert "चालीस परसेंट" in single
    assert "अड़तालीस" in single
    assert "एक अरब" in single
    assert "नहीं" in single
    assert "हिसाब" in single
    assert "%" not in single and "40" not in single and "1,000,000,000" not in single
    assert "[" not in single and "pause" not in single and "whispers" not in single
    assert "Boss:" not in single and "Narrator:" not in single
    assert "nahi" not in single and "hisaab" not in single and "toh" not in single

    assert "Narrator:" in multi and "Boss:" in multi and "Bunty:" in multi
    assert "चालीस परसेंट" in multi
    assert "Excel" in single

    assert result["cached"] is False
    assert "romanized_warnings" not in result
    assert result["script_style"] == "witty"
    assert "deadpan" in result["style_prompt"].lower()


def test_tts_export_uses_llm_when_available_and_falls_back_on_failure():
    def fake_llm(layer, prompt, temperature=0.2, max_tokens=4096, **kw):
        assert "Devanagari" in prompt
        return {"lines": ["चालीस परसेंट लोग नहीं जानते।", "यह हिसाब गलत है।", "सॉरी सर, सब हिसाब साफ है।"]}, "m", "p", 5

    with patch.object(tts_export, "call_json_llm", side_effect=fake_llm):
        result = tts_export.build_tts_export(_sample_script(), use_llm=True)
    assert "चालीस परसेंट लोग नहीं जानते।" in result["single_speaker_text"]

    with patch.object(tts_export, "call_json_llm", side_effect=RuntimeError("no keys")):
        fallback = tts_export.build_tts_export(_sample_script(), use_llm=True)
    assert "नहीं" in fallback["single_speaker_text"]
    assert "एक अरब" in fallback["single_speaker_text"]


def test_tts_export_cache_in_job_dir(tmp_path):
    script = _sample_script()
    first = tts_export.build_tts_export(script, use_llm=False, job_dir=tmp_path)
    assert first["cached"] is False
    assert (tmp_path / "tts_script_cache.json").is_file()

    second = tts_export.build_tts_export(script, use_llm=False, job_dir=tmp_path)
    assert second["cached"] is True
    assert second["single_speaker_text"] == first["single_speaker_text"]

    forced = tts_export.build_tts_export(script, use_llm=False, job_dir=tmp_path, refresh=True)
    assert forced["cached"] is False

    changed = _sample_script()
    changed["scenes"][0]["voiceover"] = "Badla hua Roman line hai, 40% log aaye."
    reconverted = tts_export.build_tts_export(changed, use_llm=False, job_dir=tmp_path)
    assert reconverted["cached"] is False
    assert "चालीस परसेंट" in reconverted["single_speaker_text"]


def test_tts_export_style_prompt_per_style():
    witty = tts_export.build_tts_export(_sample_script(), script_style="witty", use_llm=False)
    assert "deadpan" in witty["style_prompt"].lower() and "punchline" in witty["style_prompt"].lower()

    dark = tts_export.build_tts_export(_sample_script(), script_style="dark_thriller", channel_id="chitraverse", use_llm=False)
    assert "dark thriller" in dark["style_prompt"].lower()
    assert "ominous" in dark["style_prompt"].lower()

    closed = tts_export.build_tts_export(_sample_script(), script_style="closed_loop", use_llm=False)
    assert "callback" in closed["style_prompt"].lower()

    open_loop = tts_export.build_tts_export(_sample_script(), script_style="open_loop", use_llm=False)
    assert "unresolved question" in open_loop["style_prompt"].lower()


def test_tts_export_keeps_natural_english_words():
    script = {
        "title": "HR hike",
        "scenes": [
            {"speaker": "narrator", "voiceover": "HR ne bola salary offer aur AI control message sab Excel mein hai."},
        ],
    }
    result = tts_export.build_tts_export(script, use_llm=False)
    single = result["single_speaker_text"]
    assert "HR ने बोला" in single
    for word in ("salary", "offer", "AI", "control", "message", "Excel"):
        assert word in single
    assert "में है" in single


# ------------------------------------------------------------------ 5. Subtitles sanity: captions stay Romanized Hinglish

def test_captions_use_storyboard_roman_tokens_not_whisper_devanagari():
    from backend.app.engines.remotion_3d import renderer

    dialogue = "HR ne bola hike ka budget nahi hai"
    tokens = dialogue.split()
    blueprint = {
        "fps": 30,
        "shots": [
            {"id": "shot_01", "scene_index": 1, "speaker": "hr", "dialogue": dialogue, "start_sec": 0.0, "end_sec": 5.0},
        ],
    }
    whisper_devanagari = ["एचआर", "ने", "बोला", "हाइक", "का", "बजट", "नहीं", "है"]
    words = [
        {"w": w, "s": round(i * 0.5, 3), "e": round(i * 0.5 + 0.45, 3), "scene_index": 1, "speaker": "hr"}
        for i, w in enumerate(whisper_devanagari)
    ]
    synced = renderer._sync_words_to_shots(blueprint, words)
    assert [w["w"] for w in synced] == tokens
    assert synced[0]["s"] == 0.0 and synced[0]["e"] == 0.45
    assert all(0.0 <= float(w["s"]) < float(w["e"]) <= 5.0 for w in synced)
    assert all(not any("\u0900" <= ch <= "\u097f" for ch in w["w"]) for w in synced)


def test_captions_roman_tokens_when_whisper_count_mismatches():
    from backend.app.engines.remotion_3d import renderer

    dialogue = "HR ne bola hike ka budget nahi hai"
    blueprint = {
        "fps": 30,
        "shots": [
            {"id": "shot_01", "scene_index": 1, "speaker": "hr", "dialogue": dialogue, "start_sec": 0.0, "end_sec": 5.0},
        ],
    }
    words = [
        {"w": "एचआर", "s": 0.2, "e": 1.2, "scene_index": 1, "speaker": "hr"},
        {"w": "नहीं है", "s": 1.3, "e": 2.4, "scene_index": 1, "speaker": "hr"},
    ]
    synced = renderer._sync_words_to_shots(blueprint, words)
    assert [w["w"] for w in synced] == dialogue.split()
    assert all(0.0 <= float(w["s"]) < float(w["e"]) <= 5.0 for w in synced)


# ------------------------------------------------------------------ 6. Studio endpoint: cached conversion + ?refresh=true

def test_studio_tts_script_endpoint_cached_and_refresh():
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
        def _tts_endpoint_fake_llm(layer, prompt, temperature=0.2, max_tokens=4096, **kw):
            return {
                "lines": [
                    "चालीस परसेंट लोग नहीं जानते।",
                    "यह हिसाब गलत है — एक अरब का नुकसान हुआ।",
                    "सॉरी सर, सब हिसाब साफ है।",
                ],
            }, "m", "p", 5

        with patch.object(tts_export, "call_json_llm", side_effect=_tts_endpoint_fake_llm):
            r1 = client.get(f"/api/studio/jobs/{job['id']}/tts-script")
            assert r1.status_code == 200, r1.text[:500]
            data1 = r1.json()
            assert data1["job_id"] == job["id"]
            assert data1["cached"] is False
            assert data1["used_fallback"] is False
            assert data1["conversion_error"] is None
            assert data1["script_style"] == "dark_thriller"
            assert "चालीस परसेंट" in data1["single_speaker_text"]
            assert "एक अरब" in data1["single_speaker_text"]
            assert "नहीं" in data1["single_speaker_text"]
            assert "Boss:" not in data1["single_speaker_text"]
            assert "Boss:" in data1["multi_speaker_text"]
            assert "ominous" in data1["style_prompt"].lower()
            assert "romanized_warnings" not in data1
            assert "%" not in data1["single_speaker_text"]
            assert (jdir / "tts_script_cache.json").is_file()

            r2 = client.get(f"/api/studio/jobs/{job['id']}/tts-script")
            assert r2.status_code == 200
            assert r2.json()["cached"] is True
            assert r2.json()["single_speaker_text"] == data1["single_speaker_text"]

            r3 = client.get(f"/api/studio/jobs/{job['id']}/tts-script?refresh=true")
            assert r3.status_code == 200
            assert r3.json()["cached"] is False

            # Saved Layer 01 storyboard is untouched Romanized Hinglish.
            saved = json.loads((jdir / "script.json").read_text(encoding="utf-8"))
            assert "nahi" in saved["scenes"][0]["voiceover"]

        r_local = client.get(f"/api/jobs/{job['id']}/tts-script")
        assert r_local.status_code == 200

        missing = client.get("/api/studio/jobs/does-not-exist-tts/tts-script")
        assert missing.status_code == 404
    finally:
        job_store.delete(job["id"])


# ------------------------------------------------------------------ 7. CTA enforcement fixes (no double-append, no raw braces, speaker gating)

def test_enforce_series_cta_appends_once_no_double_append():
    """CTA should be appended exactly once, not double-appended on re-entry."""
    from backend.app.layers.story import enforce_series_cta
    
    scenes = [
        {"speaker": "narrator", "voiceover": "Scene 1 hook"},
        {"speaker": "bunty", "voiceover": "Scene 2 banter"},
        {"speaker": "boss", "voiceover": "Scene 3 escalation"},
        {"speaker": "narrator", "voiceover": "Final payoff scene"},  # narrator - allowed
    ]
    
    info = enforce_series_cta(scenes, topic="Law 8: office trap", channel_id="chupchaap")
    final_vo = scenes[-1]["voiceover"]
    
    # CTA appended once
    assert final_vo.count("Law 9 ke liye follow karo... chupchaap!") == 1
    # No raw braces
    assert "{next_num}" not in final_vo
    assert "{9}" not in final_vo
    # Anchor present
    assert "Law 8 ka yahi sach hai." in final_vo


def test_enforce_series_cta_no_raw_braces_leftover():
    """Ensure {next_num} placeholder never leaks into final voiceover."""
    from backend.app.layers.story import enforce_series_cta
    
    scenes = [
        {"speaker": "narrator", "voiceover": "Hook"},
        {"speaker": "narrator", "voiceover": "Payoff"},
    ]
    
    info = enforce_series_cta(scenes, topic="Law 5: test", channel_id="chupchaap")
    final_vo = scenes[-1]["voiceover"]
    
    assert "{next_num}" not in final_vo
    assert "{6}" not in final_vo
    assert "Law 6 ke liye follow karo... chupchaap!" in final_vo


def test_enforce_series_cta_not_appended_to_boss_antagonist():
    """CTA should not be appended when final scene speaker is boss (antagonist)."""
    from backend.app.layers.story import enforce_series_cta
    
    scenes = [
        {"speaker": "narrator", "voiceover": "Hook"},
        {"speaker": "boss", "voiceover": "Boss final line"},  # boss - NOT allowed
    ]
    
    info = enforce_series_cta(scenes, topic="Law 3: test", channel_id="chupchaap")
    final_vo = scenes[-1]["voiceover"]
    
    # CTA should NOT be appended to boss line
    assert "Law 4 ke liye follow karo... chupchaap!" not in final_vo
    # But anchor payoff may still be added if not present
    assert final_vo == "Boss final line" or "Law 3 ka yahi sach hai." in final_vo


def test_enforce_series_cta_appended_to_bunty_protagonist():
    """CTA should be appended when final scene speaker is bunty (protagonist)."""
    from backend.app.layers.story import enforce_series_cta
    
    scenes = [
        {"speaker": "narrator", "voiceover": "Hook"},
        {"speaker": "bunty", "voiceover": "Bunty final line"},  # bunty - allowed
    ]
    
    info = enforce_series_cta(scenes, topic="Law 7: test", channel_id="chupchaap")
    final_vo = scenes[-1]["voiceover"]
    
    # CTA should be appended to bunty line
    assert "Law 8 ke liye follow karo... chupchaap!" in final_vo
    assert "{next_num}" not in final_vo


def test_enforce_series_cta_romanized_hinglish_clean():
    """CTA and anchor payoff must stay in clean Romanized Hinglish (no Devanagari)."""
    from backend.app.layers.story import enforce_series_cta
    
    scenes = [
        {"speaker": "narrator", "voiceover": "Hook"},
        {"speaker": "narrator", "voiceover": "Payoff"},
    ]
    
    info = enforce_series_cta(scenes, topic="Law 2: test", channel_id="chupchaap")
    final_vo = scenes[-1]["voiceover"]
    
    # No Devanagari characters
    assert not any("\u0900" <= ch <= "\u097f" for ch in final_vo)
    # Romanized Hinglish words present
    assert "ka yahi sach hai" in final_vo
    assert "follow karo" in final_vo
    assert "chupchaap" in final_vo


# ------------------------------------------------------------------ 8. Layer 02 fallback + Devanagari validation + two-speaker collapse

def _tts_fake_llm(lines: list[str]):
    def fake_llm(layer, prompt, temperature=0.2, max_tokens=4096, **kw):
        return {"lines": lines}, "m", "p", 5
    return fake_llm


def test_tts_export_devanagari_validation_triggers_fallback():
    """LLM output with no Devanagari script is treated as a failed conversion (not just digits)."""
    bad_lines = ["Forty percent log nahi jaante.", "Yeh hisaab galat hai.", "Sorry sab saaf hai."]
    with patch.object(tts_export, "call_json_llm", side_effect=_tts_fake_llm(bad_lines)):
        result = tts_export.build_tts_export(_sample_script(), use_llm=True)
    assert result["used_fallback"] is True
    assert result["conversion_error"] is not None
    assert "Devanagari" in result["conversion_error"]
    # Deterministic fallback still produces real Devanagari Hindi.
    assert "चालीस परसेंट" in result["single_speaker_text"]
    assert "नहीं" in result["single_speaker_text"]
    assert "एक अरब" in result["single_speaker_text"]


def test_tts_export_fallback_not_written_to_cache(tmp_path):
    """Fallback output must never be persisted to tts_script_cache.json."""
    script = _sample_script()
    with patch.object(tts_export, "call_json_llm", side_effect=RuntimeError("no keys")):
        result = tts_export.build_tts_export(script, use_llm=True, job_dir=tmp_path)
    assert result["used_fallback"] is True
    assert result["conversion_error"] is not None
    assert not (tmp_path / "tts_script_cache.json").is_file()


def test_tts_export_fallback_sets_used_fallback_and_error():
    """LLM exception must surface used_fallback=True + conversion_error, and not cache."""
    with patch.object(tts_export, "call_json_llm", side_effect=RuntimeError("provider down")):
        result = tts_export.build_tts_export(_sample_script(), use_llm=True)
    assert result["used_fallback"] is True
    assert result["conversion_error"] == "provider down"


def test_tts_export_two_speaker_collapse():
    """3+ speakers collapse to Speaker 1 (narrator/protagonist) / Speaker 2 (antagonist)."""
    script = {
        "title": "Three speakers",
        "script_style": "witty",
        "scenes": [
            {"speaker": "narrator", "voiceover": "Monday subah Bunty ne office join kiya."},
            {"speaker": "bunty", "voiceover": "Sorry sir, main deri se aaya."},
            {"speaker": "boss", "voiceover": "Yeh acceptable nahi hai. Naukri par result chahiye."},
            {"speaker": "narrator", "voiceover": "Boss ne Bunty ko salaam diya."},
        ],
    }
    result = tts_export.build_tts_export(script, use_llm=False, max_speakers=2)
    assert result["max_speakers"] == 2
    assert result["two_speaker_text"]
    assert "Speaker 1:" in result["two_speaker_text"]
    assert "Speaker 2:" in result["two_speaker_text"]
    # Original speaker tags must not leak into the two-speaker rendering.
    assert "Boss:" not in result["two_speaker_text"]
    assert "Bunty:" not in result["two_speaker_text"]
    assert "Narrator:" not in result["two_speaker_text"]
    # Original multi-speaker rendering keeps the real names.
    assert "Boss:" in result["multi_speaker_text"]
    assert "Bunty:" in result["multi_speaker_text"]
    assert "Narrator:" in result["multi_speaker_text"]

    # Without max_speakers=2, two_speaker_text is empty.
    plain = tts_export.build_tts_export(script, use_llm=False)
    assert plain["two_speaker_text"] == ""
    assert plain["max_speakers"] is None
