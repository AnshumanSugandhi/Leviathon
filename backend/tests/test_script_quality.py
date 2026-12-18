"""Layer 01 script quality gates: channel anti-repetition, scored hooks, humanize/de-slop."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.layers import script_quality, story


def _fake_jobs(n=12):
    jobs = []
    for i in range(n):
        jobs.append({
            "id": f"job-{i}",
            "title": f"Credit stealing meeting episode {i}",
            "created": 1000.0 + i * 100,
            "options": {"topic": f"credit stealing in a meeting part {i}", "tags": ["credit-stealing", "meeting"]},
            "script": {
                "title": f"Credit stealing meeting episode {i}",
                "description": "Rahul steals Bunty credit in the Monday meeting",
                "hashtags": ["chupchaap", "law3"],
                "scenes": [],
            },
        })
    jobs[0]["script"]["description"] = "Very old episode"
    return jobs


def test_channel_memory_last_10_and_hard_ban_list():
    memory = script_quality.load_channel_memory("chupchaap", limit=10, jobs=_fake_jobs(12), include_filesystem=False)
    assert memory["count"] == 10
    assert memory["channel_id"] == "chupchaap"
    assert "episode 11" in memory["items"][0]["title"]
    assert "episode 0" not in " ".join(memory["titles"])
    ban_text = memory["ban_text"]
    assert "HARD BAN LIST" in ban_text
    assert "credit stealing" in ban_text.lower()
    assert "salary negotiation" in ban_text
    assert "startup equity" in ban_text
    assert memory["ban_list"]


def test_channel_memory_extracts_law_and_tags():
    jobs = [{
        "id": "j1",
        "title": "Law 3 trap in office #chupchaap",
        "created": 5.0,
        "options": {"topic": "Law 3 - Conceal Your Intentions at work"},
        "script": {"title": "Law 3 trap", "hashtags": ["#office"], "scenes": []},
    }]
    memory = script_quality.load_channel_memory("chupchaap", jobs=jobs, include_filesystem=False)
    assert memory["count"] == 1
    joined_tags = " ".join(memory["tags"]).lower()
    assert "law 3" in joined_tags or "office" in joined_tags


def test_generate_storyboard_injects_hard_ban_list():
    captured = {}

    def fake_llm(layer, prompt, temperature=0.5, max_tokens=4096, **kw):
        captured["prompt"] = prompt
        scenes = [
            {"chapter": f"SCENE {i + 1}", "prompt": "Bunty talks to boss", "image_prompt": "office", "voiceover": "Monday subah galat Excel sheet khul gayi.", "speaker": "narrator", "expr": "deadpan", "action": "talk", "light": "day", "duration": 5.0}
            for i in range(4)
        ]
        return {"title": "Fresh Salary Negotiation Trap", "description": "d", "hashtags": [], "thumbnail_prompt": "p", "thumbnail_text": "SALARY TRAP", "scenes": scenes}, "m", "p", 10

    with patch.object(story, "call_json_llm", side_effect=fake_llm):
        out, model, prov, tokens = story.generate_storyboard(
            topic="Bunty salary negotiation with boss",
            duration=40,
            scenes=4,
            channel_id="chupchaap",
            recent_jobs=_fake_jobs(3),
        )
    assert "HARD BAN LIST" in captured["prompt"]
    assert "Credit stealing meeting episode 2" in captured["prompt"]
    assert out["ban_list"]
    assert out["channel_memory"]["count"] == 3


def test_score_hook_ranges_and_total():
    scored = script_quality.score_hook("Boss ne client call pe Bunty ki beizzati ki, ab kya hoga?")
    assert 0 <= scored["scroll_stop"] <= 4
    assert 0 <= scored["three_second_clarity"] <= 3
    assert 0 <= scored["spoken_punch"] <= 3
    assert scored["score"] == scored["scroll_stop"] + scored["three_second_clarity"] + scored["spoken_punch"]
    assert 0 <= scored["score"] <= 10
    empty = script_quality.score_hook("")
    assert empty["score"] == 0


def _mock_scored_hooks_llm(layer, prompt, temperature=0.8, max_tokens=2000, **kw):
    assert "HARD BAN LIST" in prompt
    assert "Pattern Interrupt" in prompt
    return {
        "hooks": [
            {"hook": "Curiosity wala hook jo end tak roke rakhe?", "formula_id": "curiosity_gap", "formula": "Curiosity Gap", "visual_hook": "v", "why_it_works": "open loop", "scores": {"scroll_stop": 2, "three_second_clarity": 2, "spoken_punch": 2}, "score": 6},
            {"hook": "Ruko! Poori meeting freeze ho gayi boss ke saamne!", "formula_id": "pattern_interrupt", "formula": "Pattern Interrupt", "visual_hook": "v", "why_it_works": "shock", "scores": {"scroll_stop": 4, "three_second_clarity": 3, "spoken_punch": 3}, "score": 10},
            {"hook": "Ye galti tum roz kar rahe ho, isiliye credit chala jaata hai!", "formula_id": "callout_mistake", "formula": "Call-Out / Mistake", "visual_hook": "v", "why_it_works": "callout", "scores": {"scroll_stop": 3, "three_second_clarity": 3, "spoken_punch": 2}, "score": 8},
            {"hook": "Client live tha aur Bunty ne file khol di, ab kya hoga?", "formula_id": "high_stakes_story", "formula": "High-Stakes Story", "visual_hook": "v", "why_it_works": "stakes", "scores": {"scroll_stop": 3, "three_second_clarity": 2, "spoken_punch": 3}, "score": 8},
            {"hook": "Sach ye hai, chup rehne wala hi jeet-ta hai office mein!", "formula_id": "contrarian_truth", "formula": "Contrarian Truth", "visual_hook": "v", "why_it_works": "contrarian", "scores": {"scroll_stop": 3, "three_second_clarity": 3, "spoken_punch": 1}, "score": 7},
        ]
    }, "mock-model", "mock-provider", 42


def test_generate_scored_hooks_mocked_sorted_with_formulas():
    with patch.object(script_quality, "call_json_llm", side_effect=_mock_scored_hooks_llm):
        result = script_quality.generate_scored_hooks(
            topic="Bunty credit stealing meeting",
            channel_id="chupchaap",
            jobs=_fake_jobs(2),
        )
    hooks = result["hooks"]
    assert len(hooks) == 5
    assert {h["formula_id"] for h in hooks} == {f["id"] for f in script_quality.HOOK_FORMULAS}
    scores = [h["score"] for h in hooks]
    assert scores == sorted(scores, reverse=True)
    assert hooks[0]["score"] == 10
    for h in hooks:
        assert h["scores"]["scroll_stop"] + h["scores"]["three_second_clarity"] + h["scores"]["spoken_punch"] == h["score"]
        assert "—" not in h["hook"]


def test_generate_scored_hooks_via_story_patch_path():
    with patch.object(story, "call_json_llm", side_effect=_mock_scored_hooks_llm):
        result = script_quality.generate_scored_hooks(topic="Bunty office trap", jobs=[])
    assert len(result["hooks"]) == 5
    assert result["model"] == "mock-model"


def test_generate_scored_hooks_fallback_without_llm():
    def boom(*a, **k):
        raise RuntimeError("no keys")

    with patch.object(script_quality, "call_json_llm", side_effect=boom):
        result = script_quality.generate_scored_hooks(topic="Bunty ne boss ki galti sudhaar di", jobs=[])
    assert len(result["hooks"]) == 5
    assert {h["formula_id"] for h in result["hooks"]} == {f["id"] for f in script_quality.HOOK_FORMULAS}
    assert result["model"] == "deterministic"


def test_humanize_slop_low_score_flagged_and_rewritten():
    slop = (
        "Furthermore, in today's fast-paced world \u2014 Bunty somehow did something with things and stuff, "
        "and furthermore the situation was very important because many various things happened at some point "
        "in time with everything everywhere all at once in a shocking turn of events that nobody expected at all.\n"
        "In conclusion, this game changer will delve into the tapestry of silence fell moments \u2014 buckle up and stay tuned.\n"
        "इसके अतिरिक्त, उपरोक्त घटना फलस्वरूप अत्यंत महत्वपूर्ण है कि कृपया ध्यान दें और समझें।\n"
    )
    result = script_quality.humanize_script(slop)
    assert result["score"] < 80
    assert len(result["checks"]) == 5
    assert all(0 <= c["score"] <= 20 and c["max_score"] == 20 for c in result["checks"])
    assert sum(c["score"] for c in result["checks"]) == result["score"]
    assert result["flagged_lines"]
    assert any("\u2014" in ln or "Furthermore" in ln for ln in result["flagged_lines"])
    humanized = result["humanized_script"]
    assert humanized and humanized != slop
    assert "\u2014" not in humanized
    assert "Furthermore" not in humanized
    assert "game changer" not in humanized.lower()
    assert "इसके अतिरिक्त" not in humanized
    assert "उपरोक्त" not in humanized


def test_humanize_clean_spoken_scores_high_and_preserves():
    clean = (
        "Monday 11 baje Bunty ne galat Excel sheet screen-share kar di!\n"
        "Boss bola, client call pe beizzati karwa raha hai kya?!\n"
        "Bunty bola, sorry sir, Rahul wali file khul gayi.\n"
        "Client ne mail pe likha, deck ready hai. Toh trap Rahul ke liye tha.\n"
        "Boss chup ho gaya, matlab Bunty jeet gaya!"
    )
    result = script_quality.humanize_script(clean)
    assert result["score"] >= 80, result["checks"]
    assert result["humanized_script"] == clean


def test_humanize_clean_romanized_hinglish_not_penalized():
    """Layer 01 is Romanized Hinglish ONLY: clean spoken Roman lines score high, unflagged, preserved."""
    clean = (
        "HR ne bola hike ka budget nahi hai toh salary ruk gayi.\n"
        "Bunty bola sir offer letter mein 40% hike likha hai.\n"
        "Boss bola yeh hisaab galat hai, dobara check karo.\n"
        "Matlab trap Rahul ke liye tha, samajh gaya kya?"
    )
    result = script_quality.humanize_script(clean)
    assert result["score"] >= 85, result["checks"]
    assert result["flagged_lines"] == [], result["flagged_details"]
    assert result["humanized_script"] == clean
    assert "romanized_hindi_words" not in result


def test_humanize_preserves_devanagari_and_splits_runon():
    bookish_dev = (
        "इसके अतिरिक्त उपरोक्त घटना के संबंध में फलस्वरूप यह अत्यंत महत्वपूर्ण है कि "
        "बंटी ने सोमवार सुबह ग्यारह बजे गलत एक्सेल शीट खोल दी और बॉस ने मीटिंग में सबके सामने उसे डांट दिया "
        "और क्लाइंट कॉल पर राहुल की फाइल खुल गई जिससे पूरा ऑफिस हैरान रह गया और कोई कुछ समझ नहीं पाया।"
    )
    result = script_quality.humanize_script(bookish_dev)
    humanized = result["humanized_script"]
    assert "इसके अतिरिक्त" not in humanized
    assert "उपरोक्त" not in humanized
    assert "फलस्वरूप" not in humanized
    assert any("\u0900" <= ch <= "\u097f" for ch in humanized)
    lines = [ln for ln in humanized.splitlines() if ln.strip()]
    assert len(lines) >= 2
    assert all(len(ln.split()) <= 22 for ln in lines)


def test_humanize_clean_devanagari_preserved():
    clean_dev = "सोमवार सुबह बंटी ने गलत एक्सेल शीट खोल दी!\nबॉस बोला, क्लाइंट कॉल पर बेइज्जती करवा रहा है क्या?!\nमतलब ट्रैप राहुल के लिए था।"
    result = script_quality.humanize_script(clean_dev)
    for ln in clean_dev.splitlines():
        assert ln in result["humanized_script"]


def test_studio_scored_hooks_and_humanize_endpoints():
    from fastapi.testclient import TestClient

    from backend.app.main import app

    client = TestClient(app, raise_server_exceptions=False)
    with patch.object(script_quality, "call_json_llm", side_effect=_mock_scored_hooks_llm):
        r = client.post("/api/studio/scripts/hooks", json={"channel_id": "chupchaap", "topic": "Bunty office trap", "lang": "hinglish"})
    assert r.status_code == 200, r.text[:500]
    data = r.json()
    assert len(data["hooks"]) == 5
    assert data["hooks"][0]["score"] >= data["hooks"][-1]["score"]
    assert set(data.keys()) >= {"hooks"}

    r2 = client.post(
        "/api/studio/scripts/humanize",
        json={"channel_id": "chupchaap", "script": "Furthermore \u2014 this is a game changer and furthermore furthermore things happened somehow."},
    )
    assert r2.status_code == 200, r2.text[:500]
    h = r2.json()
    assert set(h.keys()) >= {"score", "checks", "flagged_lines", "humanized_script"}
    assert 0 <= h["score"] <= 100
    assert len(h["checks"]) == 5

    r3 = client.post("/api/studio/scripts/hooks", json={"channel_id": "chupchaap", "topic": "  "})
    assert r3.status_code == 400
    r4 = client.post("/api/studio/scripts/humanize", json={"channel_id": "chupchaap", "script": ""})
    assert r4.status_code == 400


def test_split_raw_script_metadata_guard_structured_screenplay():
    """Structured screenplay paste (TITLE/FORMAT/CAST/SCENE/Visual/Characters) must not
    turn metadata headers into spoken dialogue scenes."""
    from backend.app.layers.story import _split_raw_script_deterministic

    structured = (
        "TITLE: The Trap\n"
        "FORMAT: 9:16 short film\n"
        "CAST: Bunty, Boss, Coworker\n"
        "SCENE 1 - office_interior\n"
        "Visual: Bunty at desk looking at Excel sheet\n"
        "Characters: Bunty, Boss\n"
        "\n"
        "Bunty ne boss ki galti sudhaar di.\n"
        'Boss: Bade sir aaye hain.\n'
    )
    beats, meta, speakers, visual_inserts, scene_directions = _split_raw_script_deterministic(structured)
    # Metadata keys are captured, not spoken
    assert meta.get("title") == "The Trap"
    assert meta.get("format") == "9:16 short film"
    assert meta.get("cast") == "Bunty, Boss, Coworker"
    assert meta.get("visual") == "Bunty at desk looking at Excel sheet"
    assert meta.get("characters") == "Bunty, Boss"
    # No metadata noise in spoken beats
    joined_vo = " ".join(b["voiceover"] for b in beats).lower()
    assert "title:" not in joined_vo
    assert "format:" not in joined_vo
    assert "cast:" not in joined_vo
    assert "visual:" not in joined_vo
    assert "characters:" not in joined_vo
    # Real spoken lines remain
    assert any("galti sudhaar di" in b["voiceover"] for b in beats)
    assert any(b["speaker"] == "boss" and "bade sir" in b["voiceover"].lower() for b in beats)


def test_split_raw_script_plain_speaker_script_unchanged():
    """Plain `Kabir: ...` / `Boss: ...` scripts keep parsing exactly as before."""
    from backend.app.layers.story import _split_raw_script_deterministic

    plain = (
        "Kabir: Monday subah Bunty ne galat Excel sheet screen-share kar di.\n"
        "Bunty: Yeh sheet toh sahi thi na?\n"
        "Boss: Tumne yeh galat kar diya.\n"
    )
    beats, meta, speakers, visual_inserts, scene_directions = _split_raw_script_deterministic(plain)
    speakers_in_order = [b["speaker"] for b in beats]
    assert speakers_in_order == ["narrator", "bunty", "boss"]
    assert "galat excel sheet" in " ".join(b["voiceover"] for b in beats).lower()
    assert meta == {} or "title" not in meta


def test_split_raw_script_narrator_kabir_parenthesized():
    """`Narrator (Kabir): "..."` normalizes cleanly to speaker narrator/kabir."""
    from backend.app.layers.story import _split_raw_script_deterministic, _map_speaker_name

    role, display = _map_speaker_name("Narrator (Kabir)")
    assert role == "narrator"
    assert display == "Kabir"

    script = 'Narrator (Kabir): "Monday subah Bunty ne galat Excel sheet screen-share kar di."\n'
    beats, meta, speakers, visual_inserts, scene_directions = _split_raw_script_deterministic(script)
    assert beats[0]["speaker"] == "narrator"
    assert "screen-share" in beats[0]["voiceover"]
