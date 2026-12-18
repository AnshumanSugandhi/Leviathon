"""Local Instagram Reels publishing and scheduling endpoints."""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ...services import instagram_scheduler
from ...core.config import (
    get_channel_presets,
    ig_credential_env_keys,
    ig_missing_env_vars,
    normalize_ig_channel_key,
    resolve_ig_credentials,
)

router = APIRouter(prefix="/api/instagram", tags=["instagram"])


class InstagramPublishRequest(BaseModel):
    job_id: str
    caption: str = ""
    channel_id: str | None = None


class InstagramScheduleRequest(InstagramPublishRequest):
    scheduled_at: str


@router.get("/queue")
def api_instagram_queue(channel_id: str = ""):
    return {"items": instagram_scheduler.list_posts(channel_id=channel_id)}


@router.get("/config-status")
def api_instagram_config_status(channel_id: str = ""):
    """Report per-channel Instagram config readiness without exposing secrets."""
    cid = normalize_ig_channel_key(str(channel_id or "").strip()) or "chupchaap"
    presets = get_channel_presets()
    if cid not in presets:
        raise HTTPException(404, f"Unknown Instagram channel '{channel_id}'.")
    # Use the exact same resolver as instagram_publisher._credentials() so the
    # config-status never disagrees with the publishing path.
    token, user_id = resolve_ig_credentials(cid)
    configured = bool(token and user_id)
    token_key, user_id_key = ig_credential_env_keys(cid)
    return {
        "channel": cid,
        "configured": configured,
        "missing_env_vars": ig_missing_env_vars(cid),
        "token_key": token_key,
        "user_id_key": user_id_key,
        "token_format_check": bool(token),
    }


@router.post("/publish-now", status_code=202)
def api_instagram_publish_now(req: InstagramPublishRequest, background_tasks: BackgroundTasks):
    try:
        post = instagram_scheduler.create_post(
            req.job_id,
            req.caption,
            channel_id=req.channel_id,
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc.args[0])) from exc
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    background_tasks.add_task(instagram_scheduler.run_publication, post["id"])
    return {"ok": True, "item": post}


@router.post("/schedule", status_code=201)
def api_instagram_schedule(req: InstagramScheduleRequest):
    try:
        post = instagram_scheduler.create_post(
            req.job_id,
            req.caption,
            scheduled_at=req.scheduled_at,
            channel_id=req.channel_id,
        )
    except KeyError as exc:
        raise HTTPException(404, str(exc.args[0])) from exc
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "item": post}


@router.delete("/schedule/{post_id}")
def api_instagram_cancel(post_id: str):
    if not instagram_scheduler.cancel_post(post_id):
        raise HTTPException(404, "Scheduled Instagram Reel not found or is no longer cancellable.")
    return {"deleted": True, "id": post_id}


media_router = APIRouter(tags=["instagram"])


@media_router.get("/api/ig-media/{media_token}", include_in_schema=False)
def api_public_instagram_media(media_token: str):
    video_path = instagram_scheduler.media_path_for_token(media_token)
    if video_path is None:
        raise HTTPException(404, "Invalid or inactive media token.")
    return FileResponse(
        video_path,
        media_type="video/mp4",
        headers={"Cache-Control": "private, no-store"},
    )
