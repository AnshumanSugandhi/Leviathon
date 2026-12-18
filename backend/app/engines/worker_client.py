"""Provider-agnostic bridge to the remote GPU worker (Kaggle T4 x2 or Google Colab T4).

`colab_client` stays the low-level HTTP transport (health probes, TTS, async render polling).
This module adds the piece v2.1 needs: two provider slots (Kaggle + Colab), one active worker,
and voice-reference sync (`/voices/upload`).
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable

import httpx

from ..core.config import active_worker_kind, get_worker_url, settings, worker_slots
from . import colab_client

# Remote Render Worker compute modes: "cpu" (CPU + RAM only, swangle) vs "gpu" (angle-egl).
CPU_ONLY_COMPUTE_MODES = ("cpu", "cpu-only", "swangle", "software", "linux")
GPU_COMPUTE_MODES = ("gpu", "gpu-only", "angle-egl", "angle", "hardware")


def normalize_compute_mode(value: Any) -> str:
    """Normalize any compute-mode value to "cpu" or "gpu" (default cpu)."""
    v = str(value or "").strip().lower()
    if v in GPU_COMPUTE_MODES:
        return "gpu"
    return "cpu"


def resolve_compute_mode(compute_mode: str | None = None) -> str:
    """Resolve the compute mode: explicit value > settings (remote_worker_compute_mode)."""
    if compute_mode is not None and str(compute_mode).strip():
        return normalize_compute_mode(compute_mode)
    try:
        mode = str(getattr(settings, "remote_worker_compute_mode", "") or "cpu").strip().lower()
    except Exception:
        mode = "cpu"
    return normalize_compute_mode(mode)


def worker_compute_mode(compute_mode: str | None = None) -> str:
    """The active remote worker compute mode (settings default: cpu)."""
    return resolve_compute_mode(compute_mode)


def _env_concurrency() -> int | None:
    raw = os.environ.get("REMOTION_CONCURRENCY") or os.environ.get("COMPUTE_MODE_CONCURRENCY")
    if not raw:
        return None
    try:
        return max(1, int(raw))
    except (TypeError, ValueError):
        return None


def compute_concurrency(compute_mode: str | None = None) -> int:
    """Safe CPU concurrency (default 2, configurable via REMOTION_CONCURRENCY env var)."""
    if resolve_compute_mode(compute_mode) != "cpu":
        return 1
    conc = _env_concurrency()
    if conc is not None:
        return conc
    try:
        val = getattr(settings, "remote_worker_concurrency", None)
        if val:
            return max(1, int(val))
    except Exception:
        pass
    return 2


def compute_mode_flags(compute_mode: str | None = None) -> list[str]:
    """Remotion flags for the compute mode: cpu -> --gl=swangle + --concurrency=2, gpu -> --gl=angle-egl."""
    if resolve_compute_mode(compute_mode) == "cpu":
        return ["--gl=swangle", f"--concurrency={compute_concurrency(compute_mode)}"]
    return ["--gl=angle-egl"]


def build_render_command(
    project: str,
    output: str,
    *,
    composition_id: str | None = None,
    props: str | None = None,
    codec: str = "h264",
    crf: int = 18,
    scale: float | None = None,
    concurrency: int | None = None,
    compute_mode: str | None = None,
    extra_args: list[str] | None = None,
) -> list[str]:
    """Build the `npx remotion render ...` command for the remote worker.

    CPU-only mode (default) passes `--gl=swangle` and `--concurrency=2`
    (concurrency configurable via REMOTION_CONCURRENCY). GPU mode passes
    `--gl=angle-egl`.
    """
    cmd = ["npx", "remotion", "render", str(project)]
    if composition_id:
        cmd.append(str(composition_id))
    cmd.append(str(output))
    if props:
        cmd += ["--props", str(props)]
    cmd += ["--codec", str(codec), "--crf", str(int(crf))]
    if scale is not None:
        cmd += ["--scale", str(scale)]
    if resolve_compute_mode(compute_mode) == "cpu":
        conc = concurrency if concurrency is not None else compute_concurrency(compute_mode)
        cmd += ["--gl=swangle", f"--concurrency={conc}"]
    else:
        cmd += ["--gl=angle-egl"]
    if extra_args:
        cmd += [str(a) for a in extra_args]
    return cmd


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
    data["compute_mode"] = worker_compute_mode()
    return data


def probe(url: str | None = None, timeout_s: float = 8.0) -> dict[str, Any]:
    base = (url or get_worker_url()).strip().rstrip("/")
    if not base:
        return {"connected": False, "reason": "No GPU worker URL configured."}
    data = colab_client.probe_colab(base, timeout_s=timeout_s)
    data["kind"] = active_worker_kind() or "custom"
    data["compute_mode"] = worker_compute_mode()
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
    composition_id: str | None = None,
    frames: list[Path] | None = None,
    engine: str | None = None,
) -> Path:
    """Queue an async render on the worker and download the MP4 when it lands.

    `engine` selects the worker-side engine directory (ALLOWED_ENGINES):
    "remotion-3d" (default), "remotion-2d-chaipter", "remotion-cel" or
    "chupchaap-2d" (fast-CPU SFX + render template).
    """
    base = (url or get_worker_url()).strip().rstrip("/")
    if not base:
        raise RuntimeError("No Remote Render Worker URL configured. Add one in the Remote Render Worker tab, or render locally.")
    return colab_client.render_on_colab(
        props_file=props_file,
        audio_wav=audio_wav,
        out_mp4=out_mp4,
        scale=scale,
        concurrency=concurrency,
        url=base,
        on_progress=on_progress,
        on_stage=on_stage,
        composition_id=composition_id,
        frames=frames,
        engine=engine,
    )
