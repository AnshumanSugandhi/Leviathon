"""Standalone FFmpeg watermark remover (delogo / blur / crop) — zero PeakCut imports.

Workflow is deliberately file-based so the UI can draw a box on a real preview frame:
`POST /upload` -> `{file_id, width, height, preview_url}` -> `POST /remove` -> `{result_url}`.
"""
from __future__ import annotations

import shutil
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ...core.config import settings
from ...core.media import extract_frame, media_info, run_ffmpeg

router = APIRouter(prefix="/api/watermark", tags=["watermark"])

VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}

# Relative boxes (fraction of width/height) for the badges these tools burn in.
PRESETS: dict[str, dict[str, Any]] = {
    "bottom_right": {"label": "Bottom right (generic)", "x": 0.62, "y": 0.80, "w": 0.34, "h": 0.14},
    "top_right": {"label": "Top right (generic)", "x": 0.62, "y": 0.04, "w": 0.34, "h": 0.14},
    "bottom_left": {"label": "Bottom left (generic)", "x": 0.04, "y": 0.82, "w": 0.34, "h": 0.14},
    "veo_badge": {"label": "Google Veo badge", "x": 0.74, "y": 0.88, "w": 0.22, "h": 0.08},
    "sora_badge": {"label": "OpenAI Sora badge", "x": 0.70, "y": 0.90, "w": 0.26, "h": 0.07},
}
METHODS = ("delogo", "blur", "crop")


def _file_dir(file_id: str) -> Path:
    safe = "".join(ch for ch in file_id if ch.isalnum() or ch in "-_")
    if not safe or safe != file_id:
        raise HTTPException(400, "Invalid file id.")
    d = settings.watermark_dir / safe
    if not d.is_dir():
        raise HTTPException(404, "That upload no longer exists. Upload the clip again.")
    return d


def _source(d: Path) -> Path:
    for cand in sorted(d.glob("source.*")):
        return cand
    raise HTTPException(404, "Upload source is missing.")


def _even(n: float) -> int:
    return max(2, int(round(n / 2.0)) * 2)


def _resolve_box(meta: dict[str, Any], req: "RemoveRequest") -> tuple[int, int, int, int]:
    width = int(meta.get("width") or 0)
    height = int(meta.get("height") or 0)
    if width <= 1 or height <= 1:
        raise HTTPException(400, "Could not read the media dimensions.")

    if req.preset:
        preset = PRESETS.get(req.preset)
        if not preset:
            raise HTTPException(400, f"Unknown preset '{req.preset}'.")
        x, y = preset["x"] * width, preset["y"] * height
        w, h = preset["w"] * width, preset["h"] * height
    else:
        if req.w is None or req.h is None:
            raise HTTPException(400, "Send either a preset or a full (x, y, w, h) box.")
        x, y = float(req.x or 0), float(req.y or 0)
        w, h = float(req.w), float(req.h)

    # Clamp inside the frame; delogo dies on out-of-range boxes.
    x = max(0, min(width - 2, x))
    y = max(0, min(height - 2, y))
    w = max(2, min(width - x, w))
    h = max(2, min(height - y, h))
    return _even(x), _even(y), _even(w), _even(h)


def _filter_for(method: str, box: tuple[int, int, int, int], dims: tuple[int, int]) -> tuple[str, str]:
    """Return (mode, filter) where mode is 'vf' or 'complex'."""
    x, y, w, h = box
    width, height = dims
    if method == "delogo":
        # Delogo needs the box to sit strictly inside the frame.
        x = min(max(1, x), max(1, width - w - 2))
        y = min(max(1, y), max(1, height - h - 2))
        return "vf", f"delogo=x={x}:y={y}:w={w}:h={h}:show=0"

    if method == "blur":
        return (
            "complex",
            f"[0:v]split=2[base][region];"
            f"[region]crop={w}:{h}:{x}:{y},boxblur=16:3[blurred];"
            f"[base][blurred]overlay={x}:{y}",
        )

    # crop: delete the strip between the box and the nearest frame edge.
    distances = {
        "left": x,
        "right": width - (x + w),
        "top": y,
        "bottom": height - (y + h),
    }
    edge = min(distances, key=distances.get)
    if edge == "right":
        return "vf", f"crop={_even(max(16, x))}:ih:0:0"
    if edge == "left":
        cut = _even(x + w)
        return "vf", f"crop={_even(max(16, width - cut))}:ih:{cut}:0"
    if edge == "top":
        cut = _even(y + h)
        return "vf", f"crop=iw:{_even(max(16, height - cut))}:0:{cut}"
    return "vf", f"crop=iw:{_even(max(16, y))}:0:0"


class RemoveRequest(BaseModel):
    file_id: str
    method: str = "delogo"
    preset: str = ""
    x: float | None = None
    y: float | None = None
    w: float | None = None
    h: float | None = None


@router.get("/presets")
def watermark_presets():
    return {
        "presets": [{"id": k, **{kk: vv for kk, vv in v.items()}} for k, v in PRESETS.items()],
        "methods": [
            {"id": "delogo", "label": "Delogo (inpaint)", "note": "FFmpeg interpolates from the surrounding pixels."},
            {"id": "blur", "label": "Blur patch", "note": "Box-blur just the selected region."},
            {"id": "crop", "label": "Crop band", "note": "Removes the whole edge strip the box touches."},
        ],
    }


@router.post("/upload")
async def watermark_upload(file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in VIDEO_SUFFIXES | IMAGE_SUFFIXES:
        raise HTTPException(400, "Upload an MP4/MOV/MKV/WebM video or a PNG/JPG/WebP image.")
    raw = await file.read()
    if len(raw) < 1024:
        raise HTTPException(400, "That file looks empty.")

    file_id = uuid.uuid4().hex[:12]
    d = settings.watermark_dir / file_id
    d.mkdir(parents=True, exist_ok=True)
    src = d / f"source{suffix}"
    src.write_bytes(raw)

    info = media_info(src)
    if not info["width"] or not info["height"]:
        shutil.rmtree(d, ignore_errors=True)
        raise HTTPException(400, "Could not read that file's dimensions — is it a valid video/image?")

    preview = d / "preview.png"
    extract_frame(src, preview, at_sec=0.5 if info["kind"] == "video" else 0.0, width=min(720, info["width"]))

    meta = {
        "file_id": file_id,
        **info,
        "original_name": file.filename,
        "created": time.time(),
    }
    import json

    (d / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    return {
        "ok": True,
        **meta,
        "preview_url": f"/api/watermark/files/{file_id}/preview.png",
        "source_url": f"/api/watermark/files/{file_id}/source",
    }


@router.post("/remove")
def watermark_remove(req: RemoveRequest):
    method = (req.method or "delogo").lower()
    if method not in METHODS:
        raise HTTPException(400, f"Unknown method '{req.method}'. Use delogo, blur or crop.")

    d = _file_dir(req.file_id)
    import json

    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    box = _resolve_box(meta, req)
    mode, expr = _filter_for(method, box, (int(meta["width"]), int(meta["height"])))

    src = _source(d)
    started = time.time()
    if meta.get("kind") == "image":
        out = d / "cleaned.png"
        args = ["-i", str(src)]
        args += (["-vf", expr] if mode == "vf" else ["-filter_complex", expr])
        args += ["-frames:v", "1", str(out)]
        r = run_ffmpeg(args, timeout=120)
    else:
        out = d / "cleaned.mp4"
        args = ["-i", str(src)]
        args += (["-vf", expr] if mode == "vf" else ["-filter_complex", expr])
        args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-c:a", "copy", "-movflags", "+faststart", str(out)]
        r = run_ffmpeg(args, timeout=1800)

    if r.returncode != 0 or not out.is_file() or out.stat().st_size < 1024:
        raise HTTPException(500, f"FFmpeg {method} failed: {(r.stderr or '')[-400:]}")

    return {
        "ok": True,
        "file_id": req.file_id,
        "method": method,
        "box": {"x": box[0], "y": box[1], "w": box[2], "h": box[3]},
        "elapsed_s": round(time.time() - started, 2),
        "result_url": f"/api/watermark/files/{req.file_id}/result",
        "preview_url": f"/api/watermark/files/{req.file_id}/preview.png",
        "kind": meta.get("kind"),
    }


@router.get("/files/{file_id}/preview.png")
def watermark_preview(file_id: str):
    p = _file_dir(file_id) / "preview.png"
    if not p.is_file():
        raise HTTPException(404, "No preview for that upload.")
    return FileResponse(p, media_type="image/png")


@router.get("/files/{file_id}/source")
def watermark_source(file_id: str):
    src = _source(_file_dir(file_id))
    media = "video/mp4" if src.suffix.lower() in VIDEO_SUFFIXES else f"image/{src.suffix.lstrip('.').replace('jpg', 'jpeg')}"
    return FileResponse(src, media_type=media, filename=f"source{src.suffix}")


@router.get("/files/{file_id}/result")
def watermark_result(file_id: str):
    d = _file_dir(file_id)
    for name, media in (("cleaned.mp4", "video/mp4"), ("cleaned.png", "image/png")):
        p = d / name
        if p.is_file():
            return FileResponse(p, media_type=media, filename=f"cleaned-{name.split('.')[-1]}")
    raise HTTPException(404, "No cleaned file yet. Run the remover first.")
