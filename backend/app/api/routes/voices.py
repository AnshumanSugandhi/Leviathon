"""Voice Clone Studio: local reference clips, GPU worker sync, and inline auditions."""
from __future__ import annotations

import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ...core.config import settings
from ...core.media import probe, run_ffmpeg
from ...engines import worker_client
from ...layers import voice

router = APIRouter(prefix="/api/voices", tags=["voices"])

AUDIO_SUFFIXES = {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".webm", ".aac", ".opus"}
AUDITION_KEEP = 40


def _audition_dir() -> Path:
    p = settings.data_dir / "voice_auditions"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _safe_name(raw: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", str(raw or "").strip().lower()).strip("_")[:40]


def _local_voices() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for wav in sorted(settings.voices_dir.glob("*.wav")):
        stem = wav.stem
        speaker, _, emotion = stem.partition("_")
        items.append({
            "name": stem,
            "speaker": speaker or stem,
            "emotion": emotion or "neutral",
            "path": str(wav),
            "size_kb": round(wav.stat().st_size / 1024, 1),
            "duration": round(float(probe(wav).get("duration") or 0.0), 2),
            "modified": int(wav.stat().st_mtime),
        })
    return items


@router.get("")
def list_voices():
    """Local cloned clips + which of them the GPU worker currently has synced."""
    local = _local_voices()
    status = worker_client.status()
    remote = {str(v).split(".")[0] for v in (status.get("voices") or [])}
    for item in local:
        item["synced"] = item["name"] in remote
    unsynced = [i["name"] for i in local if not i["synced"]]
    return {
        "voices": local,
        "remote_only": sorted(remote - {i["name"] for i in local}),
        "worker": {
            "connected": bool(status.get("connected")),
            "kind": status.get("kind") or "",
            "gpu": status.get("gpu") or "",
            "reason": status.get("reason") or "",
            "url": status.get("url") or "",
        },
        "unsynced": unsynced if status.get("connected") else [],
        "hint": (
            "Upload 6-10s of clean speech per character. Filename becomes <speaker>[_<emotion>].wav."
        ),
    }


@router.post("/upload")
async def upload_voice(
    name: str = Form(...),
    file: UploadFile = File(...),
    emotion: str = Form("neutral"),
):
    """Store locally as 22.05 kHz mono WAV and mirror it to the GPU worker when connected."""
    speaker = _safe_name(name)
    if not speaker:
        raise HTTPException(400, "Give the voice a name (letters, digits, underscore).")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in AUDIO_SUFFIXES:
        raise HTTPException(400, f"Unsupported audio type '{suffix or '?'}'. Upload WAV/MP3/M4A/OGG.")
    emo = _safe_name(emotion) or "neutral"

    raw = await file.read()
    if len(raw) < 2000:
        raise HTTPException(400, "That clip is empty or too short to clone a voice.")

    target = settings.voices_dir / (f"{speaker}_{emo}.wav" if emo != "neutral" else f"{speaker}.wav")
    tmp_dir = Path(tempfile.mkdtemp(prefix="voice_up_"))
    tmp = tmp_dir / f"in{suffix or '.wav'}"
    tmp.write_bytes(raw)
    try:
        r = run_ffmpeg(["-i", str(tmp), "-ar", "22050", "-ac", "1", "-c:a", "pcm_s16le", str(target)], timeout=120)
        if r.returncode != 0 or not target.is_file():
            raise HTTPException(400, f"FFmpeg could not decode that clip: {(r.stderr or '')[:220]}")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    push = worker_client.push_voice(target.stem, target)

    # Register the speaker so the Director can cast it in new episodes.
    _remember_speaker(speaker, emo)

    return {
        "ok": True,
        "voice": {
            "name": target.stem,
            "speaker": speaker,
            "emotion": emo,
            "path": str(target),
            "duration": round(float(probe(target).get("duration") or 0.0), 2),
            "size_kb": round(target.stat().st_size / 1024, 1),
        },
        "worker": {"connected": bool(push.get("pushed")), "error": push.get("error") or ""},
        "voices": _local_voices(),
    }


class AuditionRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=600)
    speaker: str = "narrator"
    emotion: str = "neutral"
    lang: str = "hinglish"
    engine: str = "auto"  # auto | xtts_v2 | indic_parler | elevenlabs
    voice_id: str = ""


@router.post("/audition")
def audition(req: AuditionRequest):
    """Speak one line with the selected cloned voice. Streams audio straight back for playback."""
    out = _audition_dir() / f"audition_{uuid.uuid4().hex[:10]}.wav"
    try:
        result = voice.synthesize_preview(
            text=req.text,
            out_path=out,
            speaker=_safe_name(req.speaker) or "narrator",
            emotion=_safe_name(req.emotion) or "neutral",
            lang=req.lang,
            engine=req.engine,
            voice_id=req.voice_id,
        )
    except Exception as e:
        raise HTTPException(503, str(e)[:400]) from e

    path = Path(result["path"])
    if not path.is_file():
        raise HTTPException(502, "TTS reported success but produced no audio file.")

    _prune_auditions()
    media = "audio/wav" if path.suffix.lower() == ".wav" else "audio/mpeg"
    response = FileResponse(path, media_type=media, filename=f"audition{path.suffix}")
    # Which engine actually answered (worker XTTS vs Edge-TTS) is useful in the UI.
    response.headers["X-Leviathon-TTS-Engine"] = str(result.get("engine") or "")
    return response


@router.delete("/{name}")
def delete_voice(name: str):
    stem = _safe_name(name)
    target = settings.voices_dir / f"{stem}.wav"
    if not target.is_file():
        raise HTTPException(404, "No local voice clip with that name.")
    target.unlink()
    return {"ok": True, "deleted": stem}


def _prune_auditions() -> None:
    try:
        files = sorted(_audition_dir().glob("audition_*"), key=lambda p: p.stat().st_mtime, reverse=True)
        for stale in files[AUDITION_KEEP:]:
            stale.unlink(missing_ok=True)
    except Exception:
        pass


# ---------------------------------------------------------------------------------------------
# Speaker registry: the Voice Clone tab teaches Layer 1 / Layer 3 which speakers exist.
# ---------------------------------------------------------------------------------------------

_SPEAKERS_FILE = settings.data_dir / "voice_speakers.json"


def _read_speakers() -> dict[str, Any]:
    try:
        import json

        if _SPEAKERS_FILE.is_file():
            data = json.loads(_SPEAKERS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _remember_speaker(speaker: str, emotion: str) -> None:
    import json

    data = _read_speakers()
    entry = data.setdefault(speaker, {"speaker": speaker, "emotions": [], "updated": 0})
    if emotion not in entry["emotions"]:
        entry["emotions"].append(emotion)
    entry["updated"] = int(time.time())
    try:
        _SPEAKERS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass


@router.get("/speakers")
def list_speakers():
    """Cast-ready speaker ids for the Studio cast picker."""
    local = _local_voices()
    taught = _read_speakers()
    speakers = sorted({i["speaker"] for i in local} | set(taught.keys()))
    return {
        "speakers": [
            {
                "id": s,
                "emotions": sorted({i["emotion"] for i in local if i["speaker"] == s} | set(
                    (taught.get(s) or {}).get("emotions") or ["neutral"]
                )),
                "clips": sum(1 for i in local if i["speaker"] == s),
            }
            for s in speakers
        ]
    }
