"""Social OAuth Connect & Auto-Publish routes (YouTube Shorts & Instagram Reels)."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlparse

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field

from ...core import social_accounts, upload_scheduler
from ...core.config import settings
from ...core.jobs import job_store
from ...layers import auto_publish

router = APIRouter(prefix="/api/publish", tags=["publish"])


def _request_origin(request: Request) -> str:
    fwd_host = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
    fwd_proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip()
    if fwd_host:
        proto = fwd_proto or request.url.scheme or "http"
        return f"{proto}://{fwd_host}"
    host = (request.headers.get("host") or "").strip()
    if host:
        proto = fwd_proto or request.url.scheme or "http"
        return f"{proto}://{host}"
    return str(request.base_url).rstrip("/")


def _frontend_origin(request: Request) -> str:
    configured = (settings.frontend_url or os.environ.get("FRONTEND_URL") or "").strip().rstrip("/")
    if configured:
        return configured
    origin = _request_origin(request)
    parsed = urlparse(origin)
    if parsed.port == settings.port:
        host = "localhost" if parsed.hostname in ("127.0.0.1", "localhost", None) else parsed.hostname
        return f"http://{host}:5173"
    return origin


class AppConfigRequest(BaseModel):
    client_id: str | None = None
    client_secret: str | None = None
    config_id: str | None = None
    public_base_url: str | None = None


class BindAccountRequest(BaseModel):
    channel_id: str
    bind: bool = True


class PublishJobRequest(BaseModel):
    platforms: list[str] = Field(default_factory=list)
    account_ids: list[str] = Field(default_factory=list)
    youtube_title: str | None = None
    youtube_description: str | None = None
    youtube_tags: list[str] | None = None
    youtube_privacy: str = "unlisted"
    instagram_caption: str | None = None


@router.get("/apps")
def api_get_apps(request: Request):
    return social_accounts.apps_public(_request_origin(request))


@router.post("/apps/{platform}")
def api_save_app(platform: str, req: AppConfigRequest, request: Request):
    try:
        return social_accounts.save_app(
            platform=platform,
            client_id=req.client_id,
            client_secret=req.client_secret,
            config_id=req.config_id,
            public_base_url=req.public_base_url,
            request_origin=_request_origin(request),
        )
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.get("/connect/{platform}")
def api_connect_start(platform: str, request: Request, channel_id: str = ""):
    try:
        url = social_accounts.connect_url(
            platform=platform,
            channel_id=channel_id,
            request_origin=_request_origin(request),
        )
        return {"ok": True, "platform": platform, "url": url}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.get("/callback/{platform}")
def api_connect_callback(
    platform: str,
    request: Request,
    code: str = "",
    state: str = "",
    error: str = "",
    error_description: str = "",
    error_reason: str = "",
):
    if platform not in social_accounts.PLATFORM_NAMES:
        raise HTTPException(404, "Unknown platform.")
    name = social_accounts.PLATFORM_NAMES[platform]
    fe = _frontend_origin(request)
    if error or not code:
        why = (
            "you cancelled"
            if error == "access_denied" or error_reason == "user_denied"
            else (error_description or error or "no authorization code returned")
        )
        return RedirectResponse(f"{fe}/settings?" + urlencode({"connect_error": f"{name} not connected: {why[:160]}"}), 303)
    try:
        acc = social_accounts.connect_finish(
            platform=platform,
            code=code,
            state=state,
            request_origin=_request_origin(request),
        )
    except Exception as e:
        return RedirectResponse(f"{fe}/settings?" + urlencode({"connect_error": f"{name} not connected: {str(e)[:220]}"}), 303)
    return RedirectResponse(f"{fe}/settings?" + urlencode({"connected": platform, "name": acc.get("name") or ""}), 303)


@router.get("/accounts")
def api_list_accounts():
    return social_accounts.list_accounts()


@router.post("/accounts/{account_id}/bind")
def api_bind_account(account_id: str, req: BindAccountRequest):
    try:
        updated = social_accounts.bind_account(account_id, req.channel_id, bind=req.bind)
        return {"ok": True, "account": updated, **social_accounts.list_accounts()}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/accounts/{account_id}/test")
def api_test_account(account_id: str):
    """Test Connection: validate a connected account's token against the platform
    before queueing a Reel. Never logs or echoes the token."""
    acc = social_accounts.get(account_id)
    if acc is None:
        raise HTTPException(404, "Account not found.")
    return social_accounts.test_connection(acc)


@router.delete("/accounts/{account_id}")
def api_delete_account(account_id: str):
    if not social_accounts.remove(account_id):
        raise HTTPException(404, "Account not found.")
    return {"ok": True, **social_accounts.list_accounts()}


@router.post("/jobs/{job_id}")
def api_publish_job(job_id: str, req: PublishJobRequest, request: Request):
    try:
        res = auto_publish.publish_job(
            job_id=job_id,
            platforms=req.platforms,
            account_ids=req.account_ids,
            youtube_title=req.youtube_title,
            youtube_description=req.youtube_description,
            youtube_tags=req.youtube_tags,
            youtube_privacy=req.youtube_privacy,
            instagram_caption=req.instagram_caption,
            request_origin=_request_origin(request),
        )
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    except RuntimeError as e:
        raise HTTPException(400, str(e)) from e
    return res


class ScheduleCreateRequest(BaseModel):
    job_id: str
    platforms: list[str] = Field(default_factory=list)
    account_ids: list[str] = Field(default_factory=list)
    youtube_title: str | None = None
    youtube_description: str | None = None
    youtube_tags: list[str] | None = None
    youtube_privacy: str = "public"
    instagram_caption: str | None = None
    scheduled_at: str | None = None
    auto_space: bool = False
    gap_minutes: int = 240
    use_native_schedule: bool = True


class ScheduleUpdateRequest(BaseModel):
    scheduled_at: str | None = None
    title: str | None = None
    description: str | None = None
    caption: str | None = None
    tags: list[str] | None = None
    privacy: str | None = None


@router.get("/schedule")
def api_list_schedule(channel_id: str = "", status: str = ""):
    return upload_scheduler.list_schedule(channel_id=channel_id, status=status)


@router.post("/schedule")
def api_create_schedule(req: ScheduleCreateRequest, request: Request):
    try:
        return upload_scheduler.enqueue_schedule(
            job_id=req.job_id,
            platforms=req.platforms,
            account_ids=req.account_ids,
            youtube_title=req.youtube_title,
            youtube_description=req.youtube_description,
            youtube_tags=req.youtube_tags,
            youtube_privacy=req.youtube_privacy,
            instagram_caption=req.instagram_caption,
            scheduled_at=req.scheduled_at,
            auto_space=req.auto_space,
            gap_minutes=req.gap_minutes,
            use_native_schedule=req.use_native_schedule,
            request_origin=_request_origin(request),
        )
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    except (ValueError, RuntimeError) as e:
        raise HTTPException(400, str(e)) from e


@router.put("/schedule/{item_id}")
def api_update_schedule(item_id: str, req: ScheduleUpdateRequest):
    try:
        item = upload_scheduler.update_schedule_item(item_id, req.model_dump(exclude_none=True))
        return {"ok": True, "item": item}
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    except (ValueError, RuntimeError) as e:
        raise HTTPException(400, str(e)) from e


@router.post("/schedule/{item_id}/publish-now")
def api_publish_scheduled_now(item_id: str, request: Request):
    try:
        item = upload_scheduler.publish_now(item_id, request_origin=_request_origin(request))
        return {"ok": True, "item": item}
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    except RuntimeError as e:
        raise HTTPException(400, str(e)) from e


@router.delete("/schedule/{item_id}")
def api_delete_schedule(item_id: str):
    try:
        if not upload_scheduler.delete_schedule_item(item_id):
            raise HTTPException(404, "Scheduled item not found.")
        return {"deleted": True, "id": item_id}
    except RuntimeError as e:
        raise HTTPException(400, str(e)) from e


@router.get("/pub/{token}")
def api_public_clip(token: str):
    """Serve a 1-hour signed MP4 clip link for Instagram Reels container ingestion."""
    got = social_accounts.read_clip_link(token)
    if not got:
        raise HTTPException(404, "Invalid or expired media token.")
    job_id, filename = got
    if not re.fullmatch(r"[\w\-]{8,64}", job_id):
        raise HTTPException(404, "Invalid job ID.")
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    f = (Path(job["dir"]) / "clips" / filename).resolve()
    clips_dir = (Path(job["dir"]) / "clips").resolve()
    if f.parent != clips_dir or not f.is_file():
        raise HTTPException(404, "Clip file not found.")
    return FileResponse(f, media_type="video/mp4", headers={"Cache-Control": "private, no-store"})
