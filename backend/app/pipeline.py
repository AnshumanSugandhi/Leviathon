"""Leviathon Studio v2.1: Clean 5-Layer Orchestrator + fast Layer-3-only re-renders."""
from __future__ import annotations

import json
import traceback
from pathlib import Path
from typing import Any

from .core.jobs import job_store
from .engines.remotion_3d import director
from .engines.remotion_3d import renderer as remotion_renderer
from .layers import publish, story, voice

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
    skill_ids: list[str] = list(o.get("skill_ids") or ["cartoon_3d_short"])
    lang = str(o.get("lang") or "hinglish")
    aspect = str(o.get("aspect") or "9:16")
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

        if o.get("script"):
            script = o["script"]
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
            )
            job["layers"]["story"].update(status="done", model=f"{prov}/{model}")
        _update(script=script, title=script.get("title") or job["title"], progress=0.22)

        # Layer 2: Expressive Multi-Cast Voiceover + Word Timing
        job["layers"]["voice"]["status"] = "running"
        _update(stage="Layer 2 · Synthesizing Cast Voiceover", progress=0.28)
        vo = voice.synthesize(
            scenes=script.get("scenes") or [],
            job_dir=jdir,
            lang=lang,
            cast_voices=o.get("cast_voices"),
            speaker_map=o.get("speaker_map"),
            on_progress=lambda f: _update(progress=0.28 + 0.18 * f),
        )
        job["layers"]["voice"].update(status="done", engine=vo["engine"], duration=vo["duration"])
        _update(progress=0.46)

        # Layer 3: Visuals / Remotion 3D (Draft 0.5x or Final HD 1.0x)
        job["layers"]["visuals"]["status"] = "running"
        job["layers"]["visuals"]["quality"] = quality
        _update(
            stage=f"Layer 3 · Directing & Rendering 3D ({quality.upper()}, {render_mode})",
            progress=LAYER3_START,
        )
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
        )
        job["layers"]["visuals"].update(
            status="done",
            engine=vis["engine"],
            render_mode=vis["render_mode"],
            scale=vis.get("scale"),
        )
        _update(blueprint=vis["blueprint"], progress=0.88)

        # Layer 4: Thumbnail (frame extract from the rendered MP4)
        _update(stage="Layer 4 · Extracting Thumbnail", progress=0.90)
        thumb = Path(vis["final_mp4"]).parent.parent / "thumbnail.jpg"
        from .core.media import extract_frame

        extract_frame(Path(vis["final_mp4"]), thumb, at_sec=1.0)
        job["layers"]["thumbnail"].update(status="done" if thumb.is_file() else "pending", engine="frame-extract")

        # Layer 5: YouTube + Instagram Publish Pack
        job["layers"]["publish"]["status"] = "running"
        _update(stage="Layer 5 · Generating YouTube & Instagram Publish Pack", progress=0.92)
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


# --------------------------------------------------------------------------------------------
# Layer-3-only re-renders (Draft->HD upgrade, caption/FX restyle, AI edit patches)
# --------------------------------------------------------------------------------------------


def _job_dir(job: dict[str, Any]) -> Path:
    return Path(job["dir"])


def _rerender_worker(job: dict[str, Any], quality: str, label: str) -> None:
    jdir = _job_dir(job)
    _update = _stage_writer(job)
    o = job["options"]
    try:
        job["layers"]["visuals"]["status"] = "running"
        job["layers"]["visuals"]["quality"] = quality
        _update(status="running", stage=f"{label} · Rendering 3D ({quality.upper()})", progress=LAYER3_START, error=None)
        vis = remotion_renderer.render_from_props(
            job_dir=jdir,
            quality=quality,
            render_mode=str(o.get("render_mode") or "auto"),
            on_progress=lambda f: _update(progress=LAYER3_START + 0.46 * f),
            on_stage=lambda s: _update(stage=f"{label} - {s}"),
        )
        job["layers"]["visuals"].update(status="done", render_mode=vis["render_mode"], scale=vis.get("scale"))
        _update(blueprint=vis["blueprint"], progress=1.0, status="done", stage="Ready", error=None)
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
