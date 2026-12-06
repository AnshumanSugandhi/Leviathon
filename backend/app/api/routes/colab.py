"""Google Colab GPU Render Worker configuration & health-check routes."""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from ...core.config import get_colab_url, set_colab_url
from ...engines.colab_client import colab_status, diagnose_colab

router = APIRouter(prefix="/api/colab", tags=["colab"])


class ColabConfigRequest(BaseModel):
    worker_url: str


@router.get("/status")
def api_colab_status(fresh: bool = False):
    """Cached worker health. Never blocks longer than ~2.5s, so the 4s UI poll stays responsive."""
    return colab_status(force=fresh, wait_s=2.5 if fresh else 1.5)


@router.get("/diagnose")
def api_colab_diagnose():
    """Per-phase DNS/TCP/health timings for debugging a slow or dead tunnel."""
    return diagnose_colab()


@router.post("/config")
def colab_config(req: ColabConfigRequest):
    saved = set_colab_url(req.worker_url)
    if not saved:
        return {"ok": True, "worker_url": "", "health": {"connected": False, "reason": "Cleared."}}
    # User-initiated, so a longer wait is acceptable here.
    health = colab_status(saved, force=True, wait_s=12.0)
    return {"ok": True, "worker_url": saved, "health": health}
