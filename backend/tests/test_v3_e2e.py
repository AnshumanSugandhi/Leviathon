"""Comprehensive End-to-End (E2E) test suite for Leviathon Studio v3.0.

All disk writes run inside `tmp_path` with isolated `settings.data_dir` and cleared module caches,
and all external LLM / TTS / Social HTTP APIs are mocked so user data in `data/` is untouched.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from unittest.mock import patch

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

import pytest
from fastapi.testclient import TestClient

from backend.app.api.routes import clipper as clipper_routes
from backend.app.core import social_accounts, upload_scheduler
from backend.app.core.config import REPO_ROOT, settings
from backend.app.core.jobs import job_store
from backend.app.core.media import NO_WINDOW, detect_music_beats, probe, synthesize_shot_sfx_track
from backend.app.engines.clipper.layouts_and_render import FONT_FILES, build_clip_ass
from backend.app.engines.remotion_3d import qa as remotion_qa
from backend.app.engines.remotion_3d.director import direct_episode
from backend.app.layers import voice as voice_layer
from backend.app.layers.publish import sanitize_publish_pack
from backend.app.layers.story import parse_raw_script_to_storyboard, strip_ai_slop
from backend.app.main import app
from backend.app.skills.registry import compose_layer_instructions, get_skill, list_skills


def _make_synth_wav(path: Path, seconds: float = 2.0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi",
        "-i", f"sine=frequency=220:sample_rate=48000:duration={seconds:.2f}",
        "-c:a", "pcm_s16le", str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW)
    assert res.returncode == 0 and path.is_file(), f"FFmpeg WAV failed: {res.stderr}"
    return path


def _make_synth_mp4(path: Path, seconds: float = 2.0, width: int = 320, height: int = 240) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"testsrc2=size={width}x{height}:rate=24:duration={seconds:.2f}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={seconds:.2f}",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest", str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW)
    assert res.returncode == 0 and path.is_file(), f"FFmpeg MP4 failed: {res.stderr}"
    return path


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolate every disk path and in-memory store into tmp_path."""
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

    orig_clip_sessions = dict(clipper_routes._SESSIONS)
    orig_clip_workers = set(clipper_routes._LIVE_WORKERS)
    with clipper_routes._SESSION_LOCK:
        clipper_routes._SESSIONS = {}
        clipper_routes._LIVE_WORKERS = set()

    monkeypatch.setattr(upload_scheduler, "start_scheduler", lambda: None)

    with TestClient(app) as client:
        yield client, tmp_path

    with job_store._lock:
        job_store._jobs = orig_jobs
    with upload_scheduler._lock:
        upload_scheduler._items = orig_sched_items
        upload_scheduler._loaded = orig_sched_loaded
    with clipper_routes._SESSION_LOCK:
        clipper_routes._SESSIONS = orig_clip_sessions
        clipper_routes._LIVE_WORKERS = orig_clip_workers


# ------------------------------------------------------------------ Stage 1
def test_stage1_channels_and_v3_hygiene(isolated_env):
    client, _ = isolated_env
    res = client.get("/api/channels")
    assert res.status_code == 200
    channels = res.json()
    assert set(["chupchaap", "deadlock", "clipper"]).issubset(channels.keys())

    # Voice clone endpoints must be completely removed in v3.0
    assert client.get("/api/voices").status_code == 404
    assert client.post("/api/voices", json={}).status_code in (404, 405)

    # Remote GPU Colab/Kaggle files must remain intact on disk
    assert (REPO_ROOT / "backend" / "app" / "api" / "routes" / "colab.py").is_file()
    assert (REPO_ROOT / "backend" / "app" / "engines" / "colab_client.py").is_file()


# ------------------------------------------------------------------ Stage 2
def test_stage2_raw_script_verbatim_and_hook_dedupe(isolated_env):
    raw_script = "\n".join([
        "[Viraj] Office ke sabse shant employee Bunty ne aaj sabko shock kar diya.",
        "[Bunty] Rohan bhai mera annual appraisal score zero kaise dikh raha hai?",
        "[Rohan] Bunty tu check kar boss ne tera credit apne naam likh liya hai.",
        "[Boss] Bunty is quarter ka data unreliable tha isliye bonus cancel hua.",
        "[Bunty] Sir ye saara client dashboard aur automation maine hi banaya hai.",
        "[Boss] Proof kahan hai Bunty, system logs toh kuch aur bol rahe hain.",
        "[Rohan] Bunty apna backup commit history aur Slack thread khol ke dikha!",
        "[Bunty] Dekho sir timestamp ke saath har feature meri repo se deploy hua.",
        "[Boss] Ek second, ye audit log toh sabke saamne live screen pe khul gaya!",
        "[Rohan] Kya comeback mara hai Bunty, poora conference room chup ho gaya.",
        "[Viraj] Moral of the story hai ki hamesha apna work log save rakho.",
        "[Viraj] Agli office mystery ke liye abhi subscribe aur follow karo.",
    ])

    input_body_words = []
    for line in raw_script.splitlines():
        txt = line.split("]", 1)[1].strip()
        input_body_words.extend(txt.split())

    def fake_llm(layer, prompt, temperature=0.25, max_tokens=4096):
        # Intentionally return only 2 items to verify deterministic merge never drops beats 2..11
        return (
            {
                "title": "Bunty Ka Comeback",
                "description": "Audit log saves the day",
                "hashtags": ["office", "shorts"],
                "visuals": [
                    {"index": 0, "chapter": "HOOK", "expr": "curious", "action": "talk", "light": "day", "prompt": "Rahul opens"},
                    {"index": 1, "chapter": "SHOCK", "expr": "shocked", "action": "talk", "light": "day", "prompt": "Bunty checks"},
                ],
            },
            "mock-model",
            "mock",
            50,
        )

    with patch("backend.app.layers.story.call_json_llm", side_effect=fake_llm):
        result, _, _, _ = parse_raw_script_to_storyboard(
            raw_script=raw_script,
            verbal_hook="Office ke sabse shant employee Bunty ne aaj sabko shock",
            text_hook="ZERO APPRAISAL SCAM",
        )

    scenes = result["scenes"]
    output_words = " ".join(s["voiceover"] for s in scenes).split()
    assert len(output_words) == len(input_body_words)
    assert output_words == input_body_words
    for s in scenes:
        assert "\u2014" not in s["voiceover"]

    cast_by_id = {c["id"]: c for c in result["cast"]}
    assert cast_by_id["coworker"]["name"] == "Rohan"


# ------------------------------------------------------------------ Stage 3
def test_stage3_custom_vo_upload_and_overwrite_guard(isolated_env):
    client, tmp_path = isolated_env
    job = job_store.create({"topic": "Custom VO test", "channel_id": "chupchaap"}, status="draft", stage="Draft")
    jdir = Path(job["dir"])
    script = {
        "title": "Custom VO Short",
        "scenes": [
            {"chapter": "HOOK", "speaker": "bunty", "voiceover": "Scene one custom line", "expr": "shocked", "action": "talk", "light": "day", "duration": 1.0},
            {"chapter": "END", "speaker": "boss", "voiceover": "Scene two custom line", "expr": "smug", "action": "talk", "light": "day", "duration": 1.0},
        ],
    }
    job["script"] = script
    (jdir / "script.json").write_text(json.dumps(script), encoding="utf-8")
    job_store.save(job)

    wav_src = _make_synth_wav(tmp_path / "custom_in.wav", seconds=2.0)
    fake_vo = [
        {"scene": 1, "speaker": "bunty", "emotion": "shocked", "path": str(jdir / "assets" / "voice_master.wav"), "duration": 1.0, "text": "Scene one"},
        {"scene": 2, "speaker": "boss", "emotion": "smug", "path": str(jdir / "assets" / "voice_master.wav"), "duration": 1.0, "text": "Scene two"},
    ]
    fake_words = [
        {"w": "Scene", "s": 0.1, "e": 0.4, "speaker": "bunty"},
        {"w": "one", "s": 0.45, "e": 0.8, "speaker": "bunty"},
        {"w": "Scene", "s": 1.05, "e": 1.4, "speaker": "boss"},
        {"w": "two", "s": 1.45, "e": 1.9, "speaker": "boss"},
    ]

    with patch.object(voice_layer, "align_custom_vo", return_value=(fake_vo, fake_words, "custom-vo (groq-whisper-large-v3-turbo)")):
        with wav_src.open("rb") as f:
            up = client.post(f"/api/jobs/{job['id']}/layer2-upload-vo", files={"file": ("custom.wav", f, "audio/wav")})
    assert up.status_code == 200
    assert up.json()["engine"].startswith("custom-vo")
    master = jdir / "assets" / "voice_master.wav"
    assert master.is_file()
    master_bytes = master.read_bytes()

    # Edge-TTS overwrite must be rejected with HTTP 409 when custom_vo is active
    block = client.post(f"/api/jobs/{job['id']}/layer2-voice", json={"tts_engine": "edge"})
    assert block.status_code == 409
    assert master.read_bytes() == master_bytes


# ------------------------------------------------------------------ Stage 4
def test_stage4_catalog_cast_crud_and_6cue_director(isolated_env):
    client, tmp_path = isolated_env

    cat = client.get("/api/assets/catalog")
    assert cat.status_code == 200
    cat_json = cat.json()
    for key in ("sets", "characters", "actions", "styles", "cameras"):
        assert len(cat_json[key]) >= 4

    # Cast Wardrobe CRUD
    created = client.post("/api/assets/cast", json={
        "name": "HR Priya",
        "role": "Policy Enforcer",
        "outfit_style": "coat",
        "outfit_color": "#7C3AED",
        "accent_color": "#FACC15",
        "hair_style": "bun",
        "hair_color": "#1C1917",
        "accessories": ["glasses", "lanyard"],
        "scale": 0.96,
    })
    assert created.status_code == 200
    char = created.json()["character"]
    assert char["outfit_style"] == "coat" and set(char["accessories"]) == {"glasses", "lanyard"}

    updated = client.put(f"/api/assets/cast/{char['id']}", json={
        "name": "HR Priya",
        "role": "Lead Enforcer",
        "outfit_style": "hoodie",
        "outfit_color": "#0F172A",
        "accent_color": "#38BDF8",
        "hair_style": "messy",
        "hair_color": "#1C1917",
        "accessories": ["headphones", "cap"],
        "scale": 1.02,
    })
    assert updated.status_code == 200
    assert updated.json()["character"]["hair_style"] == "messy"
    assert client.delete(f"/api/assets/cast/{char['id']}").status_code == 200

    # Director 6-cue + multi-set variety + <=7.0s per-shot enforcement
    scenes = [
        {"chapter": "OFFICE", "speaker": "bunty", "voiceover": "Bunty sitting at desk checking appraisal zero!", "expr": "neutral", "action": "talk", "light": "day", "duration": 9.5},
        {"chapter": "CHAI BREAK", "speaker": "coworker", "voiceover": "Walking outside to the chai stall for evening break.", "expr": "neutral", "action": "talk", "light": "day", "duration": 4.0},
        {"chapter": "LAW REVEAL", "speaker": "narrator", "voiceover": "Law #1: Always keep receipts. Follow for part 2!", "expr": "neutral", "action": "talk", "light": "day", "duration": 4.0},
    ]
    flat_llm = {
        "title": "Variety Check",
        "set_id": "office_interior",
        "director_score": {"light": "Warm key left", "texture": "Ink grain", "depth": "Soft blur", "motion": "Ease out", "effects": "Subtle vignette", "sound": "Room tone"},
        "cast": [
            {"id": "bunty", "role": "lead", "outfit_color": "#E05A36", "hat": "curly", "scale": 1.0},
            {"id": "boss", "role": "boss", "outfit_color": "#2B4C7E", "hat": "short", "scale": 1.05},
            {"id": "coworker", "role": "friend", "outfit_color": "#2E8B57", "hat": "bun", "scale": 0.98},
        ],
        "shots": [
            {"id": f"shot_0{i+1}", "start_sec": 0.0, "end_sec": 5.0, "set_id": "office_interior", "light": "day", "camera_preset": "medium_two_shot", "actors": [{"cast_id": "bunty", "anchor": "bunty_desk", "expression": "neutral", "action": "idle", "facing": "camera"}]}
            for i in range(3)
        ],
    }
    ep_dir = tmp_path / "ep_dir"
    ep_dir.mkdir()
    with patch("backend.app.engines.remotion_3d.director.call_json_llm", return_value=(flat_llm, "m", "p", 10)):
        bp = direct_episode({"title": "Variety Check", "scenes": scenes}, [], 17.5, ep_dir)

    assert set(bp["director_score"].keys()) == {"light", "texture", "depth", "motion", "effects", "sound"}
    assert len(bp["shots"]) == 4  # 9.5s scene auto-split into two <=7.0s cuts
    assert bp["shots"][0]["set_id"] == "office_interior" and bp["shots"][0]["light"] == "day"
    assert bp["shots"][-2]["set_id"] == "indian_street_view" and bp["shots"][-2]["light"] == "golden"
    assert bp["shots"][-1]["set_id"] == "indian_street_view" and bp["shots"][-1]["actors"][0]["cast_id"] == "narrator"
    for sh in bp["shots"]:
        dur_s = (sh["b"] - sh["a"]) / bp["fps"]
        assert dur_s <= 7.0, f"Shot {sh['id']} exceeded 7.0s ({dur_s})"


# ------------------------------------------------------------------ Stage 5
def test_stage5_audio_sfx_beats_still_and_qa(isolated_env):
    client, tmp_path = isolated_env
    wav_path = _make_synth_wav(tmp_path / "beat.wav", seconds=2.0)
    mp4_path = _make_synth_mp4(tmp_path / "sample.mp4", seconds=2.0)

    beats = detect_music_beats(wav_path)
    assert isinstance(beats, list)

    shots = [
        {"id": "shot_01", "a": 0, "b": 30, "impact_kick": True, "hud_badge": {"label": "LAW"}, "sfx": ["whoosh_cut"], "actors": [{"cast_id": "bunty", "action": "walk"}]},
        {"id": "shot_02", "a": 30, "b": 60, "impact_kick": False, "sfx": ["ding_idea"], "actors": [{"cast_id": "boss", "action": "talk"}]},
    ]
    sfx_wav = synthesize_shot_sfx_track(shots, 2.0, tmp_path / "sfx.wav", room_tone="office", fps=30)
    assert sfx_wav.is_file() and sfx_wav.stat().st_size > 1000
    sfx_info = probe(sfx_wav)
    assert any(int(s.get("sample_rate") or 0) == 48000 for s in sfx_info.get("streams", []))

    qa_report = remotion_qa.check_rendered_animation(mp4_path, {"fps": 30, "shots": shots})
    assert qa_report["ok"] is True
    assert qa_report["shot_count"] == 2
    assert qa_report["over_7s_shots"] == []

    # Missing job_id must return HTTP 404
    assert client.post("/api/render/still", json={"job_id": "missing_job_id"}).status_code == 404

    # Valid still request must forward visual_style into blueprint cleanly
    captured: dict[str, Any] = {}

    def fake_still(blueprint, frame_index, output_path, **_kwargs):
        captured["blueprint"] = blueprint
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        Path(output_path).write_bytes(b"PNG")
        return Path(output_path)

    with patch("backend.app.api.routes.studio.remotion_renderer.render_still_frame", side_effect=fake_still):
        st = client.post("/api/render/still", json={
            "set_id": "office_interior",
            "character_id": "bunty",
            "visual_style": "deadlock_2d",
        })
    assert st.status_code == 200
    assert captured["blueprint"]["visual_style"] == "deadlock_2d"


# ------------------------------------------------------------------ Stage 6
def test_stage6_blueprint_save_library_isolation_and_delete(isolated_env):
    client, _ = isolated_env
    j1 = job_store.create({"topic": "Chupchaap Ep"}, status="done", stage="Ready", channel_id="chupchaap")
    j2 = job_store.create({"topic": "Deadlock Ep"}, status="done", stage="Ready", channel_id="deadlock")
    j3 = job_store.create({"topic": "Clipper Ep"}, status="running", stage="Rendering", channel_id="clipper")

    for cid, expected_id in (("chupchaap", j1["id"]), ("deadlock", j2["id"]), ("clipper", j3["id"])):
        listed = client.get(f"/api/jobs?channel_id={cid}").json()["jobs"]
        assert [j["id"] for j in listed] == [expected_id]

    bp_payload = {
        "title": "Edited Blueprint",
        "set_id": "office_interior",
        "fps": 30,
        "total_frames": 90,
        "cast": [{"id": "bunty", "role": "lead", "outfit_color": "#E05A36", "hat": "curly", "scale": 1.0}],
        "shots": [{"id": "shot_01", "a": 0, "b": 90, "set_id": "indian_street_view", "light": "golden", "camera_preset": "low_hero", "actors": [{"cast_id": "bunty", "anchor": "chai_stall", "expression": "proud", "action": "point", "facing": "camera"}]}],
    }
    put_bp = client.put(f"/api/jobs/{j1['id']}/blueprint", json={"blueprint": bp_payload})
    assert put_bp.status_code == 200
    saved_ep = json.loads((Path(j1["dir"]) / "episode.json").read_text(encoding="utf-8"))
    assert saved_ep["shots"][0]["set_id"] == "indian_street_view"

    # Running job deletion rejected with HTTP 409
    assert client.delete(f"/api/jobs/{j3['id']}").status_code == 409

    # Completed job deletion removes folder cleanly
    j1_dir = Path(j1["dir"])
    assert j1_dir.is_dir()
    del_res = client.delete(f"/api/jobs/{j1['id']}")
    assert del_res.status_code == 200 and del_res.json()["deleted"] is True
    assert not j1_dir.exists()


# ------------------------------------------------------------------ Stage 7
def test_stage7_clipper_ass_and_session_persistence(isolated_env):
    client, tmp_path = isolated_env

    layouts = client.get("/api/clipper/layouts")
    assert layouts.status_code == 200
    assert "facecam_top" in [l["id"] for l in layouts.json()["layouts"]]

    # Validate ASS generation & bundled PeakCut font file presence
    ass = build_clip_ass(
        words=[{"w": "BRO", "s": 0.1, "e": 0.4}, {"w": "WAIT", "s": 0.45, "e": 0.9}],
        start_sec=0.0,
        end_sec=2.0,
        hook_banner="WAIT FOR THIS",
        layout="facecam_top",
        caption_font="Poppins ExtraBold",
        caption_anim="pop",
    )
    assert "PlayResX: 1080" in ass and "PlayResY: 1920" in ass
    assert "Style: Cap,Poppins ExtraBold" in ass
    font_file = REPO_ROOT / "engines" / "remotion-3d" / "public" / "fonts" / FONT_FILES["Poppins ExtraBold"]
    assert font_file.is_file()

    mp4 = _make_synth_mp4(tmp_path / "vod.mp4", seconds=2.0, width=640, height=360)
    mock_words = [{"w": "Crazy", "s": 0.1, "e": 0.5}, {"w": "clutch", "s": 0.6, "e": 1.5}]
    mock_moments = [{
        "id": "m1", "title": "Clutch Moment", "hook_banner": "INSANE CLUTCH",
        "start_sec": 0.0, "end_sec": 2.0, "virality_score": 95, "reason": "High hype",
        "suggested_layout": "facecam_top", "hashtags": ["gaming", "shorts"],
        "highlight_words": ["CLUTCH"], "youtube_caption": "Clutch", "instagram_caption": "Clutch IG",
    }]

    with (
        patch.object(clipper_routes, "transcribe_audio_groq", return_value=(mock_words, "en")),
        patch.object(clipper_routes, "rank_viral_moments", return_value=mock_moments),
    ):
        with mp4.open("rb") as f:
            an = client.post("/api/clipper/analyze", data={"channel_id": "clipper", "max_clips": "3"}, files={"file": ("vod.mp4", f, "video/mp4")})
        assert an.status_code == 200
        sid = an.json()["session_id"]

        # Wait briefly for daemon worker thread to persist ready state
        sess_data: dict[str, Any] = {}
        for _ in range(40):
            r = client.get(f"/api/clipper/sessions/{sid}")
            assert r.status_code == 200
            sess_data = r.json()
            if sess_data["status"] in ("ready", "error"):
                break
            time.sleep(0.1)
        assert sess_data.get("status") == "ready", f"Unexpected clipper status: {sess_data}"

    # Simulate backend restart reload from disk session.json
    with clipper_routes._SESSION_LOCK:
        clipper_routes._SESSIONS.clear()
    reloaded = client.get("/api/clipper/sessions").json()["sessions"]
    assert any(s["session_id"] == sid and s["moments_count"] == 1 for s in reloaded)

    assert client.delete(f"/api/clipper/sessions/{sid}").status_code == 200
    assert client.get(f"/api/clipper/sessions/{sid}").status_code == 404


# ------------------------------------------------------------------ Stage 8
def test_stage8_upload_scheduler_native_youtube_and_oauth(isolated_env):
    client, _ = isolated_env

    # OAuth callback must redirect to :5173/settings, never :8765
    cb = client.get(
        "/api/publish/callback/youtube?error=access_denied",
        headers={"host": "127.0.0.1:8765"},
        follow_redirects=False,
    )
    assert cb.status_code == 303
    loc = cb.headers["location"]
    assert ":5173/settings?" in loc and ":8765" not in loc

    # Seed isolated social accounts + channel bindings in real list schema + finished job with final.mp4
    social_dir = settings.social_dir
    (social_dir / "accounts.json").write_text(json.dumps([
        {"id": "yt_test", "platform": "youtube", "name": "Test YT", "access_token": "tok", "channels": ["chupchaap"]},
        {"id": "ig_test", "platform": "instagram", "name": "Test IG", "access_token": "tok", "channels": ["chupchaap"]},
    ]), encoding="utf-8")

    job = job_store.create({"topic": "Sched Short"}, status="done", stage="Ready", channel_id="chupchaap")
    _make_synth_mp4(Path(job["dir"]) / "clips" / "final.mp4", seconds=1.5)
    job["has_video"] = True
    job_store.save(job)

    yt_calls: list[dict[str, Any]] = []

    def fake_yt_upload(**kwargs):
        yt_calls.append(kwargs)
        return "vid_123", "https://www.youtube.com/shorts/vid_123"

    with (
        patch.object(social_accounts, "youtube_upload", side_effect=fake_yt_upload),
        patch.object(social_accounts, "youtube_set_thumbnail", return_value=(True, "")),
    ):
        sched_yt = client.post("/api/publish/schedule", json={
            "job_id": job["id"],
            "platforms": ["youtube"],
            "youtube_title": "Test Scheduled Short",
            "youtube_privacy": "public",
            "scheduled_at": "2027-01-15T07:30:00Z",
            "use_native_schedule": True,
        })
    assert sched_yt.status_code == 200
    assert len(yt_calls) == 1
    assert yt_calls[0]["privacy"] == "private"
    assert yt_calls[0]["publish_at_iso"] == "2027-01-15T07:30:00Z"
    yt_item = sched_yt.json()["items"][0]
    assert yt_item["mode"] == "youtube_native" and yt_item["status"] == "scheduled"

    # Local queue auto-spacing +4h for Instagram
    ig1 = client.post("/api/publish/schedule", json={
        "job_id": job["id"], "platforms": ["instagram"], "auto_space": True, "gap_minutes": 240,
    }).json()["items"][0]
    ig2 = client.post("/api/publish/schedule", json={
        "job_id": job["id"], "platforms": ["instagram"], "auto_space": True, "gap_minutes": 240,
    }).json()["items"][0]
    assert ig2["scheduled_unix"] - ig1["scheduled_unix"] >= 240 * 60 - 5

    # Reschedule & Cancel
    upd = client.put(f"/api/publish/schedule/{ig1['id']}", json={"scheduled_at": "2027-02-01T10:00:00Z"})
    assert upd.status_code == 200 and upd.json()["item"]["scheduled_at"] == "2027-02-01T10:00:00Z"
    assert client.delete(f"/api/publish/schedule/{ig1['id']}").status_code == 200


# ------------------------------------------------------------------ Stage 9
def test_stage9_skills_registry_cap_and_anti_slop(isolated_env):
    skills = list_skills()
    assert get_skill("animation_director") is not None

    composed = compose_layer_instructions([s["id"] for s in skills], layer="director")
    assert 0 < len(composed) <= 2800

    dirty = "Let's dive in \u2014 unlock the game-changer workflow, unleash results!"
    cleaned = strip_ai_slop(dirty)
    assert "\u2014" not in cleaned
    assert "dive in" not in cleaned.lower()
    assert "unleash" not in cleaned.lower()

    pack = sanitize_publish_pack({
        "youtube": {"title": "Stop scrolling \u2014 Game changer!", "description": "Let's dive in today.", "tags": ["#shorts"]},
        "instagram": {"first_line": "Unleash this trick \u2014 wow", "caption": "In conclusion stay tuned!", "hashtags": ["reels"]},
        "pinned_comment": "Delve below \u2014 comment!",
    })
    assert "\u2014" not in pack["youtube"]["title"]
    assert "\u2014" not in pack["instagram"]["first_line"]
    assert "delve" not in pack["pinned_comment"].lower()
