"""Google Colab GPU Render Worker configuration & health-check routes."""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from ...core.config import get_colab_url, set_colab_url
from ...engines.colab_client import check_colab_health

router = APIRouter(prefix="/api/colab", tags=["colab"])


class ColabConfigRequest(BaseModel):
    worker_url: str


@router.get("/status")
def colab_status():
    return check_colab_health()


@router.post("/config")
def colab_config(req: ColabConfigRequest):
    saved = set_colab_url(req.worker_url)
    health = check_colab_health(saved) if saved else {"connected": False, "reason": "Cleared."}
    return {"ok": True, "worker_url": saved, "health": health}
