"""Leviathon web server: AI Short & Long Video Studio + Direct Social Upload."""
import contextlib
import hashlib
import json
import os
import re
import socket
import time
from pathlib import Path
from urllib.parse import urlencode, urlparse

import uvicorn
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response

from studio import accounts, ai, auth, config as studio_config, ctx, db, jobs, posting, safe, templates, usage

from . import assemble, config, pipeline, providers, router, scriptgen, videogen, voiceover
from .layers import publish, story, thumbnail, visuals, voice

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = Path(__file__).resolve().parent / "web"
BRAND_DIR = ROOT / "web" / "brand"


def _bg_sync_pool():
    try:
        rows = providers.ai_pool_raw()
        needs = [r for r in rows if r.get("enabled", True) and not r.get("discovered")
                 and not str(r.get("key") or "").startswith(("Fake", "fake", "AIzaFake", "sk-or-Fake", "gsk_Fake"))]
        if needs:
            providers.ai_pool_discover_all()
            ctx.bump()
    except Exception:  # noqa: BLE001
        pass


@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI):
    import threading
    db.init()
    studio_config.FONTS_DIR.mkdir(parents=True, exist_ok=True)
    jobs.start()
    posting.start()
    threading.Thread(target=_bg_sync_pool, daemon=True, name="lev-pool-sync").start()
    threading.Thread(target=pipeline.recover_interrupted_jobs, daemon=True, name="lev-recover").start()
    yield


app = FastAPI(title="Leviathon", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


def _own_host(host: str) -> bool:
    name = host.split(":")[0].strip().lower()
    pub = (urlparse(config.PUBLIC_URL).hostname or "").lower()
    return name in ("127.0.0.1", "localhost", "::1", "[::1]", pub) or name.endswith(".localhost")


def _same_origin(req: Request) -> bool:
    origin = req.headers.get("origin") or ""
    if not origin:
        return True
    o_host = urlparse(origin).netloc.lower()
    r_host = (req.headers.get("host") or "").lower()
    return o_host == r_host or origin.rstrip("/").lower() == config.PUBLIC_URL.rstrip("/").lower()


@app.middleware("http")
async def gate(req: Request, call_next):
    host = req.headers.get("host", "")
    if host and not _own_host(host):
        return Response(status_code=403)
    if req.method not in ("GET", "HEAD", "OPTIONS") and not _same_origin(req):
        return Response(status_code=403)
    user = auth.local_user()
    if studio_config.ACCOUNTS:
        tok = req.cookies.get("session")
        user = auth.from_session(tok) if tok else None
        if req.url.path.startswith("/api/") and not user:
            return JSONResponse({"detail": "Sign in required"}, status_code=401)
    token = ctx._uid.set(user.id if user else None)
    try:
        return await call_next(req)
    finally:
        ctx._uid.reset(token)


def _page() -> HTMLResponse:
    return HTMLResponse((WEB_DIR / "index.html").read_text(encoding="utf-8"),
                        headers={"Cache-Control": "no-store"})


@app.get("/")
@app.get("/app")
@app.get("/app/{rest:path}")
def app_shell(rest: str = ""):
    return _page()


@app.get("/brand/{name}")
def brand_asset(name: str):
    if not re.fullmatch(r"[\w.\-]+", name):
        raise HTTPException(404)
    p = BRAND_DIR / name
    if not p.is_file():
        raise HTTPException(404)
    return FileResponse(p)


@app.get("/favicon.ico")
def favicon():
    p = BRAND_DIR / "favicon.svg"
    if not p.is_file():
        raise HTTPException(404)
    return FileResponse(p, media_type="image/svg+xml")


@app.get("/healthz")
def healthz():
    mine = [j for j in jobs.all_jobs() if j.get("kind") in ("leviathon", "video-gen")]
    active = sum(1 for j in mine if j.get("status") in ("queued", "running"))
    return {"ok": True, "app": "Leviathon", "active": active, "videos": len(mine)}


def _public_jobs() -> list:
    out = []
    for j in jobs.all_jobs():
        if j.get("kind") in ("leviathon", "video-gen"):
            pub = jobs.public(j)
            cdir = Path(j["dir"]) / "clips"
            pub["has_mp4"] = (cdir / "final.mp4").is_file()
            pub["has_cover"] = (cdir / "final.jpg").is_file()
            out.append(pub)
    return sorted(out, key=lambda x: x.get("created", 0), reverse=True)


def _snapshot() -> dict:
    ai_info = ai.public()
    ai_info.update(usage.brief())
    return {
        "v": str(ctx.version()),
        "ai": ai_info,
        "ai_pool": providers.ai_pool_public(),
        "layers": router.layer_matrix(),
        "media": providers.public(),
        "voices": voiceover.VOICE_PRESETS,
        "accounts": accounts.list_accounts(),
        "apps": accounts.apps_public(),
        "settings": accounts.public_settings(),
        "styles": [{"id": k, "label": v["label"]} for k, v in templates._legacy_map().items()] if hasattr(templates, "_legacy_map") else [
            {"id": "bounce", "label": "Bounce"},
            {"id": "hype", "label": "Hype"},
            {"id": "clean", "label": "Clean"},
        ],
        "jobs": _public_jobs(),
        "overview": posting.overview(),
    }


@app.get("/api/state")
def get_state():
    return _snapshot()


@app.get("/api/sync")
def sync_state(v: str = ""):
    cur = str(ctx.version())
    if v == cur:
        return {"v": cur}
    return _snapshot()


@app.post("/api/script")
def make_script(body: dict = Body(...)):
    topic = str(body.get("topic") or "").strip()[:500]
    if not topic:
        raise HTTPException(400, "Enter a topic or video idea first.")
    duration = int(body.get("duration") or config.DEFAULT_DURATION)
    scenes = int(body["scenes"]) if body.get("scenes") else None
    lang = str(body.get("lang") or "en")
    aspect = str(body.get("aspect") or "9:16").strip()
    chosen_hook = str(body.get("chosen_hook") or "").strip()[:160]
    visual_style = str(body.get("visual_style") or "3d_animation").strip()[:40]
    try:
        script, model, tokens = scriptgen.generate_script(
            topic, duration, scenes, lang, aspect=aspect,
            chosen_hook=chosen_hook, visual_style=visual_style,
        )
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e))
    return {"script": script, "ai": {"model": model, "tokens": tokens}}


@app.post("/api/layers/hooks")
def layer_hooks(body: dict = Body(...)):
    """Layer 1: Generate 10 viral opening hooks for a topic."""
    topic = str(body.get("topic") or "").strip()[:500]
    if not topic:
        raise HTTPException(400, "Enter a topic or story idea first.")
    aspect = str(body.get("aspect") or "9:16").strip()
    lang = str(body.get("lang") or "en").strip()
    count = int(body.get("count") or 10)
    try:
        return story.generate_hooks(topic, aspect=aspect, count=count, lang=lang)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e))


@app.get("/api/layers/config")
def layers_get():
    return {"layers": router.layer_matrix()}


@app.put("/api/layers/config")
def layers_put(body: dict = Body(...)):
    try:
        router.save_layers_config(body)
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))
    ctx.bump()
    return {"layers": router.layer_matrix()}


@app.post("/api/layers/{layer_id}/test")
def layer_test(layer_id: str):
    try:
        return router.test_layer(layer_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e))


def _preview_dir() -> Path:
    d = studio_config.user_dir(ctx.uid()) / "previews"
    d.mkdir(parents=True, exist_ok=True)
    return d


@app.get("/preview/{name}")
def preview_file(name: str):
    if not re.fullmatch(r"[\w\-]+\.(mp3|mp4|jpg|png)", name):
        raise HTTPException(404)
    f = _preview_dir() / name
    if not f.is_file():
        raise HTTPException(404)
    return FileResponse(f, headers={"Cache-Control": "no-store"})


@app.get("/api/voices/sample/{voice_id}")
def voice_sample(voice_id: str, lang: str = "en"):
    """Instant pre-downloaded (or cached) sample sentence audio for voice selection."""
    if not re.fullmatch(r"[\w\-]{1,80}", voice_id):
        raise HTTPException(400, "Invalid voice ID.")
    try:
        p = voiceover.get_voice_sample(voice_id, cache_dir=_preview_dir(), lang=lang)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e))
    return FileResponse(p, media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=86400"})


@app.post("/api/layers/voice/preview")
def layer_voice_preview(body: dict = Body(...)):
    """Layer 2: Audition any voice/TTS engine cleanly and return audio URL + word timings."""
    text = str(body.get("text") or "Welcome to Leviathon Studio. This is a live voiceover audition.").strip()[:400]
    tts_provider = str(body.get("tts_provider") or "").strip()[:40]
    voice_id = str(body.get("voice") or "").strip()[:120]
    lang = str(body.get("lang") or "en").strip()[:20]
    out_dir = _preview_dir()
    vo = voiceover.generate_voiceover(text, idx=99, out_dir=out_dir, lang=lang,
                                      voice_override=voice_id, tts_override=tts_provider)
    src = Path(vo["path"])
    dst = out_dir / "voice_preview.mp3"
    if src.is_file() and src != dst:
        dst.write_bytes(src.read_bytes())
    return {
        "audio_url": f"/preview/voice_preview.mp3?t={int(time.time() * 1000)}",
        "duration": round(float(vo.get("duration") or 0), 2),
        "words": vo.get("words") or [],
        "engine": tts_provider or providers.current()["tts_provider"],
    }


@app.post("/api/layers/visuals/preview")
def layer_visuals_preview(body: dict = Body(...)):
    """Layer 3: Preview a single scene frame/clip with chosen style & engine."""
    prompt = str(body.get("prompt") or "Glowing cyberpunk crystal floating in a misty forest").strip()[:500]
    aspect = str(body.get("aspect") or "9:16").strip()
    if aspect not in ("9:16", "16:9", "1:1"):
        aspect = "9:16"
    engine = str(body.get("engine") or "auto").strip()[:40]
    style_preset = str(body.get("visual_style") or "3d_animation").strip()[:40]
    out_dir = _preview_dir()
    prepped = visuals.styled_scenes([{"prompt": prompt, "image_prompt": prompt, "duration": 4}], style_preset=style_preset)[0]
    res = videogen.generate_scene_asset(prepped, idx=98, out_dir=out_dir, aspect=aspect, engine=engine)
    src = Path(res["path"]) if res.get("path") else None
    if not src or not src.is_file():
        raise HTTPException(409, "Could not render visual preview.")
    ext = src.suffix.lower() if src.suffix.lower() in (".mp4", ".jpg", ".png") else ".png"
    dst = out_dir / f"scene_preview{ext}"
    if src != dst:
        dst.write_bytes(src.read_bytes())
    return {
        "media_url": f"/preview/{dst.name}?t={int(time.time() * 1000)}",
        "kind": res.get("kind", "image"),
        "prompt_used": prepped["prompt"],
    }


@app.post("/api/layers/thumbnail/preview")
def layer_thumbnail_preview(body: dict = Body(...)):
    """Layer 4: Standalone High-CTR Thumbnail Designer preview."""
    title = str(body.get("title") or "AI Video").strip()[:120]
    prompt = str(body.get("prompt") or title).strip()[:400]
    headline = str(body.get("headline") if "headline" in body else title).strip()[:60]
    aspect = str(body.get("aspect") or "16:9").strip()
    if aspect not in ("9:16", "16:9", "1:1"):
        aspect = "16:9"
    engine = str(body.get("engine") or "auto").strip()[:40]
    overlay_text = bool(body.get("overlay_text", True))
    reuse_raw = bool(body.get("reuse_raw", False))
    accent_color = str(body.get("accent_color") or "amber").strip()
    text_pos = str(body.get("text_pos") or "bottom").strip()
    font_scale = str(body.get("font_scale") or "medium").strip()
    out_dir = _preview_dir()
    res = thumbnail.generate_thumbnail(
        out_dir, title=title, aspect=aspect, prompt=prompt, headline=headline,
        overlay_text=overlay_text, engine=engine, reuse_raw=reuse_raw,
        accent_color=accent_color, text_pos=text_pos, font_scale=font_scale,
        out_file=out_dir / "thumb_preview.jpg",
    )
    return {
        "thumb_url": f"/preview/thumb_preview.jpg?t={int(time.time() * 1000)}",
        "headline": res["headline"],
        "engine": res["engine"],
        "model": res["model"],
    }


@app.post("/api/videos")
def create_video(body: dict = Body(...)):
    topic = str(body.get("topic") or "").strip()[:500]
    if not topic and not body.get("script"):
        raise HTTPException(400, "Enter a topic or provide a script.")
    try:
        job = pipeline.create_video_job(body)
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))
    return jobs.public(job)


@app.patch("/api/videos/{jid}")
def edit_video(jid: str, body: dict = Body(...)):
    job = jobs.get(jid)
    if not job or not job.get("clips"):
        raise HTTPException(404, "Video not found.")
    clip = job["clips"][0]
    if "title" in body:
        v = str(body["title"] or "").strip()[:120]
        clip["title"] = v
        job["title"] = v
    if "description" in body:
        clip["description"] = str(body["description"] or "").strip()[:2000]
    if "hook" in body:
        clip["hook"] = str(body["hook"] or "").strip()[:80]
    if "hashtags" in body and isinstance(body["hashtags"], list):
        clip["hashtags"] = [re.sub(r"^#+", "", str(h).strip())[:30] for h in body["hashtags"] if str(h).strip()][:12]
    jobs.save(job)
    return jobs.public(job)


def _job_assets_and_audio(job: dict):
    d = Path(job["dir"])
    script_scenes = (job.get("script") or {}).get("scenes") or []
    assets, voiceovers = [], []
    for i, s in enumerate(script_scenes):
        sdur = float(s.get("duration") or 5)
        ap = next((p for p in (d / "assets").glob(f"scene-{i:02d}.*") if p.is_file()), None)
        kind = "video" if ap and ap.suffix == ".mp4" else "image"
        assets.append({"kind": kind, "path": str(ap) if ap else "", "duration": sdur, "name": ap.name if ap else ""})
        vp = d / "assets" / f"voice-{i:02d}.mp3"
        vdur = voiceover._audio_duration(vp) if vp.is_file() else sdur
        voiceovers.append({"path": str(vp) if vp.is_file() else "", "duration": vdur})
    return script_scenes, assets, voiceovers


def _submit_reassemble(job: dict, style: str, hook: str, captions: bool, duration: float | None = None):
    d = Path(job["dir"])
    clip = job["clips"][0]
    aspect = str(clip.get("aspect") or job["options"].get("aspect") or "9:16")
    _sc, assets, voiceovers = _job_assets_and_audio(job)
    if not assets:
        raise HTTPException(409, "Original scene assets are unavailable for re-render.")
    words = json.loads((d / "words.json").read_text(encoding="utf-8")) if (d / "words.json").is_file() else []
    tot_dur = float(duration or sum(v["duration"] for v in voiceovers) or clip.get("end") or 10)
    clip.update(style=style, hook=hook, captions=captions, end=round(tot_dur, 2), status="rendering")
    jobs.save(job)

    def _work():
        try:
            assemble.assemble(assets, voiceovers, words, d / "clips" / "final.mp4",
                              style=style, hook=hook, duration=tot_dur, aspect=aspect, captions=captions)
            if (d / "assets" / "thumb_raw.png").is_file():
                th_meta = (job.get("layers") or {}).get("thumbnail") or {}
                thumbnail.generate_thumbnail(
                    d, title=clip.get("title") or job.get("title") or "",
                    aspect=aspect,
                    headline=th_meta.get("headline") or "",
                    overlay_text=th_meta.get("overlay_text"),
                    accent_color=th_meta.get("accent_color") or "amber",
                    text_pos=th_meta.get("text_pos") or "bottom",
                    font_scale=th_meta.get("font_scale") or "medium",
                    reuse_raw=True,
                )
            clip.update(status="done", version=int(clip.get("version") or 1) + 1)
            job["duration"] = round(tot_dur, 1)
        except Exception as e:  # noqa: BLE001
            clip.update(status="error", error=safe.friendly(e))
        jobs.save(job)

    jobs.submit(ctx.bind(_work))
    return jobs.public(job)


@app.post("/api/videos/{jid}/rerender")
def rerender_video(jid: str, body: dict = Body(...)):
    """Re-burn captions/style/hook on an existing video without regenerating scenes or voiceover."""
    job = jobs.get(jid)
    if not job or not job.get("clips"):
        raise HTTPException(404, "Video not found.")
    clip = job["clips"][0]
    style = str(body.get("style") or clip.get("style") or "bounce")
    hook = str(body.get("hook") if "hook" in body else clip.get("hook") or "").strip()[:80]
    captions = bool(body.get("captions", clip.get("captions", True)))
    return _submit_reassemble(job, style, hook, captions, duration=clip.get("end"))


@app.get("/api/videos/{jid}/scenes")
def video_scenes_get(jid: str):
    """Layer 2/3 helper: return scene breakdown + current generated asset URLs for an existing video."""
    job = jobs.get(jid)
    if not job:
        raise HTTPException(404, "Video not found.")
    sc, assets, voiceovers = _job_assets_and_audio(job)
    rows = []
    for i, s in enumerate(sc):
        a = assets[i] if i < len(assets) else {}
        v = voiceovers[i] if i < len(voiceovers) else {}
        rows.append({
            "index": i,
            "chapter": s.get("chapter", ""),
            "prompt": s.get("prompt", ""),
            "voiceover": s.get("voiceover", ""),
            "duration": round(float(v.get("duration") or s.get("duration") or 5), 2),
            "asset_kind": a.get("kind", "image"),
            "asset_url": f"/media/{jid}/asset/{a['name']}" if a.get("name") else "",
            "voice_url": f"/media/{jid}/asset/voice-{i:02d}.mp3" if v.get("path") else "",
        })
    return {"id": jid, "title": job.get("title", ""), "scenes": rows}


@app.post("/api/videos/{jid}/scene/{idx}")
def regenerate_one_scene(jid: str, idx: int, body: dict = Body(default={})):
    """Layer 3: Regenerate a single scene's visual with optional new prompt/engine/style, then re-assemble."""
    job = jobs.get(jid)
    if not job or not job.get("clips"):
        raise HTTPException(404, "Video not found.")
    sc = (job.get("script") or {}).get("scenes") or []
    if idx < 0 or idx >= len(sc):
        raise HTTPException(404, "Scene index out of range.")
    d = Path(job["dir"])
    clip = job["clips"][0]
    aspect = str(clip.get("aspect") or job["options"].get("aspect") or "9:16")
    prompt = str(body.get("prompt") or sc[idx].get("prompt") or "").strip()[:500]
    engine = str(body.get("engine") or "auto").strip()[:40]
    style_preset = str(body.get("visual_style") or job["options"].get("visual_style") or "3d_animation").strip()[:40]
    sc[idx]["prompt"] = prompt
    prepped = visuals.styled_scenes([{**sc[idx], "prompt": prompt}], style_preset=style_preset)[0]
    for old in (d / "assets").glob(f"scene-{idx:02d}.*"):
        old.unlink(missing_ok=True)
    res = videogen.generate_scene_asset(prepped, idx=idx, out_dir=d / "assets", aspect=aspect, engine=engine)
    if body.get("reassemble", True):
        return _submit_reassemble(job, clip.get("style", "bounce"), clip.get("hook", ""), bool(clip.get("captions", True)))
    jobs.save(job)
    return {"ok": True, "asset_kind": res.get("kind"), "asset_url": f"/media/{jid}/asset/{Path(res['path']).name}"}


@app.post("/api/videos/{jid}/voice")
def resynth_video_voice(jid: str, body: dict = Body(default={})):
    """Layer 2: Re-synthesize all voiceover tracks for an existing video with a new voice/engine & re-render."""
    job = jobs.get(jid)
    if not job or not job.get("clips"):
        raise HTTPException(404, "Video not found.")
    d = Path(job["dir"])
    clip = job["clips"][0]
    sc = (job.get("script") or {}).get("scenes") or []
    if isinstance(body.get("lines"), list):
        for i, line in enumerate(body["lines"]):
            if i < len(sc):
                sc[i]["voiceover"] = str(line or "").strip()[:600]
    lang = str(body.get("lang") or job["options"].get("lang") or "en")
    voice_id = str(body.get("voice") or "").strip()[:120]
    tts_provider = str(body.get("tts_provider") or "").strip()[:40]
    vo_res = voice.synthesize(sc, d, lang=lang, voice=voice_id, tts_provider=tts_provider, enabled=True)
    (d / "words.json").write_text(json.dumps(vo_res["words"]), encoding="utf-8")
    job.setdefault("layers", {})["voice"] = {"status": "done", "engine": vo_res["engine"], "model": vo_res["model"]}
    return _submit_reassemble(job, clip.get("style", "bounce"), clip.get("hook", ""), bool(clip.get("captions", True)), duration=vo_res["duration"])


@app.post("/api/videos/{jid}/seo")
def optimize_video_seo(jid: str):
    """Layer 5: Run AI SEO optimizer on an existing video's title, chapters, description & tags."""
    job = jobs.get(jid)
    if not job or not job.get("clips"):
        raise HTTPException(404, "Video not found.")
    clip = job["clips"][0]
    sc = (job.get("script") or {}).get("scenes") or []
    aspect = str(clip.get("aspect") or job["options"].get("aspect") or "9:16")
    lang = str(job["options"].get("lang") or "en")
    seo = publish.optimize_seo(
        topic=job["options"].get("topic") or clip.get("title") or "",
        title=clip.get("title") or job.get("title") or "",
        description=clip.get("description") or "",
        scenes=sc,
        aspect=aspect,
        lang=lang,
    )
    if seo.get("title"):
        clip["title"] = seo["title"]
        job["title"] = seo["title"]
    if seo.get("description"):
        clip["description"] = seo["description"]
    if seo.get("hashtags"):
        clip["hashtags"] = seo["hashtags"]
    job.setdefault("layers", {})["publish"] = {"status": "done", "model": seo.get("model") or "", "seo": True}
    jobs.save(job)
    return {"job": jobs.public(job), "seo": seo}


@app.post("/api/videos/{jid}/thumbnail")
def regenerate_thumbnail(jid: str, body: dict = Body(default={})):
    """Layer 4: Regenerate or restyle a High-CTR thumbnail for an existing video."""
    job = jobs.get(jid)
    if not job or not job.get("clips"):
        raise HTTPException(404, "Video not found.")
    clip = job["clips"][0]
    d = Path(job["dir"])
    aspect = str(clip.get("aspect") or job["options"].get("aspect") or "16:9")
    sc = job.get("script") or {}
    headline = str(body.get("headline") if "headline" in body else (sc.get("thumbnail_text") or clip.get("title") or "")).strip()[:60]
    prompt = str(body.get("prompt") or sc.get("thumbnail_prompt") or clip.get("title") or "").strip()[:400]
    overlay_text = bool(body.get("overlay_text", True))
    reuse_raw = bool(body.get("reuse_raw", False))
    engine = str(body.get("engine") or "auto").strip()[:40]
    accent_color = str(body.get("accent_color") or "amber").strip()[:20]
    text_pos = str(body.get("text_pos") or "bottom").strip()[:20]
    font_scale = str(body.get("font_scale") or "medium").strip()[:20]
    try:
        res = thumbnail.generate_thumbnail(
            d, title=clip.get("title") or job.get("title") or "",
            aspect=aspect, prompt=prompt, headline=headline,
            overlay_text=overlay_text, engine=engine, reuse_raw=reuse_raw,
            accent_color=accent_color, text_pos=text_pos, font_scale=font_scale,
        )
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e))
    layers_meta = job.setdefault("layers", {})
    layers_meta["thumbnail"] = {
        "status": "done", "engine": res["engine"], "model": res["model"],
        "headline": res["headline"], "overlay_text": res["overlay_text"],
        "accent_color": res["accent_color"], "text_pos": res["text_pos"], "font_scale": res["font_scale"],
    }
    clip["version"] = int(clip.get("version") or 1) + 1
    jobs.save(job)
    return jobs.public(job)


@app.get("/media/{jid}/asset/{name}")
def media_asset_file(jid: str, name: str):
    if not re.fullmatch(r"[\w\-]+\.(mp4|jpg|png|mp3)", name):
        raise HTTPException(404)
    job = jobs.get(jid)
    if not job:
        raise HTTPException(404)
    f = Path(job["dir"]) / "assets" / name
    if not f.is_file():
        raise HTTPException(404)
    return FileResponse(f, headers={"Cache-Control": "no-store"})


@app.delete("/api/videos/{jid}")
def delete_video(jid: str):
    job = jobs.get(jid)
    if not job:
        raise HTTPException(404)
    jobs.delete(jid)
    return {"ok": True}


@app.get("/media/{jid}/{name}")
def media_file(jid: str, name: str, download: int = 0):
    if not re.fullmatch(r"[\w\-]+\.(mp4|jpg)", name):
        raise HTTPException(404)
    job = jobs.get(jid)
    if not job:
        raise HTTPException(404)
    f = Path(job["dir"]) / "clips" / name
    if not f.is_file():
        raise HTTPException(404)
    save_as = None
    if download and name.endswith(".mp4"):
        raw_title = re.sub(r"[^\w\- ]", "", (job.get("title") or "leviathon-video")).strip()[:80] or "leviathon-video"
        save_as = f"{raw_title}.mp4"
    return FileResponse(f, filename=save_as, headers={"Cache-Control": "private, max-age=300"})


# ---------------------------------------------------------------- AI & Media Providers
@app.get("/api/ai")
def ai_get():
    return ai.public()


@app.put("/api/ai")
def ai_put(body: dict = Body(...)):
    k = body.get("key")
    try:
        out = ai.save(body.get("provider"), body.get("models"), body.get("base_url") or "",
                      None if k is None or (isinstance(k, str) and not k.strip() and not body.get("remove_key")) else str(k))
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))
    usage.forget_all()
    ctx.bump()
    return out


@app.delete("/api/ai/key")
def ai_del():
    out = ai.remove_key()
    usage.forget_all()
    ctx.bump()
    return out


@app.post("/api/ai/models")
def ai_models(body: dict = Body(default={})):
    try:
        return {"models": ai.list_models(body.get("provider"), body.get("base_url"), body.get("key"))}
    except ValueError as e:
        raise HTTPException(400, str(e))
    except ai.AIError as e:
        raise HTTPException(400, str(e))


@app.post("/api/ai/test")
def ai_test():
    if not ai.ready():
        raise HTTPException(400, "Save your AI key and model first.")
    try:
        out = ai.test()
    except ai.AIError as e:
        raise HTTPException(409, str(e))
    return out


@app.get("/api/usage")
def usage_get():
    return usage.summary({})


@app.get("/api/media-gen")
def media_get():
    return {**providers.public(), "voices": voiceover.VOICE_PRESETS}


@app.put("/api/media-gen")
def media_put(body: dict = Body(...)):
    try:
        out = providers.save(body)
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))
    ctx.bump()
    return {**out, "voices": voiceover.VOICE_PRESETS}


@app.get("/api/ai-pool")
def ai_pool_get():
    return {"pool": providers.ai_pool_public()}


@app.post("/api/ai-pool")
def ai_pool_post(body: dict = Body(...)):
    try:
        pool = providers.ai_pool_add(body)
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))
    usage.forget_all()
    ctx.bump()
    return {"pool": pool, "ai": ai.public(), "layers": router.layer_matrix()}


@app.post("/api/ai-pool/{pid}/promote")
def ai_pool_promote_route(pid: str):
    try:
        pool = providers.ai_pool_promote(pid)
    except ValueError as e:
        raise HTTPException(400, str(e))
    usage.forget_all()
    ctx.bump()
    return {"pool": pool, "ai": ai.public()}


@app.delete("/api/ai-pool/{pid}")
def ai_pool_del(pid: str):
    pool = providers.ai_pool_delete(pid)
    usage.forget_all()
    ctx.bump()
    return {"pool": pool, "ai": ai.public()}


@app.post("/api/ai-pool/{pid}/test")
def ai_pool_test_route(pid: str):
    try:
        return providers.ai_pool_test(pid)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e))


@app.post("/api/ai-pool/discover-all")
def ai_pool_discover_all_route():
    res = providers.ai_pool_discover_all()
    ctx.bump()
    return {**res, "layers": router.layer_matrix()}


@app.post("/api/ai-pool/{pid}/discover")
def ai_pool_discover_route(pid: str):
    try:
        found = providers.ai_pool_discover(pid)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e))
    ctx.bump()
    return {"models": found, "pool": providers.ai_pool_public(), "layers": router.layer_matrix()}


@app.post("/api/media-gen/test")
def media_test():
    """Quick smoke-test for the configured image/voice generator."""
    import tempfile, shutil
    from . import videogen
    tmp = Path(tempfile.mkdtemp(prefix="lev-mtest-"))
    try:
        m = providers.current()
        vo = voiceover.generate_voiceover("Leviathon audio check.", 0, tmp)
        img = videogen.generate_scene_asset({"prompt": "minimal orange sunset horizon", "duration": 3}, 0, tmp, aspect="16:9")
        return {"ok": True, "voice_ok": Path(vo["path"]).is_file(), "visual_ok": Path(img["path"]).is_file(),
                "visual_kind": img["kind"], "tts": m["tts_provider"],
                "visual": m["video_provider"] if m["video_provider"] != "none" else m["image_provider"]}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- Social Accounts, Direct Upload & Schedule
@app.get("/api/accounts")
def list_accounts():
    return accounts.list_accounts()


@app.delete("/api/accounts/{aid}")
def remove_account(aid: str):
    accounts.remove(aid)
    ctx.bump()
    return {"ok": True}


@app.get("/api/apps")
def apps_get():
    return accounts.apps_public()


@app.put("/api/apps")
def apps_put(body: dict = Body(...)):
    try:
        out = accounts.save_app(str(body.get("platform", "")), body.get("client_id"),
                                body.get("client_secret"), body.get("config_id"), body.get("open"))
    except ValueError as e:
        raise HTTPException(400, str(e))
    ctx.bump()
    return out


def _oauth_back(**q):
    return RedirectResponse("/app/providers?" + urlencode(q), 303)


@app.get("/oauth/{platform}/start")
def oauth_start(platform: str):
    if platform not in accounts.PLATFORM_NAMES:
        raise HTTPException(404)
    try:
        return RedirectResponse(accounts.connect_url(platform), 303)
    except ValueError as e:
        return _oauth_back(connect_error=str(e))


@app.get("/oauth/{platform}/callback")
def oauth_callback(platform: str, code: str = "", state: str = "", error: str = "", error_description: str = ""):
    if platform not in accounts.PLATFORM_NAMES:
        raise HTTPException(404)
    name = accounts.PLATFORM_NAMES[platform]
    if error or not code:
        return _oauth_back(connect_error=f"{name} was not connected: {error_description or error or 'cancelled'}")
    try:
        acc = accounts.connect_finish(platform, code, state)
    except Exception as e:  # noqa: BLE001
        return _oauth_back(connect_error=f"{name} was not connected: {safe.friendly(e, 300)}")
    ctx.bump()
    return _oauth_back(connected=platform, name=acc["name"])


@app.get("/api/settings")
def get_settings():
    return accounts.public_settings()


@app.put("/api/settings")
def put_settings(body: dict = Body(...)):
    try:
        accounts.save_settings(body)
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))
    ctx.bump()
    return accounts.public_settings()


@app.post("/api/posts")
def add_posts(body: dict = Body(...)):
    job = jobs.get(str(body.get("job")))
    clip = next((c for c in job["clips"] if c["id"] == body.get("clip")), None) if job else None
    if not clip or clip.get("status") != "done":
        raise HTTPException(404, "That video is not ready yet.")
    try:
        made = posting.enqueue(job, clip, [str(a) for a in body.get("accounts", [])][:20],
                               now=bool(body.get("now")), at=body.get("at"), day=body.get("day"))
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not made:
        raise HTTPException(400, "Pick at least one account this video has not already been sent to.")
    ctx.bump()
    return {"queued": len(made), "paused": accounts.settings()["paused"]}


@app.get("/api/schedule")
def get_schedule(start: float, end: float):
    try:
        return posting.schedule(start, end)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/posts/{pid}/move")
def move_post(pid: str, body: dict = Body(...)):
    try:
        out = posting.move(pid, body.get("at"))
    except ValueError as e:
        raise HTTPException(400, str(e))
    ctx.bump()
    return out


@app.post("/api/posts/{pid}/{action}")
def post_action(pid: str, action: str):
    try:
        {"cancel": posting.cancel, "retry": posting.retry, "now": posting.post_now}[action](pid)
    except KeyError:
        raise HTTPException(404)
    except ValueError as e:
        raise HTTPException(400, str(e))
    ctx.bump()
    return {"ok": True}


def serve():
    print(f"\n  Leviathon Studio is running:  http://{config.HOST}:{config.PORT}\n", flush=True)
    uvicorn.run(app, host=config.HOST, port=config.PORT, log_level="warning", backlog=4096)
