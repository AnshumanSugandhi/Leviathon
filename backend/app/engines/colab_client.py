"""HTTP bridge to offload Layer 2 (Free GPU TTS: XTTS-v2 / Indic-Parler-TTS) and Layer 3 (Remotion 3D) to Google Colab T4 GPU."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import httpx

from ..core.config import get_colab_url, settings


def check_colab_health(url: str | None = None) -> dict[str, Any]:
    base = (url or get_colab_url()).strip().rstrip("/")
    if not base:
        return {"connected": False, "reason": "No Colab worker URL configured."}
    try:
        r = httpx.get(f"{base}/health", timeout=10)
        if r.status_code == 200:
            data = r.json()
            return {"connected": True, "url": base, **data}
        return {"connected": False, "url": base, "reason": f"HTTP {r.status_code}"}
    except Exception as e:
        return {"connected": False, "url": base, "reason": str(e)}


def synthesize_tts_on_colab(
    text: str,
    out_wav: Path,
    speaker: str = "narrator",
    emotion: str = "neutral",
    lang: str = "hinglish",
    engine: str = "xtts_v2",
    url: str | None = None,
) -> bool:
    """Generate free GPU voice-cloned/emotion-styled speech on Colab (XTTS-v2 or Indic-Parler-TTS)."""
    base = (url or get_colab_url()).strip().rstrip("/")
    if not base or not text.strip():
        return False
    try:
        r = httpx.post(
            f"{base}/tts",
            json={
                "text": text,
                "speaker": speaker,
                "emotion": emotion,
                "lang": lang,
                "engine": engine,
            },
            timeout=120,
        )
        if r.status_code == 200 and len(r.content) > 1000:
            out_wav.parent.mkdir(parents=True, exist_ok=True)
            out_wav.write_bytes(r.content)
            return True
    except Exception:
        return False
    return False


def render_on_colab(
    props_file: Path,
    audio_wav: Path,
    out_mp4: Path,
    scale: float = 1.0,
    url: str | None = None,
) -> Path:
    """Upload props + audio to the Colab T4 worker, poll the async render job, then download the MP4.

    Cloudflare quick tunnels return HTTP 524 if an origin request runs longer than ~100s, so the
    worker intentionally responds to `POST /render` immediately and renders in a background thread.
    """
    base = (url or get_colab_url()).strip().rstrip("/")
    if not base:
        raise RuntimeError("Colab GPU worker URL is not set. Configure it in the Colab GPU panel.")

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    with props_file.open("rb") as pf, audio_wav.open("rb") as af:
        files = {
            "props": ("remotion_props.json", pf, "application/json"),
            "audio": ("mix.wav", af, "audio/wav"),
        }
        data = {"scale": str(scale)}
        start = httpx.post(f"{base}/render", files=files, data=data, timeout=180)

    if start.status_code != 200:
        detail = start.text[:500]
        raise RuntimeError(f"Colab GPU render start failed (HTTP {start.status_code}): {detail}")

    payload = start.json()
    job_id = str(payload.get("job_id") or "").strip()
    if not job_id:
        raise RuntimeError("Colab GPU worker did not return a render job id.")

    timeout_s = max(60, int(settings.colab_render_timeout))
    deadline = time.time() + timeout_s
    last_status = "queued"
    consecutive_errors = 0

    while time.time() < deadline:
        try:
            st = httpx.get(f"{base}/render/{job_id}", timeout=30)
        except Exception as e:  # transient tunnel/network blip; keep polling
            consecutive_errors += 1
            last_status = f"poll error: {e}"
            if consecutive_errors >= 20:
                raise RuntimeError(f"Colab GPU worker unreachable while polling job {job_id}.") from e
            time.sleep(3)
            continue

        consecutive_errors = 0
        if st.status_code == 404:
            raise RuntimeError("Colab GPU render job disappeared (the worker may have restarted).")
        if st.status_code != 200:
            last_status = f"HTTP {st.status_code}"
            time.sleep(3)
            continue

        info = st.json()
        status = str(info.get("status") or "")
        stage = str(info.get("stage") or "")
        last_status = f"{status} · {stage}".strip(" ·")
        if status == "done":
            break
        if status == "error":
            raise RuntimeError(f"Colab GPU render failed: {info.get('error') or 'unknown error'}")
        time.sleep(3)
    else:
        raise RuntimeError(f"Colab GPU render timed out after {timeout_s}s (last status: {last_status}).")

    with httpx.stream("GET", f"{base}/render/{job_id}/result", timeout=timeout_s) as resp:
        if resp.status_code != 200:
            detail = resp.read().decode("utf-8", errors="ignore")[:400]
            raise RuntimeError(f"Colab GPU result download failed (HTTP {resp.status_code}): {detail}")
        with out_mp4.open("wb") as out:
            for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                out.write(chunk)

    if not out_mp4.is_file() or out_mp4.stat().st_size < 10_000:
        raise RuntimeError("Colab GPU worker returned an empty or invalid MP4.")
    return out_mp4
