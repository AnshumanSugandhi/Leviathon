"""Viral Clipper API routes: analyze URL/upload -> discover viral moments -> batch 9:16 PeakCut render."""
from __future__ import annotations

import json
import shutil
import threading
import time
import traceback
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from ...core.config import settings
from ...core.jobs import job_store, normalize_channel_id
from ...engines.clipper import (
    compute_loudness_per_second,
    detect_facecam_box,
    download_source_url,
    extract_audio_16k,
    ingest_local_video,
    list_layouts,
    rank_viral_moments,
    render_viral_clip,
    transcribe_audio_groq,
)
from .studio import _decorate

router = APIRouter(prefix="/api/clipper", tags=["clipper"])

_SESSION_LOCK = threading.Lock()
_SESSIONS: dict[str, dict[str, Any]] = {}
_LIVE_WORKERS: set[str] = set()


def _sessions_root() -> Path:
    root = settings.data_dir / "clipper"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _legacy_sessions_root() -> Path:
    return settings.data_dir / "clipper_sessions"


def _save_session(sess: dict[str, Any]) -> None:
    with _SESSION_LOCK:
        sess["updated_at"] = time.time()
        _SESSIONS[sess["session_id"]] = sess
        sdir = Path(sess.get("dir") or (_sessions_root() / sess["session_id"]))
        sdir.mkdir(parents=True, exist_ok=True)
        tmp = sdir / "session.tmp"
        tmp.write_text(json.dumps(sess, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(sdir / "session.json")


def _mark_orphaned_if_needed(data: dict[str, Any], path: Path) -> bool:
    sid = str(data.get("session_id") or "")
    if data.get("status") in ("analyzing", "rendering") and sid not in _LIVE_WORKERS:
        data["status"] = "interrupted"
        data["stage"] = "Interrupted"
        data["error"] = (
            "Backend restarted while this clipper session was active. "
            "Re-analyze or re-run render when ready."
        )
        data["updated_at"] = time.time()
        try:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(path)
        except Exception:
            pass
        return True
    return False


def _load_session(session_id: str) -> dict[str, Any] | None:
    with _SESSION_LOCK:
        if session_id in _SESSIONS:
            return _SESSIONS[session_id]
    for root in (_sessions_root(), _legacy_sessions_root()):
        p = root / session_id / "session.json"
        if not p.is_file():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(data, dict) and data.get("session_id"):
            data.setdefault("dir", str(p.parent))
            _mark_orphaned_if_needed(data, p)
            with _SESSION_LOCK:
                _SESSIONS[session_id] = data
            return data
    return None


def _load_all_sessions() -> list[dict[str, Any]]:
    roots = [_sessions_root(), _legacy_sessions_root()]
    for root in roots:
        if not root.is_dir():
            continue
        for p in sorted(root.glob("*/session.json")):
            sid = p.parent.name
            with _SESSION_LOCK:
                if sid in _SESSIONS:
                    continue
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(data, dict) and data.get("session_id"):
                data.setdefault("dir", str(p.parent))
                _mark_orphaned_if_needed(data, p)
                with _SESSION_LOCK:
                    _SESSIONS[str(data["session_id"])] = data
    with _SESSION_LOCK:
        items = list(_SESSIONS.values())
    items.sort(key=lambda s: float(s.get("updated_at") or s.get("created_at") or 0.0), reverse=True)
    return items


def _session_summary(sess: dict[str, Any]) -> dict[str, Any]:
    src = sess.get("source_info") or {}
    clips = sess.get("clips") or []
    rendered_n = sum(1 for c in clips if c.get("status") == "done")
    return {
        "session_id": sess["session_id"],
        "status": sess.get("status", "analyzing"),
        "stage": sess.get("stage", ""),
        "progress": float(sess.get("progress") or 0.0),
        "source_title": str(src.get("title") or src.get("source_url") or sess["session_id"]),
        "source_url": str(src.get("source_url") or ""),
        "channel_id": normalize_channel_id(sess.get("channel_id")),
        "moments_count": len(sess.get("moments") or []),
        "rendered_count": rendered_n,
        "created_at": sess.get("created_at"),
        "updated_at": sess.get("updated_at") or sess.get("created_at"),
    }


def _public_session(sess: dict[str, Any]) -> dict[str, Any]:
    clips_out: list[dict[str, Any]] = []
    for cl in sess.get("clips") or []:
        item = dict(cl)
        jid = item.get("job_id")
        if jid:
            j = job_store.get(str(jid))
            if j:
                item["job"] = _decorate(j)
                item["video_url"] = item["job"].get("video_url") or ""
                item["thumbnail_url"] = item["job"].get("thumbnail_url") or ""
        clips_out.append(item)

    return {
        "session_id": sess["session_id"],
        "channel_id": sess.get("channel_id", "clipper"),
        "status": sess.get("status", "analyzing"),
        "stage": sess.get("stage", ""),
        "progress": sess.get("progress", 0.0),
        "source_info": sess.get("source_info") or {},
        "moments": sess.get("moments") or [],
        "clips": clips_out,
        "words_count": len(sess.get("words") or []),
        "detected_lang": sess.get("detected_lang", ""),
        "error": sess.get("error"),
        "created_at": sess.get("created_at"),
        "updated_at": sess.get("updated_at"),
    }


# Reload persisted clipper sessions at module import and close out interrupted runs.
_load_all_sessions()


def _analyze_worker(
    session_id: str,
    url: str,
    staged_file: Path | None,
    original_name: str,
    max_clips: int,
    min_sec: int,
    max_sec: int,
    channel_id: str,
) -> None:
    _LIVE_WORKERS.add(session_id)
    sess = _load_session(session_id)
    if not sess:
        _LIVE_WORKERS.discard(session_id)
        return
    sdir = Path(sess["dir"])
    try:
        if staged_file is not None:
            sess.update(status="analyzing", stage="Probing uploaded source video...", progress=0.12)
            _save_session(sess)
            video_path, source_meta = ingest_local_video(staged_file, sdir, original_name=original_name)
        else:
            sess.update(status="analyzing", stage="Downloading source video via yt-dlp...", progress=0.08)
            _save_session(sess)

            def _dl_prog(frac: float, msg: str) -> None:
                sess.update(stage=msg, progress=round(0.08 + 0.27 * frac, 3))
                _save_session(sess)

            video_path, source_meta = download_source_url(url, sdir, on_progress=_dl_prog)

        sess.update(source_info=source_meta, stage="Extracting 16kHz mono audio...", progress=0.38)
        _save_session(sess)
        wav_path = extract_audio_16k(video_path, sdir / "audio_16k.wav")
        loudness = compute_loudness_per_second(wav_path)

        sess.update(stage="Transcribing via Groq Whisper (whisper-large-v3-turbo)...", progress=0.45)
        _save_session(sess)

        def _asr_prog(frac: float, msg: str) -> None:
            sess.update(stage=msg, progress=round(0.45 + 0.30 * frac, 3))
            _save_session(sess)

        words, detected_lang = transcribe_audio_groq(wav_path, channel_id=channel_id, on_progress=_asr_prog)
        (sdir / "words.json").write_text(json.dumps(words, indent=2), encoding="utf-8")

        sess.update(
            words=words,
            detected_lang=detected_lang,
            stage="Scoring viral moments with AI...",
            progress=0.80,
        )
        _save_session(sess)

        # Probe optional facecam box once so layout defaults stay accurate.
        if int(source_meta.get("width") or 0) > int(source_meta.get("height") or 0):
            fc_box = detect_facecam_box(video_path, int(source_meta["width"]), int(source_meta["height"]))
            if fc_box:
                source_meta["facecam_box"] = list(fc_box)
                sess["source_info"] = source_meta

        moments = rank_viral_moments(
            words=words,
            source_meta=source_meta,
            loudness=loudness,
            max_clips=max_clips,
            min_sec=min_sec,
            max_sec=max_sec,
            channel_id=channel_id,
        )
        sess.update(
            status="ready",
            stage=f"Found {len(moments)} viral moment(s)",
            progress=1.0,
            moments=moments,
            error=None,
        )
        _save_session(sess)
    except Exception as exc:
        (sdir / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        sess.update(status="error", stage="Failed", error=str(exc))
        _save_session(sess)
    finally:
        _LIVE_WORKERS.discard(session_id)


class ClipRenderItem(BaseModel):
    id: str = ""
    title: str = ""
    hook_banner: str = ""
    start_sec: float
    end_sec: float
    layout: str = "facecam_top"
    caption_font: str = "Poppins ExtraBold"
    caption_anim: str = "pop"
    words_per_line: int = 3
    highlight_color: str = "#FACC15"
    caption_position: str = "bottom"
    highlight_words: list[str] = Field(default_factory=list)
    hashtags: list[str] = Field(default_factory=list)
    youtube_caption: str = ""
    instagram_caption: str = ""
    reason: str = ""


class ClipperRenderRequest(BaseModel):
    channel_id: str = "clipper"
    moments: list[ClipRenderItem] = Field(default_factory=list)
    caption_font: str = "Poppins ExtraBold"
    caption_anim: str = "pop"
    words_per_line: int = 3
    highlight_color: str = "#FACC15"
    caption_position: str = "bottom"


@router.get("/layouts")
def api_clipper_layouts():
    return {"layouts": list_layouts()}


@router.post("/analyze")
async def api_clipper_analyze(request: Request):
    """Ingest a URL (JSON) or uploaded video (multipart) -> transcribe + rank viral moments."""
    ctype = (request.headers.get("content-type") or "").lower()
    url = ""
    upload_file: UploadFile | None = None
    max_clips = 5
    min_sec = 20
    max_sec = 55
    channel_id = "clipper"

    if "multipart/form-data" in ctype:
        form = await request.form()
        url = str(form.get("url") or "").strip()
        maybe_file = form.get("file")
        if hasattr(maybe_file, "filename") and getattr(maybe_file, "filename", ""):
            upload_file = maybe_file  # type: ignore[assignment]
        max_clips = max(1, min(8, int(form.get("max_clips") or 5)))
        min_sec = max(10, min(50, int(form.get("min_sec") or 20)))
        max_sec = max(min_sec + 5, min(90, int(form.get("max_sec") or 55)))
        channel_id = normalize_channel_id(str(form.get("channel_id") or "clipper"))
    else:
        try:
            body = await request.json()
        except Exception as exc:
            raise HTTPException(400, "Invalid request body.") from exc
        if not isinstance(body, dict):
            raise HTTPException(400, "Expected JSON object.")
        url = str(body.get("url") or "").strip()
        max_clips = max(1, min(8, int(body.get("max_clips") or 5)))
        min_sec = max(10, min(50, int(body.get("min_sec") or 20)))
        max_sec = max(min_sec + 5, min(90, int(body.get("max_sec") or 55)))
        channel_id = normalize_channel_id(str(body.get("channel_id") or "clipper"))

    if not url and upload_file is None:
        raise HTTPException(400, "Provide a YouTube/stream URL or upload a source video file.")

    session_id = f"clip_{uuid.uuid4().hex[:8]}"
    sdir = _sessions_root() / session_id
    sdir.mkdir(parents=True, exist_ok=True)

    staged_file: Path | None = None
    orig_name = ""
    if upload_file is not None:
        orig_name = Path(str(upload_file.filename or "upload.mp4")).name
        ext = Path(orig_name).suffix.lower() or ".mp4"
        staged_file = sdir / f"upload_raw{ext}"
        with staged_file.open("wb") as out_f:
            shutil.copyfileobj(upload_file.file, out_f)
        await upload_file.close()

    sess: dict[str, Any] = {
        "session_id": session_id,
        "channel_id": channel_id,
        "dir": str(sdir),
        "created_at": time.time(),
        "status": "analyzing",
        "stage": "Queued for analysis...",
        "progress": 0.04,
        "source_info": {"title": orig_name or url, "source_type": "upload" if staged_file else "url"},
        "moments": [],
        "clips": [],
        "words": [],
        "detected_lang": "",
        "error": None,
    }
    _save_session(sess)
    _LIVE_WORKERS.add(session_id)

    t = threading.Thread(
        target=_analyze_worker,
        args=(session_id, url, staged_file, orig_name, max_clips, min_sec, max_sec, channel_id),
        daemon=True,
        name=f"clipper-analyze-{session_id}",
    )
    t.start()
    return {"ok": True, **_public_session(sess)}


@router.get("/sessions")
def api_clipper_list_sessions():
    """Return all persisted & active clipper sessions sorted newest-first."""
    sessions = _load_all_sessions()
    return {"sessions": [_session_summary(s) for s in sessions]}


@router.get("/sessions/{session_id}")
def api_clipper_session(session_id: str):
    sess = _load_session(session_id)
    if not sess:
        raise HTTPException(404, "Clipper session not found.")
    return _public_session(sess)


@router.delete("/sessions/{session_id}")
def api_clipper_delete_session(session_id: str):
    sess = _load_session(session_id)
    if not sess:
        raise HTTPException(404, "Clipper session not found.")
    if session_id in _LIVE_WORKERS and sess.get("status") in ("analyzing", "rendering"):
        raise HTTPException(409, "Cannot delete a clipper session while it is actively processing.")
    for path in (
        Path(str(sess.get("dir") or "")),
        _sessions_root() / session_id,
        _legacy_sessions_root() / session_id,
    ):
        if str(path) and path.exists() and path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
    with _SESSION_LOCK:
        _SESSIONS.pop(session_id, None)
    return {"deleted": True, "session_id": session_id}


@router.post("/sessions/{session_id}/render")
def api_clipper_render(session_id: str, req: ClipperRenderRequest):
    sess = _load_session(session_id)
    if not sess:
        raise HTTPException(404, "Clipper session not found.")
    if sess.get("status") == "analyzing":
        raise HTTPException(409, "Wait for video analysis to finish before rendering clips.")
    if not req.moments:
        raise HTTPException(400, "Select at least 1 clip moment to render.")

    src_meta = sess.get("source_info") or {}
    src_path = Path(str(src_meta.get("path") or ""))
    if not src_path.is_file():
        raise HTTPException(409, "Source video file is missing for this session.")

    channel_id = normalize_channel_id(req.channel_id or sess.get("channel_id") or "clipper")
    words = list(sess.get("words") or [])
    if not words:
        wfile = Path(sess["dir"]) / "words.json"
        if wfile.is_file():
            try:
                words = json.loads(wfile.read_text(encoding="utf-8"))
            except Exception:
                words = []

    facecam_raw = src_meta.get("facecam_box")
    facecam_box = tuple(int(v) for v in facecam_raw) if isinstance(facecam_raw, list) and len(facecam_raw) == 4 else None

    clip_records: list[dict[str, Any]] = []
    for idx, item in enumerate(req.moments):
        cid = item.id or f"clip_{idx + 1}"
        clip_records.append(
            {
                "id": cid,
                "title": item.title or item.hook_banner or f"Viral Clip #{idx + 1}",
                "hook_banner": item.hook_banner,
                "layout": item.layout,
                "start_sec": item.start_sec,
                "end_sec": item.end_sec,
                "status": "queued",
                "job_id": "",
                "video_url": "",
                "thumbnail_url": "",
                "error": None,
            }
        )

    sess.update(status="rendering", stage=f"Queued {len(req.moments)} 9:16 clip(s)...", progress=0.05, clips=clip_records)
    _save_session(sess)

    items_dump = [m.model_dump() for m in req.moments]

    def _run_batch() -> None:
        _LIVE_WORKERS.add(session_id)
        try:
            total = len(items_dump)
            for idx, item in enumerate(items_dump):
                rec = sess["clips"][idx]
                rec["status"] = "rendering"
                sess.update(
                    stage=f"Rendering clip {idx + 1}/{total}: {rec['title']}",
                    progress=round(idx / max(1, total), 3),
                )
                _save_session(sess)
                try:
                    job = render_viral_clip(
                        source_video=src_path,
                        source_meta=src_meta,
                        words=words,
                        moment=item,
                        channel_id=channel_id,
                        layout=item.get("layout") or "facecam_top",
                        caption_font=item.get("caption_font") or req.caption_font,
                        caption_anim=item.get("caption_anim") or req.caption_anim,
                        words_per_line=int(item.get("words_per_line") or req.words_per_line or 3),
                        highlight_color=item.get("highlight_color") or req.highlight_color,
                        caption_position=item.get("caption_position") or req.caption_position,
                        facecam_box=facecam_box,  # type: ignore[arg-type]
                    )
                    rec.update(
                        status="done",
                        job_id=job["id"],
                        video_url=f"/api/jobs/{job['id']}/video",
                        thumbnail_url=f"/api/jobs/{job['id']}/thumbnail",
                        error=None,
                    )
                except Exception as exc:
                    rec.update(status="error", error=str(exc))
                _save_session(sess)

            done_n = sum(1 for c in sess["clips"] if c.get("status") == "done")
            sess.update(
                status="done",
                stage=f"Rendered {done_n}/{total} viral clip(s)",
                progress=1.0,
            )
            _save_session(sess)
        finally:
            _LIVE_WORKERS.discard(session_id)

    # Submit onto JobStore's max_workers=1 executor so local CPU never collides with Remotion renders.
    _LIVE_WORKERS.add(session_id)
    job_store.submit(_run_batch)
    return {"ok": True, **_public_session(sess)}
