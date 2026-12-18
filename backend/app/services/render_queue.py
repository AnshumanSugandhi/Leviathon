"""Multi-VM parallel render farm: per-VM FIFO queues with dedicated worker threads.

Each registered remote VM (``vm1``, ``vm2``, ...) owns one background thread draining
its own queue, so renders on different VMs run strictly in parallel while renders on
the same VM stay FIFO-sequential. Enqueue is a cheap in-memory append (<100ms); the
slow work (props preparation + remote/local render via ``renderer.py`` /
``worker_client.py`` / ``colab_client.py``) happens inside the worker thread and
streams ``stage`` / ``frames_rendered`` / ``frames_total`` back into the queue item.

Workers persist to ``data/render_workers.json``. A built-in ``local`` worker exists
as a fallback (render on this PC) and is only surfaced when no remote VM is
registered, so remote VMs stay primary for ``"auto"`` routing.
"""
from __future__ import annotations

import json
import queue as queue_module
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from ..core.config import settings

Executor = Callable[..., Any]
ProbeFn = Callable[..., dict[str, Any]]

LOCAL_WORKER_ID = "local"


class WorkerBusyError(RuntimeError):
    """Raised when removing a worker (or cancelling its running item) mid-render."""


def _slug(value: Any) -> str:
    text = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(value or "").strip()).strip("_").lower()
    return text


def _default_probe(url: str) -> dict[str, Any]:
    """Ping a VM's ``/health`` via the existing colab/worker clients (short timeout)."""
    if not str(url or "").strip():
        return {"connected": True, "gpu": ""}
    try:
        from ..engines import worker_client

        return worker_client.probe(str(url).strip().rstrip("/"), timeout_s=3.0)
    except Exception as exc:  # pragma: no cover - defensive
        return {"connected": False, "reason": str(exc)}


class _WorkerEntry:
    __slots__ = ("worker", "queue", "thread", "stop", "created_seq")

    def __init__(self, worker: dict[str, Any], created_seq: int):
        self.worker = worker
        self.queue: queue_module.Queue[str] = queue_module.Queue()
        self.thread: threading.Thread | None = None
        self.stop = threading.Event()
        self.created_seq = created_seq


class RenderFarmManager:
    """Thread-safe registry of render VMs, each with its own FIFO worker thread."""

    def __init__(
        self,
        workers_file: Path | str | None = None,
        executor: Executor | None = None,
        probe_fn: ProbeFn | None = None,
        start_threads: bool = True,
    ):
        self.workers_file = Path(workers_file) if workers_file is not None else settings.data_dir / "render_workers.json"
        # Public + monkeypatchable: tests may assign ``manager.executor`` / ``manager.probe_fn``.
        self.executor: Executor = executor or self._default_executor
        self.probe_fn: ProbeFn = probe_fn or _default_probe
        self._start_threads = start_threads
        self._lock = threading.RLock()
        self._workers: dict[str, _WorkerEntry] = {}
        self._items: dict[str, dict[str, Any]] = {}
        self._seq = 0
        self._load_workers()

    # -- persistence -------------------------------------------------------

    def _load_workers(self) -> None:
        try:
            if self.workers_file.is_file():
                data = json.loads(self.workers_file.read_text(encoding="utf-8"))
            else:
                data = []
        except Exception:
            data = []
        records = data.get("workers") if isinstance(data, dict) else data
        if not isinstance(records, list):
            records = []
        for raw in records:
            if not isinstance(raw, dict):
                continue
            worker_id = _slug(raw.get("worker_id") or raw.get("name") or "")
            if not worker_id or worker_id == LOCAL_WORKER_ID:
                continue
            worker = {
                "worker_id": worker_id,
                "name": str(raw.get("name") or worker_id),
                "url": str(raw.get("url") or "").strip().rstrip("/"),
                "status": str(raw.get("status") or ("offline" if raw.get("url") else "online")),
                "gpu": str(raw.get("gpu") or ""),
                "active_job_id": None,
            }
            self._register_entry(worker, persist=False, start=self._start_threads)

    def _persist(self) -> None:
        records = [
            {
                "worker_id": e.worker["worker_id"],
                "name": e.worker["name"],
                "url": e.worker["url"],
                "status": e.worker["status"],
                "gpu": e.worker.get("gpu") or "",
            }
            for e in self._workers.values()
            if e.worker["worker_id"] != LOCAL_WORKER_ID
        ]
        try:
            self.workers_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.workers_file.with_suffix(".tmp")
            tmp.write_text(json.dumps({"workers": records}, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.workers_file)
        except Exception:
            pass

    # -- registry ----------------------------------------------------------

    def _next_seq(self) -> int:
        self._seq += 1
        return self._seq

    def _register_entry(self, worker: dict[str, Any], persist: bool = True, start: bool = True) -> _WorkerEntry:
        worker_id = worker["worker_id"]
        existing = self._workers.get(worker_id)
        if existing is not None:
            existing.worker.update(worker)
            existing.worker["worker_id"] = worker_id
            if persist:
                self._persist()
            return existing
        entry = _WorkerEntry(dict(worker), self._next_seq())
        self._workers[worker_id] = entry
        if start and self._start_threads:
            self._start_worker_thread(entry)
        if persist:
            self._persist()
        return entry

    def _start_worker_thread(self, entry: _WorkerEntry) -> None:
        if entry.thread is not None and entry.thread.is_alive():
            return
        entry.stop.clear()
        thread = threading.Thread(
            target=self._worker_loop,
            args=(entry.worker["worker_id"],),
            daemon=True,
            name=f"farm-{entry.worker['worker_id']}",
        )
        entry.thread = thread
        thread.start()

    def _ensure_local(self) -> _WorkerEntry:
        entry = self._workers.get(LOCAL_WORKER_ID)
        if entry is None:
            worker = {
                "worker_id": LOCAL_WORKER_ID,
                "name": "local",
                "url": "",
                "status": "online",
                "gpu": "",
                "active_job_id": None,
            }
            entry = _WorkerEntry(worker, self._next_seq())
            self._workers[LOCAL_WORKER_ID] = entry
            if self._start_threads:
                self._start_worker_thread(entry)
        return entry

    def _remote_entries(self) -> list[_WorkerEntry]:
        return [e for e in self._workers.values() if e.worker["worker_id"] != LOCAL_WORKER_ID]

    def _visible_entries(self) -> list[_WorkerEntry]:
        remote = self._remote_entries()
        if remote:
            return sorted(remote, key=lambda e: e.created_seq)
        local = self._workers.get(LOCAL_WORKER_ID)
        return [local] if local is not None else []

    def upsert_worker(
        self,
        name: str | None = None,
        url: str | None = None,
        worker_id: str | None = None,
        gpu: str | None = None,
    ) -> dict[str, Any]:
        """Add or update a VM, ping ``/health``, persist, and start its worker thread."""
        clean_url = str(url or "").strip().rstrip("/")
        raw_id = _slug(worker_id or name or "")
        clean_name = str(name or "").strip() or raw_id
        if not raw_id:
            # Auto-name vm1, vm2, ... (first unused number).
            n = 1
            while f"vm{n}" in self._workers:
                n += 1
            raw_id = f"vm{n}"
            clean_name = raw_id
        if raw_id == LOCAL_WORKER_ID:
            entry = self._ensure_local()
            if clean_url:
                entry.worker["url"] = clean_url
            return dict(entry.worker)

        health: dict[str, Any] = {}
        if clean_url:
            try:
                health = dict(self.probe_fn(clean_url) or {})
            except Exception as exc:
                health = {"connected": False, "reason": str(exc)}
            connected = bool(health.get("connected"))
            status = "online" if connected else "offline"
            resolved_gpu = str(gpu or health.get("gpu") or "")
        else:
            status = "online"
            resolved_gpu = str(gpu or "")
            health = {"connected": True}

        worker = {
            "worker_id": raw_id,
            "name": clean_name,
            "url": clean_url,
            "status": status,
            "gpu": resolved_gpu,
            "active_job_id": None,
        }
        with self._lock:
            existing = self._workers.get(raw_id)
            if existing is not None:
                running_job = existing.worker.get("active_job_id")
                existing.worker.update(worker)
                existing.worker["worker_id"] = raw_id
                existing.worker["active_job_id"] = running_job
                if existing.worker["status"] != "busy":
                    pass
                elif running_job:
                    existing.worker["status"] = "busy"
                self._persist()
                entry = existing
            else:
                entry = self._register_entry(worker, persist=True, start=True)
        out = dict(entry.worker)
        if health:
            out["health"] = health
            out["connected"] = bool(health.get("connected", status == "online"))
            if health.get("reason"):
                out["reason"] = str(health["reason"])
        return out

    # Backwards-friendly aliases.
    add_worker = upsert_worker
    register_worker = upsert_worker

    def get_worker(self, worker_id: str) -> dict[str, Any] | None:
        wid = _slug(worker_id)
        with self._lock:
            entry = self._workers.get(wid)
            if entry is None and wid == LOCAL_WORKER_ID:
                return dict(self._ensure_local().worker)
            return dict(entry.worker) if entry else None

    def remove_worker(self, worker_id: str) -> dict[str, Any]:
        wid = _slug(worker_id)
        if wid == LOCAL_WORKER_ID:
            raise ValueError("The built-in local worker cannot be removed.")
        with self._lock:
            entry = self._workers.get(wid)
            if entry is None:
                raise KeyError(f"Worker '{worker_id}' not found.")
            if entry.worker.get("active_job_id") or entry.worker.get("status") == "busy":
                raise WorkerBusyError(f"Worker '{wid}' is currently running a render and cannot be removed.")
            # Any queued items for this VM are cancelled (thread is going away).
            for item in self._items.values():
                if item.get("worker_id") == wid and item.get("status") == "queued":
                    item["status"] = "cancelled"
                    item["stage"] = "Cancelled"
                    item["updated_at"] = time.time()
            entry.stop.set()
            thread = entry.thread
            del self._workers[wid]
            self._persist()
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.0)
        return {"worker_id": wid}

    # -- queueing ----------------------------------------------------------

    def _queue_load_locked(self, worker_id: str) -> tuple[int, int]:
        queued = sum(1 for i in self._items.values() if i.get("worker_id") == worker_id and i.get("status") == "queued")
        running = sum(1 for i in self._items.values() if i.get("worker_id") == worker_id and i.get("status") == "running")
        return queued, running

    def pick_worker(self, worker_id: str | None = None) -> _WorkerEntry:
        requested = _slug(worker_id or "")
        with self._lock:
            if requested and requested != "auto":
                entry = self._workers.get(requested)
                if entry is None:
                    if requested == LOCAL_WORKER_ID:
                        return self._ensure_local()
                    raise KeyError(f"Worker '{worker_id}' not found.")
                return entry
            # "auto": shortest queue (queued first, then running) among remote VMs;
            # fall back to the built-in local worker when no remote VM is registered.
            candidates = self._remote_entries()
            if not candidates:
                return self._ensure_local()
            def load(entry: _WorkerEntry) -> tuple[int, int, int]:
                queued, running = self._queue_load_locked(entry.worker["worker_id"])
                return (queued + running, queued, entry.created_seq)

            return min(candidates, key=load)

    def enqueue(
        self,
        worker_id: str | None = None,
        job_id: str = "",
        scale: float | None = None,
        concurrency: int | None = None,
        episode_title: str | None = None,
        composition_id: str | None = None,
        quality: str | None = None,
    ) -> dict[str, Any]:
        """Enqueue immediately (no ping/render inline) and return the queue item copy."""
        entry = self.pick_worker(worker_id)
        wid = entry.worker["worker_id"]
        resolved_scale = float(scale) if scale is not None else (0.5 if str(quality or "").lower() == "draft" else 1.0)
        title = str(episode_title or "").strip()
        resolved_composition = str(composition_id or "").strip() or None
        if not title or not resolved_composition:
            try:
                from ..core.jobs import job_store, job_visual_render_mode
                from ..engines.remotion_3d.renderer import composition_for_visual_mode

                job = job_store.get(str(job_id)) if job_id else None
                if job:
                    title = title or str(job.get("title") or "")
                    if not resolved_composition:
                        resolved_composition = composition_for_visual_mode(job_visual_render_mode(job))
            except Exception:
                pass
        if not resolved_composition:
            resolved_composition = "Cartoon3DShort"
        now = time.time()
        item: dict[str, Any] = {
            "queue_id": uuid.uuid4().hex,
            "worker_id": wid,
            "job_id": str(job_id or ""),
            "episode_title": title or str(job_id or "Untitled"),
            "composition_id": resolved_composition,
            "scale": resolved_scale,
            "concurrency": int(concurrency) if concurrency is not None else 0,
            "quality": str(quality or ("draft" if resolved_scale < 1.0 else "hd")),
            "status": "queued",
            "stage": "Queued",
            "frames_rendered": 0,
            "frames_total": 0,
            "output_url": "",
            "error": "",
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            self._items[item["queue_id"]] = item
            if self._start_threads:
                self._start_worker_thread(entry)
            entry.queue.put(item["queue_id"])
        return dict(item)

    def cancel_or_delete(self, queue_id: str) -> dict[str, Any]:
        """Queued -> ``cancelled`` (kept as a card); done/error/cancelled -> deleted."""
        with self._lock:
            item = self._items.get(queue_id)
            if item is None:
                raise KeyError(f"Queue item '{queue_id}' not found.")
            status = str(item.get("status") or "")
            if status == "running":
                raise WorkerBusyError("A running render cannot be cancelled from the queue; wait for it to finish.")
            if status == "queued":
                item["status"] = "cancelled"
                item["stage"] = "Cancelled"
                item["updated_at"] = time.time()
                return {"queue_id": queue_id, "status": "cancelled", "item": dict(item)}
            snapshot = dict(item)
            del self._items[queue_id]
            return {"queue_id": queue_id, "status": "deleted", "item": snapshot}

    # Endpoint-friendly aliases.
    delete_queue_item = cancel_or_delete
    cancel = cancel_or_delete

    def get_item(self, queue_id: str) -> dict[str, Any] | None:
        with self._lock:
            item = self._items.get(queue_id)
            return dict(item) if item else None

    def list_items(self, worker_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            items = [dict(i) for i in self._items.values() if worker_id is None or i.get("worker_id") == _slug(worker_id)]
        return sorted(items, key=lambda i: float(i.get("created_at") or 0))

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            if not self._remote_entries() and LOCAL_WORKER_ID not in self._workers:
                self._ensure_local()
            items = [dict(i) for i in sorted(self._items.values(), key=lambda x: float(x.get("created_at") or 0))]
            workers: list[dict[str, Any]] = []
            for entry in self._visible_entries():
                wid = entry.worker["worker_id"]
                queued, running = self._queue_load_locked(wid)
                own = [i for i in items if i.get("worker_id") == wid]
                workers.append(
                    {
                        **entry.worker,
                        "is_local": wid == LOCAL_WORKER_ID,
                        "queued_count": queued,
                        "running_count": running,
                        "queue": own,
                        "items": own,
                    }
                )
        return {"workers": workers, "items": items}

    def wait_idle(self, worker_id: str | None = None, timeout: float = 15.0) -> bool:
        """Block until no queued/running items remain (optionally for one worker)."""
        deadline = time.time() + timeout
        wid = _slug(worker_id) if worker_id else None
        while time.time() < deadline:
            with self._lock:
                active = any(
                    i.get("status") in ("queued", "running") and (wid is None or i.get("worker_id") == wid)
                    for i in self._items.values()
                )
            if not active:
                return True
            time.sleep(0.02)
        return False

    def shutdown(self) -> None:
        with self._lock:
            entries = list(self._workers.values())
        for entry in entries:
            entry.stop.set()
        for entry in entries:
            if entry.thread is not None and entry.thread.is_alive():
                entry.thread.join(timeout=1.0)

    # -- worker threads ----------------------------------------------------

    def _worker_loop(self, worker_id: str) -> None:
        while True:
            with self._lock:
                entry = self._workers.get(worker_id)
            if entry is None or entry.stop.is_set():
                return
            try:
                queue_id = entry.queue.get(timeout=0.2)
            except queue_module.Empty:
                continue
            try:
                self._run_item(entry, queue_id)
            finally:
                try:
                    entry.queue.task_done()
                except Exception:
                    pass

    def _run_item(self, entry: _WorkerEntry, queue_id: str) -> None:
        with self._lock:
            item = self._items.get(queue_id)
            if item is None or item.get("status") != "queued":
                return
            item["status"] = "running"
            item["stage"] = "Starting…"
            item["updated_at"] = time.time()
            entry.worker["active_job_id"] = item.get("job_id") or None
            prev_status = str(entry.worker.get("status") or "online")
            base_status = prev_status if prev_status not in ("busy",) else "online"
            entry.worker["status"] = "busy"
            item_snapshot = dict(item)
            worker_snapshot = dict(entry.worker)

        def on_progress(value: Any = None, *args: Any, **kwargs: Any) -> None:
            frames_rendered = kwargs.get("frames_rendered")
            frames_total = kwargs.get("frames_total")
            if args and frames_total is None and isinstance(args[0], (int, float)):
                frames_total = args[0]
            with self._lock:
                current = self._items.get(queue_id)
                if current is None or current.get("status") == "cancelled":
                    return
                if frames_total is not None:
                    try:
                        current["frames_total"] = int(frames_total)
                    except (TypeError, ValueError):
                        pass
                if frames_rendered is not None:
                    try:
                        current["frames_rendered"] = int(frames_rendered)
                    except (TypeError, ValueError):
                        pass
                elif value is not None:
                    try:
                        frac = float(value)
                    except (TypeError, ValueError):
                        frac = None
                    if frac is not None:
                        total = int(current.get("frames_total") or 0)
                        if frac > 1.0 and total == 0:
                            current["frames_rendered"] = int(frac)
                        elif total > 0:
                            current["frames_rendered"] = int(max(0.0, min(1.0, frac / 100.0 if frac > 1.0 else frac)) * total)
                        else:
                            current["frames_rendered"] = int(max(0.0, min(1.0, frac)) * 100) if frac <= 1.0 else int(frac)
                current["updated_at"] = time.time()

        def on_stage(text: Any = None, *args: Any, **kwargs: Any) -> None:
            frames_total = kwargs.get("frames_total")
            frames_rendered = kwargs.get("frames_rendered")
            with self._lock:
                current = self._items.get(queue_id)
                if current is None or current.get("status") == "cancelled":
                    return
                if text:
                    current["stage"] = str(text)
                if frames_total is not None:
                    try:
                        current["frames_total"] = int(frames_total)
                    except (TypeError, ValueError):
                        pass
                if frames_rendered is not None:
                    try:
                        current["frames_rendered"] = int(frames_rendered)
                    except (TypeError, ValueError):
                        pass
                current["updated_at"] = time.time()

        try:
            executor = self.executor
            result = executor(item_snapshot, worker_snapshot, on_progress, on_stage)
            output_url = ""
            result_total = None
            result_composition = None
            if isinstance(result, dict):
                output_url = str(result.get("output_url") or result.get("video_url") or "")
                if result.get("frames_total") is not None:
                    result_total = result.get("frames_total")
                result_composition = result.get("composition_id")
                if result.get("final_mp4") and not output_url and item_snapshot.get("job_id"):
                    output_url = f"/api/jobs/{item_snapshot['job_id']}/video"
            elif isinstance(result, str):
                output_url = result
            if not output_url and item_snapshot.get("job_id"):
                output_url = f"/api/jobs/{item_snapshot['job_id']}/video"
            with self._lock:
                current = self._items.get(queue_id)
                if current is not None and current.get("status") != "cancelled":
                    current["status"] = "done"
                    current["stage"] = "Done"
                    current["output_url"] = output_url
                    current["error"] = ""
                    if result_total is not None:
                        try:
                            current["frames_total"] = int(result_total)
                        except (TypeError, ValueError):
                            pass
                    if result_composition:
                        current["composition_id"] = str(result_composition)
                    total = int(current.get("frames_total") or 0)
                    if total > 0:
                        current["frames_rendered"] = total
                    current["updated_at"] = time.time()
        except Exception as exc:
            with self._lock:
                current = self._items.get(queue_id)
                if current is not None and current.get("status") != "cancelled":
                    current["status"] = "error"
                    current["stage"] = "Failed"
                    current["error"] = str(exc)[:1000]
                    current["updated_at"] = time.time()
        finally:
            with self._lock:
                entry.worker["active_job_id"] = None
                # Back to the worker's own health state (busy was only the running flag).
                entry.worker["status"] = "online" if entry.worker["worker_id"] == LOCAL_WORKER_ID else base_status

    # -- default (real) executor -------------------------------------------

    def _default_executor(
        self,
        item: dict[str, Any],
        worker: dict[str, Any],
        on_progress: Callable[..., None],
        on_stage: Callable[..., None],
    ) -> dict[str, Any]:
        """Render one job on ``worker`` reusing renderer.py + worker_client/colab_client.

        Remote VM: prepare props/mix locally via renderer internals, then
        ``worker_client.render(..., url=worker_url)`` uploads to that VM and
        downloads the MP4. Local worker: ``renderer.render_from_props(local)``.
        """
        from ..core.jobs import CHUPCHAAP_2D_MODE, job_store, job_visual_render_mode
        from ..engines import worker_client
        from ..engines.chupchaap_2d import blueprint as chupchaap_blueprint
        from ..engines.chupchaap_2d import renderer as chupchaap_renderer
        from ..engines.remotion_3d import director
        from ..engines.remotion_3d import renderer as remotion_renderer
        from ..engines.remotion_3d.schema import normalize_blueprint_shot_text

        job_id = str(item.get("job_id") or "")
        job = job_store.get(job_id) if job_id else None
        if not job:
            raise RuntimeError(f"Job '{job_id}' not found for farm render.")
        jdir = Path(str(job.get("dir") or ""))
        if not jdir.is_dir():
            raise RuntimeError(f"Job directory missing for '{job_id}'.")
        options = job.get("options") if isinstance(job.get("options"), dict) else {}

        script: dict[str, Any] = {}
        script_file = jdir / "script.json"
        if script_file.is_file():
            try:
                script = json.loads(script_file.read_text(encoding="utf-8"))
            except Exception:
                script = {}
        if not script and isinstance(job.get("script"), dict):
            script = dict(job["script"])
        if not script:
            raise RuntimeError(f"Job '{job_id}' has no storyboard (script.json) to render.")

        words: list[dict[str, Any]] = []
        words_file = jdir / "words.json"
        if words_file.is_file():
            try:
                loaded = json.loads(words_file.read_text(encoding="utf-8"))
                words = loaded if isinstance(loaded, list) else []
            except Exception:
                words = []
        voiceovers = job.get("voiceovers") or []
        master_wav = jdir / "assets" / "voice_master.wav"
        vrm = job_visual_render_mode(job)
        aspect = str(options.get("aspect_ratio") or options.get("aspect") or "9:16")
        quality = str(item.get("quality") or options.get("quality") or "hd").lower()
        if quality not in ("draft", "hd"):
            quality = "draft" if float(item.get("scale") or 1.0) < 1.0 else "hd"
        scale = float(item.get("scale") or remotion_renderer.scale_for(quality))
        concurrency = int(item.get("concurrency") or 0)

        blueprint: dict[str, Any]
        ep_file = jdir / "episode.json"
        if ep_file.is_file():
            blueprint = json.loads(ep_file.read_text(encoding="utf-8"))
        elif isinstance(job.get("blueprint"), dict) and job["blueprint"].get("shots"):
            blueprint = dict(job["blueprint"])
        else:
            blueprint = director.direct_episode(
                script=script,
                words=words,
                total_duration=remotion_renderer.resolve_episode_duration(
                    jdir, script, voiceovers=voiceovers,
                    master_wav=str(master_wav) if master_wav.is_file() else "",
                ),
                job_dir=jdir,
                aspect=aspect,
                fps=30,
                skill_ids=list(options.get("skill_ids") or ["cartoon_3d_short"]),
                voiceovers=voiceovers,
            )

        frames_total = int(blueprint.get("total_frames") or 0)
        if not frames_total and blueprint.get("shots"):
            frames_total = max(int(s.get("b") or 0) for s in blueprint["shots"] if isinstance(s, dict))
        composition_id = str(item.get("composition_id") or remotion_renderer.composition_for_visual_mode(vrm, blueprint))
        on_stage("Preparing farm render…", frames_total=frames_total)
        on_progress(0.05, frames_total=frames_total)

        description = f"Layer 3 · Farm render on {worker.get('name') or worker.get('worker_id')} ({quality.upper()})"
        try:
            job["status"] = "running"
            job["stage"] = description
            job["progress"] = 0.5
            job.setdefault("layers", {}).setdefault("visuals", {})["status"] = "running"
            job_store.save(job)
        except Exception:
            pass

        try:
            # ChupChaap 2D fast-beat engine: dedicated blueprint/props/SFX path
            # (engine embeds VO+SFX via --props; no ffmpeg mux, no frame uploads).
            if vrm == CHUPCHAAP_2D_MODE:
                caption_style = chupchaap_blueprint.normalize_caption_style(options.get("caption_style"))
                ep_file_ch = jdir / chupchaap_renderer.CHUPCHAAP_EPISODE_FILE
                if ep_file_ch.is_file():
                    blueprint = json.loads(ep_file_ch.read_text(encoding="utf-8"))
                elif isinstance(job.get("blueprint"), dict) and job["blueprint"].get("schema_version") == "chupchaap_2d/v1":
                    blueprint = dict(job["blueprint"])
                else:
                    blueprint = chupchaap_blueprint.build_chupchaap_blueprint(
                        script=script,
                        words=words,
                        total_duration=remotion_renderer.resolve_episode_duration(
                            jdir, script, voiceovers=voiceovers,
                            master_wav=str(master_wav) if master_wav.is_file() else "",
                        ),
                        job_dir=jdir,
                        aspect=aspect,
                        fps=30,
                        episode_id=job_id,
                        channel=str(job.get("channel_id") or ""),
                        law_title=chupchaap_blueprint.derive_law_title(
                            str(options.get("topic") or script.get("title") or "")
                        ),
                        title=str(script.get("title") or job.get("title") or ""),
                        caption_style=caption_style,
                    )
                bp_errors = chupchaap_blueprint.validate_chupchaap_blueprint(blueprint)
                if bp_errors:
                    raise RuntimeError("Invalid chupchaap_2d/v1 blueprint:\n- " + "\n- ".join(bp_errors[:12]))
                frames_total = int(blueprint.get("total_frames") or 0)
                on_stage("Rendering ChupChaap 2D…", frames_total=frames_total)
                worker_url = str(worker.get("url") or "").strip().rstrip("/")
                result = chupchaap_renderer.render_chupchaap_episode(
                    blueprint=blueprint,
                    words=words,
                    job_dir=jdir,
                    master_wav=str(master_wav) if master_wav.is_file() else "",
                    render_mode="colab" if worker_url else "local",
                    quality=quality,
                    caption_style=caption_style,
                    on_progress=lambda f: on_progress(f, frames_total=frames_total),
                    on_stage=lambda s: on_stage(s, frames_total=frames_total),
                    worker_url=worker_url or None,
                )
                final_mp4 = Path(result.get("final_mp4") or (jdir / "clips" / "final.mp4"))
                on_progress(1.0, frames_total=frames_total)
                job["layers"]["visuals"].update(
                    status="done",
                    engine=str(result.get("engine") or "chupchaap_2d"),
                    visual_render_mode=vrm,
                    scale=result.get("scale") or 1.0,
                )
                job["blueprint"] = result.get("blueprint") or blueprint
                job["status"] = "done"
                job["stage"] = "Ready"
                job["progress"] = 1.0
                job["error"] = None
                job_store.save(job)
                return {
                    "output_url": f"/api/jobs/{job_id}/video",
                    "final_mp4": str(final_mp4),
                    "composition_id": chupchaap_renderer.CHUPCHAAP_COMPOSITION,
                    "frames_total": frames_total,
                    "scale": result.get("scale") or 1.0,
                }

            audio_path = master_wav
            probed_dur = 0.0
            if audio_path.is_file():
                from ..core.media import probe

                probed_dur = float(probe(audio_path).get("duration") or 0.0)
            if probed_dur > 0.0:
                blueprint = remotion_renderer.sync_episode_to_voiceovers(
                    blueprint, list(voiceovers or []), probed_dur,
                    aligner=str((job.get("layers") or {}).get("voice", {}).get("engine") or "custom-vo")
                    if isinstance((job.get("layers") or {}).get("voice"), dict) else "custom-vo",
                )
                frames_total = int(blueprint.get("total_frames") or frames_total)
            blueprint = remotion_renderer._with_persisted_cast(blueprint)  # noqa: SLF001 - shared prep
            blueprint = normalize_blueprint_shot_text(blueprint)
            blueprint = {**blueprint, "aspect": aspect, "visual_render_mode": vrm}
            fps = max(1, int(blueprint.get("fps") or 30))
            dur_for_audio = max(probed_dur, float(blueprint.get("total_frames") or frames_total or 900) / float(fps))
            bgm_wav = remotion_renderer._ensure_bgm_wav(jdir, dur_for_audio, str(options.get("bgm_path") or ""))  # noqa: SLF001
            jdir.mkdir(parents=True, exist_ok=True)
            (jdir / "episode.json").write_text(json.dumps(blueprint, indent=2, ensure_ascii=False), encoding="utf-8")
            remotion_renderer._write_props(  # noqa: SLF001
                blueprint, words, jdir,
                master_wav=str(master_wav) if master_wav.is_file() else "",
                reset_style=False,
                caption_config=options.get("caption_config") or None,
                add_sfx=True, bgm=True, bgm_wav=bgm_wav,
                aspect_ratio=aspect, visual_render_mode=vrm,
            )
            frames_total = int(blueprint.get("total_frames") or frames_total)
            on_stage("Rendering on VM…", frames_total=frames_total)

            def _progress(frac: float, **_kw: Any) -> None:
                on_progress(frac, frames_total=frames_total)

            def _stage(text: str, **_kw: Any) -> None:
                on_stage(text, frames_total=frames_total)

            final_mp4 = jdir / "clips" / "final.mp4"
            final_mp4.parent.mkdir(parents=True, exist_ok=True)
            worker_url = str(worker.get("url") or "").strip().rstrip("/")
            if worker_url:
                mix_wav = jdir / "mix.wav"
                if mix_wav.is_file():
                    mix_render = remotion_renderer._mix_audio(  # noqa: SLF001
                        mix_wav, blueprint, jdir / "mix_render.wav",
                        add_sfx=False, bgm=False, bed_wav=None,
                    )
                else:
                    mix_render = mix_wav
                worker_client.render(
                    props_file=jdir / "remotion_props.json",
                    audio_wav=mix_render,
                    out_mp4=final_mp4,
                    scale=scale,
                    concurrency=concurrency,
                    url=worker_url,
                    on_progress=_progress,
                    on_stage=_stage,
                    composition_id=composition_id,
                    frames=remotion_renderer.sorted_frame_files(jdir) if vrm == "2d_frames" else None,
                )
                result_blueprint = blueprint
                render_scale = scale
                engine = "remotion_3d"
            else:
                result = remotion_renderer.render_from_props(
                    job_dir=jdir,
                    quality=quality,
                    render_mode="local",
                    on_progress=_progress,
                    on_stage=_stage,
                    visual_render_mode=vrm,
                )
                final_mp4 = Path(result.get("final_mp4") or final_mp4)
                result_blueprint = result.get("blueprint") or blueprint
                render_scale = float(result.get("scale") or scale)
                engine = str(result.get("engine") or "remotion_3d")
                composition_id = str(result.get("composition_id") or composition_id)

            on_progress(1.0, frames_total=frames_total)
            try:
                job["layers"]["visuals"].update(
                    status="done", engine=engine, visual_render_mode=vrm, scale=render_scale,
                )
                job["blueprint"] = result_blueprint
                job["status"] = "done"
                job["stage"] = "Ready"
                job["progress"] = 1.0
                job["error"] = None
                job_store.save(job)
            except Exception:
                pass
            return {
                "output_url": f"/api/jobs/{job_id}/video",
                "final_mp4": str(final_mp4),
                "composition_id": composition_id,
                "frames_total": frames_total,
                "scale": render_scale,
            }
        except Exception:
            try:
                job["layers"]["visuals"]["status"] = "error"
                job["status"] = "error"
                job["stage"] = "Failed"
                job_store.save(job)
            except Exception:
                pass
            raise


# Process-wide farm used by the Studio routes. Workers file lives under data/.
farm_manager = RenderFarmManager()


# --------------------------------------------------------------------------------------------
# Two-lane background render queue (Studio "Queue Render")
#
# Independent of the multi-VM farm above: exactly two FIFO lanes, one active render each.
# The `colab` lane serializes remote (T4) renders; the `local` lane serializes on-PC renders
# (e.g. Deadlock2DShort). Because each lane has its own worker thread, a local 2D render and a
# Colab 3D render run in parallel and never block each other, while the HTTP enqueue returns
# immediately so the user can switch jobs and keep queuing.
# --------------------------------------------------------------------------------------------

RENDER_QUEUE_LANES = ("colab", "local")


def _queue_composition_for(payload: dict[str, Any], job: dict[str, Any] | None = None) -> str:
    explicit = str(payload.get("composition_id") or "").strip()
    if explicit:
        return explicit
    candidates: list[Any] = [
        payload.get("visual_render_mode") or payload.get("visualRenderMode"),
    ]
    for key in ("episode", "blueprint"):
        ep = payload.get(key)
        if isinstance(ep, dict):
            candidates.append(ep.get("visual_render_mode") or ep.get("visualRenderMode"))
    candidates.append(payload.get("composition_id"))
    if isinstance(job, dict):
        options = job.get("options") if isinstance(job.get("options"), dict) else {}
        candidates.append(job.get("render_mode") or options.get("visual_render_mode"))
        blueprint = job.get("blueprint") if isinstance(job.get("blueprint"), dict) else {}
        candidates.append(blueprint.get("visual_render_mode") or blueprint.get("visualRenderMode"))
    for cand in candidates:
        text = str(cand or "").strip().lower()
        # ChupChaap 2D first: its id also contains "2d", so it must win the
        # generic 2D substring check below.
        if "chupchaap" in text:
            return "ChupChaap2DShort"
        if "2d" in text:
            return "Deadlock2DShort"
        if text:
            return "Cartoon3DShort"
    return "Cartoon3DShort"


def resolve_render_lane(payload: dict[str, Any] | None = None, **kwargs: Any) -> str:
    """Pick the lane for a render payload: ``"colab"`` (remote) or ``"local"``.

    Precedence: explicit ``lane`` > ``worker_id`` (``local`` vs any VM) > ``use_remote`` >
    ``remote_url``/``worker_url`` > ``render_mode`` (colab/kaggle vs local) > configured
    remote worker URL (``auto``, mirroring ``renderer.render_from_props``) > ``local``.
    """
    merged: dict[str, Any] = {}
    if isinstance(payload, dict):
        merged.update(payload)
    for key, value in kwargs.items():
        if value is not None:
            merged[key] = value
    lane = str(merged.get("lane") or "").strip().lower()
    if lane in RENDER_QUEUE_LANES:
        return lane
    worker_id = str(merged.get("worker_id") or merged.get("workerId") or "").strip().lower()
    if worker_id == LOCAL_WORKER_ID:
        return "local"
    if worker_id:
        return "colab"
    use_remote = merged.get("use_remote", merged.get("useRemote"))
    if use_remote is True:
        return "colab"
    if use_remote is False:
        return "local"
    if str(merged.get("remote_url") or merged.get("worker_url") or merged.get("workerUrl") or "").strip():
        return "colab"
    render_mode = str(merged.get("render_mode") or "").strip().lower()
    if render_mode in ("colab", "kaggle", "remote", "gpu"):
        return "colab"
    if render_mode in ("local", "cpu"):
        return "local"
    try:
        from ..engines import worker_client

        if str(worker_client.resolve().get("url") or "").strip():
            return "colab"
    except Exception:
        pass
    return "local"


class RenderQueueManager:
    """Thread-safe two-lane (``colab`` / ``local``) FIFO background render queue.

    ``executor(item, payload, on_progress, on_stage)`` performs one render and may stream
    progress through the callbacks (fraction 0..1 and/or ``frames_rendered``/``frames_total``
    kwargs). The default executor delegates to the farm executor above, reusing
    ``renderer.py`` prep plus ``worker_client``/``colab_client`` for the remote lane.
    Tests can inject a fake executor via the constructor or by assigning ``manager.executor``.
    """

    lanes = RENDER_QUEUE_LANES

    def __init__(self, executor: Executor | None = None, *, start_threads: bool = True):
        self.executor: Executor = executor or self._default_executor
        self._start_threads = start_threads
        self._lock = threading.RLock()
        self._items: dict[str, dict[str, Any]] = {}
        self._payloads: dict[str, dict[str, Any]] = {}
        self._queues: dict[str, queue_module.Queue[str]] = {lane: queue_module.Queue() for lane in RENDER_QUEUE_LANES}
        self._threads: dict[str, threading.Thread | None] = {lane: None for lane in RENDER_QUEUE_LANES}
        self._stop: dict[str, threading.Event] = {lane: threading.Event() for lane in RENDER_QUEUE_LANES}
        self._seq = 0

    @staticmethod
    def resolve_lane(payload: dict[str, Any] | None = None, **kwargs: Any) -> str:
        return resolve_render_lane(payload, **kwargs)

    # -- enqueue / listing ---------------------------------------------------

    def enqueue(
        self,
        job_id: str | dict[str, Any] = "",
        payload: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Append a render to its lane queue and return the new item immediately."""
        data: dict[str, Any] = {}
        if isinstance(job_id, dict) and payload is None:
            payload = job_id
            job_id = ""
        if isinstance(payload, dict):
            data.update(payload)
        for key, value in kwargs.items():
            if value is not None:
                data[key] = value
        if job_id and not data.get("job_id"):
            data["job_id"] = job_id
        resolved_job_id = str(data.get("job_id") or job_id or "")
        data["job_id"] = resolved_job_id
        lane = resolve_render_lane(data)
        data["lane"] = lane

        title = str(data.get("episode_title") or data.get("title") or "").strip()
        composition_id = str(data.get("composition_id") or "").strip() or None
        job: dict[str, Any] | None = None
        if resolved_job_id:
            try:
                from ..core.jobs import job_store

                job = job_store.get(resolved_job_id)
            except Exception:
                job = None
        if job:
            title = title or str(job.get("title") or "")
        composition_id = composition_id or _queue_composition_for(data, job)

        frames_total = 0
        for key in ("episode", "blueprint"):
            ep = data.get(key)
            if isinstance(ep, dict) and ep.get("total_frames"):
                try:
                    frames_total = int(ep.get("total_frames") or 0)
                except (TypeError, ValueError):
                    frames_total = 0
                break

        scale = data.get("scale")
        try:
            scale_value = float(scale) if scale is not None else None
        except (TypeError, ValueError):
            scale_value = None
        quality = str(data.get("quality") or "").strip().lower()
        if quality not in ("draft", "hd"):
            quality = "draft" if (scale_value is not None and scale_value < 1.0) else "hd"
        try:
            concurrency_value = int(data.get("concurrency") or 0)
        except (TypeError, ValueError):
            concurrency_value = 0

        now = time.time()
        with self._lock:
            self._seq += 1
            item: dict[str, Any] = {
                "queue_id": uuid.uuid4().hex,
                "job_id": resolved_job_id,
                "episode_title": title or resolved_job_id or "Untitled",
                "composition_id": composition_id,
                "lane": lane,
                "status": "queued",
                "stage": "Queued",
                "frames_rendered": 0,
                "frames_total": frames_total,
                "eta_sec": None,
                "output_url": "",
                "error": "",
                "created_at": now,
                "started_at": None,
                "finished_at": None,
                "progress": 0.0,
                "scale": scale_value,
                "concurrency": concurrency_value,
                "quality": quality,
                "updated_at": now,
            }
            self._items[item["queue_id"]] = item
            self._payloads[item["queue_id"]] = data
            self._ensure_lane_thread(lane)
            self._queues[lane].put(item["queue_id"])
        return dict(item)

    def get_item(self, queue_id: str) -> dict[str, Any] | None:
        with self._lock:
            item = self._items.get(queue_id)
            return dict(item) if item else None

    def list_items(self, limit: int | None = 30) -> list[dict[str, Any]]:
        with self._lock:
            items = [dict(i) for i in sorted(self._items.values(), key=lambda x: float(x.get("created_at") or 0))]
        if limit is not None and int(limit) > 0:
            items = items[-int(limit):]
        return items

    def snapshot(self, limit: int | None = 30) -> dict[str, Any]:
        with self._lock:
            active = sum(1 for i in self._items.values() if i.get("status") == "running")
            queued = sum(1 for i in self._items.values() if i.get("status") == "queued")
        return {"items": self.list_items(limit=limit), "active_count": active, "queued_count": queued}

    # -- cancel / delete -----------------------------------------------------

    def cancel_or_delete(self, queue_id: str) -> dict[str, Any]:
        """Queued -> ``cancelled`` (kept, never executed); done/error/cancelled -> removed."""
        with self._lock:
            item = self._items.get(queue_id)
            if item is None:
                raise KeyError(f"Queue item '{queue_id}' not found.")
            status = str(item.get("status") or "")
            if status == "running":
                raise WorkerBusyError("A running render cannot be cancelled from the queue; wait for it to finish.")
            if status == "queued":
                now = time.time()
                item["status"] = "cancelled"
                item["stage"] = "Cancelled"
                item["eta_sec"] = None
                item["finished_at"] = now
                item["updated_at"] = now
                return {"queue_id": queue_id, "status": "cancelled", "item": dict(item)}
            snapshot = dict(item)
            del self._items[queue_id]
            self._payloads.pop(queue_id, None)
            return {"queue_id": queue_id, "status": "deleted", "item": snapshot}

    def cancel(self, queue_id: str) -> dict[str, Any]:
        return self.cancel_or_delete(queue_id)["item"]

    delete_queue_item = cancel_or_delete
    remove = cancel_or_delete

    def wait_idle(self, timeout: float = 15.0) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            with self._lock:
                active = any(i.get("status") in ("queued", "running") for i in self._items.values())
            if not active:
                return True
            time.sleep(0.02)
        return False

    def shutdown(self) -> None:
        for lane in RENDER_QUEUE_LANES:
            self._stop[lane].set()
        for lane in RENDER_QUEUE_LANES:
            thread = self._threads.get(lane)
            if thread is not None and thread.is_alive():
                thread.join(timeout=1.0)

    # -- progress ------------------------------------------------------------

    def _refresh_eta_locked(self, item: dict[str, Any]) -> None:
        item["eta_sec"] = None
        started = item.get("started_at")
        if item.get("status") != "running" or not started:
            return
        frac = item.get("progress")
        if frac is None:
            total = int(item.get("frames_total") or 0)
            frac = (float(item.get("frames_rendered") or 0) / total) if total > 0 else None
        try:
            frac_value = float(frac) if frac is not None else 0.0
        except (TypeError, ValueError):
            frac_value = 0.0
        if frac_value > 0.01:
            elapsed = max(0.0, time.time() - float(started))
            item["eta_sec"] = round(elapsed * (1.0 - frac_value) / frac_value, 1)

    def update_progress(
        self,
        queue_id: str,
        *,
        stage: str | None = None,
        frames_rendered: int | float | None = None,
        frames_total: int | float | None = None,
        progress: float | None = None,
    ) -> dict[str, Any] | None:
        with self._lock:
            item = self._items.get(queue_id)
            if item is None or item.get("status") == "cancelled":
                return dict(item) if item else None
            if stage:
                item["stage"] = str(stage)
            if frames_total is not None:
                try:
                    item["frames_total"] = max(0, int(frames_total))
                except (TypeError, ValueError):
                    pass
            if frames_rendered is not None:
                try:
                    item["frames_rendered"] = max(0, int(frames_rendered))
                except (TypeError, ValueError):
                    pass
            if progress is not None:
                try:
                    frac_value = max(0.0, min(1.0, float(progress) / 100.0 if float(progress) > 1.0 else float(progress)))
                    item["progress"] = round(frac_value, 4)
                    total = int(item.get("frames_total") or 0)
                    if total > 0 and frames_rendered is None:
                        item["frames_rendered"] = int(round(frac_value * total))
                except (TypeError, ValueError):
                    pass
            elif int(item.get("frames_total") or 0) > 0:
                item["progress"] = round(
                    max(0.0, min(1.0, float(item.get("frames_rendered") or 0) / int(item.get("frames_total") or 1))), 4
                )
            self._refresh_eta_locked(item)
            item["updated_at"] = time.time()
            return dict(item)

    # -- worker threads ------------------------------------------------------

    def _ensure_lane_thread(self, lane: str) -> None:
        if not self._start_threads:
            return
        thread = self._threads.get(lane)
        if thread is not None and thread.is_alive():
            return
        self._stop[lane].clear()
        thread = threading.Thread(
            target=self._worker_loop,
            args=(lane,),
            daemon=True,
            name=f"render-queue-{lane}",
        )
        self._threads[lane] = thread
        thread.start()

    def _worker_loop(self, lane: str) -> None:
        lane_queue = self._queues[lane]
        while not self._stop[lane].is_set():
            try:
                queue_id = lane_queue.get(timeout=0.2)
            except queue_module.Empty:
                continue
            try:
                self._run_item(lane, queue_id)
            finally:
                try:
                    lane_queue.task_done()
                except Exception:
                    pass

    def _run_item(self, lane: str, queue_id: str) -> None:
        with self._lock:
            item = self._items.get(queue_id)
            if item is None or item.get("status") != "queued":
                return
            now = time.time()
            item["status"] = "running"
            item["stage"] = "Starting..."
            item["started_at"] = now
            item["updated_at"] = now
            item_snapshot = dict(item)
            payload = dict(self._payloads.get(queue_id) or {})

        def on_progress(value: Any = None, *args: Any, **kwargs: Any) -> None:
            frames_rendered = kwargs.get("frames_rendered")
            frames_total = kwargs.get("frames_total")
            if args and frames_total is None and isinstance(args[0], (int, float)):
                frames_total = args[0]
            if kwargs.get("stage") and frames_rendered is None and value is None:
                pass
            progress = None
            if frames_rendered is None and value is not None:
                try:
                    raw = float(value)
                except (TypeError, ValueError):
                    raw = None
                if raw is not None:
                    with self._lock:
                        current_total = frames_total if frames_total is not None else (self._items.get(queue_id) or {}).get("frames_total")
                    try:
                        total_value = int(current_total) if current_total else 0
                    except (TypeError, ValueError):
                        total_value = 0
                    if raw > 1.0 and total_value == 0:
                        frames_rendered = int(raw)
                    elif total_value > 0:
                        progress = raw / 100.0 if raw > 1.0 else raw
                    else:
                        progress = raw
            self.update_progress(
                queue_id,
                stage=str(kwargs.get("stage")) if kwargs.get("stage") else None,
                frames_rendered=frames_rendered,
                frames_total=frames_total,
                progress=progress,
            )

        def on_stage(text: Any = None, *args: Any, **kwargs: Any) -> None:
            self.update_progress(
                queue_id,
                stage=str(text) if text else None,
                frames_rendered=kwargs.get("frames_rendered"),
                frames_total=kwargs.get("frames_total"),
            )

        try:
            result = self.executor(item_snapshot, payload, on_progress, on_stage)
            output_url = ""
            result_total = None
            result_composition = None
            if isinstance(result, dict):
                output_url = str(result.get("output_url") or result.get("video_url") or "")
                if result.get("frames_total") is not None:
                    result_total = result.get("frames_total")
                if result.get("composition_id"):
                    result_composition = str(result.get("composition_id"))
                if result.get("final_mp4") and not output_url and item_snapshot.get("job_id"):
                    output_url = f"/api/jobs/{item_snapshot['job_id']}/video"
            elif isinstance(result, str):
                output_url = result
            if not output_url and item_snapshot.get("job_id"):
                output_url = f"/api/jobs/{item_snapshot['job_id']}/video"
            with self._lock:
                current = self._items.get(queue_id)
                if current is not None and current.get("status") != "cancelled":
                    now = time.time()
                    if result_total is not None:
                        try:
                            current["frames_total"] = int(result_total)
                        except (TypeError, ValueError):
                            pass
                    if result_composition:
                        current["composition_id"] = result_composition
                    total = int(current.get("frames_total") or 0)
                    current["status"] = "done"
                    current["stage"] = "Done"
                    current["output_url"] = output_url
                    current["error"] = ""
                    current["progress"] = 1.0
                    if total > 0:
                        current["frames_rendered"] = total
                    current["eta_sec"] = 0.0
                    current["finished_at"] = now
                    current["updated_at"] = now
        except Exception as exc:
            with self._lock:
                current = self._items.get(queue_id)
                if current is not None and current.get("status") != "cancelled":
                    now = time.time()
                    current["status"] = "error"
                    current["stage"] = "Failed"
                    current["error"] = str(exc)[:1000]
                    current["eta_sec"] = None
                    current["finished_at"] = now
                    current["updated_at"] = now

    # -- default (real) executor ---------------------------------------------

    def _default_executor(
        self,
        item: dict[str, Any],
        payload: dict[str, Any],
        on_progress: Callable[..., None],
        on_stage: Callable[..., None],
    ) -> dict[str, Any]:
        """Render via the farm executor: ``renderer.py`` prep, then the remote worker
        (``worker_client``/``colab_client``) for the colab lane or a local
        ``render_from_props`` for the local lane."""
        from ..engines import worker_client

        lane = str(item.get("lane") or payload.get("lane") or "local").strip().lower()
        if lane not in RENDER_QUEUE_LANES:
            lane = "local"
        remote_url = str(payload.get("remote_url") or payload.get("worker_url") or "").strip().rstrip("/")
        if lane == "colab" and not remote_url:
            try:
                remote_url = str(worker_client.resolve().get("url") or "").strip().rstrip("/")
            except Exception:
                remote_url = ""
        worker = {
            "worker_id": lane,
            "name": "T4 (Colab)" if lane == "colab" else "local",
            "url": remote_url if lane == "colab" else "",
        }
        scale = payload.get("scale", item.get("scale"))
        quality = str(payload.get("quality") or item.get("quality") or "").strip().lower()
        if scale is not None:
            try:
                quality = "draft" if float(scale) < 1.0 else "hd"
            except (TypeError, ValueError):
                pass
        if quality not in ("draft", "hd"):
            quality = "hd"
        farm_item = dict(item)
        farm_item.update(
            quality=quality,
            scale=float(scale) if scale is not None else item.get("scale"),
            concurrency=int(payload.get("concurrency") or item.get("concurrency") or 0),
        )
        try:
            return farm_manager._default_executor(farm_item, worker, on_progress, on_stage)  # noqa: SLF001 - shared render path
        except Exception:
            try:
                from ..core.jobs import job_store

                job = job_store.get(str(item.get("job_id") or ""))
                if job and job.get("status") == "queued":
                    job["status"] = "error"
                    job["stage"] = "Failed"
                    job_store.save(job)
            except Exception:
                pass
            raise


# Process-wide two-lane queue used by the Studio routes.
render_queue = RenderQueueManager()
queue_manager = render_queue
