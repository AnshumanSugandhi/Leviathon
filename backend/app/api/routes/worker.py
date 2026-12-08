"""GPU Worker routes (Kaggle T4 x2 / Google Colab T4): connect and probe."""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from ...core.config import set_worker_url, worker_slots
from ...engines import worker_client

router = APIRouter(prefix="/api/worker", tags=["worker"])


class WorkerConfigRequest(BaseModel):
    worker_url: str
    kind: str = "kaggle"  # kaggle | colab


@router.get("/status")
def worker_status(fresh: bool = False):
    """Cached /health of the active worker, annotated with provider + both saved slots."""
    return worker_client.status(force=fresh, wait_s=2.5 if fresh else 1.5)


@router.post("/config")
def worker_config(req: WorkerConfigRequest):
    kind = req.kind if req.kind in ("kaggle", "colab") else "kaggle"
    saved = set_worker_url(req.worker_url, kind=kind)
    if not saved:
        return {
            "ok": True,
            "worker_url": "",
            "kind": kind,
            "slots": worker_slots(),
            "health": {"connected": False, "reason": "Cleared."},
        }
    health = worker_client.status(url=saved, force=True, wait_s=12.0)
    return {"ok": True, "worker_url": saved, "kind": kind, "slots": worker_slots(), "health": health}


@router.get("/diagnose")
def worker_diagnose():
    status = worker_client.probe(timeout_s=10.0)
    return {
        "slots": worker_slots(),
        "kind": status.get("kind") or "",
        "url": status.get("url") or "",
        "health": status,
        "hint": (
            "Kaggle: run the notebook's Cell 5 and paste the trycloudflare URL. "
            "Colab: run Cell 5 then Cell 6."
        ),
    }
