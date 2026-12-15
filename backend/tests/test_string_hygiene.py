"""String hygiene & script-import fixes: no {next_num} leaks, no markup/Devanagari in Romanized output."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.layers import script_quality, story
from backend.app.layers.story import sanitize_romanized_line


# ------------------------------------------------------------------ 1. missing episode number never leaks {next_num}


def test_resolve_series_cta_no_episode_strips_all_braces():
    """No episode number -> resolved CTA must be brace-free (never {next_num})."""
    info = script_quality.resolve_series_cta("just a random office story", channel_id="chupchaap")
    assert info["episode_number"] is None
    assert info["next_number"] is None
    resolved = info["resolved_cta"]
    assert "{" not in resolved and "}" not in resolved, resolved
    assert "{next_num}" not in resolved
    # Clean Romanized Hinglish fallback
    assert resolved.strip(), "fallback CTA must not be empty"


def test_resolve_series_cta_all_placeholder_variants_resolved():
    """{next_num}, {N}, {ep}, {law_no} all substituted when episode parses."""
    info = script_quality.resolve_series_cta("Law 3 office trap", cta_template="Part {next_num} / {N} / {ep} / {law_no} follow karo!", channel_id="chupchaap")
    assert info["episode_number"] == 3
    assert info["resolved_cta"] == "Part 4 / 4 / 4 / 4 follow karo!"
    assert "{" not in info["resolved_cta"] and "}" not in info["resolved_cta"]


def test_storyboard_prompt_has_no_literal_next_num_when_no_episode():
    """generate_storyboard prompt must not inject a literal {next_num} when no episode parses."""
    captured = {}

    def fake_llm(layer, prompt, temperature=0.5, max_tokens=4096, **kw):
        captured["prompt"] = prompt
        scenes = [
            {"chapter": "Hook", "prompt": "Bunty talks", "image_prompt": "office", "voiceover": "Monday subah galat Excel khul di.", "speaker": "narrator", "expr": "deadpan", "action": "talk", "light": "day", "duration": 5.0}
            for _ in range(4)
        ]
        return {"title": "Trap", "description": "d", "hashtags": [], "thumbnail_prompt": "p", "thumbnail_text": "TRAP", "scenes": scenes}, "m", "p", 10

    with patch.object(story, "call_json_llm", side_effect=fake_llm):
        story.generate_storyboard(topic="Bunty office story", scenes=4, channel_id="chupchaap", recent_jobs=[])
    prompt = captured["prompt"]
    assert "{next_num}" not in prompt, prompt[:1500]


# ------------------------------------------------------------------ 2. [Boss]/<Speaker1>/Devanagari stripped from storyboards & captions


def test_sanitizer_strips_bracket_and_angle_prefixes():
    assert sanitize_romanized_line("[Boss] नमस्ते {next_num} hello") == "hello"
    assert sanitize_romanized_line("<Speaker1> लॉ 8 test line") == "8 test line"
    assert sanitize_romanized_line("<Scene> Bunty: yeh galat hai") == "yeh galat hai"
    assert sanitize_romanized_line("Boss: client call freeze ho gayi") == "client call freeze ho gayi"
    assert sanitize_romanized_line("नमस्ते, how are you?") == "how are you?"


def test_sanitizer_never_returns_next_num():
    assert "{next_num}" not in sanitize_romanized_line("follow for {next_num}")
    assert "{" not in sanitize_romanized_line("{N} ke liye {ep} {law_no}")


def test_generate_storyboard_strips_devanagari_from_final_scene():
    """Devanagari anchor label must never concatenate into a Romanized voiceover."""
    captured = {}

    def fake_llm(layer, prompt, temperature=0.5, max_tokens=4096, **kw):
        captured["prompt"] = prompt
        scenes = [
            {"chapter": "Hook", "prompt": "Bunty talks", "image_prompt": "office", "voiceover": "लॉ 8 ka yahi sach hai.", "speaker": "narrator", "expr": "deadpan", "action": "talk", "light": "day", "duration": 5.0}
            for _ in range(4)
        ]
        return {"title": "Trap", "description": "d", "hashtags": [], "thumbnail_prompt": "p", "thumbnail_text": "TRAP", "scenes": scenes}, "m", "p", 10

    with patch.object(story, "call_json_llm", side_effect=fake_llm):
        out, _m, _p, _t = story.generate_storyboard(
            topic="लॉ 8 office trap", scenes=4, channel_id="chupchaap", recent_jobs=[]
        )
    final_vo = out["scenes"][-1]["voiceover"]
    assert not any("\u0900" <= ch <= "\u097f" for ch in final_vo), final_vo
    assert "{next_num}" not in final_vo


def test_sync_words_to_shots_sanitizes_whisper_devanagari():
    from backend.app.engines.remotion_3d import renderer

    dialogue = "HR ne bola hike ka budget nahi hai"
    blueprint = {
        "fps": 30,
        "shots": [
            {"id": "shot_01", "scene_index": 1, "speaker": "hr", "dialogue": dialogue, "start_sec": 0.0, "end_sec": 5.0},
        ],
    }
    # Whisper returns Devanagari text; caption must use sanitized Roman tokens.
    words = [
        {"w": "एचआर", "s": 0.2, "e": 1.2, "scene_index": 1, "speaker": "hr"},
        {"w": "नहीं", "s": 1.3, "e": 2.4, "scene_index": 1, "speaker": "hr"},
    ]
    synced = renderer._sync_words_to_shots(blueprint, words)
    assert all(not any("\u0900" <= ch <= "\u097f" for ch in w["w"]) for w in synced), [w["w"] for w in synced]


def test_normalize_scenes_strips_devanagari_and_placeholders():
    from backend.app.api.routes.studio import _normalize_scenes

    scenes = _normalize_scenes([
        {"chapter": "लॉ 8 {next_num}", "speaker": "boss", "voiceover": "[Boss] नमस्ते hello {N}", "prompt": "<Scene> office briefing"},
    ])
    s = scenes[0]
    assert not any("\u0900" <= ch <= "\u097f" for ch in s["voiceover"]), s["voiceover"]
    assert "{next_num}" not in s["voiceover"] and "{N}" not in s["voiceover"]
    assert "[Boss]" not in s["voiceover"]
    assert "<Scene>" not in s["prompt"]


# ------------------------------------------------------------------ 3. /import-script parses [boss] and Boss: into distinct speakers


def _make_job():
    from backend.app.core.jobs import job_store
    return job_store.create(
        {"topic": "Imported office trap", "channel_id": "chupchaap"},
        status="draft", stage="Draft", channel_id="chupchaap",
    )


def test_import_script_parses_bracket_and_colon_speakers():
    from fastapi.testclient import TestClient
    from backend.app.core.jobs import job_store
    from backend.app.main import app

    job = _make_job()
    try:
        client = TestClient(app, raise_server_exceptions=False)
        raw = (
            "[boss] Ye hisaab galat hai, Bunty!\n"
            "Bunty: Sorry sir, mera galti nahi.\n"
            "[coworker] Sir, client call pe freeze ho gaye.\n"
            "<narrator> Trap Rahul ke liye tha.\n"
        )
        r = client.post(f"/api/jobs/{job['id']}/import-script", json={"raw_script": raw})
        assert r.status_code == 200, r.text[:500]
        data = r.json()
        speakers = [sc["speaker"] for sc in data["script"]["scenes"]]
        assert "boss" in speakers, speakers
        assert "bunty" in speakers, speakers
        assert "coworker" in speakers, speakers
        assert "narrator" in speakers, speakers
        # Voiceover lines are clean (no [Boss]/Boss:/<narrator> prefixes, no Devanagari)
        vos = [sc["voiceover"] for sc in data["script"]["scenes"]]
        assert all(not any("\u0900" <= ch <= "\u097f" for ch in v) for v in vos), vos
        assert all("{" not in v and "}" not in v for v in vos), vos
        assert all(not v.startswith("[") and not v.startswith("<") for v in vos), vos
        # Durations are auto-computed (words/2.6 clamped 1.8-10.0), not hardcoded 5.0
        assert all(sc["duration"] != 5.0 for sc in data["script"]["scenes"]), [sc["duration"] for sc in data["script"]["scenes"]]
        assert all(1.8 <= sc["duration"] <= 10.0 for sc in data["script"]["scenes"]), [sc["duration"] for sc in data["script"]["scenes"]]
    finally:
        job_store.delete(job["id"])
