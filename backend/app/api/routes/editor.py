"""Post-render Frame Inspector & AI Edit Studio.

Everything here works on an already-finished job:
- `GET  /frames`        sampled JPEG thumbnails + timestamp -> shot_id mapping (cached)
- `GET  /frames/{i}`    full-resolution PNG for the active frame
- `POST /restyle`       patch captionConfig/fxConfig and re-render Layer 3 only
- `POST /ai-edits`      send pinned frame notes to the Director LLM, patch those shots, re-render
- `POST /rerender`      Draft -> HD (or HD -> Draft) quality switch
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ... import pipeline
from ...core.jobs import job_store
from ...core.media import extract_frame, extract_frames
from ...engines.remotion_3d.renderer import scale_for

router = APIRouter(prefix="/api/jobs", tags=["editor"])

THUMB_WIDTH = 360


class Annotation(BaseModel):
    id: str = ""
    frame: int = 0
    time_sec: float = 0.0
    shot_id: str = ""
    x_pct: float = 0.5
    y_pct: float = 0.5
    note: str = Field("", max_length=400)


class RestyleRequest(BaseModel):
    captionConfig: dict[str, Any] | None = None
    fxConfig: dict[str, Any] | None = None
    quality: str = ""


class AiEditsRequest(BaseModel):
    annotations: list[Annotation] = Field(default_factory=list)
    notes: str = ""
    quality: str = ""


class RerenderRequest(BaseModel):
    quality: str = "hd"


def _job(job_id: str) -> dict[str, Any]:
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    return job


def _video(job: dict[str, Any]) -> Path:
    mp4 = Path(job["dir"]) / "clips" / "final.mp4"
    if not mp4.is_file():
        raise HTTPException(409, "This job has no rendered MP4 yet.")
    return mp4


def _shots(job: dict[str, Any]) -> list[dict[str, Any]]:
    ep = Path(job["dir"]) / "episode.json"
    if not ep.is_file():
        return []
    try:
        return json.loads(ep.read_text(encoding="utf-8")).get("shots") or []
    except Exception:
        return []


def _shot_at(shots: list[dict[str, Any]], frame: int) -> str:
    for s in shots:
        if int(s.get("a") or 0) <= frame < int(s.get("b") or 0):
            return str(s.get("id") or "")
    return str(shots[-1].get("id") or "") if shots else ""


@router.get("/{job_id}/frames")
def list_frames(job_id: str, fps: float = 2.0, force: bool = False):
    """Sampled thumbnails for the Frame Editor scrubber (cached per video mtime + fps)."""
    job = _job(job_id)
    video = _video(job)
    fps = max(0.5, min(10.0, float(fps or 2.0)))
    jdir = Path(job["dir"])
    frames_dir = jdir / "frames"
    thumbs_dir = frames_dir / "thumbs"
    meta_file = frames_dir / "meta.json"

    sig = f"{int(video.stat().st_mtime)}:{video.stat().st_size}:{fps}"
    cached: dict[str, Any] = {}
    if meta_file.is_file() and not force:
        try:
            cached = json.loads(meta_file.read_text(encoding="utf-8"))
        except Exception:
            cached = {}
    if cached.get("sig") != sig or not thumbs_dir.is_dir():
        extract_frames(video, thumbs_dir, fps=fps, width=THUMB_WIDTH)
        cached = {"sig": sig, "fps": fps, "files": [p.name for p in sorted(thumbs_dir.glob("f_*.jpg"))]}
        meta_file.parent.mkdir(parents=True, exist_ok=True)
        meta_file.write_text(json.dumps(cached, indent=2), encoding="utf-8")

    shots = _shots(job)
    total = len(cached.get("files") or [])
    frames = []
    for idx, name in enumerate(cached.get("files") or []):
        t = round(idx / fps, 3)
        frames.append({
            "idx": idx,
            "t": t,
            "frame": int(round(t * 30)),
            "shot_id": _shot_at(shots, int(round(t * 30))),
            "thumb_url": f"/api/jobs/{job_id}/frames/{idx}/thumb",
            "full_url": f"/api/jobs/{job_id}/frames/{idx}",
        })
    props = {}
    props_file = jdir / "remotion_props.json"
    if props_file.is_file():
        try:
            props = json.loads(props_file.read_text(encoding="utf-8"))
        except Exception:
            props = {}

    return {
        "job_id": job_id,
        "fps": fps,
        "count": total,
        "duration": round(total / fps, 3),
        "frames": frames,
        "shots": [
            {
                "id": s.get("id"),
                "a": s.get("a"),
                "b": s.get("b"),
                "camera_preset": s.get("camera_preset"),
                "beat_note": s.get("beat_note"),
                "actors": [{"cast_id": a.get("cast_id"), "anchor": a.get("anchor"), "expression": a.get("expression")} for a in (s.get("actors") or [])],
            }
            for s in shots
        ],
        "video_url": f"/api/jobs/{job_id}/video",
        "captionConfig": props.get("captionConfig") or {},
        "fxConfig": props.get("fxConfig") or {},
        "quality": (job.get("layers", {}).get("visuals") or {}).get("quality") or job.get("options", {}).get("quality") or "hd",
    }


def _thumb_file(job: dict[str, Any], idx: int) -> Path:
    thumbs = Path(job["dir"]) / "frames" / "thumbs" / f"f_{idx + 1:05d}.jpg"
    if not thumbs.is_file():
        raise HTTPException(404, "Frame thumbnail not found. Refresh the frame list first.")
    return thumbs


@router.get("/{job_id}/frames/{idx}/thumb")
def frame_thumb(job_id: str, idx: int):
    job = _job(job_id)
    return FileResponse(_thumb_file(job, idx), media_type="image/jpeg")


@router.get("/{job_id}/frames/{idx}")
def frame_full(job_id: str, idx: int):
    """Full-resolution PNG of one sampled frame (extracted on demand, then cached)."""
    job = _job(job_id)
    video = _video(job)
    meta_file = Path(job["dir"]) / "frames" / "meta.json"
    fps = 2.0
    count = 0
    if meta_file.is_file():
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            fps = float(meta.get("fps") or 2.0)
            count = len(meta.get("files") or [])
        except Exception:
            pass
    if idx < 0 or (count and idx >= count):
        raise HTTPException(404, "Frame index out of range.")

    full = Path(job["dir"]) / "frames" / "full" / f"f_{idx + 1:05d}.png"
    if not full.is_file():
        if not extract_frame(video, full, at_sec=idx / fps, width=0):
            raise HTTPException(500, "Could not extract that frame.")
    return FileResponse(full, media_type="image/png")


@router.get("/{job_id}/episode")
def get_episode(job_id: str):
    """Raw blueprint + render props, for debugging an edit."""
    job = _job(job_id)
    jdir = Path(job["dir"])
    out: dict[str, Any] = {"job_id": job_id}
    for name, key in (("episode.json", "episode"), ("remotion_props.json", "props")):
        p = jdir / name
        if p.is_file():
            try:
                out[key] = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                out[key] = None
    return out


@router.post("/{job_id}/restyle")
def restyle(job_id: str, req: RestyleRequest):
    """Caption style/position/effects + quality, re-rendering Layer 3 without re-writing anything."""
    try:
        return pipeline.restyle_job(
            job_id,
            caption_config=req.captionConfig,
            fx_config=req.fxConfig,
            quality=req.quality,
        )
    except KeyError as e:
        raise HTTPException(404, str(e).strip("'\"")) from e
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e


@router.post("/{job_id}/ai-edits")
def ai_edits(job_id: str, req: AiEditsRequest):
    """Patch only the pinned shots through the Director LLM, then re-render Layer 3."""
    if not req.annotations:
        raise HTTPException(400, "Pin at least one frame note before asking the AI to edit.")
    try:
        return pipeline.apply_ai_edits(
            job_id,
            [a.model_dump() for a in req.annotations],
            notes=req.notes,
            quality=req.quality,
        )
    except KeyError as e:
        raise HTTPException(404, str(e).strip("'\"")) from e
    except (RuntimeError, ValueError) as e:
        raise HTTPException(409, str(e)) from e


@router.post("/{job_id}/rerender")
def rerender(job_id: str, req: RerenderRequest):
    """Draft -> HD upgrade (or back) at the same edit state."""
    q = req.quality.lower()
    if q not in ("draft", "hd"):
        raise HTTPException(400, "quality must be 'draft' or 'hd'.")
    try:
        res = pipeline.rerender_layer3(job_id, quality=q, label=f"{q.upper()} render")
    except KeyError as e:
        raise HTTPException(404, str(e).strip("'\"")) from e
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e
    res["scale"] = scale_for(q)
    return res


@router.delete("/{job_id}/frames")
def clear_frames(job_id: str):
    """Drop the frame cache (used when the render changed outside the API)."""
    job = _job(job_id)
    shutil.rmtree(Path(job["dir"]) / "frames", ignore_errors=True)
    return {"ok": True, "cleared": job_id}
