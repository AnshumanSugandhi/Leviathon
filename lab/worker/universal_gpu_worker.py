"""lab/worker/universal_gpu_worker.py — Colab/Kaggle GPU Render Worker for Leviation Lab.

Serves FastAPI endpoints matching the exact contract in colab/leviathon_final_t4_gpu_worker.ipynb:
- GET /health
- POST /render (sends props, audio, frames)
- GET /render/{job_id} (poll status)
- GET /render/{job_id}/frames/{filename} (serve uploaded frames)

Engine routing:
- remotion-3d -> engines/remotion-3d (Cartoon3DShort)
- remotion-2d-chaipter -> engines/remotion-2d-chaipter (Deadlock2DShort)
- remotion-cel -> engines/remotion-cel (CELAnimeShort)

Hardcodes the verified zero-flicker T4 flags:
    --gl=angle-egl --chrome-mode=headless-shell --concurrency=1 --image-format=png

Supports:
- Server mode: --host 127.0.0.1 --port 8899 (for Colab T4 + cloudflared)
- Batch CLI mode: --batch-dir <folder> (for Kaggle T4 burst runs without persistent tunnels)
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import argparse
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fastapi import FastAPI, Response

try:
    from fastapi import FastAPI, File, Form, HTTPException, UploadFile
    from fastapi.responses import FileResponse
except ImportError:
    FPS = FastAPI


# --------------------------------------------------------------------------------------------
# Engine configuration
# --------------------------------------------------------------------------------------------
ENGINE_PATHS = {
    "remotion-3d": Path("engines/remotion-3d"),
    "remotion-2d-chaipter": Path("engines/remotion-2d-chaipter"),
    "remotion-cel": Path("engines/remotion-cel"),
}
DEFAULT_ENGINE = "remotion-3d"
DEFAULT_COMPOSITION = "Cartoon3DShort"
CELL_2D_COMPOSITION = "Deadlock2DShort"
CEL_ANIME_COMPOSITION = "CELAnimeShort"

# Zero-flicker T4 flags hard-fixed
ZERO_FLICKER_FLAGS = [
    "--gl=angle-egl",
    "--chrome-mode=headless-shell",
    "--concurrency=1",
    "--image-format=png",
]
REMOTION_TIMEOUT_MS = str(int(os.environ.get("REMOTION_TIMEOUT_MS") or "300000"))  # 5 minutes
CHROMIUM_OPTS = "--no-sandbox,--disable-dev-shm-usage"


# --------------------------------------------------------------------------------------------
# FastAPI app
# --------------------------------------------------------------------------------------------
app = FastAPI(title="Leviathon Universal GPU Worker (Lab Mode)")


def _rewrite_frame_urls(obj: Any, job_id: str, frame_names: set[str]) -> Any:
    """Rewrite local Windows/Unix paths or relative filenames to local HTTP URLs served by this worker."""
    if not frame_names:
        return obj
    if isinstance(obj, dict):
        return {k: _rewrite_frame_urls(v, job_id, frame_names) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_rewrite_frame_urls(v, job_id, frame_names) for v in obj]
    if isinstance(obj, str) and obj:
        clean = obj.split("?", 1)[0].split("#", 1)[0]
        base = clean.replace("\\", "/").rsplit("/", 1)[-1]
        if base in frame_names:
            from config import BASE_DIR

            if BASE_DIR:
                # Use relative path if running in repo
                return f"http://127.0.0.1:8899/render/{job_id}/frames/{base}"
            return f"http://127.0.0.1:8899/render/{job_id}/frames/{base}"
    return obj


# --------------------------------------------------------------------------------------------
# Job tracking
# --------------------------------------------------------------------------------------------
_render_lock = threading.Lock()
_render_jobs: dict[str, dict[str, Any]] = {}
_render_semaphore = threading.Semaphore(1)


# --------------------------------------------------------------------------------------------
# Render helper
# --------------------------------------------------------------------------------------------
def _detect_gpu() -> tuple[bool, str]:
    if os.environ.get("FORCE_CPU", "").strip().lower() in ("1", "true", "yes"):
        return False, ""
    smi = shutil.which("nvidia-smi")
    if smi:
        try:
            r = subprocess.run(
                [smi, "--query-gpu=name", "--format=csv,noheader"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            name = (r.stdout or "").strip().splitlines()[0].strip() if r.returncode == 0 and r.stdout.strip() else ""
            if name:
                return True, name
        except Exception:
            pass
    return False, ""


# --------------------------------------------------------------------------------------------
# Render command builder (single source of truth for zero-flicker flags)
# --------------------------------------------------------------------------------------------
def build_render_cmd(
    engine: str,
    composition: str,
    props_path: str,
    out_path: str,
    quality: str = "hd",
) -> list[str]:
    """Build the npx remotion render command with mandatory zero-flicker flags.

    Always includes:
      --gl=angle-egl --chrome-mode=headless-shell --concurrency=1 --image-format=png
    regardless of engine or composition.
    """
    scale = 1.0 if quality == "hd" else 0.5
    cmd = [
        "uv run", "npx", "remotion", "render", "src/index.ts", composition, str(out_path),
        "--props", str(props_path),
        "--codec", "h264", "--crf", "16", "--scale", str(scale),
    ]
    cmd.extend(ZERO_FLICKER_FLAGS)
    cmd.extend([
        "--timeout", REMOTION_TIMEOUT_MS,
        "--chromium-options", CHROMIUM_OPTS,
    ])
    return cmd


# --------------------------------------------------------------------------------------------
# Render execution
# --------------------------------------------------------------------------------------------

def _run_render(
    job_id: str,
    work: Path,
    props_path: Path,
    audio_path: Path,
    engine: str,
    composition: str,
    scale: float,
) -> None:
    with _render_semaphore:
        started_at = time.time()
        is_2d = composition in (CELL_2D_COMPOSITION,)

        with _render_lock:
            _render_jobs[job_id].update(
                status="running",
                stage=f"Rendering {engine} ({composition})",
                render_started_at=started_at,
                frames_rendered=0,
                frames_total=0,
            )
        try:
            raw_mp4 = work / "raw.mp4"
            final_mp4 = work / "final.mp4"
            work_dir = Path("engines") / str(engine.replace("-", " "))

            cmd = build_render_cmd(engine, composition, str(props_path), str(raw_mp4), quality)

            print(f"[render:{job_id[:8]}] starting ({engine}, comp={composition})", flush=True)
            tail: list[str] = []
            proc = subprocess.Popen(
                cmd,
                cwd=str(work_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            assert proc.stdout is not None
            for raw_line in proc.stdout:
                line = raw_line.rstrip()
                if line:
                    print(f"[render:{job_id[:8]}] {line}", flush=True)
                    tail.append(line)
                    if is_2d:
                        # Simulate frame progress for 2D
                        total_frames = 13
                        import re as re_mod
                        m = re_mod.search(r"Rendering (\d+)/(\d+)", line)
                        if m:
                            cur, tot = int(m.group(1)), int(m.group(2))
                            with _render_lock:
                                _render_jobs[job_id].update(
                                    frames_rendered=cur,
                                    frames_total=tot,
                                    stage=f"Rendering ({cur}/{tot})",
                                )
                    else:
                        # 3D: no simulated progress for now
                        pass
            rc = proc.wait(timeout=3600)
            if rc != 0 or not raw_mp4.is_file():
                raise RuntimeError("Remotion render failed:\n" + "\n".join(tail)[-2000:])

            with _render_lock:
                _render_jobs[job_id].update(stage="Muxing audio")
            mux = subprocess.run([
                "ffmpeg", "-y", "-v", "error",
                "-i", str(raw_mp4), "-i", str(audio_path),
                "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-shortest", "-movflags", "+faststart", str(final_mp4),
            ], capture_output=True, text=True)
            if mux.returncode != 0 or not final_mp4.is_file():
                raise RuntimeError("FFmpeg mux failed: " + mux.stderr[-500:])

            total_s = int(time.time() - started_at)
            print(f"[render:{job_id[:8]}] DONE in {total_s}s -> {final_mp4}", flush=True)
            with _render_lock:
                _render_jobs[job_id].update(status="done", stage=f"Ready ({total_s}s)", path=str(final_mp4))
        except Exception as e:
            print(f"[render:{job_id[:8]}] ERROR: {e}", flush=True)
            with _render_lock:
                _render_jobs[job_id].update(status="error", stage="Failed", error=str(e)[-2000:])


def _cleanup_old_jobs(max_age_sec: int = 7200) -> None:
    now = time.time()
    stale: list[tuple[str, str]] = []
    with _render_lock:
        for jid, info in list(_render_jobs.items()):
            if info.get("status") in ("done", "error") and (now - float(info.get("created", now))) > max_age_sec:
                stale.append((jid, str(info.get("work_dir") or "")))
                _render_jobs.pop(jid, None)
    for _, wdir in stale:
        if wdir and os.path.isdir(wdir):
            shutil.rmtree(wdir, ignore_errors=True)


# --------------------------------------------------------------------------------------------
# FastAPI routes
# --------------------------------------------------------------------------------------------
@app.get("/ping")
def ping() -> dict[str, Any]:
    return {"ok": True}


@app.get("/health")
def health() -> dict[str, Any]:
    engines_ready = {
        name: (epath / "src" / "index.ts").is_file()
        for name, epath in ENGINE_PATHS.items()
        if epath.is_dir()
    }
    has_gpu, gpu_name = _detect_gpu()
    compute_mode = "gpu" if has_gpu else "cpu"
    active = sum(1 for j in _render_jobs.values() if j.get("status") in ("queued", "running"))

    return {
        "ok": all(engines_ready.values()),
        "compute_mode": compute_mode,
        "gpu": gpu_name or None,
        "engines_ready": engines_ready,
        "default_engine": DEFAULT_ENGINE,
        "default_composition": DEFAULT_COMPOSITION,
        "cell_2d_composition": CELL_2D_COMPOSITION,
        "cel_anime_composition": CEL_ANIME_COMPOSITION,
        "active_renders": active,
        "platform": "kaggle" if os.environ.get("KAGGLE") or str(Path.cwd()).startswith("/kaggle") else "colab",
    }


@app.post("/render")
async def render(
    props: UploadFile = File(...),
    audio: UploadFile = File(...),
    frames: list[UploadFile] = File(default=[]),
    engine: str = Form(DEFAULT_ENGINE),
    composition: str = Form(DEFAULT_COMPOSITION),
    scale: float = Form(1.0),
) -> dict[str, Any]:
    engine = str(engine).strip().lower()
    if engine not in ENGINE_PATHS:
        raise HTTPException(400, f"Unsupported engine: {engine}. Supported: {list(ENGINE_PATHS.keys())}")
    if engine == "remotion-2d-chaipter":
        composition = CELL_2D_COMPOSITION
    elif engine == "remotion-cel":
        composition = CEL_ANIME_COMPOSITION

    if not (ENGINE_PATHS[engine] / "src" / "index.ts").is_file():
        raise HTTPException(409, f"Engine {engine} not ready — ensure engines/{engine}/src/index.ts exists.")

    _cleanup_old_jobs()

    job_id = uuid.uuid4().hex
    work = Path(tempfile.mkdtemp(prefix="lev_gpu_" + job_id[:6] + "_"))
    frames_dir = work / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    saved_frame_names: set[str] = set()
    for uf in frames or []:
        if not uf or not uf.filename:
            continue
        safe_name = Path(uf.filename.replace("\\", "/")).name
        if not safe_name:
            continue
        (frames_dir / safe_name).write_bytes(await uf.read())
        saved_frame_names.add(safe_name)

    raw_props = await props.read()
    if saved_frame_names:
        try:
            parsed = json.loads(raw_props.decode("utf-8"))
            rewritten = _rewrite_frame_urls(parsed, job_id, saved_frame_names)
            raw_props = json.dumps(rewritten, ensure_ascii=False).encode("utf-8")
        except Exception as e:
            print(f"[render:{job_id[:8]}] warning: props rewrite skipped ({e})", flush=True)

    props_path = work / "remotion_props.json"
    audio_path = work / "mix.wav"
    props_path.write_bytes(raw_props)
    audio_path.write_bytes(await audio.read())

    with _render_lock:
        _render_jobs[job_id] = {
            "job_id": job_id,
            "status": "queued",
            "stage": f"Queued (engine={engine}, comp={composition})",
            "engine": engine,
            "composition": composition,
            "error": None,
            "path": "",
            "work_dir": str(work),
            "frames_dir": str(frames_dir),
            "created": time.time(),
            "frames_rendered": 0,
            "frames_total": 0,
        }
    threading.Thread(
        target=_run_render,
        args=(job_id, work, props_path, audio_path, engine, composition, scale),
        daemon=True,
    ).start()
    return {"ok": True, "job_id": job_id, "status": "queued"}


@app.get("/render/{job_id}/frames/{filename}")
def render_frame(job_id: str, filename: str):
    job = _render_jobs.get(job_id)
    if not job or not job.get("frames_dir"):
        raise HTTPException(404, "Frame not found.")
    safe_name = Path(filename).name
    fp = Path(job["frames_dir"]) / safe_name
    if not fp.is_file():
        raise HTTPException(404, "Frame file missing.")
    return FileResponse(str(fp))


@app.get("/render/{job_id}")
def render_status(job_id: str):
    job = _render_jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Render job not found.")
    hidden = {"path", "work_dir", "frames_dir"}
    return {k: v for k, v in job.items() if k not in hidden}


@app.get("/render/{job_id}/result")
def render_result(job_id: str):
    job = _render_jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Render job not found.")
    if job.get("status") == "error":
        raise HTTPException(500, detail=str(job.get("error") or "Render failed."))
    if job.get("status") != "done":
        raise HTTPException(409, "Render is not ready: " + str(job.get("status")))
    path = job.get("path") or ""
    if not path or not Path(path).is_file():
        raise HTTPException(500, "Render job file missing.")
    return FileResponse(path, media_type="video/mp4", filename="final.mp4")


# --------------------------------------------------------------------------------------------
# Batch CLI entrypoint
# --------------------------------------------------------------------------------------------
def main_batch(batch_dir: str, engine: str = DEFAULT_ENGINE, composition: str = DEFAULT_COMPOSITION) -> None:
    """Run renders for all render_props.json / audio.mp3 pairs in batch_dir.

    Expects directory contract:
    - batch_dir/{episode_id}/render_props.json
    - batch_dir/{episode_id}/audio.mp3

    Returns 0 on success, non-zero if any render fails.
    """
    batch_path = Path(batch_dir)
    # Find all subdirectories with render_props.json
    episodes = []
    for ep_dir in batch_path.iterdir():
        if ep_dir.is_dir():
            props_file = ep_dir / "render_props.json"
            audio_file = ep_dir / "audio.mp3"
            if props_file.is_file() and audio_file.is_file():
                episodes.append((ep_dir.name, props_file, audio_file))
            else:
                print(f"[batch] Skipping {ep_dir.name} (missing render_props.json or audio.mp3)", flush=True)

    if not episodes:
        print("[batch] No valid episodes found in batch_dir", flush=True)
        return

    print(f"[batch] Found {len(episodes)} episode(s) to render", flush=True)

    for ep_name, props_file, audio_file in episodes:
        job_id = uuid.uuid4().hex
        work = Path(tempfile.mkdtemp(prefix="lev_gpu_" + job_id[:6] + "_"))
        try:
            shutil.copy2(props_file, work / "remotion_props.json")
            shutil.copy2(audio_file, work / "mix.wav")
            print(f"[batch] Rendering {ep_name}...", flush=True)
            _run_render(job_id, work, work / "remotion_props.json", work / "mix.wav", engine, composition, scale=1.0)
            # Wait for completion
            deadline = time.time() + 600
            while job_id in _render_jobs:
                with _render_lock:
                    status = _render_jobs.get(job_id, {}).get("status", "queued")
                print(f"[batch] {ep_name}: {status}", flush=True)
                if "done" in status:
                    break
                if "error" in status:
                    raise RuntimeError(f"{ep_name} failed: {status}")
                if time.time() >= deadline:
                    raise RuntimeError(f"{ep_name} timed out")
                time.sleep(2)
            final_mp4 = work / "final.mp4"
            if not final_mp4.is_file():
                raise RuntimeError(f"{ep_name} render failed — no final.mp4")
            dst_path = batch_path / ep_name / "final.mp4"
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(final_mp4), str(dst_path))
            print(f"[batch] {ep_name} DONE -> {dst_path}", flush=True)
        finally:
            if work.exists():
                shutil.rmtree(work, ignore_errors=True)

    print("[batch] All renders completed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Universal GPU Render Worker for Leviation Lab.")
    engine_group = parser.add_mutually_exclusive_group()
    engine_group.add_argument("--engine", choices=list(ENGINE_PATHS.keys()), default=DEFAULT_ENGINE)
    engine_group.add_argument("--batch-dir", help="Batch directory with render_props.json + audio.mp3 pairs")
    args = parser.parse_args()

    if args.batch_dir:
        main_batch(args.batch_dir, engine=args.engine)
    else:
        # Server mode — import from entry point or run uvicorn directly
        print("Running as FastAPI server (start with uvicorn: uvicorn universal_gpu_worker:app --host 127.0.0.1 --port 8899", flush=True)
        import uvicorn
        uvicorn.run(app, host="127.0.0.1", port=8899, log_level="info")
