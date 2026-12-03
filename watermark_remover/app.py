"""Standalone local Watermark Remover desktop/web micro-app (reuses leviathon.watermark)."""
import atexit
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import uvicorn  # noqa: E402
from fastapi import Body, FastAPI, File, HTTPException, UploadFile  # noqa: E402
from fastapi.responses import FileResponse, HTMLResponse, Response  # noqa: E402

from leviathon import watermark  # noqa: E402
from studio import media  # noqa: E402

APP_DIR = Path(__file__).resolve().parent
SESSION_DIR = Path(tempfile.mkdtemp(prefix="wm-remover-"))
VIDEO_EXTS = (".mp4", ".mov", ".webm", ".mkv", ".m4v")
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif")
ALL_EXTS = VIDEO_EXTS + IMAGE_EXTS

_items: dict[str, dict] = {}
_lock = threading.RLock()


def _cleanup():
    shutil.rmtree(SESSION_DIR, ignore_errors=True)


atexit.register(_cleanup)

app = FastAPI(title="Watermark Remover", docs_url=None, redoc_url=None, openapi_url=None)


def _probe_safe(path: Path) -> dict:
    if path.suffix.lower() in IMAGE_EXTS:
        info = watermark._image_info(path)
        return {
            "width": int(info.get("width") or 1080),
            "height": int(info.get("height") or 1920),
            "duration": 0.0,
        }
    try:
        pr = media.probe(path)
        return {
            "width": int(pr.get("width") or 1080),
            "height": int(pr.get("height") or 1920),
            "duration": round(float(pr.get("duration") or 10.0), 2),
        }
    except Exception:  # noqa: BLE001
        info = watermark._video_info(path)
        return {
            "width": int(info.get("width") or 1080),
            "height": int(info.get("height") or 1920),
            "duration": round(float(info.get("duration") or 10.0), 2),
        }


def _register_item(src: Path, name: str, original_path: Path | None = None) -> dict:
    sid = uuid.uuid4().hex[:12]
    item_dir = SESSION_DIR / sid
    item_dir.mkdir(parents=True, exist_ok=True)
    meta = _probe_safe(src)
    is_img = src.suffix.lower() in IMAGE_EXTS
    out_ext = ".jpg" if is_img else ".mp4"
    item = {
        "id": sid,
        "name": name,
        "src": src,
        "original_path": original_path,
        "dir": item_dir,
        "out": item_dir / f"{Path(name).stem}_no_watermark{out_ext}",
        "width": meta["width"],
        "height": meta["height"],
        "duration": meta["duration"],
        "is_image": is_img,
        "status": "ready",
        "progress": 0.0,
        "stage": "Ready",
        "error": "",
        "saved_path": "",
        "version": 1,
    }
    with _lock:
        _items[sid] = item
    return item


def _public_item(item: dict) -> dict:
    return {
        "id": item["id"],
        "name": item["name"],
        "has_local_origin": bool(item.get("original_path")),
        "local_dir": str(item["original_path"].parent) if item.get("original_path") else "",
        "width": item["width"],
        "height": item["height"],
        "duration": item["duration"],
        "is_image": item.get("is_image", False),
        "status": item["status"],
        "progress": item["progress"],
        "stage": item["stage"],
        "error": item["error"],
        "has_output": item["out"].is_file(),
        "saved_path": item["saved_path"],
        "version": item["version"],
    }


def _get_item(sid: str) -> dict:
    with _lock:
        it = _items.get(sid)
    if not it or not it["src"].is_file():
        raise HTTPException(404, "Session not found.")
    return it


@app.get("/")
def index():
    return HTMLResponse((APP_DIR / "index.html").read_text(encoding="utf-8"), headers={"Cache-Control": "no-store"})


@app.get("/healthz")
def healthz():
    return {"ok": True, "app": "WatermarkRemover"}


@app.get("/api/config")
def get_config():
    return {"presets": watermark.PRESETS, "methods": watermark.METHODS}


@app.post("/api/browse")
def browse_local_video():
    """Open a native OS file picker dialog and load the chosen video or image directly from disk."""
    chosen: list[str] = []
    err: list[str] = []

    def _pick():
        try:
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            p = filedialog.askopenfilename(
                title="Select Video or Image to Remove Watermark",
                filetypes=[
                    ("Video files", "*.mp4 *.mov *.webm *.mkv *.m4v"),
                    ("Image files", "*.jpg *.jpeg *.png *.webp *.bmp *.tiff *.tif"),
                    ("All files", "*.*"),
                ],
            )
            root.destroy()
            if p:
                chosen.append(p)
        except Exception as e:  # noqa: BLE001
            err.append(str(e))

    t = threading.Thread(target=_pick)
    t.start()
    t.join(timeout=120)
    if err:
        raise HTTPException(500, f"Could not open file picker: {err[0]}")
    if not chosen:
        return {"cancelled": True}

    src = Path(chosen[0])
    if not src.is_file() or src.suffix.lower() not in ALL_EXTS:
        raise HTTPException(400, "Please choose a video (MP4/MOV/WebM/MKV) or image (JPG/PNG/WebP) file.")
    item = _register_item(src, src.name, original_path=src)
    return {"item": _public_item(item)}


@app.post("/api/upload")
def upload_video(file: UploadFile = File(...)):
    """Upload or drag-and-drop a video or image into the local session."""
    raw_name = Path(str(file.filename or "file")).name
    ext = Path(raw_name).suffix.lower()
    if ext not in ALL_EXTS:
        raise HTTPException(400, "Please choose a video (MP4/MOV/WebM/MKV) or image (JPG/PNG/WebP) file.")

    sid_dir = SESSION_DIR / ("up_" + uuid.uuid4().hex[:10])
    sid_dir.mkdir(parents=True, exist_ok=True)
    dst = sid_dir / f"source{ext}"
    try:
        with dst.open("wb") as fh:
            shutil.copyfileobj(file.file, fh)
    finally:
        file.file.close()

    if not dst.is_file() or dst.stat().st_size < 512:
        shutil.rmtree(sid_dir, ignore_errors=True)
        raise HTTPException(400, "Selected file appears empty or unreadable.")

    item = _register_item(dst, raw_name)
    return {"item": _public_item(item)}


@app.get("/api/items/{sid}/frame")
def item_frame(sid: str, t: float = 1.0):
    item = _get_item(sid)
    try:
        if item.get("is_image"):
            # Serve the image directly; t is ignored for images
            data = item["src"].read_bytes()
            ext = item["src"].suffix.lower()
            mime = {
                ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                ".webp": "image/webp", ".bmp": "image/bmp", ".tiff": "image/tiff", ".tif": "image/tiff",
            }.get(ext, "image/jpeg")
            return Response(
                content=data,
                media_type=mime,
                headers={"Cache-Control": "no-store", "X-Video-Width": str(item["width"]), "X-Video-Height": str(item["height"]), "X-Video-Duration": "0"},
            )
        jpg, w, h, dur = watermark.extract_frame(item["src"], t=t)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e))
    return Response(
        content=jpg,
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store", "X-Video-Width": str(w), "X-Video-Height": str(h), "X-Video-Duration": str(dur)},
    )


@app.post("/api/items/{sid}/preview")
def item_preview(sid: str, body: dict = Body(default={})):
    item = _get_item(sid)
    preset = str(body.get("preset") or "genie_br").strip()[:40]
    method = str(body.get("method") or "smart").strip()[:20]
    t = float(body.get("t") or 1.0)
    boxes = body.get("boxes") if isinstance(body.get("boxes"), list) else None
    box = body.get("box") if isinstance(body.get("box"), dict) else None
    before_p = item["dir"] / "before.jpg"
    after_p = item["dir"] / "after.jpg"
    try:
        res = watermark.preview_frame(
            item["src"], t=t, preset=preset, method=method,
            box=box, boxes=boxes, before_out=before_p, after_out=after_p,
        )
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e))
    ts = int(time.time() * 1000)
    return {
        **res,
        "before_url": f"/preview/{sid}_before.jpg?t={ts}",
        "after_url": f"/preview/{sid}_after.jpg?t={ts}",
    }


@app.get("/preview/{name}")
def preview_file(name: str):
    m = re.fullmatch(r"([a-f0-9]{12})_(before|after)\.jpg", name)
    if not m:
        raise HTTPException(404)
    item = _get_item(m.group(1))
    f = item["dir"] / f"{m.group(2)}.jpg"
    if not f.is_file():
        raise HTTPException(404)
    return FileResponse(f, headers={"Cache-Control": "no-store"})


@app.post("/api/items/{sid}/clean")
def item_clean(sid: str, body: dict = Body(default={})):
    item = _get_item(sid)
    if item["status"] == "running":
        raise HTTPException(409, "Already cleaning this video.")
    preset = str(body.get("preset") or "genie_br").strip()[:40]
    method = str(body.get("method") or "smart").strip()[:20]
    boxes = body.get("boxes") if isinstance(body.get("boxes"), list) else None
    box = body.get("box") if isinstance(body.get("box"), dict) else None
    run_sync = bool(body.get("sync", False))

    def _run():
        try:
            with _lock:
                item.update(status="running", progress=0.05, stage="Removing watermark…", error="")

            def _prog(f: float):
                with _lock:
                    item["progress"] = round(max(0.05, min(0.96, float(f))), 3)

            watermark.remove_watermark(
                item["src"], item["out"],
                preset=preset, method=method, box=box, boxes=boxes, on_progress=_prog,
            )
            saved_path = ""
            if item.get("original_path"):
                orig = Path(item["original_path"])
                out_ext = orig.suffix.lower() if orig.suffix.lower() in IMAGE_EXTS else ".mp4"
                target = orig.parent / f"{orig.stem}_no_watermark{out_ext}"
                if target.exists():
                    target = orig.parent / f"{orig.stem}_no_watermark_{int(time.time())}{out_ext}"
                shutil.copy2(str(item["out"]), str(target))
                saved_path = str(target)
            with _lock:
                item.update(
                    status="done", progress=1.0, stage="Done", error="",
                    saved_path=saved_path, version=item["version"] + 1,
                )
        except Exception as e:  # noqa: BLE001
            with _lock:
                item.update(status="error", stage="Failed", error=str(e))

    if run_sync:
        _run()
        if item["status"] == "error":
            raise HTTPException(409, item["error"])
        return {"item": _public_item(item)}

    with _lock:
        item.update(status="running", progress=0.05, stage="Removing watermark…", error="")
    threading.Thread(target=_run, daemon=True).start()
    return {"item": _public_item(item), "queued": True}


@app.get("/api/items/{sid}/status")
def item_status(sid: str):
    return {"item": _public_item(_get_item(sid))}


@app.get("/api/items/{sid}/video")
def item_video(sid: str):
    item = _get_item(sid)
    if not item["out"].is_file():
        raise HTTPException(404, "Cleaned file is not ready yet.")
    if item.get("is_image"):
        ext = item["out"].suffix.lower()
        mime = {
            ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
            ".webp": "image/webp", ".bmp": "image/bmp", ".tiff": "image/tiff", ".tif": "image/tiff",
        }.get(ext, "image/jpeg")
        return FileResponse(item["out"], media_type=mime, headers={"Cache-Control": "no-store"})
    return FileResponse(item["out"], media_type="video/mp4", headers={"Cache-Control": "no-store"})


@app.get("/api/items/{sid}/download")
def item_download(sid: str):
    item = _get_item(sid)
    if not item["out"].is_file():
        raise HTTPException(404, "Cleaned file is not ready yet.")
    if item.get("is_image"):
        dl_name = f"{Path(item['name']).stem}_no_watermark{item['out'].suffix}"
        ext = item["out"].suffix.lower()
        mime = {
            ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
            ".webp": "image/webp", ".bmp": "image/bmp", ".tiff": "image/tiff", ".tif": "image/tiff",
        }.get(ext, "image/jpeg")
        return FileResponse(item["out"], media_type=mime, filename=dl_name)
    dl_name = f"{Path(item['name']).stem}_no_watermark.mp4"
    return FileResponse(item["out"], media_type="video/mp4", filename=dl_name)


@app.post("/api/items/{sid}/open-folder")
def item_open_folder(sid: str):
    item = _get_item(sid)
    target = Path(item["saved_path"]) if item.get("saved_path") else item["out"]
    if not target.exists():
        raise HTTPException(404, "Output file not found.")
    if os.name == "nt":
        subprocess.Popen(["explorer", "/select,", str(target)])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(target)])
    else:
        subprocess.Popen(["xdg-open", str(target.parent)])
    return {"ok": True}


def _is_wm_running(port: int) -> bool:
    try:
        import urllib.request, json
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=1.0) as r:
            return json.loads(r.read().decode("utf-8")).get("app") == "WatermarkRemover"
    except Exception:  # noqa: BLE001
        return False


def _pick_port(preferred: int = 8790) -> int:
    for p in (preferred, *range(preferred + 1, preferred + 20)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    return preferred


def _open_in_browser(url: str, port: int):
    # Wait until uvicorn is actually accepting connections before opening browser tab
    for _ in range(40):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                break
        time.sleep(0.15)
    if os.name == "nt":
        try:
            os.startfile(url)
            return
        except OSError:
            pass
    webbrowser.open(url, new=2)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    preferred = int(argv[argv.index("--port") + 1]) if "--port" in argv else int(os.environ.get("WM_PORT", "8790"))
    if _is_wm_running(preferred):
        url = f"http://127.0.0.1:{preferred}"
        print(f"\n  Watermark Remover already running at:  {url}\n", flush=True)
        if "--no-browser" not in argv:
            _open_in_browser(url, preferred)
        return
    port = _pick_port(preferred)
    url = f"http://127.0.0.1:{port}"
    print(f"\n  Watermark Remover running at:  {url}\n", flush=True)
    if "--no-browser" not in argv:
        threading.Thread(target=_open_in_browser, args=(url, port), daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
