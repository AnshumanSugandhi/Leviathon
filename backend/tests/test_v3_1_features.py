"""Unit & integration tests for Leviathon Studio v3.1 features.

Runs completely isolated in `tmp_path` with mocked HTTP/LLM/Remotion calls so user data
in `data/` is untouched and no external uploads occur.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

import pytest
from fastapi.testclient import TestClient

from backend.app.core import social_accounts, upload_scheduler
from backend.app.core.config import settings
from backend.app.core.jobs import job_store
from backend.app.engines.remotion_3d.director import direct_episode
from backend.app.engines.remotion_3d.schema import validate_blueprint
from backend.app.layers import publish as publish_layer
from backend.app.layers import story as story_layer
from backend.app.main import app
from backend.app.services import insights as insights_svc


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "data_dir", data_dir)

    orig_jobs = dict(job_store._jobs)
    with job_store._lock:
        job_store._jobs = {}

    orig_sched_items = list(upload_scheduler._items)
    orig_sched_loaded = upload_scheduler._loaded
    with upload_scheduler._lock:
        upload_scheduler._items = []
        upload_scheduler._loaded = False

    monkeypatch.setattr(upload_scheduler, "start_scheduler", lambda: None)

    with TestClient(app) as client:
        yield client, data_dir, tmp_path

    with job_store._lock:
        job_store._jobs = orig_jobs
    with upload_scheduler._lock:
        upload_scheduler._items = orig_sched_items
        upload_scheduler._loaded = orig_sched_loaded


def test_director_props_validation_and_clamping(tmp_path: Path):
    words = [
        {"w": "Bunty", "s": 0.0, "e": 0.5, "speaker": "bunty"},
        {"w": "chai", "s": 0.5, "e": 1.2, "speaker": "bunty"},
        {"w": "boss", "s": 1.5, "e": 2.2, "speaker": "boss"},
    ]
    raw_bp = {
        "title": "Props Validation Test",
        "set_id": "office_interior",
        "cast": [
            {"id": "bunty", "role": "protagonist", "outfit_color": "#E05A36"},
            {"id": "boss", "role": "boss", "outfit_color": "#2B4C7E"},
        ],
        "shots": [
            {
                "id": "shot_01",
                "start_sec": 0.0,
                "end_sec": 2.5,
                "set_id": "indian_street_view",
                "light": "golden",
                "camera_preset": "establishing_wide",
                # Unknown key + duplicates + >3 props must clamp cleanly to 3 valid unique props
                "props": ["invalid_laser", "scooter", "chai_cup", "scooter", "auto_rickshaw", "laptop"],
                "actors": [{"cast_id": "bunty", "anchor": "chai_stall", "expression": "smug", "action": "talk"}],
            }
        ],
    }
    validated = validate_blueprint(raw_bp, total_duration=2.5, words=words)
    shot0 = validated["shots"][0]
    assert shot0["props"] == ["scooter", "chai_cup", "auto_rickshaw"]
    assert len(shot0["props"]) <= 3

    # Verify Director populates contextual props on street vs office shots
    script = {
        "title": "Office Tea",
        "scenes": [
            {"chapter": "Desk", "voiceover": "Bunty laptop excel report!", "speaker": "bunty", "expr": "worried", "action": "talk", "duration": 2.0},
            {"chapter": "Chai", "voiceover": "Chai tapri scooter break!", "speaker": "narrator", "expr": "smug", "action": "walk", "duration": 2.0},
        ],
    }
    mock_llm_out = {
        "title": "Office Tea",
        "set_id": "office_interior",
        "cast": [
            {"id": "bunty", "name": "Bunty", "role": "protagonist", "outfit_color": "#E05A36"},
            {"id": "narrator", "name": "Rahul", "role": "storyteller", "outfit_color": "#D97706"},
        ],
        "shots": [
            {"id": "shot_01", "start_sec": 0.0, "end_sec": 2.0, "set_id": "office_interior", "light": "day", "camera_preset": "medium_two_shot", "actors": [{"cast_id": "bunty", "anchor": "bunty_desk", "expression": "worried", "action": "talk"}]},
            {"id": "shot_02", "start_sec": 2.0, "end_sec": 4.0, "set_id": "indian_street_view", "light": "golden", "camera_preset": "tracking_side", "actors": [{"cast_id": "narrator", "anchor": "chai_stall", "expression": "smug", "action": "walk"}]},
        ],
    }
    with patch("backend.app.engines.remotion_3d.director.call_json_llm", return_value=(mock_llm_out, "mock", "mock", 10)):
        bp = direct_episode(script, words, total_duration=4.0, job_dir=tmp_path)
    assert "laptop" in bp["shots"][0]["props"]
    assert len(bp["shots"][0]["props"]) <= 3
    assert any(p in bp["shots"][1]["props"] for p in ("chai_cup", "scooter"))
    assert len(bp["shots"][1]["props"]) <= 3


def test_ig_reel_skill_wired_in_story_and_publish():
    captured: list[str] = []

    def fake_compose(skill_ids, layer=""):
        captured.extend(list(skill_ids))
        return "compact-skills"

    with (
        patch.object(story_layer, "compose_layer_instructions", side_effect=fake_compose),
        patch.object(story_layer, "call_json_llm", return_value=({"hooks": [{"hook": "Test hook"}]}, "m", "p", 5)),
    ):
        story_layer.generate_hooks(topic="Office twist")
    assert "ig_reel" in captured
    assert "cartoon_3d_short" in captured
    assert "hook_writer" in captured

    pub_captured: list[str] = []
    with (
        patch.object(publish_layer, "compose_layer_instructions", side_effect=lambda s, layer="": (pub_captured.extend(s) or "pack")),
        patch.object(publish_layer, "call_json_llm", return_value=({"youtube": {"title": "Hi", "description": "D", "tags": ["a"]}, "instagram": {"first_line": "Wait", "caption": "Cap", "hashtags": ["h"]}}, "m", "p", 5)),
    ):
        publish_layer.optimize_publish_pack(topic="Office twist", script={"title": "T", "scenes": []})
    assert "ig_reel" in pub_captured and "youtube_publishing" in pub_captured


def test_live_insights_cache_and_needs_reauth(isolated_env):
    client, data_dir, _ = isolated_env

    # Seed fake connected accounts bound to chupchaap
    accounts_path = data_dir / "social" / "accounts.json"
    accounts_path.parent.mkdir(parents=True, exist_ok=True)
    accounts_path.write_text(
        json.dumps([
            {
                "id": "yt_test1",
                "platform": "youtube",
                "name": "ChupChaap YT",
                "channels": ["chupchaap"],
                "access_token": "tok_yt",
                "refresh_token": "ref_yt",
                "expires": time.time() + 3600,
            },
            {
                "id": "ig_test1",
                "platform": "instagram",
                "name": "@chupchaap_ig",
                "channels": ["chupchaap"],
                "user_id": "17841",
                "token": "tok_ig",
                "token_time": time.time(),
            },
        ]),
        encoding="utf-8",
    )

    def _resp(code: int, payload: dict[str, Any]):
        return SimpleNamespace(status_code=code, json=lambda: payload, text=json.dumps(payload))

    # 1) Simulate missing scopes (HTTP 403) -> graceful needs_reauth without crashing
    def fake_get_403(url: str, **kwargs):
        return _resp(403, {"error": {"message": "insufficient scope"}})

    with patch.object(insights_svc.httpx, "get", side_effect=fake_get_403):
        r1 = client.get("/api/insights/live?channel_id=chupchaap&days=28&refresh=true")
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["needs_reauth"] is True
    assert d1["source"] == "needs_reauth"
    assert set(d1["reauth_platforms"]) == {"youtube", "instagram"}

    # 2) Simulate live analytics API responses + verify 15-min file cache hit
    call_count = {"n": 0}

    def fake_get_live(url: str, **kwargs):
        call_count["n"] += 1
        params = kwargs.get("params") or {}
        if "youtubeanalytics.googleapis.com" in url:
            if params.get("dimensions") == "video":
                return _resp(200, {"rows": [["vid_abc", 12500, 38.4, 86.2, 920, 44, 180]]})
            return _resp(200, {"rows": [[12500, 38.4, 86.2, 920, 44, 180, 310]]})
        if "youtube/v3/videos" in url:
            return _resp(200, {"items": [{"id": "vid_abc", "snippet": {"title": "Bunty Excel Trap", "publishedAt": "2026-12-08T07:30:00Z"}}]})
        if url.endswith("/media"):
            return _resp(200, {"data": [{"id": "reel_1", "caption": "Reel Hook Line", "permalink": "https://ig.test/reel_1", "timestamp": "2026-12-08T07:30:00Z", "like_count": 300, "comments_count": 12}]})
        if url.endswith("/insights"):
            return _resp(200, {"data": [{"name": "plays", "values": [{"value": 4200}]}, {"name": "shares", "values": [{"value": 65}]}, {"name": "saved", "values": [{"value": 88}]}]})
        return _resp(404, {})

    with patch.object(insights_svc.httpx, "get", side_effect=fake_get_live):
        r2 = client.get("/api/insights/live?channel_id=chupchaap&days=28&refresh=true")
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["source"] == "live"
        assert d2["needs_reauth"] is False
        assert d2["totals"]["views"] == 16700
        assert d2["totals"]["saves"] == 88
        assert d2["totals"]["subscribers_gained"] == 310
        assert d2["totals"]["best_posting_hour_ist"] == "13:00 IST"
        assert len(d2["top_videos"]) == 2
        prev_calls = call_count["n"]

        # Second call without refresh=true must hit insights_cache.json
        r3 = client.get("/api/insights/live?channel_id=chupchaap&days=28")
        assert r3.status_code == 200
        assert r3.json()["source"] == "cached"
        assert call_count["n"] == prev_calls
        assert (data_dir / "social" / "insights_cache.json").is_file()


def test_live_insights_sameday_left_join(isolated_env):
    """Data API v3 -> Analytics left-join shows same-day uploads immediately with retention=None and updates totals."""
    from datetime import datetime, timezone

    client, data_dir, _ = isolated_env
    accounts_path = data_dir / "social" / "accounts.json"
    accounts_path.parent.mkdir(parents=True, exist_ok=True)
    accounts_path.write_text(
        json.dumps([
            {
                "id": "yt_sameday",
                "platform": "youtube",
                "name": "ChupChaap YT",
                "channels": ["chupchaap"],
                "access_token": "tok_yt",
                "refresh_token": "ref_yt",
                "expires": time.time() + 3600,
            }
        ]),
        encoding="utf-8",
    )

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    old_iso = "2026-12-01T07:30:00Z"

    def _resp(code: int, payload: dict[str, Any]):
        return SimpleNamespace(status_code=code, json=lambda: payload, text=json.dumps(payload))

    def fake_get(url: str, **kwargs):
        params = kwargs.get("params") or {}
        if "youtube/v3/channels" in url:
            return _resp(200, {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU_123"}}}]})
        if "youtube/v3/playlistItems" in url:
            return _resp(200, {
                "items": [
                    {"contentDetails": {"videoId": "vid_today"}},
                    {"contentDetails": {"videoId": "vid_old"}},
                ]
            })
        if "youtube/v3/videos" in url:
            return _resp(200, {
                "items": [
                    {
                        "id": "vid_today",
                        "snippet": {"title": "Today Fresh Short", "publishedAt": now_iso},
                        "statistics": {"viewCount": "340", "likeCount": "28", "commentCount": "4"},
                        "contentDetails": {"duration": "PT42S"},
                    },
                    {
                        "id": "vid_old",
                        "snippet": {"title": "Older Viral Short", "publishedAt": old_iso},
                        # Live Data API viewCount (1500) is higher than lagged Analytics views (1000)
                        "statistics": {"viewCount": "1500", "likeCount": "95", "commentCount": "9"},
                        "contentDetails": {"duration": "PT48S"},
                    },
                ]
            })
        if "youtubeanalytics.googleapis.com" in url:
            if params.get("dimensions") == "video":
                # Today's Short has NOT landed in Analytics yet!
                return _resp(200, {"rows": [["vid_old", 1000, 41.0, 88.0, 80, 6, 12]]})
            return _resp(200, {"rows": [[1000, 41.0, 88.0, 80, 6, 12, 25]]})
        return _resp(404, {})

    with patch.object(insights_svc.httpx, "get", side_effect=fake_get):
        res = client.get("/api/insights/live?channel_id=chupchaap&days=28&refresh=true")

    assert res.status_code == 200
    data = res.json()
    top = data["top_videos"]
    assert len(top) == 2

    # Sorted newest first: vid_today at index 0
    assert top[0]["id"] == "vid_today"
    assert top[0]["is_new"] is True
    assert top[0]["views"] == 340
    assert top[0]["likes"] == 28
    assert top[0]["retention"] is None
    assert top[0]["avg_view_percentage"] is None
    assert top[0]["shares"] == 0

    # vid_old keeps higher viewCount (1500 vs 1000) + Analytics retention (88.0%)
    assert top[1]["id"] == "vid_old"
    assert top[1]["views"] == 1500
    assert top[1]["retention"] == 88.0
    assert top[1]["shares"] == 12

    # Summary KPIs reflect today's Short + live counts, while Avg Retention ignores Pending vid_today
    assert data["totals"]["views"] == 1840
    assert data["totals"]["likes"] == 123
    assert data["totals"]["avg_view_percentage"] == 88.0
    assert data["totals"]["avg_view_duration_sec"] == 41.0


def test_autonomous_series_pipeline_and_hard_review_gate(isolated_env):
    client, data_dir, _ = isolated_env

    # Bind a connected YouTube account to chupchaap so final approval can auto-schedule cleanly
    accounts_path = data_dir / "social" / "accounts.json"
    accounts_path.parent.mkdir(parents=True, exist_ok=True)
    accounts_path.write_text(
        json.dumps([
            {
                "id": "yt_chup1",
                "platform": "youtube",
                "name": "ChupChaap Official",
                "channels": ["chupchaap"],
                "access_token": "tok_yt",
                "refresh_token": "ref_yt",
                "expires": time.time() + 3600,
            }
        ]),
        encoding="utf-8",
    )

    # 1) Generate Scripts (todo -> scripted)
    gen_llm_payload = {
        "episodes": [
            {
                "title": "The Hidden CC Email",
                "premise": "Bunty CCs the client by mistake.",
                "script_text": "[Bunty] Sir sheet bhej di.\n[Boss] Kis ko bheji?!",
            }
        ]
    }
    with patch("backend.app.services.series_pipeline.call_json_llm", return_value=(gen_llm_payload, "m", "p", 10)):
        rg = client.post("/api/series/chupchaap/generate-scripts", json={"count": 1})
    assert rg.status_code == 200
    assert rg.json()["series"]["episodes"][0]["status"] == "scripted"

    # 2) Bulk Upload Scripts (-> queued)
    ru = client.post(
        "/api/series/chupchaap/upload-scripts",
        json={
            "scripts": ["Title: Chai Break Trap\n[Bunty] Sir chai piyo.\n[Rahul] Game over boss."],
            "queue_immediately": True,
        },
    )
    assert ru.status_code == 200
    eps = ru.json()["series"]["episodes"]
    assert len(eps) == 2
    ep_id = eps[1]["episode_id"]
    assert eps[1]["status"] == "queued"

    # 3) Run Autonomous Queue (must run sequentially & stop strictly at needs_review)
    def fake_parse_raw(raw_script: str, **kwargs):
        return (
            {
                "title": "Chai Break Trap",
                "scenes": [
                    {"chapter": "HOOK", "voiceover": "Sir chai piyo.", "speaker": "bunty", "expr": "smug", "action": "talk", "duration": 2.0},
                    {"chapter": "END", "voiceover": "Game over boss.", "speaker": "narrator", "expr": "proud", "action": "point", "duration": 2.0},
                ],
                "cast": [],
            },
            "mock",
            "mock",
            5,
        )

    def fake_run_pipeline(job: dict[str, Any]):
        jdir = Path(job["dir"])
        clips = jdir / "clips"
        clips.mkdir(parents=True, exist_ok=True)
        (clips / "final.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42")
        (clips / "thumbnail.jpg").write_bytes(b"\xff\xd8\xff\xd9")
        job["blueprint"] = {
            "director_score": {
                "light": "Warm key", "texture": "Matte", "depth": "Soft haze",
                "motion": "Ease out", "effects": "Rim", "sound": "Chai stall",
            }
        }
        job["qa"] = {"passed": True, "duration_ok": True, "black_frames": 0}
        job["seo"] = {
            "youtube": {"title": "Chai Break Trap #shorts", "description": "Office comedy", "tags": ["office", "shorts"]},
            "instagram": {"first_line": "Chai pe game over!", "caption": "Watch till end", "hashtags": ["reels"]},
        }
        job["status"] = "done"
        job["stage"] = "Ready"
        job["progress"] = 1.0
        job_store.save(job)

    with (
        patch("backend.app.services.series_pipeline.story.parse_raw_script_to_storyboard", side_effect=fake_parse_raw),
        patch("backend.app.services.series_pipeline.run_pipeline", side_effect=fake_run_pipeline),
    ):
        rr = client.post("/api/series/chupchaap/run-queue", json={"episode_ids": [ep_id]})
        assert rr.status_code == 200
        # Wait briefly for single-worker JobStore thread to finish mock pipeline
        for _ in range(40):
            s_cur = client.get("/api/series/chupchaap").json()
            target_ep = next(e for e in s_cur["episodes"] if e["episode_id"] == ep_id)
            if target_ep["status"] in ("needs_review", "rejected"):
                break
            time.sleep(0.05)

    assert target_ep["status"] == "needs_review"
    assert target_ep["qa_summary"]["passed"] is True

    # HARD REVIEW GATE CHECK: Nothing must exist in upload_scheduler / schedule.json before Approve!
    sched_before = client.get("/api/publish/schedule").json()
    assert sched_before["items"] == []

    # 4) Reject with note & requeue check
    r_rej = client.post(
        f"/api/series/chupchaap/episodes/{ep_id}/reject",
        json={"note": "Sharpen Shot 2", "requeue": False},
    )
    assert r_rej.status_code == 200
    assert r_rej.json()["status"] == "rejected"
    assert client.get("/api/publish/schedule").json()["items"] == []

    # 5) Approve & Auto-Schedule -> enqueues into upload_scheduler.py
    with patch.object(social_accounts, "youtube_upload", return_value=("yt_vid_999", "https://youtube.com/shorts/yt_vid_999")):
        r_app = client.post(
            f"/api/series/chupchaap/episodes/{ep_id}/approve",
            json={"platforms": ["youtube"], "preferred_time_ist": "13:00", "use_native_schedule": True},
        )
    assert r_app.status_code == 200
    app_data = r_app.json()
    assert app_data["ok"] is True
    assert len(app_data["schedule_items"]) == 1
    assert app_data["schedule_items"][0]["platform"] == "youtube"
    assert app_data["schedule_items"][0]["mode"] == "youtube_native"

    sched_after = client.get("/api/publish/schedule").json()
    assert len(sched_after["items"]) == 1
    s_final = client.get("/api/series/chupchaap").json()
    approved_ep = next(e for e in s_final["episodes"] if e["episode_id"] == ep_id)
    assert approved_ep["status"] == "approved"


def test_road_prop_and_gapfree_whisper_mapping(tmp_path: Path):
    from backend.app.engines.remotion_3d.schema import BUILTIN_PROPS
    from backend.app.layers.voice import _map_whisper_words_to_scenes

    assert "road" in BUILTIN_PROPS
    bp = validate_blueprint(
        {
            "title": "Road Check",
            "set_id": "indian_street_view",
            "cast": [{"id": "bunty", "role": "protagonist", "outfit_color": "#E05A36"}],
            "shots": [
                {
                    "id": "shot_01",
                    "start_sec": 0.0,
                    "end_sec": 3.0,
                    "light": "golden",
                    "camera_preset": "establishing_wide",
                    "props": ["road", "scooter", "car"],
                    "actors": [{"cast_id": "bunty", "anchor": "chai_stall", "expression": "smug", "action": "talk"}],
                }
            ],
        },
        total_duration=3.0,
        words=[{"w": "Road", "s": 0.0, "e": 0.8, "speaker": "bunty"}],
    )
    assert bp["shots"][0]["props"] == ["road", "scooter", "car"]

    # Gap-free voiceovers + clamped k_toks != m_wh captions
    scenes = [
        {"voiceover": "Bunty ran outside fast today", "speaker": "bunty", "expr": "smug"},
        {"voiceover": "Boss shouted loudly", "speaker": "boss", "expr": "angry"},
    ]
    # Note leading 0.25s silence, 1.4s inter-scene pause (1.65..3.05), trailing gap (4.20..5.00), and m_wh != k_toks
    raw_words = [
        {"w": "Bunty", "s": 0.25, "e": 0.60},
        {"w": "ran", "s": 0.65, "e": 1.00},
        {"w": "fast", "s": 1.05, "e": 1.65},
        {"w": "Boss", "s": 3.05, "e": 3.55},
        {"w": "shouted", "s": 3.60, "e": 4.20},
    ]
    vos, tagged = _map_whisper_words_to_scenes(raw_words, scenes, tmp_path / "voice_master.wav", total_dur=5.0)
    assert vos[0]["start_s"] == 0.0
    assert vos[0]["end_s"] == vos[1]["start_s"]  # zero inter-scene dead gap!
    assert vos[0]["end_s"] == pytest.approx((1.65 + 3.05) / 2.0, abs=0.01)
    assert vos[-1]["end_s"] == 5.0

    # Scene 1 (k_toks=5 != m_wh=3) captions must stay strictly inside [0.25 .. 1.65]
    s1_words = [w for w in tagged if w["speaker"] == "bunty"]
    assert len(s1_words) == 5
    assert s1_words[0]["s"] >= 0.25
    assert s1_words[-1]["e"] <= 1.65


def test_align_audio_groq_whisper_short_prompt_and_chunking(tmp_path: Path):
    from backend.app.layers import voice as voice_layer

    wav = tmp_path / "long_vo.wav"
    wav.write_bytes(b"RIFF")
    long_scenes = [
        {"voiceover": "Bunty stepped into the boss cabin with a confident smile " * 8, "speaker": "bunty", "expr": "smug"},
        {"voiceover": "Rahul explained the hidden law cleanly at the chai stall.", "speaker": "narrator", "expr": "proud"},
    ]

    seen_prompts: list[str] = []
    chunk_calls: list[str] = []

    def fake_post(url: str, headers=None, files=None, data=None, timeout=None):
        seen_prompts.append(str(data.get("prompt") or ""))
        assert data.get("language") == "en"
        assert len(seen_prompts[-1]) <= 160
        fname = files["file"][0]
        chunk_calls.append(fname)
        # Return chunk-local word timestamps starting around 1.0s & 8.0s
        return SimpleNamespace(
            status_code=200,
            json=lambda: {
                "words": [
                    {"word": "Bunty", "start": 1.0, "end": 1.5},
                    {"word": "Rahul", "start": 8.0, "end": 8.6},
                ]
            },
            text="",
        )

    def fake_ffmpeg(args: list[str]):
        out_path = Path(args[-1])
        out_path.write_bytes(b"RIFF")
        return SimpleNamespace(returncode=0, stderr="")

    with (
        patch.object(voice_layer, "get_channel_api_key", return_value="gsk_test"),
        patch.object(voice_layer, "probe", return_value={"duration": 40.0}),
        patch.object(voice_layer, "run_ffmpeg", side_effect=fake_ffmpeg),
        patch.object(voice_layer.httpx, "post", side_effect=fake_post),
    ):
        vos, words = voice_layer.align_audio_groq_whisper(wav, long_scenes)

    assert len(chunk_calls) == 2  # 40s audio -> 25s + 15s chunks
    assert all(len(p) <= 160 for p in seen_prompts)
    assert vos[0]["start_s"] == 0.0
    assert vos[-1]["end_s"] == 40.0
    assert words[-1]["e"] > 25.0  # second chunk shifted by +25.0s!


# ------------------------------------------------------------------ Layer 01: Visual Insert & 3D Scene Direction Parsing
def test_visual_insert_parsing_whatsapp_chat():
    from backend.app.layers.story import _parse_visual_insert

    # Test WhatsApp Chat parsing - using the expected format with Type: prefix
    result = _parse_visual_insert(
        "Type: whatsapp_chat | title: Management Group | sender: Rohan | lines: ✅ Server live / ✅ Zero downtime / ✅ Client deck ready | start: 5.0 | dur: 4.0"
    )
    assert result["type"] == "whatsapp_chat"
    assert result["title"] == "Management Group"
    assert result["sender"] == "Rohan"
    assert result["lines"] == ["✅ Server live", "✅ Zero downtime", "✅ Client deck ready"]
    assert result["start_offset_s"] == 5.0
    assert result["duration_s"] == 4.0


def test_visual_insert_parsing_notification():
    from backend.app.layers.story import _parse_visual_insert

    result = _parse_visual_insert(
        "Type: notification | title: System Alert | lines: New message from Boss / Appraisal cycle started | start: 2.5 | dur: 3.0"
    )
    assert result["type"] == "notification"
    assert result["title"] == "System Alert"
    assert result["sender"] == ""
    assert result["lines"] == ["New message from Boss", "Appraisal cycle started"]
    assert result["start_offset_s"] == 2.5
    assert result["duration_s"] == 3.0


def test_visual_insert_parsing_checklist_card():
    from backend.app.layers.story import _parse_visual_insert

    result = _parse_visual_insert(
        "Type: checklist_card | title: Sprint Goals | lines: Finish API design / Write tests / Deploy to staging | start: 0.0 | dur: 5.0"
    )
    assert result["type"] == "checklist_card"
    assert result["title"] == "Sprint Goals"
    assert result["lines"] == ["Finish API design", "Write tests", "Deploy to staging"]


def test_visual_insert_parsing_law_card():
    from backend.app.layers.story import _parse_visual_insert

    result = _parse_visual_insert(
        "Type: law_card | title: Labor Law Section 42 | lines: Employee rights protected / No retaliation allowed | start: 10.0 | dur: 6.0"
    )
    assert result["type"] == "law_card"
    assert result["title"] == "Labor Law Section 42"
    assert result["lines"] == ["Employee rights protected", "No retaliation allowed"]


def test_visual_insert_type_inference():
    from backend.app.layers.story import _parse_visual_insert

    # Test type inference from title when type not explicitly provided
    result = _parse_visual_insert("WhatsApp Group Chat | lines: Hello / World")
    assert result["type"] == "whatsapp_chat"
    assert result["title"] == "WhatsApp Group Chat"

    result = _parse_visual_insert("System Notification | lines: Alert")
    assert result["type"] == "notification"

    result = _parse_visual_insert("My Checklist Card | lines: Item 1")
    assert result["type"] == "checklist_card"

    # "law" is checked after "card" in inference, so use "Legal Law" without "Card"
    result = _parse_visual_insert("Legal Law | lines: Clause 1")
    assert result["type"] == "law_card"


def test_scene_direction_parsing_full():
    from backend.app.layers.story import _parse_scene_direction

    result = _parse_scene_direction(
        "set: boardroom | props: coffee_cup,phone,laptop | lighting: spotlight | blocking: foreground_bg_blur | pose: bunty=leaning,boss=presenting | expr: bunty=smirk,boss=stressed"
    )
    assert result["set"] == "boardroom"
    assert result["props"] == ["coffee_cup", "phone", "laptop"]
    assert result["lighting"] == "spotlight"
    assert result["blocking"] == "foreground_bg_blur"
    assert result["character_poses"]["bunty"] == {"pose": "leaning", "expression": "smirk"}
    assert result["character_poses"]["boss"] == {"pose": "presenting", "expression": "stressed"}


def test_scene_direction_parsing_partial():
    from backend.app.layers.story import _parse_scene_direction

    # Test with only some fields
    result = _parse_scene_direction("set: indian_street_view | lighting: dramatic_dim")
    assert result["set"] == "indian_street_view"
    assert result["lighting"] == "dramatic_dim"
    assert "blocking" not in result
    assert "props" not in result
    assert "character_poses" not in result


def test_scene_direction_parsing_props_normalization():
    from backend.app.layers.story import _parse_scene_direction

    result = _parse_scene_direction("props: Coffee Cup, Phone, Laptop Stand")
    # Props should be lowercased and spaces replaced with underscores
    assert result["props"] == ["coffee_cup", "phone", "laptop_stand"]


def test_scene_direction_parsing_blocking_validation():
    from backend.app.layers.story import _parse_scene_direction

    result = _parse_scene_direction("blocking: solo_focus")
    assert result["blocking"] == "solo_focus"

    # Invalid blocking should be ignored
    result = _parse_scene_direction("blocking: invalid_value")
    assert "blocking" not in result


def test_scene_direction_parsing_lighting_validation():
    from backend.app.layers.story import _parse_scene_direction

    result = _parse_scene_direction("lighting: spotlight")
    assert result["lighting"] == "spotlight"

    result = _parse_scene_direction("lighting: invalid")
    assert "lighting" not in result


def test_scene_direction_parsing_character_poses_with_only_expr():
    from backend.app.layers.story import _parse_scene_direction

    result = _parse_scene_direction("expr: bunty=happy,boss=angry")
    assert result["character_poses"]["bunty"] == {"expression": "happy"}
    assert result["character_poses"]["boss"] == {"expression": "angry"}


def test_scene_direction_parsing_character_poses_with_only_pose():
    from backend.app.layers.story import _parse_scene_direction

    result = _parse_scene_direction("pose: bunty=sitting,boss=standing")
    assert result["character_poses"]["bunty"] == {"pose": "sitting"}
    assert result["character_poses"]["boss"] == {"pose": "standing"}


def test_integration_parse_raw_script_with_visual_inserts_and_scene_directions(tmp_path: Path):
    from backend.app.layers.story import parse_raw_script_to_storyboard, _split_raw_script_deterministic

    # Create a mock script with visual inserts and scene directions
    raw_script = """# EPISODE: Test Episode
## HOOK
Bunty: "Office mein aaj kuch alag hai."

## SHOCK
Boss: "Bunty, tumne appraisal kaise maanga?!"

Visual Insert: Type: whatsapp_chat | title: Management Group | sender: Rohan | lines: ✅ Server live / ✅ Zero downtime / ✅ Client deck ready | start: 5.0 | dur: 4.0

Visual / 3D Scene: set: boardroom | props: coffee_cup,phone,laptop | lighting: spotlight | blocking: foreground_bg_blur | pose: bunty=leaning,boss=presenting | expr: bunty=smirk,boss=stressed

## RESOLUTION
Bunty: "Sir, maine toh sirf chai maangi thi."
"""

    # Test the deterministic splitting directly to verify visual inserts and scene directions are extracted
    locked_beats, meta, speaker_names, visual_inserts, scene_directions = _split_raw_script_deterministic(raw_script)
    
    # Check visual inserts were parsed
    assert len(visual_inserts) == 1
    vi = visual_inserts[0]
    assert vi["type"] == "whatsapp_chat"
    assert vi["title"] == "Management Group"
    assert vi["sender"] == "Rohan"
    assert vi["lines"] == ["✅ Server live", "✅ Zero downtime", "✅ Client deck ready"]
    assert vi["start_offset_s"] == 5.0
    assert vi["duration_s"] == 4.0

    # Check scene directions were parsed
    assert len(scene_directions) == 1
    sd = scene_directions[0]
    assert sd["set"] == "boardroom"
    assert sd["props"] == ["coffee_cup", "phone", "laptop"]
    assert sd["lighting"] == "spotlight"
    assert sd["blocking"] == "foreground_bg_blur"
    assert sd["character_poses"]["bunty"] == {"pose": "leaning", "expression": "smirk"}
    assert sd["character_poses"]["boss"] == {"pose": "presenting", "expression": "stressed"}

    # Now test the full parse with mocked LLM
    with patch("backend.app.layers.story.call_json_llm") as mock_llm:
        # Mock LLM to return a simple structured response
        mock_llm.return_value = {
            "scenes": [
                {"index": 0, "chapter": "HOOK", "speaker": "bunty", "voiceover": "Office mein aaj kuch alag hai.", "expr": "curious", "action": "talk", "light": "day", "prompt": "Bunty enters office", "duration": 3.0},
                {"index": 1, "chapter": "SHOCK", "speaker": "boss", "voiceover": "Bunty, tumne appraisal kaise maanga?!", "expr": "shocked", "action": "talk", "light": "day", "prompt": "Boss reacts", "duration": 4.0},
                {"index": 2, "chapter": "RESOLUTION", "speaker": "bunty", "voiceover": "Sir, maine toh sirf chai maangi thi.", "expr": "smug", "action": "talk", "light": "day", "prompt": "Bunty smirks", "duration": 3.0},
            ],
            "cast": [
                {"id": "bunty", "name": "Bunty", "role": "protagonist", "outfit_color": "#E05A36"},
                {"id": "boss", "name": "Boss", "role": "antagonist", "outfit_color": "#2B4C7E"},
            ],
        }

        result, _, _, _ = parse_raw_script_to_storyboard(
            raw_script=raw_script,
            verbal_hook="Office ke sabse shant employee Bunty ne aaj sabko shock",
            text_hook="ZERO APPRAISAL SCAM",
        )

    # Check that the result has the expected structure
    scenes = result["scenes"]
    assert len(scenes) >= 3  # At least the 3 main scenes
    # The visual inserts and scene directions should be merged into the appropriate scenes
    # by the LLM processing (which we mocked)


