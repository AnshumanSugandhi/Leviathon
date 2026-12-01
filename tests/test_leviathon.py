"""End-to-end tests for Leviathon AI Short & Long Video Studio."""
import base64
import os
import shutil
import sys
import tempfile
import types
from pathlib import Path

os.environ["PEAKCUT_DATA"] = tempfile.mkdtemp(prefix="lev-test-")
os.environ.update(DATABASE_URL="", PEAKCUT_ACCOUNTS="0", PEAKCUT_FETCH_MODEL="0", PEAKCUT_UPDATE_CHECK="0")
sys.path.insert(0, ".")

from fastapi.testclient import TestClient  # noqa: E402
from studio import accounts, ai, auth, ctx, db, jobs, media  # noqa: E402
from leviathon import pipeline, providers, router, scriptgen, server, videogen, voiceover  # noqa: E402

db.init()
fails = []


def check(name, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  got {got!r}"))
    if not ok:
        fails.append(name)


u = auth.local_user()
with ctx.as_user(u.id):
    # 1. Providers catalog & persistence
    saved = providers.save({
        "video_provider": "gemini_omni",
        "video_key": "AIzaSyFakeKey12345678",
        "image_provider": "gemini_banana",
        "tts_provider": "gemini_tts",
        "tts_voice": "Kore",
    })
    check("providers.save sets gemini_omni", saved["video_provider"], "gemini_omni")
    check("providers.save masks video key", saved["video_has_key"] and saved["video_key_hint"] == "5678", True)
    check("providers.save sets gemini_banana", saved["image_provider"], "gemini_banana")
    check("providers.save sets gemini_tts", saved["tts_provider"], "gemini_tts")

    # 2. Verify Gemini Omni 1.2 Flash & Nano Banana 2.1 SDK integration via mocked genai.Client
    import google.genai as real_genai
    calls = []

    class FakeInteractions:
        def create(self, **kw):
            calls.append(kw)
            if kw.get("response_format", {}).get("type") == "video":
                return types.SimpleNamespace(output_video=types.SimpleNamespace(data=base64.b64encode(b"\x00\x00\x00\x18ftypmp42" + b"0" * 5000).decode()))
            return types.SimpleNamespace(output_image=types.SimpleNamespace(data=base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 1500).decode(), mime_type="image/png"))

    orig_client = real_genai.Client
    real_genai.Client = lambda **kw: types.SimpleNamespace(interactions=FakeInteractions())
    try:
        tmp_g = Path(os.environ["PEAKCUT_DATA"]) / "gmock"
        vo = videogen._gemini_omni_video("AIzaFakeKey12345678", "", "neon city", 12, tmp_g, "s0", "9:16")
        check("gemini_omni calls gemini-omni-1.2-flash", calls[-1]["model"], "gemini-omni-1.2-flash")
        check("gemini_omni sends 9:16 + 12s", (calls[-1]["response_format"]["aspect_ratio"], calls[-1]["response_format"]["duration"]), ("9:16", "12s"))
        check("gemini_omni writes mp4 file", Path(vo["path"]).is_file(), True)

        im = videogen._gemini_banana("AIzaFakeKey12345678", "space nebula", tmp_g, "s1", 6, "16:9")
        check("gemini_banana calls gemini-nano-banana-2.1", calls[-1]["model"], "gemini-nano-banana-2.1")
        check("gemini_banana writes png file", Path(im["path"]).is_file(), True)
    finally:
        real_genai.Client = orig_client

    # 3. Long script scaling
    sc = scriptgen.tidy_script({
        "title": "Deep Dive",
        "description": "Explainer",
        "hashtags": ["#ai", "space"],
        "scenes": [{"prompt": "a", "voiceover": "one", "duration": 5}, {"prompt": "b", "voiceover": "two", "duration": 5}],
    }, target_duration=600)
    check("scriptgen strips # from hashtags", sc["hashtags"], ["ai", "space"])
    check("scriptgen scales long video to 600s", round(sum(s["duration"] for s in sc["scenes"])), 600)

    # 4. End-to-end Leviathon pipeline render (offline Motion Cards + silent voiceover -> 16:9 MP4)
    providers.save({"video_provider": "none", "image_provider": "motion", "tts_provider": "edge"})
    tmp_aud = Path(os.environ["PEAKCUT_DATA"]) / "aud.mp3"
    voiceover.silent(tmp_aud, 2.0)
    orig_vo_all = voiceover.generate_all
    voiceover.generate_all = lambda lines, jd, on_progress=None, **kw: [
        {"path": str(tmp_aud), "duration": 2.0, "words": [{"w": "Leviathon", "s": 0.1, "e": 0.8}, {"w": "Rocks", "s": 0.9, "e": 1.6}]}
        for _ in lines
    ]
    try:
        job = pipeline.create_video_job({
            "topic": "Black holes explained",
            "aspect": "16:9",
            "duration": 300,
            "scenes": 1,
            "visual_engine": "motion",
            "script": {
                "title": "Black Holes Explained",
                "description": "Deep space guide",
                "hashtags": ["space"],
                "scenes": [{"prompt": "black hole", "image_prompt": "black hole", "voiceover": "Leviathon Rocks", "duration": 2.0}],
            },
        })
        pipeline.run_video_job(job)
    finally:
        voiceover.generate_all = orig_vo_all

    done_j = jobs.get(job["id"])
    check("pipeline finishes job", done_j["status"], "done")
    mp4_path = Path(done_j["dir"]) / "clips" / "final.mp4"
    check("pipeline writes clips/final.mp4", mp4_path.is_file(), True)
    pr = media.probe(mp4_path)
    check("16:9 output is 1920x1080", (pr["width"], pr["height"]), (1920, 1080))

    # 5. FastAPI server routes
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    check("GET /healthz", client.get("/healthz").json()["app"], "Leviathon")
    check("GET / returns Leviathon HTML", "Leviathon" in client.get("/").text, True)
    st = client.get("/api/state")
    check("GET /api/state returns 200", st.status_code, 200)
    check("GET /api/state includes created video", any(x["id"] == job["id"] for x in st.json()["jobs"]), True)
    # /api/sync with matching string version must NOT return jobs (prevents UI form reset)
    sync_same = client.get(f"/api/sync?v={st.json()['v']}")
    check("GET /api/sync unchanged omits jobs", "jobs" not in sync_same.json(), True)
    check("GET /media streams mp4", client.get(f"/media/{job['id']}/final.mp4").status_code, 200)
    pat = client.patch(f"/api/videos/{job['id']}", headers={"Origin": "http://127.0.0.1:8765"}, json={"title": "Updated Space Video"})
    check("PATCH /api/videos updates title", pat.status_code == 200 and pat.json()["title"] == "Updated Space Video", True)

    # 6. Multi-provider AI pool (no 1-provider=1-model limit), full catalog routing & 404 fix
    hdrs = {"Origin": "http://127.0.0.1:8765"}
    many_or = [f"openrouter/model-{i:02d}" for i in range(18)] + ["google/gemini-2.5-flash", "openai/gpt-4o-mini", "anthropic/claude-3.7-sonnet"]
    p1 = client.post("/api/ai-pool", headers=hdrs, json={
        "provider": "openrouter",
        "key": "sk-or-FakeOpenRouterKey1234",
        "discovered": many_or,
    })
    p2 = client.post("/api/ai-pool", headers=hdrs, json={
        "provider": "gemini",
        "key": "AIzaFakeBackupGemini1234",
        "discovered": ["gemini-4-neon", "gemini-4-hydrogen", "gemini-3.5-flash-lite"],
    })
    check("ai-pool adds primary and backup without forcing 1 model", p1.status_code == 200 and p2.status_code == 200 and len(p2.json()["pool"]) == 2, True)
    check("ai-pool labels roles properly", [x["role"] for x in p2.json()["pool"]], ["Primary", "Backup #1"])

    backup_id = p2.json()["pool"][1]["id"]

    # Smart capability selection per task + full un-capped candidate list across all providers
    mat = client.get("/api/layers/config").json()["layers"]
    by_lid = {x["id"]: x for x in mat}
    check("All >20 models returned across all providers (no 12-model cap)", len(by_lid["story"]["candidates"]) >= 24, True)
    check("Task hooks auto-picks top creative model", by_lid["hooks"]["selected"]["model"], "gemini-4-neon")
    check("Task story auto-picks frontier reasoning model", by_lid["story"]["selected"]["model"], "gemini-4-neon")
    check("Task seo auto-picks fast low-cost SEO model", by_lid["seo"]["selected"]["model"], "gemini-3.5-flash-lite")

    # Different models pinned per task from different providers simultaneously
    or_id = p1.json()["pool"][0]["id"]
    gem_id = p2.json()["pool"][1]["id"]
    multi_pin = client.put("/api/layers/config", headers=hdrs, json={
        "hooks": {"mode": "manual", "provider_id": or_id, "model": "anthropic/claude-3.7-sonnet"},
        "story": {"mode": "manual", "provider_id": gem_id, "model": "gemini-4-neon"},
        "seo": {"mode": "manual", "provider_id": or_id, "model": "openai/gpt-4o-mini"},
    }).json()["layers"]
    mp_map = {x["id"]: x["selected"]["model"] for x in multi_pin}
    check("Different models assigned per task (hooks/story/seo)", (mp_map["hooks"], mp_map["story"], mp_map["seo"]), ("anthropic/claude-3.7-sonnet", "gemini-4-neon", "openai/gpt-4o-mini"))
    client.put("/api/layers/config", headers=hdrs, json={"hooks": {"mode": "auto"}, "story": {"mode": "auto"}, "seo": {"mode": "auto"}})

    # Verify Backup #1 Test sends request strictly to Google Gemini URL with Gemini key (NEVER OpenRouter -> 404!)
    import httpx as real_httpx
    orig_httpx_post = real_httpx.post
    http_hits = []

    class FakeResp:
        def __init__(self, status, data):
            self.status_code = status
            self._data = data
            self.text = ""
        def json(self):
            return self._data

    def fake_post(url, **kw):
        http_hits.append((url, kw.get("headers") or {}, kw.get("json") or {}))
        if "generativelanguage.googleapis.com" in url:
            body_txt = str(kw.get("json") or "")
            if "ONE JSON object" in body_txt and "hooks" not in body_txt:
                return FakeResp(200, {"candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}], "usageMetadata": {"promptTokenCount": 5, "totalTokenCount": 9}})
            if "gemini-4-neon" in url or "hooks" in body_txt:
                hooks_payload = '{"hooks": [{"hook": "Wait until second 4", "angle": "Curiosity Gap", "score": 96, "why_it_works": "Opens with an immediate puzzle."}]}'
                return FakeResp(200, {"candidates": [{"content": {"parts": [{"text": hooks_payload}]}}], "usageMetadata": {"promptTokenCount": 12, "totalTokenCount": 40}})
        if "upload/youtube/v3/thumbnails/set" in url:
            return FakeResp(200, {"kind": "youtube#thumbnailSetResponse"})
        if "openrouter.ai" in url:
            return FakeResp(404, {"error": {"message": "No endpoints found for gemini-4-hydrogen"}})
        return FakeResp(200, {"choices": [{"message": {"content": '{"ok": true}'}}], "usage": {"prompt_tokens": 5, "completion_tokens": 4}})

    real_httpx.post = fake_post
    try:
        t_res = client.post(f"/api/ai-pool/{backup_id}/test", headers=hdrs)
        check("Backup #1 test returns 200 without hitting OpenRouter", t_res.status_code == 200 and t_res.json()["ok"], True)
        check("Backup #1 hit generativelanguage.googleapis.com", any("generativelanguage.googleapis.com" in u for u, *_ in http_hits), True)

        # Layer 1: 10 Viral Hooks endpoint
        hk_res = client.post("/api/layers/hooks", headers=hdrs, json={"topic": "Why deep sea fish glow", "aspect": "9:16", "count": 10})
        check("POST /api/layers/hooks returns scored hooks", hk_res.status_code == 200 and hk_res.json()["hooks"][0]["score"] == 96, True)

        # Layer 4: High-CTR Thumbnail restyle + regenerate
        th_res = client.post(f"/api/videos/{job['id']}/thumbnail", headers=hdrs, json={"headline": "99% MISS THIS", "overlay_text": True, "reuse_raw": True})
        check("POST /api/videos/{id}/thumbnail updates cover jpg", th_res.status_code == 200 and (Path(done_j["dir"]) / "clips" / "final.jpg").is_file(), True)

        # Layer 5: YouTube custom thumbnail attachment
        ok_th, _why = accounts.youtube_set_thumbnail({"id": "acc1", "access_token": "tok", "expires": 9999999999}, "vid123", Path(done_j["dir"]) / "clips" / "final.jpg")
        check("youtube_set_thumbnail uploads cover cleanly", ok_th, True)
    finally:
        real_httpx.post = orig_httpx_post

    # Layer config manual pin & reset to auto
    lp = client.put("/api/layers/config", headers=hdrs, json={"story": {"mode": "manual", "provider_id": p1.json()["pool"][0]["id"], "model": "openai/gpt-4o-mini"}})
    check("PUT /api/layers/config pins manual override", next(x for x in lp.json()["layers"] if x["id"] == "story")["selected"]["model"], "openai/gpt-4o-mini")
    lp2 = client.put("/api/layers/config", headers=hdrs, json={"story": {"mode": "auto"}})
    check("PUT /api/layers/config resets to auto", next(x for x in lp2.json()["layers"] if x["id"] == "story")["selected"]["model"], "gemini-4-neon")

    # Fallback test via stateless call_layer_text
    orig_direct = router.call_provider_direct
    tried_models = []

    def fake_direct(entry, model, prompt, schema, **kw):
        tried_models.append((entry["provider"], model))
        if model == "gemini-4-neon":
            raise RuntimeError("429 quota exceeded")
        return {"ok": True}, 10, 5

    router.call_provider_direct = fake_direct
    try:
        res_fb, used_m, _tok = providers.call_script_with_fallback("test", {})
        check("fallback tries next highest-ranked model across chain", (tried_models[0], res_fb["ok"], used_m != ""), (("gemini", "gemini-4-neon"), True, True))
    finally:
        router.call_provider_direct = orig_direct

    # 7. Dedicated 5-layer routes, favicon, preview tools, scenes & SEO
    check("GET /favicon.ico returns 200", client.get("/favicon.ico").status_code, 200)
    check("GET /app/layer-1..5 serve SPA cleanly", all(client.get(f"/app/layer-{i}").status_code == 200 for i in range(1, 6)), True)

    orig_gen_vo = voiceover.generate_voiceover
    voiceover.generate_voiceover = lambda text, idx=0, out_dir=None, **kw: (
        voiceover.silent(Path(out_dir) / "voice-99.mp3", 1.2) or {"path": str(Path(out_dir) / "voice-99.mp3"), "duration": 1.2, "words": [{"w": "Audition", "s": 0.1, "e": 0.6}]}
    )
    try:
        vp = client.post("/api/layers/voice/preview", headers=hdrs, json={"text": "Audition"})
        check("POST /api/layers/voice/preview returns playable mp3", vp.status_code == 200 and client.get(vp.json()["audio_url"].split("?")[0]).status_code == 200, True)
    finally:
        voiceover.generate_voiceover = orig_gen_vo

    visp = client.post("/api/layers/visuals/preview", headers=hdrs, json={"prompt": "crystal tower", "engine": "motion", "visual_style": "3d_animation"})
    check("POST /api/layers/visuals/preview streams image", visp.status_code == 200 and client.get(visp.json()["media_url"].split("?")[0]).status_code == 200, True)

    thp = client.post("/api/layers/thumbnail/preview", headers=hdrs, json={"title": "Test Title", "headline": "TOP SECRET", "engine": "motion", "accent_color": "cyan", "text_pos": "top", "font_scale": "large"})
    check("POST /api/layers/thumbnail/preview streams jpg", thp.status_code == 200 and client.get(thp.json()["thumb_url"].split("?")[0]).status_code == 200, True)

    sc_list = client.get(f"/api/videos/{job['id']}/scenes")
    check("GET /api/videos/{id}/scenes lists scenes + asset url", sc_list.status_code == 200 and len(sc_list.json()["scenes"]) == 1, True)
    sc_reg = client.post(f"/api/videos/{job['id']}/scene/0", headers=hdrs, json={"prompt": "updated neon sun", "engine": "motion", "reassemble": False})
    check("POST /api/videos/{id}/scene/0 regenerates asset cleanly", sc_reg.status_code == 200 and client.get(sc_reg.json()["asset_url"]).status_code == 200, True)

    orig_seo_direct = router.call_provider_direct
    router.call_provider_direct = lambda e, m, p, s, **kw: ({"title": "SEO Optimized Title", "description": "Sharper summary", "hashtags": ["seo", "ai"]}, 8, 6)
    try:
        seo_res = client.post(f"/api/videos/{job['id']}/seo", headers=hdrs)
        check("POST /api/videos/{id}/seo updates title", seo_res.status_code == 200 and seo_res.json()["job"]["title"] == "SEO Optimized Title", True)
    finally:
        router.call_provider_direct = orig_seo_direct

    # 8. Pre-downloaded voice samples, Layer 4 cross-model fix, :batch filtering, recovery & delete
    vs_res = client.get("/api/voices/sample/en-GB-SoniaNeural")
    check("GET /api/voices/sample/en-GB-SoniaNeural returns audio/mpeg", vs_res.status_code == 200 and "audio/" in vs_res.headers.get("content-type", ""), True)

    sc_batch, _ = router.score_text_model("openrouter", "google/gemini-4-neon:batch", "story")
    check("score_text_model skips :batch models", sc_batch < 0, True)

    providers.save({"video_provider": "none", "image_provider": "pollinations", "image_model": "flux", "tts_provider": "edge"})
    called_banana_models = []
    orig_banana = videogen._gemini_banana
    def spy_banana(key, prompt, out_dir, stem, dur, aspect, model=""):
        called_banana_models.append(model)
        return videogen._styled_card(out_dir, stem, dur, (640, 360))
    videogen._gemini_banana = spy_banana
    try:
        videogen.generate_scene_asset({"prompt": "test", "duration": 3}, 0, Path(os.environ["PEAKCUT_DATA"]) / "tiso", aspect="16:9", engine="gemini_banana", prefer_image=True)
        check("generate_scene_asset does not leak 'flux' into gemini_banana", called_banana_models == ["gemini-nano-banana-2.1"], True)
    finally:
        videogen._gemini_banana = orig_banana

    # Recover an interrupted job that already rendered final.mp4
    done_j["status"] = "running"
    done_j["progress"] = 0.88
    done_j["clips"] = []
    jobs.save(done_j)
    pipeline.recover_interrupted_jobs()
    check("recover_interrupted_jobs finishes Layer 4-5 cleanly", jobs.get(done_j["id"])["status"], "done")

    del_res = client.delete(f"/api/videos/{job['id']}", headers=hdrs)
    check("DELETE /api/videos/{id} removes job cleanly", del_res.status_code == 200 and jobs.get(job["id"]) is None, True)

    from leviathon import motionfx
    mfx_mp4 = Path(os.environ["PEAKCUT_DATA"]) / "mfx_test" / "scene_00.mp4"
    mfx_out = motionfx.render_motion_scene(
        "the origin of the universe and the drop of desire",
        out_mp4=mfx_mp4,
        dur=2.0,
        aspect="9:16",
        idx=0,
        chapter="ORIGIN",
    )
    check("motionfx renders valid animated MP4 asset", mfx_out["kind"] == "video" and mfx_mp4.exists() and mfx_mp4.stat().st_size > 10000, True)

print("ALL PASSED" if not fails else f"{len(fails)} failed: {fails}")
db.engine.dispose()
shutil.rmtree(os.environ["PEAKCUT_DATA"], ignore_errors=True)
sys.exit(1 if fails else 0)
