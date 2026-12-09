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
