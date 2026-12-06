"""Leviathon Studio v2 — Clean Modular FastAPI Application Entrypoint."""
from __future__ import annotations

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.routes import colab, skills, studio
from .core.config import get_colab_url, settings
from .core.jobs import job_store

app = FastAPI(
    title="Leviathon Studio v2",
    version="2.0.0",
    description="Modular 5-Layer AI Short-Form Video Studio with Composable Skills & Colab GPU Rendering",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(studio.router)
app.include_router(skills.router)
app.include_router(colab.router)


@app.get("/healthz")
def healthz():
    jobs = job_store.list_all()
    active = sum(1 for j in jobs if j.get("status") in ("queued", "running"))
    return {
        "ok": True,
        "app": settings.app_name,
        "version": "2.0.0",
        "active_jobs": active,
        "total_jobs": len(jobs),
        "colab_configured": bool(get_colab_url()),
    }


def run():
    uvicorn.run("backend.app.main:app", host=settings.host, port=settings.port, reload=False)


if __name__ == "__main__":
    run()
