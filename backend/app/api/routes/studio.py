"""Studio & Jobs API routes: hooks, storyboards, 5-layer jobs, video streaming."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ...core.jobs import job_store
from ...layers import story
from ...pipeline import create_and_queue_job

router = APIRouter(prefix="/api", tags=["studio"])


class HooksRequest(BaseModel):
    topic: str
    lang: str = "hinglish"
    aspect: str = "9:16"
    skill_ids: list[str] = Field(default_factory=lambda: ["cartoon_3d_short"])
    count: int = 8
    notes: str = ""


class StoryboardRequest(BaseModel):
    topic: str
    duration: int = 60
    scenes: int = 8
    lang: str = "hinglish"
    aspect: str = "9:16"
    chosen_hook: str = ""
    skill_ids: list[str] = Field(default_factory=lambda: ["cartoon_3d_short"])
    cast: list[dict[str, Any]] | None = None
    notes: str = ""


class CreateJobRequest(BaseModel):
    topic: str
    duration: int = 60
    scenes: int = 8
    lang: str = "hinglish"
    aspect: str = "9:16"
    chosen_hook: str = ""
    skill_ids: list[str] = Field(default_factory=lambda: ["cartoon_3d_short", "ig_reel", "youtube_publishing"])
    render_mode: str = "auto"  # auto | local | colab
    cast: list[dict[str, Any]] | None = None
    cast_voices: dict[str, str] | None = None
    script: dict[str, Any] | None = None
    notes: str = ""


@router.post("/hooks")
def api_hooks(req: HooksRequest):
    if not req.topic.strip():
        raise HTTPException(400, "Topic is required.")
    return story.generate_hooks(
        topic=req.topic, lang=req.lang, aspect=req.aspect,
        skill_ids=req.skill_ids, count=req.count, notes=req.notes,
    )


@router.post("/script")
def api_script(req: StoryboardRequest):
    if not req.topic.strip():
        raise HTTPException(400, "Topic is required.")
    sb, model, prov, tokens = story.generate_storyboard(
        topic=req.topic, duration=req.duration, scenes=req.scenes,
        lang=req.lang, aspect=req.aspect, chosen_hook=req.chosen_hook,
        skill_ids=req.skill_ids, cast=req.cast, notes=req.notes,
    )
    return {"script": sb, "model": model, "provider": prov, "tokens": tokens}


@router.post("/jobs")
def api_create_job(req: CreateJobRequest):
    if not req.topic.strip() and not req.script:
        raise HTTPException(400, "Provide a topic or a pre-generated script.")
    job = create_and_queue_job(req.model_dump())
    return {"ok": True, "job": job}


@router.get("/jobs")
def api_list_jobs():
    return {"jobs": job_store.list_all()}


@router.get("/jobs/{job_id}")
def api_get_job(job_id: str):
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    return job


@router.get("/jobs/{job_id}/video")
def api_job_video(job_id: str):
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    mp4 = Path(job["dir"]) / "clips" / "final.mp4"
    if not mp4.is_file():
        raise HTTPException(404, "Video not rendered yet.")
    return FileResponse(mp4, media_type="video/mp4", filename=f"leviathon-{job_id}.mp4")
