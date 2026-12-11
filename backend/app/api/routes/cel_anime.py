from __future__ import annotations
import sys, os, threading
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import sys
sys.path.insert(0, str((Path(__file__).resolve().parents[4] / "engines" / "cel-anime").resolve()))
import engine as cel_engine

router = APIRouter(prefix="/api/cel-anime", tags=["cel-anime"])

_JOBS = {}


class ShotIn(BaseModel):
    id: str
    prompt: str = ""
    frame_path: str = ""


class RenderIn(BaseModel):
    shots: list = []
    aspect: str = "9:16"
    out_dir: str = ""


@router.get("/kaands")
def kaands():
    return {"kaands": cel_engine.kaands()}


from fastapi import APIRouter, HTTPException, Request

@router.post("/jobs/{job_id}/shots")
async def upload_shots(job_id: str, request: Request):
    try:
        data = await request.json()
    except Exception:
        data = []
    if isinstance(data, dict):
        shots = data.get("shots", [])
    elif isinstance(data, list):
        shots = data
    else:
        shots = []
    _JOBS[job_id] = {"shots": shots, "status": "ready", "stage": "Shots uploaded"}
    return {"job_id": job_id, "count": len(shots)}


@router.post("/jobs/{job_id}/render")
def render(job_id: str, body: RenderIn):
    shots = body.shots or _JOBS.get(job_id, {}).get("shots", [])
    out_dir = body.out_dir or ""
    status = {"stage": "Queued"}

    def worker():
        def prog(msg):
            status["stage"] = msg
        try:
            res = cel_engine.run_render(job_id, shots, body.aspect, progress=prog, out_dir=out_dir or None)
            _JOBS[job_id] = {"shots": shots, "status": "done", "stage": "Done", "result": res}
        except Exception as e:
            _JOBS[job_id] = {"shots": shots, "status": "error", "stage": str(e)}

    threading.Thread(target=worker, daemon=True).start()
    _JOBS[job_id] = {"shots": shots, "status": "running", "stage": "Queued"}
    return {"job_id": job_id, "status": "running"}


@router.get("/jobs/{job_id}/status")
def status(job_id: str):
    return _JOBS.get(job_id, {"status": "unknown", "stage": "Unknown"})
