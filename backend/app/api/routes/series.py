"""API routes for Autonomous Series Pipeline & Hard Human Review Gate."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Any

from ...services import series_pipeline

router = APIRouter(prefix="/api/series", tags=["series"])


class SeriesConfigUpdate(BaseModel):
    series_name: str | None = None
    theme_prompt: str | None = None
    script_style: str | None = None
    cta_template: str | None = None
    default_cast: list[str] | None = None
    preferred_time_ist: str | None = None
    daily_cap: int | None = None
    quality: str | None = None
    render_mode: str | None = None


class GenerateScriptsRequest(BaseModel):
    count: int = 3
    theme_override: str = ""
    script_style: str | None = None
    cta_template: str | None = None


class UploadScriptsRequest(BaseModel):
    scripts: list[dict[str, Any] | str]
    queue_immediately: bool = True


class RunQueueRequest(BaseModel):
    episode_ids: list[str] | None = None
    quality: str = ""
    render_mode: str = ""


class ApproveEpisodeRequest(BaseModel):
    platforms: list[str] | None = None
    preferred_time_ist: str | None = None
    use_native_schedule: bool = True


class RejectEpisodeRequest(BaseModel):
    note: str = ""
    requeue: bool = False


@router.get("/{channel_id}")
def api_get_series(channel_id: str):
    return series_pipeline.get_series(channel_id)


@router.put("/{channel_id}")
def api_update_series(channel_id: str, req: SeriesConfigUpdate):
    return series_pipeline.update_series_config(channel_id, req.model_dump(exclude_none=True))


@router.post("/{channel_id}/generate-scripts")
def api_generate_scripts(channel_id: str, req: GenerateScriptsRequest):
    try:
        return series_pipeline.generate_next_scripts(
            channel_id=channel_id,
            count=req.count,
            theme_override=req.theme_override,
            script_style=req.script_style,
            cta_template=req.cta_template,
        )
    except Exception as exc:
        raise HTTPException(400, str(exc))


@router.post("/{channel_id}/upload-scripts")
def api_upload_scripts(channel_id: str, req: UploadScriptsRequest):
    try:
        return series_pipeline.upload_scripts_batch(
            channel_id=channel_id,
            scripts=req.scripts,
            queue_immediately=req.queue_immediately,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/{channel_id}/run-queue")
def api_run_queue(channel_id: str, req: RunQueueRequest):
    try:
        return series_pipeline.run_series_queue(
            channel_id=channel_id,
            episode_ids=req.episode_ids,
            quality=req.quality,
            render_mode=req.render_mode,
        )
    except Exception as exc:
        raise HTTPException(400, str(exc))


@router.post("/{channel_id}/episodes/{episode_id}/approve")
def api_approve_episode(channel_id: str, episode_id: str, req: ApproveEpisodeRequest):
    try:
        return series_pipeline.approve_episode(
            channel_id=channel_id,
            episode_id=episode_id,
            platforms=req.platforms,
            preferred_time_ist=req.preferred_time_ist,
            use_native_schedule=req.use_native_schedule,
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc))
    except RuntimeError as exc:
        raise HTTPException(400, str(exc))


@router.post("/{channel_id}/episodes/{episode_id}/reject")
def api_reject_episode(channel_id: str, episode_id: str, req: RejectEpisodeRequest):
    try:
        return series_pipeline.reject_episode(
            channel_id=channel_id,
            episode_id=episode_id,
            note=req.note,
            requeue=req.requeue,
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc))
