"""Provider-agnostic bridge to the remote GPU worker (Kaggle T4 x2 or Google Colab T4).

`colab_client` stays the low-level HTTP transport (health probes, TTS, async render polling).
This module adds the piece v2.1 needs: two provider slots (Kaggle + Colab), one active worker,
and voice-reference sync (`/voices/upload`).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import httpx

from ..core.config import active_worker_kind, get_worker_url, worker_slots
from . import colab_client


def resolve(url: str | None = None) -> dict[str, Any]:
    """Pick the worker URL to use: explicit override > active provider slot."""
    base = (url or get_worker_url()).strip().rstrip("/")
    kind = active_worker_kind()
    if url:
        # An explicit URL is only ever used for one call, so report it as an override.
        kind = kind or "custom"
    return {"url": base, "kind": kind if base else "", "slots": worker_slots()}


def status(url: str | None = None, force: bool = False, wait_s: float = 1.5) -> dict[str, Any]:
    """Cached `/health` of the active worker, annotated with the provider name."""
    base = (url or get_worker_url()).strip().rstrip("/")
    if not base:
        return {"connected": False, "kind": "", "reason": "No GPU worker URL configured.", "checking": False}
    data = colab_client.colab_status(base, wait_s=wait_s, force=force)
    data["kind"] = active_worker_kind() or "custom"
    data["slots"] = worker_slots()
    return data


def probe(url: str | None = None, timeout_s: float = 8.0) -> dict[str, Any]:
    base = (url or get_worker_url()).strip().rstrip("/")
    if not base:
        return {"connected": False, "reason": "No GPU worker URL configured."}
    data = colab_client.probe_colab(base, timeout_s=timeout_s)
    data["kind"] = active_worker_kind() or "custom"
    return data


def push_voice(name: str, wav_path: Path, url: str | None = None, timeout_s: float = 120.0) -> dict[str, Any]:
    """Upload a reference clip to `{worker}/voices/upload` so XTTS clones it.

    Returns `{"ok": bool, "pushed": bool, "error": str, "voices": [..]}`; never raises, because a
    missing worker must not block saving the clip locally.
    """
    base = (url or get_worker_url()).strip().rstrip("/")
    if not base:
        return {"ok": False, "pushed": False, "error": "No GPU worker configured."}
    try:
        with Path(wav_path).open("rb") as fh:
            r = httpx.post(
                f"{base}/voices/upload",
                data={"name": name},
                files={"file": (Path(wav_path).name, fh, "audio/wav")},
                headers=colab_client._tunnel_headers(base),  # noqa: SLF001 - shared transport helper
                timeout=timeout_s,
            )
        if r.status_code == 200:
            data = r.json() if r.content else {}
            return {"ok": True, "pushed": True, "voices": data.get("voices") or [], "error": ""}
        if r.status_code == 404:
            return {
                "ok": False,
                "pushed": False,
                "error": "The worker has no /voices/upload endpoint. Re-run its Cell 4 (worker.py) then Cell 5.",
            }
        return {"ok": False, "pushed": False, "error": f"HTTP {r.status_code}: {r.text[:200]}"}
    except Exception as e:
        return {"ok": False, "pushed": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}


def tts(
    text: str,
    out_wav: Path,
    speaker: str = "narrator",
    emotion: str = "neutral",
    lang: str = "hinglish",
    engine: str = "xtts_v2",
    url: str | None = None,
) -> bool:
    """Free GPU voice cloning. False means "fall back to ElevenLabs / Edge-TTS"."""
    base = (url or get_worker_url()).strip().rstrip("/")
    if not base:
        return False
    return colab_client.synthesize_tts_on_colab(
        text=text,
        out_wav=out_wav,
        speaker=speaker,
        emotion=emotion,
        lang=lang,
        engine=engine,
        url=base,
    )


def render(
    props_file: Path,
    audio_wav: Path,
    out_mp4: Path,
    scale: float = 1.0,
    concurrency: int = 0,
    url: str | None = None,
    on_progress: Callable[[float], None] | None = None,
    on_stage: Callable[[str], None] | None = None,
) -> Path:
    """Queue an async render on the worker and download the MP4 when it lands."""
    base = (url or get_worker_url()).strip().rstrip("/")
    if not base:
        raise RuntimeError("No GPU worker URL configured. Add one in the GPU Worker tab, or render locally.")
    return colab_client.render_on_colab(
        props_file=props_file,
        audio_wav=audio_wav,
        out_mp4=out_mp4,
        scale=scale,
        concurrency=concurrency,
        url=base,
        on_progress=on_progress,
        on_stage=on_stage,
    )
