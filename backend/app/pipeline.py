"""Leviathon Studio v2: Clean 5-Layer Orchestrator."""
from __future__ import annotations

import traceback
from pathlib import Path
from typing import Any

from .core.jobs import job_store
from .engines.remotion_3d import renderer as remotion_renderer
from .layers import publish, story, voice


def create_and_queue_job(options: dict[str, Any]) -> dict[str, Any]:
    job = job_store.create(options)
    job_store.submit(lambda: run_pipeline(job))
    return job


def run_pipeline(job: dict[str, Any]) -> None:
    jdir = Path(job["dir"])
    o = job["options"]
    skill_ids: list[str] = list(o.get("skill_ids") or ["cartoon_3d_short"])
    lang = str(o.get("lang") or "hinglish")
    aspect = str(o.get("aspect") or "9:16")
    render_mode = str(o.get("render_mode") or "auto")

    def _update(**kw):
        job.update(kw)
        job_store.save(job)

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
            on_progress=lambda f: _update(progress=0.28 + 0.18 * f),
        )
        job["layers"]["voice"].update(status="done", engine=vo["engine"], duration=vo["duration"])
        _update(progress=0.46)

        # Layer 3: Visuals / Remotion 3D (Local or Google Colab T4 GPU)
        job["layers"]["visuals"]["status"] = "running"
        _update(stage=f"Layer 3 · Directing & Rendering 3D ({render_mode})", progress=0.50)
        vis = remotion_renderer.render_episode(
            script=script,
            words=vo["words"],
            voiceovers=vo["voiceovers"],
            job_dir=jdir,
            aspect=aspect,
            skill_ids=skill_ids,
            render_mode=render_mode,
            master_wav=vo["master_wav"],
            on_progress=lambda f: _update(progress=0.50 + 0.36 * f),
            on_stage=lambda s: _update(stage=f"Layer 3 - {s}"),
        )
        job["layers"]["visuals"].update(
            status="done",
            engine=vis["engine"],
            render_mode=vis["render_mode"],
        )
        _update(blueprint=vis["blueprint"], progress=0.88)

        # Layer 4: Thumbnail placeholder hook (extensible)
        job["layers"]["thumbnail"].update(status="done", engine="frame-extract")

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
