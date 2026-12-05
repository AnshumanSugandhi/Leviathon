"""Leviathon web server: AI Short & Long Video Studio + Direct Social Upload."""
import contextlib
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import time
import uuid
from pathlib import Path
from urllib.parse import urlencode, urlparse

import uvicorn
from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response

from studio import accounts, ai, auth, config as studio_config, ctx, db, jobs, media, posting, safe, templates, usage

from . import assemble, config, hyperframes_engine, pipeline, playbook, providers, router, scriptgen, sfx, skill_director, skills, storyboards, videogen, voiceover, watermark, whisper_align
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

# Uploaded custom skills (.md) stored in memory for this server process.
UPLOADED_SKILLS: dict = {}


def _parse_skill_md(content: str, filename: str) -> dict:
    """Parse an uploaded .md skill file into a skill dict compatible with skills.VIDEO_SKILLS."""
    import re, hashlib, time
    from pathlib import Path
    stem = Path(filename).stem
    skill = {
        "id": re.sub(r"[^a-z0-9_]", "_", stem.lower()) or f"custom-{int(time.time())}",
        "name": stem,
        "badge": "Custom Skill · Uploaded",
        "desc": "Skill uploaded from a .md file.",
        "visual_style": "3d_animation",
        "visual_engine": "skill_2d",
        "voice_style": "storyteller",
        "sfx_preset": "cinematic_sfx",
        "caption_style": "bounce",
        "hook_banner": False,
        "story_prompt": content[:3000],
    }
    m = re.match(r"---\s*\n(.*?)\n---\s*\n", content, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                k = k.strip(); v = v.strip().strip('"').strip("'")
                if k == "id": skill["id"] = v
                elif k == "name": skill["name"] = v
                elif k == "badge": skill["badge"] = v
                elif k == "desc": skill["desc"] = v
                elif k == "visual_style": skill["visual_style"] = v
                elif k == "visual_engine": skill["visual_engine"] = v
                elif k == "voice_style": skill["voice_style"] = v
                elif k == "sfx_preset": skill["sfx_preset"] = v
                elif k == "caption_style": skill["caption_style"] = v
                elif k == "hook_banner": skill["hook_banner"] = v.lower() == "true"
        body = content[m.end():].strip()
        if body:
            skill["story_prompt"] = body
    else:
        for line in content.splitlines():
            if line.startswith("# "):
                skill["name"] = line[2:].strip()
            elif line.startswith("## "):
                skill["desc"] = line[3:].strip()
        skill["story_prompt"] = content
    return skill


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


def _public_one(j: dict) -> dict:
    pub = jobs.public(j)
    cdir = Path(j["dir"]) / "clips"
    adir = Path(j["dir"]) / "assets"
    pub["has_mp4"] = (cdir / "final.mp4").is_file()
    pub["has_cover"] = (cdir / "final.jpg").is_file()
    pub["has_wm_backup"] = (adir / "original_before_wm.mp4").is_file()
    return pub


def _public_jobs() -> list:
    out = []
    for j in jobs.all_jobs():
        if j.get("kind") in ("leviathon", "video-gen"):
            out.append(_public_one(j))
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
        "voicestudio_voices": providers.voicestudio_voices(),
        "voice_styles": voiceover.VOICE_STYLES,
        "sfx_presets": sfx.SFX_PRESETS,
        "animation_styles": visuals.ANIMATION_STYLES,
        "video_skills": skills.VIDEO_SKILLS,
        "watermark_presets": watermark.PRESETS,
        "watermark_methods": watermark.METHODS,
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
        "storyboards": storyboards.list_storyboards(),
        "l1_draft": storyboards.get_draft(),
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
    scenes_in = body.get("scenes")
    if isinstance(scenes_in, list):
        scenes = len(scenes_in)
    else:
        scenes = int(scenes_in) if scenes_in else None
    lang = str(body.get("lang") or "en")
    aspect = str(body.get("aspect") or "9:16").strip()
    chosen_hook = str(body.get("chosen_hook") or "").strip()[:160]
    visual_style = str(body.get("visual_style") or "3d_animation").strip()[:40]
    ai_model = str(body.get("ai_model") or "").strip()[:160]
    video_skill = str(body.get("video_skill") or "").strip()[:40]
    notes = str(body.get("notes") or "").strip()[:300]
    cast = body.get("cast") or []
    try:
        script, model, tokens = scriptgen.generate_script(
            topic, duration, scenes, lang, aspect=aspect,
            chosen_hook=chosen_hook, visual_style=visual_style,
            model_override=ai_model, video_skill=video_skill, notes=notes,
            cast=cast,
        )
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e))
    storyboards.save_draft({
        "topic": topic, "aspect": aspect, "duration": duration,
        "video_skill": video_skill, "visual_style": visual_style,
        "lang": lang, "notes": notes, "chosen_hook": chosen_hook,
        "script": script,
    })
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
    ai_model = str(body.get("ai_model") or "").strip()[:160]
    video_skill = str(body.get("video_skill") or "").strip()[:40]
    visual_style = str(body.get("visual_style") or "3d_animation").strip()[:40]
    notes = str(body.get("notes") or "").strip()[:300]
    try:
        res = story.generate_hooks(
            topic, aspect=aspect, count=count, lang=lang,
            model_override=ai_model, video_skill=video_skill,
            visual_style=visual_style, notes=notes,
        )
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e))
    storyboards.save_draft({
        "topic": topic, "aspect": aspect, "video_skill": video_skill,
        "visual_style": visual_style, "lang": lang, "notes": notes,
        "hooks": res.get("hooks") or [],
        "chosen_hook": (res.get("hooks") or [{}])[0].get("hook", ""),
        "model": res.get("model") or "",
    })
    return res


@app.get("/api/storyboards")
def list_storyboards_route():
    return {"storyboards": storyboards.list_storyboards(), "draft": storyboards.get_draft()}


@app.put("/api/storyboards/draft")
def save_draft_route(body: dict = Body(...)):
    return {"draft": storyboards.save_draft(body)}


@app.post("/api/storyboards")
def save_storyboard_route(body: dict = Body(...)):
    try:
        sb = storyboards.save_storyboard(body)
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))
    return {"storyboard": sb, "storyboards": storyboards.list_storyboards()}


@app.delete("/api/storyboards/{sb_id}")
def delete_storyboard_route(sb_id: str):
    try:
        rows = storyboards.delete_storyboard(sb_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"storyboards": rows}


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
def voice_sample(voice_id: str, lang: str = "en", voice_style: str = "", tts_provider: str = ""):
    """Instant pre-downloaded (or cached) sample sentence audio for voice + delivery style."""
    if not re.fullmatch(r"[\w\-]{1,80}", voice_id):
        raise HTTPException(400, "Invalid voice ID.")
    try:
        p = voiceover.get_voice_sample(voice_id, cache_dir=_preview_dir(), lang=lang,
                                       voice_style=voice_style, tts_provider=tts_provider)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e))
    return FileResponse(p, media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/voices/elevenlabs")
def voices_elevenlabs():
    """List available ElevenLabs voices using the first configured TTS key (supports comma-separated backup keys)."""
    import httpx
    m = providers.current()
    raw_key = str(m.get("tts_key") or "").strip()
    keys = [k.strip() for k in re.split(r"[,\n]+", raw_key) if k.strip()]
    if not keys:
        return {"voices": [], "keys_configured": 0}
    last_err = ""
    for k in keys:
        try:
            r = httpx.get("https://api.elevenlabs.io/v1/voices",
                          headers={"xi-api-key": k}, timeout=30)
            if r.status_code == 200:
                data = r.json() or {}
                vs = data.get("voices") or []
                out = []
                for v in vs:
                    vid = str(v.get("voice_id") or v.get("voice_id") or "").strip()
                    if not vid:
                        continue
                    out.append({
                        "voice_id": vid,
                        "name": str(v.get("name") or vid),
                        "category": str(v.get("category") or ""),
                        "labels": v.get("labels") or {},
                    })
                return {"voices": out, "keys_configured": len(keys)}
            body = (r.text or "").lower()
            if r.status_code in (401, 402, 429) or any(w in body for w in ("quota", "credit", "insufficient")):
                last_err = f"HTTP {r.status_code}"
                continue
            return {"voices": [], "keys_configured": len(keys), "error": f"HTTP {r.status_code} {r.text[:200]}"}
        except Exception as e:  # noqa: BLE001
            last_err = str(e)
            continue
    return {"voices": [], "keys_configured": len(keys), "error": last_err or "request failed"}


@app.post("/api/voices/upload")
def voice_upload(file: UploadFile = File(...)):
    """Upload a custom voice file (mp3/wav/m4a) to use as the script voiceover instead of TTS."""
    from studio import ctx
    u = ctx.uid()
    d = studio_config.user_dir(u) / "voice-uploads"
    d.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", file.filename or "custom-voice.mp3")
    if not safe_name.lower().endswith((".mp3", ".wav", ".m4a", ".aac", ".ogg")):
        safe_name += ".mp3"
    dst = d / safe_name
    with dst.open("wb") as out:
        shutil.copyfileobj(file.file, out)
    file.file.close()
    return {"ok": True, "path": str(dst), "name": file.filename}


@app.post("/api/skills/upload")
def skill_upload(file: UploadFile = File(...)):
    """Upload a .md skill definition file and persist it to DATA_DIR/leviathon_skills/."""
    if not file.filename or not file.filename.lower().endswith(".md"):
        raise HTTPException(400, "Please upload a .md skill file.")
    content = file.file.read().decode("utf-8", errors="ignore")
    file.file.close()
    skill = skills.parse_and_save_skill_md(content, file.filename)
    UPLOADED_SKILLS[skill["id"]] = skill
    ctx.bump()
    return {"ok": True, "skill": skill}


@app.get("/api/skills")
def skills_list():
    """List built-in skills plus all persisted custom skills."""
    return skills.list_all_skills()


@app.delete("/api/skills/{skill_id}")
def skill_delete(skill_id: str):
    """Delete a user-uploaded custom skill from disk."""
    if not skills.delete_custom_skill(skill_id):
        raise HTTPException(404, "Custom skill not found (built-in skills cannot be deleted).")
    UPLOADED_SKILLS.pop(skill_id, None)
    ctx.bump()
    return {"ok": True}


@app.get("/api/styles/sample/{style_id}")
def style_sample(style_id: str):
    """Instant looping reference video for any Production Skill or animation style."""
    if not re.fullmatch(r"[\w\-]{1,60}", style_id):
        raise HTTPException(400, "Invalid style ID.")
    try:
        if skills.normalize_skill_id(style_id):
            p = skill_director.get_skill_preview(style_id, cache_dir=_preview_dir())
        else:
            p = hyperframes_engine.get_style_preview(style_id, cache_dir=_preview_dir())
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e))
    return FileResponse(p, media_type="video/mp4", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/styles/playbook")
def styles_playbook(style_id: str = ""):
    """Return full 2-step Image + Motion prompt playbook for one or all styles."""
    return playbook.get_playbook(style_id)


@app.post("/api/styles/playbook/rewrite")
def styles_playbook_rewrite(body: dict = Body(...)):
    """Rewrite a style's Image & Motion prompts for a new character and location."""
    try:
        return playbook.rewrite_playbook(
            character=str(body.get("character") or "").strip(),
            setting=str(body.get("setting") or "").strip(),
            style_id=str(body.get("style_id") or "claymation").strip(),
            props=str(body.get("props") or "").strip(),
            model_override=str(body.get("model") or "").strip(),
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e))


@app.post("/api/layers/voice/preview")
def layer_voice_preview(body: dict = Body(...)):
    """Layer 2: Audition any voice/TTS engine + voice style cleanly and return audio URL + word timings."""
    text = str(body.get("text") or "Welcome to Leviathon Studio. This is a live voiceover audition.").strip()[:400]
    tts_provider = str(body.get("tts_provider") or "").strip()[:40]
    voice_id = str(body.get("voice") or "").strip()[:120]
    voice_style = str(body.get("voice_style") or "").strip()[:40]
    lang = str(body.get("lang") or "en").strip()[:20]
    out_dir = _preview_dir()
    vo = voiceover.generate_voiceover(text, idx=99, out_dir=out_dir, lang=lang,
                                      voice_override=voice_id, tts_override=tts_provider,
                                      voice_style=voice_style)
    words = vo.get("words") or []
    if not words and Path(vo.get("path") or "").is_file():
        words = voice._asr_words(Path(vo["path"]), lang=lang)
    src = Path(vo["path"])
    dst = out_dir / "voice_preview.mp3"
    if src.is_file() and src != dst:
        dst.write_bytes(src.read_bytes())
    return {
        "audio_url": f"/preview/voice_preview.mp3?t={int(time.time() * 1000)}",
        "duration": round(float(vo.get("duration") or 0), 2),
        "words": words,
        "engine": tts_provider or providers.current()["tts_provider"],
    }


@app.post("/api/layers/visuals/preview")
def layer_visuals_preview(body: dict = Body(...)):
    """Layer 3: Preview one animated 2D Skill scene (optionally lip-synced to Layer 2 speech) or visual scene."""
    prompt = str(body.get("prompt") or "Midnight courtyard suspense scene").strip()[:4500]
    exp_img = str(body.get("image_prompt") or "").strip()[:4500]
    exp_mot = str(body.get("motion_prompt") or "").strip()[:4500]
    step = str(body.get("step") or "auto").strip().lower()
    aspect = str(body.get("aspect") or "9:16").strip()
    if aspect not in ("9:16", "16:9", "1:1"):
        aspect = "9:16"
    video_skill = str(body.get("video_skill") or "").strip()[:60]
    engine = str(body.get("engine") or "auto").strip()[:40]
    style_preset = str(body.get("visual_style") or video_skill or "3d_animation").strip()[:60]
    out_dir = _preview_dir()

    norm_skill = skills.normalize_skill_id(video_skill or style_preset)
    if norm_skill and engine in ("auto", "skill_2d"):
        vo_text = str(body.get("voiceover_text") or "").strip()[:400]
        audio_path = None
        dur = 3.0
        if vo_text:
            try:
                vo = voiceover.generate_voiceover(
                    vo_text, idx=98, out_dir=out_dir,
                    lang=str(body.get("lang") or "en").strip()[:20],
                    voice_override=str(body.get("voice") or "").strip()[:120],
                    tts_override=str(body.get("tts_provider") or "").strip()[:40],
                    voice_style=str(body.get("voice_style") or "").strip()[:40],
                )
                if vo.get("path") and Path(vo["path"]).is_file():
                    audio_path = Path(vo["path"])
                    dur = max(2.2, min(8.0, float(vo.get("duration") or 3.0)))
            except Exception as e:  # noqa: BLE001
                print(f"[leviathon:preview] voice synthesis failed ({e}), animating without speech", flush=True)
        dst = out_dir / "scene_preview.mp4"
        raw_mp4 = out_dir / "scene_preview_raw.mp4"
        sc_obj = {
            "prompt": prompt,
            "voiceover": vo_text or prompt,
            "chapter": str(body.get("chapter") or "").strip()[:40],
            "duration": dur,
        }
        skill_director.render_skill_scene(
            sc_obj, out_mp4=raw_mp4, skill_id=norm_skill, audio_path=audio_path,
            aspect=aspect, dur=dur, idx=0, total=1, topic=str(body.get("topic") or prompt),
        )
        if audio_path and audio_path.is_file():
            import subprocess
            subprocess.run([
                "ffmpeg", "-y", "-v", "error", "-i", str(raw_mp4), "-i", str(audio_path),
                "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(dst),
            ], check=True)
        else:
            dst.write_bytes(raw_mp4.read_bytes())
        return {
            "media_url": f"/preview/{dst.name}?t={int(time.time() * 1000)}",
            "kind": "video",
            "prompt_used": prompt,
            "skill_id": norm_skill,
            "step": "skill_2d",
        }

    if exp_img or exp_mot:
        prepped = {
            "prompt": exp_mot or exp_img or prompt,
            "image_prompt": exp_img or prompt,
            "duration": 8 if exp_mot else 4,
            "style_preset": visuals.normalize_style(style_preset) if style_preset != "none" else "none",
        }
    else:
        prepped = visuals.styled_scenes([{"prompt": prompt, "image_prompt": prompt, "duration": 4}], style_preset=style_preset)[0]
    res = videogen.generate_scene_asset(
        prepped, idx=98, out_dir=out_dir, aspect=aspect, engine=engine, prefer_image=(step == "image"),
    )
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
        "prompt_used": prepped["image_prompt"] if step == "image" else prepped["prompt"],
        "step": step,
    }


@app.post("/api/layers/thumbnail/preview")
def layer_thumbnail_preview(body: dict = Body(...)):
    """Layer 4: Standalone High-CTR Thumbnail Designer preview."""
    title = str(body.get("title") or body.get("headline") or "AI Video").strip()[:120]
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
    video_skill = str(body.get("video_skill") or "").strip()[:60]
    out_dir = _preview_dir()
    res = thumbnail.generate_thumbnail(
        out_dir, title=title, aspect=aspect, prompt=prompt, headline=headline,
        overlay_text=overlay_text, engine=engine, reuse_raw=reuse_raw,
        accent_color=accent_color, text_pos=text_pos, font_scale=font_scale,
        out_file=out_dir / "thumb_preview.jpg", video_skill=video_skill,
    )
    return {
        "thumb_url": f"/preview/thumb_preview.jpg?t={int(time.time() * 1000)}",
        "headline": res["headline"],
        "engine": res["engine"],
        "model": res["model"],
    }


def _parse_wm_box(raw_box) -> tuple[dict | None, list | None]:
    if isinstance(raw_box, str):
        raw_box = raw_box.strip()
        if not raw_box:
            return None, None
        try:
            raw_box = json.loads(raw_box)
        except ValueError:
            return None, None
    if isinstance(raw_box, list):
        return None, [b for b in raw_box if isinstance(b, dict)]
    if isinstance(raw_box, dict):
        return raw_box, None
    return None, None


def _refresh_video_cover(d: Path, mp4_path: Path, dur: float = 30.0) -> bool:
    clips_dir = d / "clips"
    assets_dir = d / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    cover_t = min(2.0, max(0.2, float(dur or 10.0) * 0.25))
    raw_cover = assets_dir / "thumb_raw.png"
    cover_jpg = clips_dir / "final.jpg"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-ss", f"{cover_t:.2f}", "-i", str(mp4_path), "-vframes", "1", str(raw_cover)],
        capture_output=True,
    )
    if raw_cover.is_file():
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(raw_cover), "-q:v", "3", str(cover_jpg)], capture_output=True)
    return cover_jpg.is_file()


def _wm_source_video(job: dict, source: str = "original") -> Path:
    d = Path(job["dir"])
    backup = d / "assets" / "original_before_wm.mp4"
    final = d / "clips" / "final.mp4"
    if source != "current" and backup.is_file():
        return backup
    if final.is_file():
        return final
    if backup.is_file():
        return backup
    raise HTTPException(404, "Video file not found.")


@app.post("/api/videos/upload")
def upload_external_video(
    file: UploadFile = File(...),
    topic: str = Form(""),
    title: str = Form(""),
    lang: str = Form("en"),
    auto_seo: bool = Form(True),
    remove_watermark: bool = Form(False),
    wm_preset: str = Form("genie_br"),
    wm_method: str = Form("smart"),
    wm_box: str = Form(""),
):
    """Upload a finished MP4/MOV/WebM video, optionally remove watermark, transcribe speech, grab cover & SEO."""
    raw_name = Path(str(file.filename or "uploaded_video.mp4")).name
    ext = Path(raw_name).suffix.lower()
    if ext not in (".mp4", ".mov", ".webm", ".mkv", ".m4v"):
        raise HTTPException(400, "Please upload an MP4, MOV, WebM, or MKV video file.")

    jid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:10]
    d = studio_config.user_dir(ctx.uid()) / "jobs" / jid
    clips_dir = d / "clips"
    assets_dir = d / "assets"
    clips_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)

    mp4_path = clips_dir / "final.mp4"
    tmp_up = assets_dir / f"upload_src{ext}"
    try:
        with tmp_up.open("wb") as fh:
            shutil.copyfileobj(file.file, fh)
    finally:
        file.file.close()

    if not tmp_up.is_file() or tmp_up.stat().st_size < 1024:
        shutil.rmtree(d, ignore_errors=True)
        raise HTTPException(400, "Uploaded video file appears empty or corrupted.")

    if ext == ".mp4":
        shutil.move(str(tmp_up), str(mp4_path))
    else:
        conv = subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", str(tmp_up),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(mp4_path),
        ], capture_output=True)
        tmp_up.unlink(missing_ok=True)
        if conv.returncode != 0 or not mp4_path.is_file():
            shutil.rmtree(d, ignore_errors=True)
            raise HTTPException(400, "Could not convert uploaded video to MP4.")

    wm_meta = None
    if remove_watermark:
        backup_path = assets_dir / "original_before_wm.mp4"
        shutil.copy2(str(mp4_path), str(backup_path))
        p_box, p_boxes = _parse_wm_box(wm_box)
        try:
            wm_res = watermark.remove_watermark(
                backup_path, mp4_path,
                preset=wm_preset or "genie_br",
                method=wm_method or "smart",
                box=p_box, boxes=p_boxes,
            )
            wm_meta = {
                "preset": wm_res["preset"],
                "method": wm_res["method"],
                "boxes": wm_res["boxes"],
                "smart_mask": wm_res["smart_mask"],
            }
        except Exception as e:  # noqa: BLE001
            shutil.copy2(str(backup_path), str(mp4_path))
            shutil.rmtree(d, ignore_errors=True)
            raise HTTPException(400, f"Watermark removal failed: {e}")

    try:
        pr = media.probe(mp4_path)
    except Exception:  # noqa: BLE001
        pr = {"width": 1080, "height": 1920, "duration": 30.0}
    w, h, dur = int(pr.get("width") or 1080), int(pr.get("height") or 1920), float(pr.get("duration") or 30.0)
    aspect = "1:1" if abs(w - h) <= 40 else ("9:16" if h > w else "16:9")

    # Extract cover frame cleanly for thumbnail + social upload preview
    has_cover = _refresh_video_cover(d, mp4_path, dur)

    # Transcribe spoken words cleanly (via numpy PCM so PyAV never breaks)
    transcript = ""
    try:
        words = whisper_align.transcribe_words(mp4_path, lang=lang)
        transcript = " ".join(str(x.get("w") or "").strip() for x in words if x.get("w")).strip()
    except Exception as e:  # noqa: BLE001
        print(f"[leviathon:upload] transcript skipped ({e})", flush=True)

    clean_stem = re.sub(r"[_\-]+", " ", Path(raw_name).stem).strip()
    base_title = str(title or "").strip()[:120] or clean_stem or "Uploaded Video"
    base_topic = str(topic or "").strip()[:300] or clean_stem or base_title

    if auto_seo:
        seo = publish.optimize_seo(
            topic=base_topic, title=base_title, description="", scenes=[],
            aspect=aspect, lang=lang, transcript=transcript,
        )
    else:
        seo = {"tagline": "", "title": base_title, "description": transcript[:300], "hashtags": [], "model": None}

    final_title = seo.get("title") or base_title
    final_tagline = seo.get("tagline") or ""
    final_desc = seo.get("description") or ""
    final_tags = seo.get("hashtags") or []

    clip = {
        "id": "clip-01",
        "start": 0.0,
        "end": round(dur, 2),
        "style": "clean",
        "layout": "landscape" if aspect == "16:9" else ("square" if aspect == "1:1" else "crop"),
        "aspect": aspect,
        "captions": False,
        "status": "done",
        "version": 1,
        "file": "final.mp4",
        "cover": "final.jpg" if has_cover else "",
        "title": final_title,
        "tagline": final_tagline,
        "description": final_desc,
        "hashtags": final_tags,
        "transcript": transcript,
        "hook": final_tagline[:80],
        "score": 100,
        "watermark_removed": bool(wm_meta),
        "watermark_config": wm_meta,
    }
    job = {
        "id": jid,
        "user": ctx.uid(),
        "kind": "leviathon",
        "creator": None,
        "dir": str(d),
        "created": time.time(),
        "source": {"type": "upload", "name": raw_name},
        "options": {"topic": base_topic, "aspect": aspect, "duration": round(dur, 1), "lang": lang},
        "status": "done",
        "stage": "Ready",
        "progress": 1.0,
        "title": final_title,
        "description": final_desc,
        "duration": round(dur, 1),
        "clips": [clip],
        "error": None,
        "ai": {},
        "campaign": "",
        "layers": {
            "story": {"status": "done", "model": "uploaded-video", "provider": "upload"},
            "voice": {"status": "done", "engine": "uploaded", "model": "whisper-transcript" if transcript else "audio-track"},
            "visuals": {"status": "done", "engine": "uploaded", "model": f"{w}x{h}"},
            "thumbnail": {"status": "done", "engine": "video_frame", "model": "video-frame", "headline": "", "overlay_text": False},
            "publish": {"status": "done", "model": seo.get("model") or "", "seo": bool(seo.get("model"))},
        },
    }
    with jobs._lock:
        jobs._jobs[jid] = job
        jobs._by_user.setdefault(job["user"], {})[jid] = job
    jobs.save(job)
    ctx.bump()
    return {"job": _public_one(job), "seo": seo, "transcript": transcript}


@app.get("/api/videos/{jid}/watermark/frame")
def watermark_frame_route(jid: str, t: float = 1.0, source: str = "original"):
    """Extract a single frame from an uploaded or generated video for interactive watermark selection."""
    job = jobs.get(jid)
    if not job:
        raise HTTPException(404, "Video not found.")
    src = _wm_source_video(job, source=source)
    try:
        jpg, w, h, dur = watermark.extract_frame(src, t=t)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e))
    return Response(
        content=jpg,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "no-store",
            "X-Video-Width": str(w),
            "X-Video-Height": str(h),
            "X-Video-Duration": str(dur),
        },
    )


@app.post("/api/videos/{jid}/watermark/preview")
def watermark_preview_route(jid: str, body: dict = Body(default={})):
    """Render an instant before/after frame preview of watermark removal before processing the video."""
    job = jobs.get(jid)
    if not job:
        raise HTTPException(404, "Video not found.")
    src = _wm_source_video(job, source=str(body.get("source") or "original"))
    preset = str(body.get("preset") or "genie_br").strip()[:40]
    method = str(body.get("method") or "smart").strip()[:20]
    t = float(body.get("t") or 1.0)
    p_box, p_boxes = _parse_wm_box(body.get("boxes") if body.get("boxes") else body.get("box"))
    pv = _preview_dir()
    before_p = pv / f"wm_before_{jid}.jpg"
    after_p = pv / f"wm_after_{jid}.jpg"
    try:
        res = watermark.preview_frame(
            src, t=t, preset=preset, method=method,
            box=p_box, boxes=p_boxes, before_out=before_p, after_out=after_p,
        )
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e))
    ts = int(time.time() * 1000)
    return {
        **res,
        "before_url": f"/preview/{before_p.name}?t={ts}",
        "after_url": f"/preview/{after_p.name}?t={ts}",
    }


@app.post("/api/videos/{jid}/watermark")
def watermark_remove_route(jid: str, body: dict = Body(default={})):
    """Remove watermark(s) from an uploaded or generated video cleanly (preserving original backup)."""
    job = jobs.get(jid)
    if not job or not job.get("clips"):
        raise HTTPException(404, "Video not found.")
    d = Path(job["dir"])
    clip = job["clips"][0]
    final_mp4 = d / "clips" / "final.mp4"
    backup_mp4 = d / "assets" / "original_before_wm.mp4"
    (d / "assets").mkdir(parents=True, exist_ok=True)
    if not backup_mp4.is_file():
        if not final_mp4.is_file():
            raise HTTPException(404, "Video file not found.")
        shutil.copy2(str(final_mp4), str(backup_mp4))

    preset = str(body.get("preset") or "genie_br").strip()[:40]
    method = str(body.get("method") or "smart").strip()[:20]
    p_box, p_boxes = _parse_wm_box(body.get("boxes") if body.get("boxes") else body.get("box"))
    run_sync = bool(body.get("sync", False))

    def _run_clean():
        last_bump = [0.0]

        def _prog(frac: float):
            job["progress"] = round(max(0.05, min(0.96, float(frac))), 3)
            now = time.time()
            if now - last_bump[0] >= 0.8:
                last_bump[0] = now
                ctx.bump(job.get("user"))

        wm_res = watermark.remove_watermark(
            backup_mp4, final_mp4,
            preset=preset, method=method, box=p_box, boxes=p_boxes, on_progress=_prog,
        )
        dur = float(job.get("duration") or clip.get("end") or 30.0)
        th_engine = ((job.get("layers") or {}).get("thumbnail") or {}).get("engine", "video_frame")
        if th_engine == "video_frame" or not (d / "clips" / "final.jpg").is_file():
            if _refresh_video_cover(d, final_mp4, dur):
                clip["cover"] = "final.jpg"
        clip.update(
            status="done",
            version=int(clip.get("version") or 1) + 1,
            watermark_removed=True,
            watermark_config={
                "preset": wm_res["preset"],
                "method": wm_res["method"],
                "boxes": wm_res["boxes"],
                "smart_mask": wm_res["smart_mask"],
            },
        )
        job.update(status="done", stage="Ready", progress=1.0, error=None)
        jobs.save(job)
        ctx.bump(job.get("user"))
        return wm_res

    if run_sync:
        try:
            wm_res = _run_clean()
        except Exception as e:  # noqa: BLE001
            raise HTTPException(409, safe.friendly(e))
        return {"job": _public_one(job), "watermark": wm_res}

    clip.update(status="rendering")
    job.update(status="running", stage="Removing watermark…", progress=0.05, error=None)
    jobs.save(job)

    def _work():
        try:
            _run_clean()
        except Exception as e:  # noqa: BLE001
            clip.update(status="error", error=safe.friendly(e))
            job.update(status="error", stage="Failed", error=safe.friendly(e))
            jobs.save(job)
            ctx.bump(job.get("user"))

    jobs.submit(ctx.bind(_work))
    return {"job": _public_one(job), "queued": True}


@app.post("/api/videos/{jid}/watermark/restore")
def watermark_restore_route(jid: str):
    """Restore the untouched original video from before watermark removal."""
    job = jobs.get(jid)
    if not job or not job.get("clips"):
        raise HTTPException(404, "Video not found.")
    d = Path(job["dir"])
    clip = job["clips"][0]
    backup_mp4 = d / "assets" / "original_before_wm.mp4"
    final_mp4 = d / "clips" / "final.mp4"
    if not backup_mp4.is_file():
        raise HTTPException(404, "No original backup available to restore.")
    tmp_rest = final_mp4.parent / f".rest_{os.urandom(5).hex()}.mp4"
    shutil.copy2(str(backup_mp4), str(tmp_rest))
    os.replace(str(tmp_rest), str(final_mp4))
    dur = float(job.get("duration") or clip.get("end") or 30.0)
    th_engine = ((job.get("layers") or {}).get("thumbnail") or {}).get("engine", "video_frame")
    if th_engine == "video_frame":
        _refresh_video_cover(d, final_mp4, dur)
    clip.update(
        status="done",
        version=int(clip.get("version") or 1) + 1,
        watermark_removed=False,
        watermark_config=None,
    )
    job.update(status="done", stage="Ready", progress=1.0, error=None)
    jobs.save(job)
    ctx.bump(job.get("user"))
    return {"job": _public_one(job)}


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
    if "tagline" in body:
        clip["tagline"] = str(body["tagline"] or "").strip()[:140]
        clip["hook"] = clip["tagline"][:80]
    if "description" in body:
        clip["description"] = str(body["description"] or "").strip()[:2000]
    if "hook" in body:
        clip["hook"] = str(body["hook"] or "").strip()[:80]
    if "privacy" in body and body["privacy"] in ("public", "unlisted", "private"):
        clip["privacy"] = str(body["privacy"])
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


def _submit_reassemble(job: dict, style: str, hook: str, captions: bool, duration: float | None = None, sfx_preset: str = ""):
    d = Path(job["dir"])
    clip = job["clips"][0]
    aspect = str(clip.get("aspect") or job["options"].get("aspect") or "9:16")
    sfx_p = sfx_preset or str((job.get("options") or {}).get("sfx_preset") or "cinematic_sfx")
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
                              style=style, hook=hook, duration=tot_dur, aspect=aspect, captions=captions,
                              sfx_preset=sfx_p)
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
    voice_style = str(body.get("voice_style") or "").strip()[:40]
    sfx_preset = str(body.get("sfx_preset") or job.get("options", {}).get("sfx_preset") or "cinematic_sfx").strip()[:40]
    tts_provider = str(body.get("tts_provider") or "").strip()[:40]
    vo_res = voice.synthesize(sc, d, lang=lang, voice=voice_id, tts_provider=tts_provider, voice_style=voice_style, enabled=True)
    (d / "words.json").write_text(json.dumps(vo_res["words"]), encoding="utf-8")
    job.setdefault("layers", {})["voice"] = {"status": "done", "engine": vo_res["engine"], "model": vo_res["model"], "voice_style": vo_res.get("voice_style", "")}
    return _submit_reassemble(job, clip.get("style", "bounce"), clip.get("hook", ""), bool(clip.get("captions", True)), duration=vo_res["duration"], sfx_preset=sfx_preset)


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
    transcript = str(clip.get("transcript") or "").strip() or " ".join(str(s.get("voiceover") or "").strip() for s in sc if s.get("voiceover"))
    seo = publish.optimize_seo(
        topic=job["options"].get("topic") or clip.get("title") or "",
        title=clip.get("title") or job.get("title") or "",
        description=clip.get("description") or "",
        scenes=sc,
        aspect=aspect,
        lang=lang,
        transcript=transcript,
    )
    if seo.get("tagline"):
        clip["tagline"] = seo["tagline"]
        clip["hook"] = seo["tagline"][:80]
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
    from_video = bool(body.get("from_video", False))
    engine = str(body.get("engine") or "auto").strip()[:40]
    accent_color = str(body.get("accent_color") or "amber").strip()[:20]
    text_pos = str(body.get("text_pos") or "bottom").strip()[:20]
    font_scale = str(body.get("font_scale") or "medium").strip()[:20]
    video_skill = str(body.get("video_skill") or (job.get("options") or {}).get("video_skill") or "").strip()[:60]
    try:
        res = thumbnail.generate_thumbnail(
            d, title=clip.get("title") or job.get("title") or "",
            aspect=aspect, prompt=prompt, headline=headline,
            overlay_text=overlay_text, engine=engine, reuse_raw=reuse_raw,
            accent_color=accent_color, text_pos=text_pos, font_scale=font_scale,
            from_video=from_video, video_skill=video_skill,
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


@app.post("/api/accounts/instagram/token")
def add_instagram_token(body: dict = Body(...)):
    """Connect an Instagram Business/Creator account directly using a Meta Graph access token."""
    tok = str(body.get("token") or "").strip()
    if not tok:
        raise HTTPException(400, "Paste an Instagram / Meta User access token first.")
    try:
        acc = accounts.instagram_add(tok)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, str(e))
    ctx.bump()
    return {"account": {"id": acc["id"], "platform": acc["platform"], "name": acc["name"], "detail": acc.get("detail", "")}}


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


def _oauth_back(target: str = "providers", **q):
    safe_target = target if target in ("providers", "layer-5", "schedule") else "providers"
    resp = RedirectResponse(f"/app/{safe_target}?" + urlencode(q), 303)
    resp.delete_cookie("lev_oauth_next", path="/")
    return resp


@app.get("/oauth/{platform}/start")
def oauth_start(platform: str, next: str = "providers"):
    if platform not in accounts.PLATFORM_NAMES:
        raise HTTPException(404)
    target = next if next in ("providers", "layer-5", "schedule") else "providers"
    try:
        resp = RedirectResponse(accounts.connect_url(platform), 303)
        resp.set_cookie("lev_oauth_next", target, max_age=600, httponly=True, samesite="lax", path="/")
        return resp
    except ValueError as e:
        return _oauth_back(target, connect_error=str(e))


@app.get("/oauth/{platform}/callback")
def oauth_callback(request: Request, platform: str, code: str = "", state: str = "", error: str = "", error_description: str = "", error_reason: str = ""):
    if platform not in accounts.PLATFORM_NAMES:
        raise HTTPException(404)
    target = request.cookies.get("lev_oauth_next") or "providers"
    name = accounts.PLATFORM_NAMES[platform]
    if error or not code:
        why = "you cancelled" if error in ("access_denied",) or error_reason == "user_denied" else (error_description or error or "cancelled")
        return _oauth_back(target, connect_error=f"{name} was not connected: {why[:160]}")
    try:
        acc = accounts.connect_finish(platform, code, state)
    except Exception as e:  # noqa: BLE001
        raw = str(e)
        if "has not been used in project" in raw or "SERVICE_DISABLED" in raw or "accessNotConfigured" in raw:
            return _oauth_back(target, connect_error=f"{name} posting API is not enabled in this Google/Meta developer console project yet.")
        return _oauth_back(target, connect_error=f"{name} was not connected: {safe.friendly(e, 300)}")
    ctx.bump()
    return _oauth_back(target, connected=platform, name=acc["name"])


@app.get("/pub/{token}.mp4")
def public_clip(token: str):
    """Signed 1-hour public clip link for Instagram Reels API ingestion."""
    got = accounts.read_clip_link(token)
    if not got:
        raise HTTPException(404)
    uid, job_id, name = got
    with ctx.as_user(uid):
        job = jobs.get(job_id) if re.fullmatch(r"[\w\-]{8,60}", job_id) else None
        f = Path(job["dir"]) / "clips" / name if job else None
    if not f or not f.is_file():
        raise HTTPException(404)
    return FileResponse(f, media_type="video/mp4", headers={"Cache-Control": "private, no-store"})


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
