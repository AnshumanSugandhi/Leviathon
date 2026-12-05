"""Leviathon 5-Layer background generation pipeline and job store (compatible with studio.posting)."""
import json
import time
import traceback
import uuid
from pathlib import Path

from studio import config as studio_config, ctx, jobs as studio_jobs, safe

from .layers import publish, story, thumbnail, visuals, voice


def _init_layers() -> dict:
    return {
        "story": {"status": "pending", "model": "", "provider": ""},
        "voice": {"status": "pending", "model": "", "engine": ""},
        "visuals": {"status": "pending", "model": "", "engine": "", "style_preset": ""},
        "thumbnail": {"status": "pending", "model": "", "engine": "", "headline": ""},
        "publish": {"status": "pending", "model": "", "seo": False},
    }


def create_video_job(options: dict) -> dict:
    """Create and queue a Leviathon 5-Layer AI video generation job."""
    jid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:10]
    topic = str(options.get("topic") or "").strip()[:500]
    aspect = str(options.get("aspect") or "9:16").strip()
    if aspect not in ("9:16", "16:9", "1:1"):
        aspect = "9:16"
    duration = max(10, min(1800, int(options.get("duration") or studio_config.VIDEO_DEFAULT_DURATION)))
    scenes = max(1, min(40, int(options.get("scenes") or studio_config.VIDEO_SCENE_MAX)))
    voiceover_on = bool(options.get("voiceover", True))
    lang = str(options.get("lang") or "en")
    video_skill = str(options.get("video_skill") or "").strip()[:40]
    from . import skills
    sk = skills.get_skill(video_skill)
    voice_id = str(options.get("voice") or "").strip()[:120]
    voice_style = str(options.get("voice_style") or (sk["voice_style"] if sk else "")).strip()[:40]
    sfx_preset = str(options.get("sfx_preset") or (sk.get("sfx_preset") if sk else "cinematic_sfx")).strip()[:40]
    tts_provider = str(options.get("tts_provider") or "").strip()[:40]
    visual_engine = str(options.get("visual_engine") or (sk["visual_engine"] if sk else "auto")).strip()[:40]
    visual_style = str(options.get("visual_style") or (sk["visual_style"] if sk else "3d_animation")).strip()[:40]
    chosen_hook = str(options.get("chosen_hook") or "").strip()[:160]
    notes = str(options.get("notes") or "").strip()[:300]
    style = str(options.get("style") or (sk["caption_style"] if sk else "bounce"))
    default_caps = bool(sk.get("captions", True)) if sk else True
    captions = bool(options.get("captions", default_caps))
    hook_text = str(options.get("hook_text") or "").strip()[:80]
    custom_voice = str(options.get("custom_voice") or "").strip()[:260]
    cast_voices = options.get("cast_voices") or {}
    default_hb = sk["hook_banner"] if sk else (visual_style not in ("cartoon_3d", "flat_vector", "cartoon", "anime", "comic_book", "explainer_hud", "cartoon_2d", "comic_noir"))
    hook_banner = bool(options.get("hook_banner", default_hb))
    thumb_text = str(options.get("thumbnail_text") or "").strip()[:60]
    thumb_overlay = bool(options.get("thumbnail_overlay", True))
    ai_model = str(options.get("ai_model") or "").strip()[:160]
    post_accounts = [str(a) for a in (options.get("post_accounts") or []) if a][:20]
    post_now = bool(options.get("post_now", True))
    script = options.get("script")

    opts = {
        "topic": topic, "aspect": aspect, "duration": duration, "scenes": scenes,
        "voiceover": voiceover_on, "lang": lang, "voice": voice_id, "voice_style": voice_style, "sfx_preset": sfx_preset, "tts_provider": tts_provider,
        "visual_engine": visual_engine, "visual_style": visual_style, "video_skill": video_skill, "chosen_hook": chosen_hook, "notes": notes,
        "style": style, "captions": captions, "hook_text": hook_text, "hook_banner": hook_banner,
        "thumbnail_text": thumb_text, "thumbnail_overlay": thumb_overlay, "ai_model": ai_model,
        "post_accounts": post_accounts, "post_now": post_now,
        "custom_voice": custom_voice,
        "cast_voices": cast_voices,
    }
    if script:
        opts["script"] = script

    d = studio_config.user_dir(ctx.uid()) / "jobs" / jid
    (d / "clips").mkdir(parents=True)
    job = {
        "id": jid, "user": ctx.uid(), "kind": "leviathon", "creator": None,
        "dir": str(d), "created": time.time(),
        "source": {"type": "topic", "name": topic},
        "options": opts, "status": "queued", "stage": "Waiting in queue", "progress": 0.0,
        "title": (script.get("title") if isinstance(script, dict) else "") or topic or "AI video",
        "uploader": "", "duration": 0, "clips": [], "error": None, "ai": {}, "campaign": "",
        "layers": _init_layers(),
    }
    with studio_jobs._lock:
        studio_jobs._jobs[jid] = job
        studio_jobs._by_user.setdefault(job["user"], {})[jid] = job
    studio_jobs.save(job)
    studio_jobs.submit(lambda: run_video_job(job))
    return job


def _finish_layers_4_and_5(job: dict, script: dict, script_scenes: list, voiceovers: list,
                           total_dur: float, hook_txt: str, _set):
    """Run Layer 4 Thumbnail + Layer 5 SEO & optional auto-upload for a rendered MP4."""
    d = Path(job["dir"])
    o = job.get("options") or {}
    topic = str(o.get("topic") or "").strip()
    aspect = str(o.get("aspect") or "9:16")
    lang = str(o.get("lang") or "en")
    layers_meta = job.get("layers") or _init_layers()

    # ── Layer 4: High-CTR Thumbnail Studio ─────────────────────────────────
    layers_meta["thumbnail"]["status"] = "running"
    _set(stage="Layer 4 · Crafting High-CTR Thumbnail", progress=0.88)
    thumb_prompt = script.get("thumbnail_prompt") or (script_scenes[0].get("image_prompt") if script_scenes else "") or topic
    thumb_head = str(o.get("thumbnail_text") or "").strip() or script.get("thumbnail_text") or script.get("title") or topic
    th_res = thumbnail.generate_thumbnail(
        d,
        title=script.get("title") or topic,
        aspect=aspect,
        prompt=thumb_prompt,
        headline=thumb_head,
        overlay_text=o.get("thumbnail_overlay"),
    )
    layers_meta["thumbnail"].update(status="done", engine=th_res["engine"], model=th_res["model"],
                                    headline=th_res["headline"], overlay_text=th_res["overlay_text"])

    # ── Layer 5: YouTube & Social SEO + Direct Upload Queue ────────────────
    layers_meta["publish"]["status"] = "running"
    _set(stage="Layer 5 · Optimizing SEO & Upload Readiness", progress=0.95)
    seo = publish.optimize_seo(
        topic=topic or (script.get("title") or ""),
        title=script.get("title") or topic,
        description=script.get("description") or "",
        scenes=script_scenes,
        durations=[v.get("duration", 5.0) for v in voiceovers],
        aspect=aspect,
        lang=lang,
        model_override=str(o.get("ai_model") or "").strip(),
    )
    final_title = seo["title"] or script.get("title") or topic
    final_desc = seo["description"] or script.get("description") or ""
    final_tags = seo["hashtags"] or script.get("hashtags") or []
    layers_meta["publish"].update(status="done", model=seo.get("model") or "", seo=bool(seo.get("model")))

    clip = {
        "id": "clip-01", "start": 0.0, "end": round(total_dur, 2),
        "style": o.get("style", "bounce"),
        "layout": "landscape" if aspect == "16:9" else "square" if aspect == "1:1" else "blur",
        "aspect": aspect, "captions": bool(o.get("captions", True)),
        "status": "done", "version": 1, "file": "final.mp4", "cover": "final.jpg",
        "title": final_title,
        "description": final_desc,
        "hashtags": final_tags,
        "hook": hook_txt, "score": 100,
    }
    job["clips"] = [clip]
    _set(status="done", stage="Ready", progress=1.0, duration=round(total_dur, 1),
         title=final_title, description=final_desc, clips=job["clips"], error=None,
         took=round(time.time() - float(job.get("started_at") or job.get("created") or time.time())))

    post_accs = [str(a) for a in (o.get("post_accounts") or []) if a]
    if post_accs:
        try:
            from studio import posting
            posting.enqueue(job, clip, post_accs, now=bool(o.get("post_now", True)))
        except Exception as pe:  # noqa: BLE001
            print(f"[leviathon] auto-upload queue failed: {pe}", flush=True)


def run_video_job(job: dict):
    """Execute Layers 1 (Story) -> 2 (Voice) -> 3 (Visuals/3D) -> 4 (Thumbnail) -> 5 (SEO & Upload)."""
    d = Path(job["dir"])
    (d / "clips").mkdir(parents=True, exist_ok=True)
    o = job["options"]
    topic = str(o.get("topic") or "").strip()
    aspect = str(o.get("aspect") or "9:16")
    dur = int(o.get("duration") or 60)
    scenes_n = int(o.get("scenes") or 6)
    lang = str(o.get("lang") or "en")
    voice_id = str(o.get("voice") or "")
    voice_style = str(o.get("voice_style") or "")
    tts_provider = str(o.get("tts_provider") or "")
    visual_engine = str(o.get("visual_engine") or "auto")
    visual_style = str(o.get("visual_style") or "3d_animation")
    chosen_hook = str(o.get("chosen_hook") or "")
    ai_model = str(o.get("ai_model") or "").strip()
    use_vo = bool(o.get("voiceover", True))
    layers_meta = job.get("layers") or _init_layers()

    def _set(**kw):
        job["layers"] = layers_meta
        job.update(kw)
        studio_jobs.save(job)

    try:
        # ── Layer 1: Story & Viral Hooks ───────────────────────────────────────
        layers_meta["story"]["status"] = "running"
        _set(status="running", started_at=time.time(), stage="Layer 1 · Writing Story & Hooks", progress=0.05)
        script = o.get("script")
        if script:
            script = {**script, "lang": lang, "aspect": aspect}
            model, tokens = None, 0
            layers_meta["story"].update(status="done", model="custom-script", provider="edited")
        else:
            script, model, tokens = story.generate_storyboard(
                topic, dur, scenes_n, lang, aspect=aspect,
                chosen_hook=chosen_hook, visual_style=visual_style,
                model_override=ai_model, video_skill=str(o.get("video_skill") or ""),
                notes=str(o.get("notes") or ""),
            )
            layers_meta["story"].update(status="done", model=model or "", provider=script.get("provider", ""))
        _set(ai={"model": model, "tokens": tokens, "note": ""}, script=script,
             title=script.get("title") or topic, description=script.get("description", ""), progress=0.14)

        script_scenes = script.get("scenes") or []

        # ── Layer 2: Expressive Voiceover + Word Alignment ─────────────────────
        layers_meta["voice"]["status"] = "running"
        _set(stage="Layer 2 · Synthesizing Expressive Voiceover", progress=0.18)
        vo_res = voice.synthesize(
            script_scenes,
            d,
            lang=lang,
            voice=voice_id,
            tts_provider=tts_provider,
            voice_style=voice_style,
            enabled=use_vo,
            custom_voice=str(o.get("custom_voice") or "").strip(),
            cast_voices=o.get("cast_voices") or {},
            on_progress=lambda f: _set(stage="Layer 2 · Synthesizing Expressive Voiceover", progress=0.18 + 0.22 * f),
        )
        voiceovers = vo_res["voiceovers"]
        words = vo_res["words"]
        total_dur = vo_res["duration"]
        (d / "words.json").write_text(json.dumps(words), encoding="utf-8")
        layers_meta["voice"].update(status="done", engine=vo_res["engine"], model=vo_res["model"], voice_style=vo_res.get("voice_style", ""))

        # ── Layer 3: 2D Skill Studio / AI Visuals + Caption Assembly ─────────────
        layers_meta["visuals"]["status"] = "running"
        _set(stage="Layer 3 · Generating Visuals & Animation", progress=0.42)
        vis_res = visuals.generate_assets(
            script_scenes,
            d,
            aspect=aspect,
            engine=visual_engine,
            style_preset=visual_style,
            voiceovers=voiceovers,
            video_skill=str(o.get("video_skill") or ""),
            story_seed=topic or (script.get("title") or "") or job["id"],
            script=script,
            words=words,
            master_wav=str(vo_res.get("master_wav") or ""),
            model_override=ai_model,
            on_progress=lambda f: _set(stage="Layer 3 · Generating Visuals & Animation", progress=0.42 + 0.34 * f),
        )
        assets = vis_res["assets"]
        layers_meta["visuals"].update(engine=vis_res["engine"], model=vis_res["model"], style_preset=vis_res["style_preset"])

        out = d / "clips" / "final.mp4"
        hook_txt = (str(o.get("hook_text") or "").strip() or chosen_hook or (script.get("title") or topic)) if o.get("hook_banner", True) else ""
        if vis_res.get("final_mp4") and Path(vis_res["final_mp4"]).is_file():
            # Direct-final engines (e.g., remotion_3d) already output muxed final.mp4; do NOT overwrite via assemble_short()
            _set(stage="Layer 3 · Final 3D Render Complete", progress=0.84)
        else:
            _set(stage="Layer 3 · Rendering Video & Captions", progress=0.78)
            visuals.render_video(
                assets, voiceovers, words, out,
                style=str(o.get("style", "bounce")),
                hook=hook_txt, duration=total_dur, aspect=aspect, captions=bool(o.get("captions", True)),
                sfx_preset=str(o.get("sfx_preset") or "cinematic_sfx"),
            )
        layers_meta["visuals"]["status"] = "done"

        _finish_layers_4_and_5(job, script, script_scenes, voiceovers, total_dur, hook_txt, _set)
    except Exception as e:  # noqa: BLE001
        (d / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        _set(status="error", error=safe.friendly(e), stage="Failed")


def recover_interrupted_jobs():
    """On server start, rescue Leviathon jobs interrupted mid-run (finish Layers 4-5 if MP4 exists)."""
    for job in studio_jobs.all_jobs():
        if job.get("kind") != "leviathon":
            continue
        layers = job.get("layers") or {}
        mid_tail = layers.get("thumbnail", {}).get("status") == "running" or layers.get("publish", {}).get("status") == "running"
        interrupted = job.get("status") in ("running", "queued") or (job.get("status") == "error" and mid_tail)
        if not interrupted:
            continue
        d = Path(job["dir"])
        mp4 = d / "clips" / "final.mp4"
        with ctx.as_user(job.get("user") or "u_local"):
            def _set(**kw):
                job.update(kw)
                studio_jobs.save(job)
            if mp4.is_file() and mp4.stat().st_size > 10000:
                try:
                    from studio import media
                    script = job.get("script") or {"title": job.get("title") or "AI Video", "scenes": []}
                    scenes = script.get("scenes") or []
                    o = job.get("options") or {}
                    dur = float(media.probe(mp4).get("duration") or o.get("duration") or 30)
                    hook_txt = str(o.get("hook_text") or "").strip() or str(o.get("chosen_hook") or "").strip() or (script.get("title") or "")
                    _finish_layers_4_and_5(job, script, scenes, [{"duration": s.get("duration", 5)} for s in scenes], dur, hook_txt, _set)
                    print(f"[leviathon] recovered job {job['id']} -> done", flush=True)
                    continue
                except Exception as e:  # noqa: BLE001
                    _set(status="error", error=safe.friendly(e), stage="Failed")
            else:
                _set(status="error", error="Server restarted before rendering completed — please retry.", stage="Interrupted")
