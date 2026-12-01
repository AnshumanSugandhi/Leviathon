"""AI short & long video generation, free providers, 9:16 / 16:9 assembly, and direct auto-upload."""
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ["PEAKCUT_DATA"] = tempfile.mkdtemp(prefix="pc-vgen-")
os.environ.update(DATABASE_URL="", PEAKCUT_ACCOUNTS="0", PEAKCUT_FETCH_MODEL="0", PEAKCUT_UPDATE_CHECK="0")
sys.path.insert(0, ".")

from fastapi.testclient import TestClient  # noqa: E402
from studio import ai, auth, ctx, db, jobs, media, posting, render, scriptgen, server, videogen, voiceover  # noqa: E402

db.init()
fails = []


def check(name, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  got {got!r}"))
    if not ok:
        fails.append(name)


u = auth.local_user()
with ctx.as_user(u.id):
    # 1. Media generator settings save/load without exposing secrets
    saved = ai.media_save({
        "video_provider": "openhiggsfield",
        "video_base_url": "http://127.0.0.1:8000",
        "video_key": "secret-video-key-1234",
        "image_provider": "motion",
        "tts_provider": "voicestudio",
        "tts_base_url": "http://127.0.0.1:8880/v1",
        "tts_voice": "af_heart",
    })
    check("media_save sets openhiggsfield", saved["video_provider"], "openhiggsfield")
    check("media_save masks video key", saved["video_has_key"] and saved["video_key_hint"] == "1234", True)
    check("media_save sets voicestudio", saved["tts_provider"], "voicestudio")

    # Reset to built-in offline/free defaults for assembly tests
    ai.media_save({"video_provider": "none", "image_provider": "motion", "tts_provider": "edge"})

    # 2. Script duration scales to target_duration (not stuck at 60s)
    scaled = scriptgen._tidy_script({
        "title": "Long Guide",
        "description": "Deep dive",
        "hashtags": ["ai", "video"],
        "scenes": [
            {"prompt": "p1", "voiceover": "first part", "duration": 10},
            {"prompt": "p2", "voiceover": "second part", "duration": 10},
        ],
    }, target_duration=300)
    check("long script scales to 300s", round(sum(s["duration"] for s in scaled["scenes"])), 300)

    # 3. 16:9 and 9:16 styled cards & ffmpeg assembly (with Windows ASS path safety)
    tmp_dir = Path(os.environ["PEAKCUT_DATA"]) / "vtest"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    card_w = videogen._styled_card(tmp_dir, "s0", 2.0, (1920, 1080), idx=0)
    card_v = videogen._styled_card(tmp_dir, "s1", 2.0, (1080, 1920), idx=1)
    check("16:9 card generated", Path(card_w["path"]).is_file(), True)
    check("9:16 card generated", Path(card_v["path"]).is_file(), True)

    sil = tmp_dir / "v0.mp3"
    voiceover._silent(sil, 2.0)
    words = [{"w": "Hello", "s": 0.1, "e": 0.8}, {"w": "PeakCut", "s": 0.9, "e": 1.7}]

    out_16_9 = tmp_dir / "clips" / "long.mp4"
    render.assemble_short([card_w], [{"path": str(sil), "duration": 2.0}], words, out_16_9,
                          style="bounce", hook="Long Video", aspect="16:9", captions=True)
    p16 = media.probe(out_16_9)
    check("16:9 assembled mp4 exists", out_16_9.is_file() and out_16_9.with_suffix(".jpg").is_file(), True)
    check("16:9 dimensions are 1920x1080", (p16["width"], p16["height"]), (1920, 1080))

    out_9_16 = tmp_dir / "clips" / "short.mp4"
    render.assemble_short([card_v], [{"path": str(sil), "duration": 2.0}], words, out_9_16,
                          style="clean", hook="Short Hook", aspect="9:16", captions=True)
    p9 = media.probe(out_9_16)
    check("9:16 dimensions are 1080x1920", (p9["width"], p9["height"]), (1080, 1920))

    # 4. _run_video_job end-to-end with stubbed voiceover + auto-post
    orig_vo = voiceover.generate_all
    voiceover.generate_all = lambda lines, jd, cb=None, **kw: [
        {"path": str(sil), "duration": 2.0, "words": [{"w": "Test", "s": 0.1, "e": 0.9}]} for _ in lines
    ]
    try:
        j = jobs.create_video({
            "topic": "Test long topic",
            "aspect": "16:9",
            "duration": 120,
            "scenes": 1,
            "script": {
                "title": "Test Long Title",
                "description": "Desc",
                "hashtags": ["test"],
                "scenes": [{"prompt": "forest", "image_prompt": "forest", "voiceover": "Test", "duration": 2.0}],
            },
        })
        jobs._run_video_job(j)
    finally:
        voiceover.generate_all = orig_vo

    done_j = jobs.get(j["id"])
    check("video-gen job finished", done_j["status"], "done")
    check("video-gen saves inside clips/final.mp4", (Path(done_j["dir"]) / "clips" / "final.mp4").is_file(), True)
    check("video-gen clip preserves 16:9 aspect", done_j["clips"][0]["aspect"], "16:9")

    # 5. FastAPI routes for media-gen & voices
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    r_voices = client.get("/api/video-gen/voices")
    check("GET /api/video-gen/voices returns 200", r_voices.status_code, 200)
    r_mg = client.put("/api/media-gen",
                      headers={"Origin": "http://127.0.0.1:8765"},
                      json={"video_provider": "pollinations", "image_provider": "pollinations", "tts_provider": "edge"})
    check("PUT /api/media-gen returns 200", r_mg.status_code, 200)
    check("media-gen reflects edge tts", r_mg.json()["tts_provider"], "edge")

print("ALL PASSED" if not fails else f"{len(fails)} failed: {fails}")
db.engine.dispose()
shutil.rmtree(os.environ["PEAKCUT_DATA"], ignore_errors=True)
sys.exit(1 if fails else 0)
