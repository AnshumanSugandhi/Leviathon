from __future__ import annotations
import sys, os, threading
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request, UploadFile, File
from fastapi.responses import FileResponse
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
    result = cel_engine.kaands()
    if result and isinstance(result[0], dict) and "kaands" in result[0] and "episodes" not in result[0]:
        result = result[0]["kaands"]
    return {"kaands": result}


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


@router.post("/jobs/{job_id}/shots/{shot_index}/frame")
async def upload_shot_frame(job_id: str, shot_index: int, file: UploadFile = File(...)):
    ext = Path(file.filename or "").suffix.lower() or ".png"
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        ext = ".png"
    out_dir = Path(__file__).resolve().parents[3] / "output" / job_id / "uploads"
    out_dir.mkdir(parents=True, exist_ok=True)
    content = await file.read()
    for idx in {shot_index, shot_index - 1, shot_index + 1}:
        if idx < 0:
            continue
        dest = out_dir / f"shot_{idx}{ext}"
        with open(dest, "wb") as f:
            f.write(content)
    canonical = out_dir / f"shot_{shot_index if shot_index > 0 else 1}{ext}"
    return {"job_id": job_id, "shot_index": shot_index, "path": str(canonical)}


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
    job = _JOBS.get(job_id, {"status": "unknown", "stage": "Unknown"})
    result = job.get("result")
    resp = {"status": job.get("status"), "stage": job.get("stage")}
    if result:
        # Add cache-busting timestamp
        import time
        ts = int(time.time())
        resp["result"] = result
        resp["video_url"] = f"/api/cel-anime/jobs/{job_id}/video?t={ts}"
        resp["thumbnail_url"] = f"/api/cel-anime/jobs/{job_id}/thumbnail?t={ts}"
    return resp


@router.get("/jobs/{job_id}/video")
def video(job_id: str):
    job = _JOBS.get(job_id)
    if not job or job.get("status") != "done":
        raise HTTPException(status_code=404, detail="Video not ready")
    result = job.get("result")
    if not result:
        raise HTTPException(status_code=404, detail="Video not found")
    video_path = Path(result.get("final", ""))
    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Video file not found")
    return FileResponse(
        path=video_path,
        media_type="video/mp4",
        filename="final.mp4",
    )


@router.get("/jobs/{job_id}/thumbnail")
def thumbnail(job_id: str):
    job = _JOBS.get(job_id)
    if not job or job.get("status") != "done":
        raise HTTPException(status_code=404, detail="Thumbnail not ready")
    result = job.get("result")
    if not result:
        raise HTTPException(status_code=404, detail="Thumbnail not found")
    thumb_path = Path(result.get("thumbnail", ""))
    if not thumb_path.exists():
        raise HTTPException(status_code=404, detail="Thumbnail file not found")
    return FileResponse(
        path=thumb_path,
        media_type="image/png",
        filename="thumbnail.png",
    )
