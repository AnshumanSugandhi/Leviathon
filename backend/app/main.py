"""Leviathon Studio v3.0 — Clean Modular FastAPI Application Entrypoint."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.routes import (
    assets,
    clipper,
    colab,
    editor,
    instagram,
    publish,
    series,
    cel_anime,
    settings as settings_routes,
    skills,
    studio,
    watermark,
    worker,
)
from .core.config import active_worker_kind, get_worker_url, settings
from .core.jobs import job_store
from .core.upload_scheduler import start_scheduler
from .services import instagram_scheduler
from .engines.remotion_3d.renderer import QUALITY_SCALES


log = logging.getLogger(__name__)


def _log_oauth_callback_urls() -> None:
    """Print the exact OAuth redirect URIs so they can be matched against the
    Google Cloud Console / Meta app 'Authorized redirect URIs' at a glance."""
    from .core import social_accounts

    base = social_accounts.get_public_base_url("")
    log.info("[social] OAuth callback base URL: %s", base)
    log.info("[social] Authorized Redirect URI (YouTube): %s", social_accounts.redirect_for("youtube"))
    log.info("[social] Authorized Redirect URI (Instagram): %s", social_accounts.redirect_for("instagram"))
    log.info(
        "[social] App credentials — google: %s, instagram: %s",
        "configured" if social_accounts.can_connect("youtube") else "MISSING (set GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET)",
        "configured" if social_accounts.can_connect("instagram") else "missing (optional; IG .env tokens still work)",
    )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _log_oauth_callback_urls()
    start_scheduler()
    instagram_scheduler.initialize(recover_interrupted=True)
    scheduler_task = asyncio.create_task(instagram_scheduler.scheduler_loop())
    try:
        yield
    finally:
        scheduler_task.cancel()
        with suppress(asyncio.CancelledError):
            await scheduler_task


app = FastAPI(
    title="Leviathon Studio v3.0",
    version=settings.app_version,
    lifespan=lifespan,
    description=(
        "Multi-Channel 5-Layer AI Short-Form Studio: Composable Skills, Kaggle/Colab GPU rendering, "
        "Watermark Remover, and post-render Frame Editor."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Leviathon-TTS-Engine"],
)

app.include_router(studio.router)
app.include_router(assets.router)
app.include_router(editor.router)
app.include_router(skills.router)
app.include_router(watermark.router)
app.include_router(worker.router)
app.include_router(colab.router)  # legacy aliases
app.include_router(settings_routes.router)
app.include_router(publish.router)
app.include_router(instagram.router)
app.include_router(instagram.media_router)
app.include_router(clipper.router)
app.include_router(series.router)
app.include_router(cel_anime.router)


@app.get("/api/health")
def api_health():
    return {"ok": True}


@app.get("/healthz")
def healthz():
    jobs = job_store.list_all()
    active = sum(1 for j in jobs if j.get("status") in ("queued", "running"))
    worker_url = get_worker_url()
    return {
        "ok": True,
        "app": settings.app_name,
        "version": settings.app_version,
        "active_jobs": active,
        "total_jobs": len(jobs),
        "worker_configured": bool(worker_url),
        "worker_kind": active_worker_kind(),
        # Kept for older clients that polled this flag.
        "colab_configured": bool(worker_url),
        "quality_presets": QUALITY_SCALES,
        "features": [
            "multi_channel",
            "auto_publish",
            "kaggle_gpu",
            "colab_gpu",
            "watermark_remover",
            "frame_editor",
            "ai_edits",
            "draft_hd",
        ],
    }


def run():
    uvicorn.run("backend.app.main:app", host=settings.host, port=settings.port, reload=False)


if __name__ == "__main__":
    run()
