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

    # 4. End-to-end Leviathon pipeline render (offline HyperFrames + silent voiceover -> 16:9 MP4)
    providers.save({"video_provider": "none", "image_provider": "hyperframes", "tts_provider": "edge"})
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
            "visual_engine": "hyperframes",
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

        # Layer 1: 10 Viral Hooks endpoint (with video_skill + visual_style + notes)
        hk_res = client.post("/api/layers/hooks", headers=hdrs, json={
            "topic": "Why deep sea fish glow", "aspect": "9:16", "count": 10,
            "video_skill": "ai_explainer_hud", "visual_style": "flat_vector", "notes": "Fast punchy tone",
        })
        check("POST /api/layers/hooks returns scored hooks", hk_res.status_code == 200 and hk_res.json()["hooks"][0]["score"] == 96, True)
        check("POST /api/layers/hooks passes notes & skill to prompt", any("Fast punchy tone" in str(b) and "Explainer" in str(b) for _, _, b in http_hits), True)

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

    visp = client.post("/api/layers/visuals/preview", headers=hdrs, json={"prompt": "crystal tower", "engine": "hyperframes", "visual_style": "3d_animation"})
    check("POST /api/layers/visuals/preview streams video/image", visp.status_code == 200 and client.get(visp.json()["media_url"].split("?")[0]).status_code == 200, True)

    thp = client.post("/api/layers/thumbnail/preview", headers=hdrs, json={"title": "Test Title", "headline": "TOP SECRET", "engine": "hyperframes", "accent_color": "cyan", "text_pos": "top", "font_scale": "large"})
    check("POST /api/layers/thumbnail/preview streams jpg", thp.status_code == 200 and client.get(thp.json()["thumb_url"].split("?")[0]).status_code == 200, True)

    sc_list = client.get(f"/api/videos/{job['id']}/scenes")
    check("GET /api/videos/{id}/scenes lists scenes + asset url", sc_list.status_code == 200 and len(sc_list.json()["scenes"]) == 1, True)
    sc_reg = client.post(f"/api/videos/{job['id']}/scene/0", headers=hdrs, json={"prompt": "updated neon sun", "engine": "hyperframes", "reassemble": False})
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

    # Persistent Layer 1 draft & Saved Storyboards library across reloads
    dr_res = client.put("/api/storyboards/draft", headers=hdrs, json={
        "topic": "Mythological snakes",
        "chosen_hook": "Wait until you see Jormungandr.",
        "script": {
            "title": "Mythological Snakes",
            "aspect": "9:16",
            "lang": "en",
            "scenes": [{"chapter": "WORLD SERPENT", "prompt": "colossal serpent", "voiceover": "Wait until you see Jormungandr.", "duration": 6}],
        },
    })
    check("PUT /api/storyboards/draft saves active draft", dr_res.status_code == 200 and dr_res.json()["draft"]["topic"] == "Mythological snakes", True)
    st_after = client.get("/api/state").json()
    check("GET /api/state returns persisted l1_draft", st_after.get("l1_draft", {}).get("script", {}).get("title") == "Mythological Snakes", True)

    sb_save = client.post("/api/storyboards", headers=hdrs, json={
        "topic": "Mythological snakes",
        "title": "Mythological Snakes Saved",
        "chosen_hook": "Wait until you see Jormungandr.",
        "script": st_after["l1_draft"]["script"],
    })
    sb_id = sb_save.json()["storyboard"]["id"]
    check("POST /api/storyboards saves to library", sb_save.status_code == 200 and len(sb_save.json()["storyboards"]) == 1, True)
    sb_del = client.delete(f"/api/storyboards/{sb_id}", headers=hdrs)
    check("DELETE /api/storyboards/{id} removes saved storyboard", sb_del.status_code == 200 and len(sb_del.json()["storyboards"]) == 0, True)

    from leviathon import hyperframes_engine, whisper_align
    check("hyperframes_engine picks celestial_strata/subterranean_vault/sacred_lotus", (
        hyperframes_engine.pick_archetype("Seven upper Lokas ascending realm") == "celestial_strata"
        and hyperframes_engine.pick_archetype("Patala underworld serpent realm") == "subterranean_vault"
        and hyperframes_engine.pick_archetype("Sacred Vedic lotus yantra") == "sacred_lotus"
    ), True)
    hf_mp4 = Path(os.environ["PEAKCUT_DATA"]) / "hf_test" / "scene_00.mp4"
    hf_out = hyperframes_engine.render_scene(
        "Seven upper Lokas ascending celestial realms",
        out_mp4=hf_mp4,
        dur=2.0,
        aspect="9:16",
        idx=0,
        chapter="14 LOKAS",
    )
    check("hyperframes_engine renders valid animated MP4 asset", hf_out["kind"] == "video" and hf_mp4.exists() and hf_mp4.stat().st_size > 10000, True)

    # Hybrid Whisper word alignment test (mocked faster-whisper -> sherpa -> API fallback chain)
    orig_fw = whisper_align._faster_whisper_words
    whisper_align._faster_whisper_words = lambda p, lang="en": [{"w": "Hello", "s": 0.1, "e": 0.4}, {"w": "HyperFrames", "s": 0.45, "e": 0.9}]
    try:
        wh_words = whisper_align.transcribe_words(tmp_aud, lang="en")
        check("whisper_align returns faster-whisper words first", [w["w"] for w in wh_words], ["Hello", "HyperFrames"])
    finally:
        whisper_align._faster_whisper_words = orig_fw

    # Verify Whisper fallback chain reaches Whisper API when local engines return empty
    whisper_align._faster_whisper_words = lambda p, lang="en": []
    orig_sherpa = whisper_align._sherpa_words
    whisper_align._sherpa_words = lambda p, lang="en": []
    orig_api_wh = whisper_align._api_whisper_words
    whisper_align._api_whisper_words = lambda p, lang="en": [{"w": "Fallback", "s": 0.0, "e": 0.5}]
    try:
        wh_fb = whisper_align.transcribe_words(tmp_aud, lang="en")
        check("whisper_align falls back cleanly across hybrid chain", [w["w"] for w in wh_fb], ["Fallback"])
    finally:
        whisper_align._faster_whisper_words = orig_fw
        whisper_align._sherpa_words = orig_sherpa
        whisper_align._api_whisper_words = orig_api_wh

    sc_sonnet, _ = router.score_text_model("openrouter", "anthropic/claude-sonnet-5.5", "story")
    sc_alias, _ = router.score_text_model("openrouter", "~anthropic/claude-sonnet-latest", "story")
    sc_hk_sonnet, _ = router.score_text_model("openrouter", "anthropic/claude-sonnet-5.5", "hooks")
    sc_hk_r1, _ = router.score_text_model("openrouter", "deepseek/deepseek-r1-0528", "hooks")
    check("score_text_model ranks claude-sonnet-5.5 at top & skips ~ aliases", sc_sonnet >= 100 and sc_alias < 0, True)
    check("score_text_model prefers creative writers over reasoning models for hooks", sc_hk_sonnet > sc_hk_r1, True)

    # Adaptive 402 max_tokens downgrade & model_override test
    providers.ai_pool_add({"provider": "openrouter", "key": "sk-or-Fake-test", "models": ["anthropic/claude-sonnet-5.5"], "auto_discover": False})
    import json as _json
    seen_calls = []
    class _FakeResp:
        def __init__(self, status_code, body):
            self.status_code = status_code
            self._body = body
            self.text = _json.dumps(body) if isinstance(body, dict) else str(body)
        def json(self):
            return self._body
    orig_post = router.httpx.post
    def fake_post(url, json=None, headers=None, timeout=None):
        seen_calls.append((json.get("model"), json.get("max_tokens")))
        if (json.get("max_tokens") or 0) > 1800:
            return _FakeResp(402, {"error": {"message": "requested 2600 tokens, can only afford 1800"}})
        return _FakeResp(200, {"choices": [{"message": {"content": '{"title":"14 Lokas","scenes":[]}'}}], "usage": {"prompt_tokens": 10, "completion_tokens": 20}})
    router.httpx.post = fake_post
    try:
        ov_out, ov_mod, _, _ = router.call_layer_text("story", "test", {"type": "OBJECT", "properties": {"title": {"type": "STRING"}}}, model_override="anthropic/claude-sonnet-5.5")
        check("call_layer_text uses model_override & retries 402 afford cap cleanly", ov_mod == "anthropic/claude-sonnet-5.5" and any(mt <= 1800 for _, mt in seen_calls), True)
    finally:
        router.httpx.post = orig_post

    # Incomplete empty-scenes rejection + fallback test for Layer 1B storyboard
    orig_dir_sb = router.call_provider_direct
    sb_calls = []
    def fake_sb_direct(entry, model, prompt, schema, **kw):
        sb_calls.append(model)
        if len(sb_calls) == 1:
            return {"title": "Broken Empty", "scenes": []}, 10, 50
        return {
            "title": "Fixed Story",
            "description": "Engaging summary.",
            "hashtags": ["story"],
            "thumbnail_prompt": "Dramatic scene",
            "thumbnail_text": "NO WAY",
            "scenes": [{"chapter": "HOOK", "prompt": "dramatic serpent", "image_prompt": "dramatic serpent", "voiceover": "Wait until you hear this.", "duration": 5}],
        }, 12, 80
    router.call_provider_direct = fake_sb_direct
    try:
        from leviathon.layers import story as _story
        sb_res, sb_mod, _ = _story.generate_storyboard("Mythological serpents", duration=30, scenes=1, lang="hi")
        check("generate_storyboard rejects empty scenes & falls back to complete script", len(sb_calls) >= 2 and bool(sb_res["scenes"][0]["voiceover"]), True)
    finally:
        router.call_provider_direct = orig_dir_sb

    # 9. Multiple Animation Styles, Multiple Voice Styles & Director Skill Templates
    st2 = client.get("/api/state").json()
    check("GET /api/state exposes voice_styles (>=6)", len(st2.get("voice_styles") or []) >= 6, True)
    check("GET /api/state exposes animation_styles (>=8)", len(st2.get("animation_styles") or []) >= 8, True)
    check("GET /api/state exposes video_skills (>=4)", len(st2.get("video_skills") or []) >= 4, True)
    check("GET /api/state exposes sfx_presets (>=4)", len(st2.get("sfx_presets") or []) >= 4, True)

    vp_st = client.post("/api/layers/voice/preview", headers=hdrs, json={
        "text": "Wait until you see this setup!",
        "voice": "en-US-AndrewNeural",
        "voice_style": "hype_shorts",
    })
    check("POST /api/layers/voice/preview works with voice_style", vp_st.status_code == 200 and vp_st.json()["duration"] > 0.2, True)

    for sp_id in ("flat_vector", "cartoon"):
        sp_mp4 = Path(os.environ["PEAKCUT_DATA"]) / "hf_styles" / f"{sp_id}.mp4"
        sp_res = hyperframes_engine.render_scene("AI Setup & Style Breakdown", out_mp4=sp_mp4, dur=2.0, aspect="9:16", idx=2, chapter="STYLE BREAKDOWN", style_preset=sp_id)
        check(f"hyperframes_engine renders style_preset={sp_id}", sp_res["kind"] == "video" and sp_mp4.exists() and sp_mp4.stat().st_size > 10000, True)

    from leviathon import sfx, skill_director, skills
    sk_hud = skills.get_skill("ai_explainer_hud")
    check("skills.get_skill resolves ai_explainer_hud cleanly", bool(sk_hud and sk_hud["id"] == "explainer_presenter_2d" and sk_hud["voice_style"] == "hype_shorts"), True)

    vo_wav = Path(os.environ["PEAKCUT_DATA"]) / "sfx_test" / "vo.mp3"
    voiceover.silent(vo_wav, 3.0)
    sfx_m4a = Path(os.environ["PEAKCUT_DATA"]) / "sfx_test" / "mastered.m4a"
    sfx.render_sfx_and_master(vo_wav, [1.5, 1.5], sfx_m4a, preset="cinematic_sfx")
    check("sfx.render_sfx_and_master produces mastered audio", sfx_m4a.is_file() and sfx_m4a.stat().st_size > 5000, True)

    for sid in ("claymation", "anime", "pixel_art", "flat_vector", "comic_book", "3d_animation", "cartoon", "retro_low_poly", "storybook", "toy_bricks", "none", "ai_explainer_hud"):
        sr = client.get(f"/api/styles/sample/{sid}")
        check(f"GET /api/styles/sample/{sid} serves MP4", sr.status_code == 200 and "video/mp4" in sr.headers.get("content-type", "") and len(sr.content) > 2000, True)

    # 10. 2-Step Image + Motion Prompt Playbook & Character/Place Rewriter
    pb_all = client.get("/api/styles/playbook")
    check("GET /api/styles/playbook returns all 10 styles with image+motion prompts",
          pb_all.status_code == 200 and len(pb_all.json().get("styles") or []) == 10
          and "9:16" in (pb_all.json()["items"]["claymation"]["image_prompt"])
          and "12-fps" in (pb_all.json()["items"]["claymation"]["motion_prompt"]), True)
    pb_one = client.get("/api/styles/playbook?style_id=anime")
    check("GET /api/styles/playbook?style_id=anime returns single style", pb_one.status_code == 200 and pb_one.json()["id"] == "anime", True)
    rw_bad = client.post("/api/styles/playbook/rewrite", headers=hdrs, json={"style_id": "anime"})
    check("POST /api/styles/playbook/rewrite validates empty character+setting", rw_bad.status_code == 400, True)
    rw_ok = client.post("/api/styles/playbook/rewrite", headers=hdrs, json={
        "style_id": "anime",
        "character": "astronaut walking briskly",
        "setting": "Mars greenhouse dome",
        "props": "glowing core canister",
    })
    check("POST /api/styles/playbook/rewrite returns image+motion prompts",
          rw_ok.status_code == 200
          and "astronaut" in rw_ok.json().get("image_prompt", "").lower()
          and "mars" in rw_ok.json().get("motion_prompt", "").lower(), True)
    pv_step1 = client.post("/api/layers/visuals/preview", headers=hdrs, json={
        "image_prompt": rw_ok.json()["image_prompt"],
        "visual_style": "anime",
        "engine": "hyperframes",
        "step": "image",
        "aspect": "9:16",
    })
    check("POST /api/layers/visuals/preview supports Step 1 image prompt",
          pv_step1.status_code == 200 and pv_step1.json().get("step") == "image" and "astronaut" in pv_step1.json().get("prompt_used", "").lower(), True)

    # 11. Multi-Skill 2D Puppet & Vector Engine (6 Skills + 30fps Lip-Sync)
    check("VIDEO_SKILLS exposes 6 deep 2D studio skills", len(skills.VIDEO_SKILLS) == 6, True)
    for sk in skills.VIDEO_SKILLS:
        sr = client.get(f"/api/styles/sample/{sk['id']}")
        check(f"GET /api/styles/sample/{sk['id']} serves Skill MP4", sr.status_code == 200 and "video/mp4" in sr.headers.get("content-type", "") and len(sr.content) > 10000, True)

    lips = skill_director.extract_lipsync(vo_wav, 2.0, fps=30, has_speech=True)
    check("extract_lipsync extracts 60 mouth states for 2s @ 30fps", len(lips) == 60 and all(x in ("closed", "half", "open") for x in lips), True)

    from leviathon.layers import visuals as _vis
    skill_dir = Path(os.environ["PEAKCUT_DATA"]) / "skill_test"
    vis_sk = _vis.generate_assets(
        [{"prompt": "Glowing serpent coils inside moonlit temple", "voiceover": "The sacred serpent guarded the gate.", "duration": 2.0}],
        skill_dir, aspect="9:16", engine="auto", style_preset="mythology_cosmos_2d",
        voiceovers=[{"path": str(vo_wav), "duration": 2.0}],
        video_skill="mythology_cosmos_2d", story_seed="mythological snakes",
    )
    check("visuals.generate_assets routes skill_2d with lip-sync MP4",
          vis_sk["engine"] == "skill_2d" and Path(vis_sk["assets"][0]["path"]).is_file() and Path(vis_sk["assets"][0]["path"]).stat().st_size > 20000, True)

    # 12. Layer 4 High-CTR Hindi/Devanagari shaping, skill_2d key art & Pollinations watermark crop
    from leviathon.layers import thumbnail as _th
    th_hindi = client.post("/api/layers/thumbnail/preview", headers=hdrs, json={
        "title": "14 Lokas",
        "prompt": "Ancient golden serpent inside cosmic temple",
        "headline": "14 लोक का राज़",
        "engine": "skill_2d",
        "video_skill": "mythology_cosmos_2d",
        "aspect": "9:16",
        "accent_color": "amber",
        "text_pos": "bottom",
        "font_scale": "large",
    })
    check("POST /api/layers/thumbnail/preview renders Hindi headline with skill_2d",
          th_hindi.status_code == 200 and th_hindi.json().get("engine") == "skill_2d"
          and len(client.get(th_hindi.json()["thumb_url"].split("?")[0]).content) > 15000, True)

    from PIL import Image as _PImg
    raw_in = Path(os.environ["PEAKCUT_DATA"]) / "pollin_wm.jpg"
    raw_out = Path(os.environ["PEAKCUT_DATA"]) / "pollin_clean.png"
    _PImg.new("RGB", (768, 1000), (20, 40, 80)).save(raw_in)
    _th._save_clean_raw(raw_in, raw_out, crop_bottom=True)
    check("thumbnail._save_clean_raw strips bottom watermark area", _PImg.open(raw_out).height == 935, True)

    # 13. External Video Upload + Auto Tagline / Metadata / Tags + Direct Publish Ready
    up_mp4 = Path(os.environ["PEAKCUT_DATA"]) / "external_clip.mp4"
    import subprocess as _sub
    _sub.run([
        "ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=#181210:s=720x1280:d=2.0",
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(up_mp4),
    ], check=True)
    orig_seo_up = router.call_provider_direct
    router.call_provider_direct = lambda e, m, p, s, **kw: ({
        "tagline": "90% fail Day 1 before they even hear sirens.",
        "title": "Day 1 Zombie Survival Rules Nobody Tells You",
        "description": "Skip the crowded supermarkets, fill your bathtub before pressure fails, and secure upper floors.",
        "hashtags": ["zombiesurvival", "survivalrules", "apocalypse", "shorts"],
    }, 10, 12)
    try:
        with up_mp4.open("rb") as fh:
            up_res = client.post(
                "/api/videos/upload",
                headers=hdrs,
                files={"file": ("day1_zombie.mp4", fh, "video/mp4")},
                data={"topic": "Day 1 Zombie Survival Rules", "lang": "en", "auto_seo": "true"},
            )
        up_json = up_res.json()
        up_job = up_json.get("job") or {}
        up_clip = (up_job.get("clips") or [{}])[0]
        up_stored = jobs.get(up_job.get("id") or "") or {}
        check("POST /api/videos/upload imports MP4 & generates tagline/title/tags",
              up_res.status_code == 200
              and up_clip.get("tagline") == "90% fail Day 1 before they even hear sirens."
              and up_clip.get("title") == "Day 1 Zombie Survival Rules Nobody Tells You"
              and "zombiesurvival" in (up_clip.get("hashtags") or [])
              and (Path(up_stored.get("dir", "")) / "clips" / "final.jpg").is_file(), True)

        tok_bad = client.post("/api/accounts/instagram/token", headers=hdrs, json={"token": "   "})
        check("POST /api/accounts/instagram/token rejects empty token", tok_bad.status_code, 400)

        priv_res = client.patch(f"/api/videos/{up_job['id']}", headers=hdrs, json={
            "privacy": "unlisted",
            "hashtags": ["zombie survival", "apocalypse"],
        })
        check("PATCH /api/videos persists privacy=unlisted",
              priv_res.status_code == 200 and priv_res.json()["clips"][0].get("privacy") == "unlisted", True)

        from studio import accounts as _acc, posting as _post
        cap_txt = _post._caption({"description": "Rule 1", "hashtags": ["zombie survival", "#prepper"]}, {})
        check("posting._caption cleans multi-word hashtags", "#zombiesurvival #prepper" in cap_txt, True)

        pub_url = _acc.clip_link(up_job["id"], "final.mp4")
        pub_path = "/" + pub_url.split("/", 3)[-1]
        pub_ok = client.get(pub_path)
        pub_bad = client.get("/pub/nonexistent-token.mp4")
        check("GET /pub/{token}.mp4 serves signed clip and 404s invalid",
              pub_ok.status_code == 200 and pub_bad.status_code == 404, True)
    finally:
        router.call_provider_direct = orig_seo_up

    # 14. Watermark Remover (Genie/Gemini preset, smart mask, interactive preview, remove on upload & restore)
    import cv2 as _cv2
    import numpy as _np
    wm_mp4 = Path(os.environ["PEAKCUT_DATA"]) / "genie_watermarked.mp4"
    _wcmd = [
        "ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", "360x640", "-r", "15", "-i", "pipe:0",
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(wm_mp4),
    ]
    _wp = _sub.Popen(_wcmd, stdin=_sub.PIPE)
    for _fi in range(24):
        _fr = _np.full((640, 360, 3), (35, 50, 85), dtype=_np.uint8)
        _cv2.rectangle(_fr, (40 + _fi * 4, 200), (140 + _fi * 4, 300), (60, 120, 180), -1)
        _cv2.putText(_fr, "GENIE", (280, 615), _cv2.FONT_HERSHEY_SIMPLEX, 0.75, (250, 250, 250), 2, _cv2.LINE_AA)
        _wp.stdin.write(_fr.tobytes())
    _wp.stdin.close()
    _wp.wait()

    with wm_mp4.open("rb") as fh:
        wm_up = client.post(
            "/api/videos/upload",
            headers=hdrs,
            files={"file": ("genie_clip.mp4", fh, "video/mp4")},
            data={"topic": "Genie Test", "auto_seo": "false", "remove_watermark": "true", "wm_preset": "genie_br", "wm_method": "smart"},
        )
    wm_up_j = wm_up.json().get("job") or {}
    wm_up_id = wm_up_j.get("id") or ""
    wm_up_clip = (wm_up_j.get("clips") or [{}])[0]
    check("POST /api/videos/upload with remove_watermark cleans video & keeps backup",
          wm_up.status_code == 200 and wm_up_clip.get("watermark_removed") is True and wm_up_j.get("has_wm_backup") is True, True)

    # Verify white GENIE text pixels in bottom-right were actually cleaned toward background
    _orig_cap = _cv2.VideoCapture(str(Path(jobs.get(wm_up_id)["dir"]) / "assets" / "original_before_wm.mp4"))
    _clean_cap = _cv2.VideoCapture(str(Path(jobs.get(wm_up_id)["dir"]) / "clips" / "final.mp4"))
    _ok1, _of = _orig_cap.read()
    _ok2, _cf = _clean_cap.read()
    _orig_cap.release(); _clean_cap.release()
    _orig_max = int(_of[585:628, 275:355].max()) if _ok1 else 0
    _clean_max = int(_cf[585:628, 275:355].max()) if _ok2 else 999
    check("Watermark removal eliminates bright GENIE text in bottom-right", _orig_max > 190 and _clean_max < 130, True)

    # Frame extraction, before/after preview, custom box delogo, and restore
    fr_res = client.get(f"/api/videos/{wm_up_id}/watermark/frame?t=0.5")
    check("GET /api/videos/{id}/watermark/frame returns JPEG",
          fr_res.status_code == 200 and fr_res.headers.get("content-type") == "image/jpeg" and len(fr_res.content) > 1000, True)

    pv_res = client.post(f"/api/videos/{wm_up_id}/watermark/preview", headers=hdrs, json={
        "t": 0.5, "preset": "genie_br", "method": "smart", "box": {"x": 0.75, "y": 0.90, "w": 0.24, "h": 0.09},
    })
    pv_json = pv_res.json()
    check("POST /api/videos/{id}/watermark/preview returns before/after URLs",
          pv_res.status_code == 200 and pv_json.get("before_url") and pv_json.get("after_url")
          and client.get(pv_json["after_url"].split("?")[0]).status_code == 200, True)

    del_res = client.post(f"/api/videos/{wm_up_id}/watermark", headers=hdrs, json={
        "preset": "custom", "method": "delogo", "box": {"x": 0.75, "y": 0.90, "w": 0.24, "h": 0.09}, "sync": True,
    })
    check("POST /api/videos/{id}/watermark supports custom box + delogo",
          del_res.status_code == 200 and del_res.json()["job"]["clips"][0]["watermark_removed"] is True, True)

    rest_res = client.post(f"/api/videos/{wm_up_id}/watermark/restore", headers=hdrs, json={})
    check("POST /api/videos/{id}/watermark/restore reverts to original",
          rest_res.status_code == 200 and rest_res.json()["job"]["clips"][0]["watermark_removed"] is False, True)

    st_wm = client.get("/api/state").json()
    check("GET /api/state exposes watermark_presets & watermark_methods",
          len(st_wm.get("watermark_presets") or []) >= 6 and len(st_wm.get("watermark_methods") or []) == 4, True)

print("ALL PASSED" if not fails else f"{len(fails)} failed: {fails}")
db.engine.dispose()
shutil.rmtree(os.environ["PEAKCUT_DATA"], ignore_errors=True)
sys.exit(1 if fails else 0)
