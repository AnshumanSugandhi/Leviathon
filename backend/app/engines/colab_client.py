"""HTTP bridge to offload Layer 2 (Free GPU TTS: XTTS-v2 / Indic-Parler-TTS) and Layer 3 (Remotion 3D) to Google Colab T4 GPU."""
from __future__ import annotations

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
    """Upload remotion_props.json + mix.wav to Colab T4 GPU worker and stream back final.mp4."""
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
        with httpx.stream(
            "POST",
            f"{base}/render",
            files=files,
            data=data,
            timeout=settings.colab_render_timeout,
        ) as resp:
            if resp.status_code != 200:
                detail = resp.read().decode("utf-8", errors="ignore")[:400]
                raise RuntimeError(f"Colab GPU render failed (HTTP {resp.status_code}): {detail}")
            with out_mp4.open("wb") as out:
                for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                    out.write(chunk)

    if not out_mp4.is_file() or out_mp4.stat().st_size < 10_000:
        raise RuntimeError("Colab GPU worker returned an empty or invalid MP4.")
    return out_mp4
