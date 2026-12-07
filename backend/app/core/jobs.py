"""Thread-safe filesystem job store and background worker pool for Leviathon Studio."""
from __future__ import annotations

import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from .config import settings


class JobStore:
    def __init__(self, max_workers: int = 2):
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="leviathon-job")
        self._load_existing()

    def _load_existing(self) -> None:
        for meta in sorted(settings.jobs_dir.glob("*/job.json")):
            try:
                data = json.loads(meta.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(data, dict) or not data.get("id"):
                continue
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
            self._jobs[data["id"]] = data

    def create(
        self,
        options: dict[str, Any],
        status: str = "queued",
        stage: str = "Queued",
    ) -> dict[str, Any]:
        jid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8]
        jdir = settings.jobs_dir / jid
        (jdir / "clips").mkdir(parents=True, exist_ok=True)
        (jdir / "assets").mkdir(parents=True, exist_ok=True)

        job: dict[str, Any] = {
            "id": jid,
            "dir": str(jdir),
            "created": time.time(),
            "status": status,
            "stage": stage,
            "progress": 0.0,
            "title": str(options.get("topic") or "Untitled Short")[:120],
            "options": options,
            "layers": {
                "story": {"status": "pending", "model": "", "skills": []},
                "voice": {"status": "pending", "engine": "", "duration": 0.0},
                "visuals": {"status": "pending", "engine": "", "render_mode": options.get("render_mode", "local")},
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

    def list_all(self) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._jobs.values())
        return sorted(items, key=lambda j: j.get("created", 0), reverse=True)

    def submit(self, fn: Callable[[], None]) -> None:
        self._pool.submit(fn)


job_store = JobStore()
