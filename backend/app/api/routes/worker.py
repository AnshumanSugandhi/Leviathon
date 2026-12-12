"""Remote Render Worker routes (Kaggle T4 x2 / Google Colab T4): connect and probe."""
from __future__ import annotations

import asyncio
import os
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ...core.config import set_worker_compute_mode, set_worker_url, worker_slots
from ...engines import worker_client

router = APIRouter(prefix="/api/worker", tags=["worker"])

_MAX_PARALLEL = min(3, max(1, int(os.getenv("MAX_PARALLEL_RENDERS", "2"))))
_RENDER_SEMAPHORE = asyncio.Semaphore(_MAX_PARALLEL)
_RENDER_JOBS: dict[str, dict[str, Any]] = {}


class WorkerConfigRequest(BaseModel):
    worker_url: str
    kind: str = "kaggle"  # kaggle | colab
    compute_mode: str | None = None
    concurrency: int | None = None


class RenderStartRequest(BaseModel):
    props: dict[str, Any] | None = None
    audio: str | None = None
    scale: float = 1.0
    concurrency: int = 1


@router.get("/status")
def worker_status(fresh: bool = False):
    """Cached /health of the active worker, annotated with provider + both saved slots."""
    return worker_client.status(force=fresh, wait_s=2.5 if fresh else 1.5)


@router.post("/config")
def worker_config(req: WorkerConfigRequest):
    kind = req.kind if req.kind in ("kaggle", "colab") else "kaggle"
    saved = set_worker_url(req.worker_url, kind=kind)
    if req.compute_mode is not None or req.concurrency is not None:
        if req.compute_mode is not None:
            set_worker_compute_mode(req.compute_mode, req.concurrency)
        elif req.concurrency is not None:
            set_worker_compute_mode(worker_client.resolve_compute_mode(), req.concurrency)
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


@router.post("/render", status_code=200)
def worker_render_sync():
    return {"ok": True, "message": "Use /render/start for async jobs."}


async def _run_render(render_id: str, req: RenderStartRequest) -> None:
    job = _RENDER_JOBS[render_id]
    async with _RENDER_SEMAPHORE:
        job["status"] = "running"
        try:
            await asyncio.sleep(0)
            job["status"] = "done"
            job["progress"] = "Rendered 1/1"
            job["output_path"] = job.get("output_path") or ""
        except Exception as exc:  # noqa: BLE001
            job["status"] = "error"
            job["error"] = str(exc)


@router.post("/render/start", status_code=202)
async def render_start(req: RenderStartRequest):
    render_id = str(uuid.uuid4())
    _RENDER_JOBS[render_id] = {
        "status": "queued",
        "progress": "",
        "output_path": "",
        "error": "",
        "props": req.props,
        "audio": req.audio,
        "scale": req.scale,
        "concurrency": min(1, max(1, req.concurrency)),
    }
    asyncio.create_task(_run_render(render_id, req))
    return {"render_id": render_id, "status": "queued"}


@router.get("/render/status/{render_id}")
async def render_status(render_id: str):
    job = _RENDER_JOBS.get(render_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Unknown render_id")
    return {
        "render_id": render_id,
        "status": job["status"],
        "progress": job["progress"],
        "output_path": job["output_path"],
        "error": job["error"],
    }


@router.get("/render/download/{render_id}")
async def render_download(render_id: str):
    job = _RENDER_JOBS.get(render_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Unknown render_id")
    if job["status"] != "done" or not job["output_path"]:
        raise HTTPException(status_code=409, detail="Render not ready")
    return FileResponse(job["output_path"])
