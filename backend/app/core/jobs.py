"""Thread-safe filesystem job store and background worker pool for Leviathon Studio."""
from __future__ import annotations

import json
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from fastapi import HTTPException

from .config import ALLOWED_CHANNELS, DEFAULT_CHANNEL, settings


def normalize_channel_id(channel_id: str | None) -> str:
    cid = str(channel_id or "").strip().lower()
    return cid if cid in ALLOWED_CHANNELS else DEFAULT_CHANNEL


CHUPCHAAP_2D_MODE = "chupchaap-2d"
VISUAL_RENDER_MODES = ("3d_cartoon", "2d_frames", CHUPCHAAP_2D_MODE)
DEFAULT_VISUAL_RENDER_MODE = "3d_cartoon"
TWO_D_DEFAULT_CHANNELS = frozenset({"deadlock", "chitraverse"})
_VISUAL_RENDER_MODE_ALIASES = {
    "3d": "3d_cartoon",
    "3d_cartoon": "3d_cartoon",
    "cartoon_3d": "3d_cartoon",
    "2d": "2d_frames",
    "2d_frames": "2d_frames",
    "2dframe": "2d_frames",
    "deadlock_2d": "2d_frames",
    # ChupChaap 2D fast-beat engine (engines/chupchaap-2d, composition ChupChaap2DShort).
    "chupchaap-2d": CHUPCHAAP_2D_MODE,
    "chupchaap_2d": CHUPCHAAP_2D_MODE,
    "chupchaap2d": CHUPCHAAP_2D_MODE,
}


def default_visual_render_mode(channel_id: str | None = None) -> str:
    return "2d_frames" if str(channel_id or "").strip().lower() in TWO_D_DEFAULT_CHANNELS else DEFAULT_VISUAL_RENDER_MODE


def normalize_visual_render_mode(value: Any = None, channel_id: str | None = None) -> str:
    key = str(value or "").strip().lower()
    if key in _VISUAL_RENDER_MODE_ALIASES:
        return _VISUAL_RENDER_MODE_ALIASES[key]
    return default_visual_render_mode(channel_id)


def job_visual_render_mode(job: dict[str, Any] | None) -> str:
    if not isinstance(job, dict):
        return DEFAULT_VISUAL_RENDER_MODE
    options = job.get("options") if isinstance(job.get("options"), dict) else {}
    return normalize_visual_render_mode(
        job.get("render_mode") or options.get("visual_render_mode") or options.get("visual_mode"),
        channel_id=job.get("channel_id") or options.get("channel_id"),
    )


class JobStore:
    def __init__(self, max_workers: int = 1):
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        # Sequential worker pool (max_workers=1) so batch/local Remotion renders never OOM an 8GB laptop.
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="leviathon-job")
        self._load_existing()

    def _load_meta(self, meta: Path, inferred_channel: str | None = None) -> None:
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except Exception:
            return
        if not isinstance(data, dict) or not data.get("id"):
            return
        jid = str(data["id"])
        if jid in self._jobs:
            return
        opts = data.get("options") if isinstance(data.get("options"), dict) else {}
        cid = normalize_channel_id(data.get("channel_id") or opts.get("channel_id") or inferred_channel)
        data["channel_id"] = cid
        vrm = normalize_visual_render_mode(
            data.get("render_mode") or opts.get("visual_render_mode") or opts.get("visual_mode")
            or (opts.get("render_mode") if str(opts.get("render_mode") or "").strip().lower() in _VISUAL_RENDER_MODE_ALIASES else None),
            channel_id=cid,
        )
        data["render_mode"] = vrm
        if isinstance(data.get("options"), dict):
            data["options"].setdefault("channel_id", cid)
            data["options"]["visual_render_mode"] = vrm
        if not data.get("dir") or not Path(str(data["dir"])).exists():
            data["dir"] = str(meta.parent)
        # A job can only be "running" while this process owns the thread. Anything still
        # queued/running at startup died with the previous backend, so close it out instead
        # of leaving a phantom active job in the UI forever.
        if data.get("status") in ("queued", "running"):
            data["status"] = "error"
            data["stage"] = "Interrupted"
            data["error"] = (
                "Backend restarted while this job was running, so the render thread is gone. "
                "Re-launch the job."
            )
            try:
                meta.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            except Exception:
                pass
        self._jobs[jid] = data

    def _load_existing(self) -> None:
        # 1. v3 multi-channel layout: data/outputs/<channel_id>/<job_id>/job.json
        for meta in sorted(settings.outputs_dir.glob("*/*/job.json")):
            parent_channel = meta.parent.parent.name
            inferred = parent_channel if parent_channel in ALLOWED_CHANNELS else None
            self._load_meta(meta, inferred_channel=inferred)

        # 2. Legacy outputs layout: data/outputs/<job_id>/job.json
        for meta in sorted(settings.outputs_dir.glob("*/job.json")):
            self._load_meta(meta, inferred_channel=DEFAULT_CHANNEL)

        # 3. Legacy v2 jobs layout: data/jobs/<job_id>/job.json
        for meta in sorted(settings.jobs_dir.glob("*/job.json")):
            self._load_meta(meta, inferred_channel=DEFAULT_CHANNEL)

    def create(
        self,
        options: dict[str, Any],
        status: str = "queued",
        stage: str = "Queued",
        channel_id: str | None = None,
    ) -> dict[str, Any]:
        cid = normalize_channel_id(channel_id or options.get("channel_id"))
        opts = {**options, "channel_id": cid}
        vrm = normalize_visual_render_mode(
            opts.get("visual_render_mode") or opts.get("visual_mode") or opts.get("render_mode_visual")
            or (opts.get("render_mode") if str(opts.get("render_mode") or "").strip().lower() in _VISUAL_RENDER_MODE_ALIASES else None),
            channel_id=cid,
        )
        opts["visual_render_mode"] = vrm
        if str(opts.get("render_mode") or "").strip().lower() in _VISUAL_RENDER_MODE_ALIASES:
            opts["render_mode"] = "auto"
        elif not opts.get("render_mode"):
            opts["render_mode"] = "auto"
        jid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8]
        jdir = settings.outputs_dir / cid / jid
        (jdir / "clips").mkdir(parents=True, exist_ok=True)
        (jdir / "assets").mkdir(parents=True, exist_ok=True)
        (jdir / "frames").mkdir(parents=True, exist_ok=True)

        job: dict[str, Any] = {
            "id": jid,
            "channel_id": cid,
            "render_mode": vrm,
            "dir": str(jdir),
            "created": time.time(),
            "status": status,
            "stage": stage,
            "progress": 0.0,
            "title": str(opts.get("topic") or "Untitled Short")[:120],
            "options": opts,
            "layers": {
                "story": {"status": "pending", "model": "", "skills": []},
                "voice": {"status": "pending", "engine": "", "duration": 0.0},
                "visuals": {"status": "pending", "engine": "", "render_mode": opts.get("render_mode", "local"), "visual_render_mode": vrm},
                "thumbnail": {"status": "pending", "engine": ""},
                "publish": {"status": "pending", "model": ""},
            },
            "script": None,
            "blueprint": None,
            "seo": None,
            "error": None,
        }
        self.save(job)
        return job

    def save(self, job: dict[str, Any]) -> None:
        with self._lock:
            self._jobs[job["id"]] = job
            p = Path(job["dir"]) / "job.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(job, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(p)

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._jobs.get(job_id)

    def delete(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return False
            if job.get("status") in ("running", "queued"):
                raise HTTPException(409, "Cannot delete a job that is currently running or queued.")
            cid = normalize_channel_id(job.get("channel_id"))
            candidates: list[Path] = []
            if job.get("dir"):
                candidates.append(Path(str(job["dir"])))
            candidates.extend([
                settings.outputs_dir / cid / job_id,
                settings.outputs_dir / job_id,
                settings.jobs_dir / job_id,
            ])
            for path in candidates:
                if path.exists() and path.is_dir():
                    shutil.rmtree(path, ignore_errors=True)
            self._jobs.pop(job_id, None)
            return True

    def list_all(
        self,
        channel_id: str | None = None,
        status: str | None = None,
        search: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._jobs.values())

        cid = str(channel_id or "").strip().lower()
        if cid and cid != "all":
            items = [j for j in items if normalize_channel_id(j.get("channel_id")) == cid]

        st = str(status or "").strip().lower()
        if st and st != "all":
            if st in ("running", "active"):
                items = [j for j in items if str(j.get("status") or "").lower() in ("running", "queued")]
            else:
                items = [j for j in items if str(j.get("status") or "").lower() == st]

        q = str(search or "").strip().lower()
        if q:
            items = [
                j
                for j in items
                if q in str(j.get("title") or "").lower()
                or q in str(j.get("stage") or "").lower()
                or q in str(j.get("id") or "").lower()
                or q in str((j.get("options") or {}).get("topic") or "").lower()
                or q in str(j.get("channel_id") or "").lower()
            ]

        return sorted(items, key=lambda j: j.get("created", 0), reverse=True)

    def submit(self, fn: Callable[[], None]) -> None:
        self._pool.submit(fn)


job_store = JobStore()
