"""Leviathon Studio v2.1: Clean 5-Layer Orchestrator + fast Layer-3-only re-renders."""
from __future__ import annotations

import json
import shutil
import traceback
from pathlib import Path
from typing import Any

from .core.config import ACTIVE_CHANNEL_CTX, DEFAULT_CHANNEL
from .core.jobs import CHUPCHAAP_2D_MODE, job_store, job_visual_render_mode
from .core.media import probe
from .engines.chupchaap_2d import blueprint as chupchaap_blueprint
from .engines.chupchaap_2d import renderer as chupchaap_renderer
from .engines.remotion_3d import director, qa
from .engines.remotion_3d import renderer as remotion_renderer
from .engines.remotion_3d.schema import lint_and_repair_storyboard, normalize_episode_aspect_ratio, validate_blueprint
from .layers import publish, story, thumbnail as thumbnail_layer, voice


def _enforce_max_scene_duration(script: dict[str, Any], max_sec: float = 10.0) -> dict[str, Any]:
    """Sentence-safe scene splitter (v2): word-based durations, never mid-sentence.

    A scene is only split when it exceeds 10.0s (``words / 2.6``) or 28 words,
    and then only at full sentence boundaries (``।``, ``?``, ``!``, ``.``) —
    never on commas/dashes or mid-sentence, and never leaving a fragment
    under 4 words. Single over-long sentences are kept whole. Whitespace word
    count (not raw character count) drives the estimate so Devanagari
    combining marks do not inflate durations.
    """
    threshold = max(10.0, float(max_sec or 10.0))
    scenes = list(script.get("scenes") or [])
    if not scenes:
        return script
    cleaned: list[dict[str, Any]] = []
    for raw in scenes:
        sc = dict(raw)
        text_key = "dialogue" if sc.get("dialogue") is not None else ("narration" if sc.get("narration") is not None else ("voiceover" if sc.get("voiceover") is not None else "dialogue"))
        for txt_k in ("dialogue", "narration"):
            if sc.get(txt_k):
                sc[txt_k] = str(sc[txt_k]).replace(" — ", ", ").replace("—", ", ")
        text = str(sc.get(text_key) or "").strip()
        words_list = text.split()
        est_dur = len(words_list) / 2.6 if words_list else float(sc.get("duration") or 0.0)
        if est_dur <= threshold and len(words_list) <= 28:
            if words_list and not sc.get("duration"):
                sc["duration"] = story.estimate_duration_sec(len(words_list))
            cleaned.append(sc)
            continue
        parts = story.split_text_into_beats(text) if text else [text]
        for part_text in parts:
            if not str(part_text).strip():
                continue
            sub = dict(sc)
            for key in ("dialogue", "narration", "voiceover"):
                if sub.get(key) is not None:
                    sub[key] = part_text
            sub["duration"] = story.estimate_duration_sec(len(str(part_text).split()))
            cleaned.append(sub)
    for idx, sc in enumerate(cleaned, start=1):
        sc["scene_number"] = idx
    out = dict(script)
    out["scenes"] = cleaned
    return out

# Layer 3 alone occupies most of the wall clock, so its slice of the progress bar is wide.
LAYER3_START = 0.50
LAYER3_SPAN = 0.36


def create_and_queue_job(options: dict[str, Any]) -> dict[str, Any]:
    job = job_store.create(options)
    job_store.submit(lambda: run_pipeline(job))
    return job


def _stage_writer(job: dict[str, Any]):
    def update(**kw: Any) -> None:
        job.update(kw)
        job_store.save(job)

    return update


def run_pipeline(job: dict[str, Any]) -> None:
    jdir = Path(job["dir"])
    o = job["options"]
    channel_id = str(job.get("channel_id") or o.get("channel_id") or DEFAULT_CHANNEL)
    token = ACTIVE_CHANNEL_CTX.set(channel_id)
    skill_ids: list[str] = list(o.get("skill_ids") or ["cartoon_3d_short"])
    lang = str(o.get("lang") or "hinglish")
    aspect = normalize_episode_aspect_ratio(o.get("aspect_ratio") or o.get("aspect"))
    render_mode = str(o.get("render_mode") or "auto")
    quality = str(o.get("quality") or "hd").lower()
    if quality not in ("draft", "hd"):
        quality = "hd"

    _update = _stage_writer(job)

    try:
        # Layer 1: Story & Viral Hooks
        job["layers"]["story"]["status"] = "running"
        job["layers"]["story"]["skills"] = skill_ids
        _update(status="running", stage="Layer 1 · Writing Script with Active Skills", progress=0.08)

        # A draft job from the Studio stepper already carries the hand-edited storyboard: never
        # overwrite it with a fresh LLM script when the user clicks "Run All 5 Layers".
        existing_script = job.get("script") if isinstance(job.get("script"), dict) else o.get("script")
        if isinstance(existing_script, dict) and existing_script.get("scenes"):
            script = existing_script
            job["layers"]["story"].update(status="done", model="custom-script")
        else:
            script, model, prov, _ = story.generate_storyboard(
                topic=str(o.get("topic") or ""),
                duration=int(o.get("duration") or 60),
                scenes=int(o.get("scenes") or 8),
                lang=lang,
                aspect=aspect,
                chosen_hook=str(o.get("chosen_hook") or ""),
                skill_ids=skill_ids,
                cast=o.get("cast"),
                notes=str(o.get("notes") or ""),
                channel_id=channel_id,
                script_style=o.get("script_style"),
                cta_template=o.get("cta_template"),
            )
            job["layers"]["story"].update(status="done", model=f"{prov}/{model}")
        if o.get("enforce_7s", True):
            script = _enforce_max_scene_duration(script, max_sec=10.0)
            script = lint_and_repair_storyboard(script)
        job["script"] = script
        (jdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
        _update(script=script, title=script.get("title") or job["title"], progress=0.22)

        # Layer 2: Expressive Multi-Cast Voiceover + Word Timing
        job["layers"]["voice"]["status"] = "running"
        _update(stage="Layer 2 · Synthesizing Cast Voiceover", progress=0.28)
        vo = voice.synthesize(
            scenes=script.get("scenes") or [],
            job_dir=jdir,
            lang=lang,
            cast_voices=o.get("cast_voices"),
            tts_engine=str(o.get("tts_engine") or "auto"),
            on_progress=lambda f: _update(progress=0.28 + 0.18 * f),
            channel_id=channel_id,
            bgm_path=str(o.get("bgm_path") or "") or None,
        )
        jid = job["id"]
        for item in vo.get("voiceovers") or []:
            fname = Path(str(item.get("path") or "")).name
            if fname:
                item["audio_url"] = f"/api/jobs/{jid}/assets/{fname}"
        job["voiceovers"] = vo.get("voiceovers") or []
        job["bgm_mix_wav"] = vo.get("bgm_mix_wav") or ""
        job["layers"]["voice"].update(status="done", engine=vo["engine"], duration=vo["duration"])
        _update(progress=0.46)

        # Layer 3: Visuals / Remotion 3D (Draft 0.5x or Final HD 1.0x)
        job["layers"]["visuals"]["status"] = "running"
        job["layers"]["visuals"]["quality"] = quality
        vrm = job_visual_render_mode(job)
        _update(
            stage=f"Layer 3 · Directing & Rendering 3D ({quality.upper()}, {render_mode})",
            progress=LAYER3_START,
        )
        if vrm == CHUPCHAAP_2D_MODE:
            # ChupChaap 2D fast-beat engine: beat blueprint + SFX bed + fast-CPU render.
            caption_style = chupchaap_blueprint.normalize_caption_style(o.get("caption_style"))
            o["caption_style"] = caption_style
            master_wav = str(vo.get("master_wav") or "")
            existing = job.get("blueprint") if isinstance(job.get("blueprint"), dict) else {}
            if existing.get("schema_version") == "chupchaap_2d/v1":
                blueprint = existing
            elif (jdir / chupchaap_renderer.CHUPCHAAP_EPISODE_FILE).is_file():
                blueprint = json.loads(
                    (jdir / chupchaap_renderer.CHUPCHAAP_EPISODE_FILE).read_text(encoding="utf-8")
                )
            else:
                voice_dur = float(probe(master_wav).get("duration") or 0.0) if master_wav and Path(master_wav).is_file() else 0.0
                blueprint = chupchaap_blueprint.build_chupchaap_blueprint(
                    script=script,
                    words=vo["words"],
                    total_duration=voice_dur,
                    job_dir=jdir,
                    aspect=aspect,
                    fps=30,
                    episode_id=job["id"],
                    channel=channel_id,
                    law_title=chupchaap_blueprint.derive_law_title(str(o.get("topic") or script.get("title") or "")),
                    title=str(script.get("title") or job.get("title") or ""),
                    caption_style=caption_style,
                )
            bp_errors = chupchaap_blueprint.validate_chupchaap_blueprint(blueprint)
            if bp_errors:
                raise RuntimeError("Invalid chupchaap_2d/v1 blueprint:\n- " + "\n- ".join(bp_errors[:12]))
            _update(stage=f"Layer 3 · Rendering ChupChaap 2D ({quality.upper()}, {render_mode})")
            vis = chupchaap_renderer.render_chupchaap_episode(
                blueprint=blueprint,
                words=vo["words"],
                job_dir=jdir,
                master_wav=master_wav,
                render_mode=render_mode,
                quality=quality,
                caption_style=caption_style,
                on_progress=lambda f: _update(progress=LAYER3_START + LAYER3_SPAN * f),
                on_stage=lambda s: _update(stage=f"Layer 3 - {s}"),
                strict_gpu=o.get("strict_gpu"),
            )
        else:
            vis = remotion_renderer.render_episode(
                script=script,
                words=vo["words"],
                voiceovers=vo["voiceovers"],
                job_dir=jdir,
                aspect=aspect,
                skill_ids=skill_ids,
                render_mode=render_mode,
                quality=quality,
                master_wav=vo["master_wav"],
                on_progress=lambda f: _update(progress=LAYER3_START + LAYER3_SPAN * f),
                on_stage=lambda s: _update(stage=f"Layer 3 - {s}"),
                caption_config=o.get("caption_config") or None,
                snap_to_beat=bool(o.get("snap_to_beat", False)),
                add_sfx=bool(o.get("procedural_sfx", True)),
                bgm_path=str(o.get("bgm_path") or ""),
                strict_gpu=o.get("strict_gpu"),
                aspect_ratio=aspect,
                visual_render_mode=vrm,
            )
        final_mp4 = Path(vis["final_mp4"])
        qa_report = qa.check_rendered_animation(
            final_mp4, vis["blueprint"], voice_wav=_qa_voice_wav(jdir, str(vo.get("master_wav") or "")),
        )
        job["layers"]["visuals"].update(
            status="done",
            engine=vis["engine"],
            render_mode=vis["render_mode"],
            visual_render_mode=vis.get("visual_render_mode") or job_visual_render_mode(job),
            scale=vis.get("scale"),
            qa=qa_report,
        )
        _update(blueprint=vis["blueprint"], qa=qa_report, progress=0.88)

        # Layer 4: Thumbnail (frame extract + bold High-CTR headline burned in with Pillow)
        _update(stage="Layer 4 · Cooking Thumbnail", progress=0.90)
        thumb_path = jdir / "clips" / "thumbnail.jpg"
        try:
            tg = thumbnail_layer.render_thumbnail(
                video=final_mp4,
                out_jpg=thumb_path,
                text=str(script.get("thumbnail_text") or str(o.get("topic") or "") or ""),
                at_sec=1.0,
                width=1080,
            )
            shutil.copy2(thumb_path, jdir / "clips" / "final.jpg")
            job["layers"]["thumbnail"].update(status="done", engine="pillow-headline", duration=tg.get("height") or 0)
            _update(thumbnail_url=f"/api/jobs/{job['id']}/thumbnail", progress=0.92)
        except Exception:
            # Fall back to a plain frame extract so Layer 5 still has something to show.
            thumb_path = jdir / "thumbnail.jpg"
            from .core.media import extract_frame

            extract_frame(final_mp4, thumb_path, at_sec=1.0)
            job["layers"]["thumbnail"].update(status="done", engine="frame-extract")
            _update(thumbnail_url=f"/api/jobs/{job['id']}/thumbnail" if thumb_path.is_file() else "", progress=0.92)

        # Layer 5: YouTube + Instagram Publish Pack
        if o.get("auto_seo") is False:
            job["layers"]["publish"].update(status="skipped", model="disabled")
            _update(status="done", stage="Ready", progress=1.0, error=None)
        else:
            job["layers"]["publish"]["status"] = "running"
            _update(stage="Layer 5 · Generating YouTube & Instagram Publish Pack", progress=0.94)
            pub = publish.optimize_publish_pack(
                topic=str(o.get("topic") or ""),
                script=script,
                lang=lang,
                skill_ids=skill_ids,
            )
            job["layers"]["publish"].update(status="done", model=pub["model"])
            _update(status="done", stage="Ready", progress=1.0, seo=pub["pack"], error=None)

    except Exception as e:
        (jdir / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        _update(status="error", stage="Failed", error=str(e))
    finally:
        ACTIVE_CHANNEL_CTX.reset(token)


# --------------------------------------------------------------------------------------------
# Layer-3-only re-renders (Draft->HD upgrade, caption/FX restyle, AI edit patches)
# --------------------------------------------------------------------------------------------


def _job_dir(job: dict[str, Any]) -> Path:
    return Path(job["dir"])


def _qa_voice_wav(job_dir: Path, master_wav: str = "") -> Path | None:
    """Narration track the MP4 must not be shorter than (drives the QA duration guard)."""
    if master_wav and Path(master_wav).is_file():
        return Path(master_wav)
    return remotion_renderer.voice_master_path(Path(job_dir))


def _rerender_worker(job: dict[str, Any], quality: str, label: str) -> None:
    jdir = _job_dir(job)
    _update = _stage_writer(job)
    o = job["options"]
    try:
        job["layers"]["visuals"]["status"] = "running"
        job["layers"]["visuals"]["quality"] = quality
        _update(status="running", stage=f"{label} · Rendering 3D ({quality.upper()})", progress=LAYER3_START, error=None)
        # Re-probe voice_master.wav before every Layer-3-only pass (Draft->HD, restyle, AI edit) so a
        # stale short total_frames baked into episode.json/remotion_props.json can never survive.
        reprobe = remotion_renderer.reprobe_episode_audio(jdir)
        if reprobe.get("changed"):
            _update(
                stage=f"{label} · Re-synced timeline to {float(reprobe.get('voice_duration') or 0.0):.1f}s voiceover",
            )
        vis = remotion_renderer.render_from_props(
            job_dir=jdir,
            quality=quality,
            render_mode=str(o.get("render_mode") or "auto"),
            on_progress=lambda f: _update(progress=LAYER3_START + 0.46 * f),
            on_stage=lambda s: _update(stage=f"{label} - {s}"),
            strict_gpu=o.get("strict_gpu"),
            visual_render_mode=job_visual_render_mode(job),
        )
        qa_report = qa.check_rendered_animation(
            Path(vis["final_mp4"]), vis["blueprint"], voice_wav=_qa_voice_wav(jdir),
        )
        job["layers"]["visuals"].update(
            status="done",
            render_mode=vis["render_mode"],
            visual_render_mode=vis.get("visual_render_mode") or job_visual_render_mode(job),
            scale=vis.get("scale"),
            qa=qa_report,
        )
        _update(blueprint=vis["blueprint"], qa=qa_report, progress=1.0, status="done", stage="Ready", error=None)
    except Exception as e:
        (jdir / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        job["layers"]["visuals"]["status"] = "error"
        _update(status="error", stage="Failed", error=str(e))


def _guard_idle(job: dict[str, Any]) -> None:
    if job.get("status") in ("queued", "running"):
        raise RuntimeError("This job is already working. Wait for it to finish before re-rendering.")


def rerender_layer3(job_id: str, quality: str = "", label: str = "Re-render") -> dict[str, Any]:
    """Re-render Layer 3 from the saved props (keeps Layer 1 script and Layer 2 voiceover)."""
    job = job_store.get(job_id)
    if not job:
        raise KeyError("Job not found.")
    _guard_idle(job)
    jdir = _job_dir(job)
    if not (jdir / "remotion_props.json").is_file():
        raise RuntimeError("This job has no remotion_props.json yet, so there is nothing to re-render.")

    q = (quality or str(job["options"].get("quality") or "hd")).lower()
    if q not in ("draft", "hd"):
        q = "hd"
    job_store.submit(lambda: _rerender_worker(job, q, label))
    return {"ok": True, "job_id": job_id, "quality": q, "status": "running", "label": label}


def restyle_job(
    job_id: str,
    caption_config: dict[str, Any] | None = None,
    fx_config: dict[str, Any] | None = None,
    quality: str = "",
) -> dict[str, Any]:
    """Patch captionConfig / fxConfig in remotion_props.json and re-render Layer 3."""
    job = job_store.get(job_id)
    if not job:
        raise KeyError("Job not found.")
    _guard_idle(job)
    props_file = _job_dir(job) / "remotion_props.json"
    if not props_file.is_file():
        raise RuntimeError("This job has no remotion_props.json yet.")

    props = json.loads(props_file.read_text(encoding="utf-8"))
    if caption_config is not None:
        props["captionConfig"] = {**(props.get("captionConfig") or {}), **caption_config}
    if fx_config is not None:
        props["fxConfig"] = {**(props.get("fxConfig") or {}), **fx_config}
    props_file.write_text(json.dumps(props, indent=2), encoding="utf-8")

    res = rerender_layer3(job_id, quality=quality, label="Restyle")
    res["captionConfig"] = props.get("captionConfig") or {}
    res["fxConfig"] = props.get("fxConfig") or {}
    return res


def apply_ai_edits(
    job_id: str,
    annotations: list[dict[str, Any]],
    notes: str = "",
    quality: str = "",
) -> dict[str, Any]:
    """Patch only the pinned shots via the Director LLM, then re-render Layer 3."""
    job = job_store.get(job_id)
    if not job:
        raise KeyError("Job not found.")
    _guard_idle(job)
    jdir = _job_dir(job)
    props_file = jdir / "remotion_props.json"
    episode_file = jdir / "episode.json"
    if not props_file.is_file() or not episode_file.is_file():
        raise RuntimeError("This job has no episode.json/remotion_props.json yet.")

    props = json.loads(props_file.read_text(encoding="utf-8"))
    blueprint = json.loads(episode_file.read_text(encoding="utf-8"))
    words = props.get("words") or []

    patched = director.patch_blueprint(blueprint, annotations, words=words, notes=notes)
    episode_file.write_text(json.dumps(patched, indent=2), encoding="utf-8")
    props["blueprint"] = patched
    props_file.write_text(json.dumps(props, indent=2), encoding="utf-8")

    changes = [
        {
            "shot_id": s.get("id"),
            "camera_preset": s.get("camera_preset"),
            "actors": [
                {"cast_id": a.get("cast_id"), "anchor": a.get("anchor"), "expression": a.get("expression")}
                for a in (s.get("actors") or [])
            ],
        }
        for s in (patched.get("shots") or [])
    ]
    res = rerender_layer3(job_id, quality=quality, label="AI Edit")
    res["patched_shots"] = changes
    res["meta"] = patched.get("_meta") or {}
    return res
