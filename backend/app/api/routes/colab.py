"""Google Colab GPU Worker routes (kept for backwards compatibility).

The UI now talks to `/api/worker/*`, which understands both Kaggle and Colab. These aliases stay
so older bookmarks/tabs and any external script keep working.
"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from ...engines import worker_client

router = APIRouter(prefix="/api/colab", tags=["colab"])


class ColabConfigRequest(BaseModel):
    worker_url: str


@router.get("/status")
def api_colab_status(fresh: bool = False):
    return worker_client.status(force=fresh, wait_s=2.5 if fresh else 1.5)


@router.get("/diagnose")
def api_colab_diagnose():
    return worker_client.probe(timeout_s=10.0)


@router.post("/config")
def colab_config(req: ColabConfigRequest):
    from ...core.config import set_worker_url, worker_slots

    saved = set_worker_url(req.worker_url, kind="colab")
    if not saved:
        return {"ok": True, "worker_url": "", "health": {"connected": False, "reason": "Cleared."}}
    health = worker_client.status(url=saved, force=True, wait_s=12.0)
    return {"ok": True, "worker_url": saved, "slots": worker_slots(), "health": health}
