"""HTTP bridge to offload Layer 2 (Free GPU TTS: XTTS-v2 / Indic-Parler-TTS) and Layer 3 (Remotion 3D) to Google Colab T4 GPU."""
from __future__ import annotations

import socket
import threading
import time
from pathlib import Path
from typing import Any, Callable

import httpx

from ..core.config import get_colab_url, settings

# Health probes hit a Cloudflare quick tunnel, which can take several seconds on a cold
# connection. Cache the result so the UI polls stay instant instead of queueing requests.
_STATUS_TTL_S = 15.0
_status_lock = threading.Lock()
_status_cache: dict[str, Any] = {"data": {}, "ts": 0.0, "url": ""}
_status_inflight = False


def _base_url(url: str | None = None) -> str:
    return (url or get_colab_url()).strip().rstrip("/")


def _tunnel_headers(base: str) -> dict[str, str]:
    """ngrok's free tier serves an HTML warning page unless this header is present."""
    try:
        host = httpx.URL(base).host or ""
    except Exception:
        host = ""
    return {"ngrok-skip-browser-warning": "true"} if "ngrok" in str(host) else {}


def _ping_alive(base: str, timeout_s: float = 6.0) -> bool | None:
    """True/False if the worker's trivial `/ping` answers, None if it does not exist (old worker)."""
    try:
        r = httpx.get(
            f"{base}/ping",
            headers=_tunnel_headers(base),
            timeout=httpx.Timeout(timeout_s, connect=min(6.0, timeout_s)),
        )
        if r.status_code == 200:
            return True
        if r.status_code == 404:
            return None
        return False
    except Exception:
        return False


def probe_colab(url: str | None = None, timeout_s: float = 6.0) -> dict[str, Any]:
    """Single `/health` probe with timing + a human-readable reason on failure."""
    base = _base_url(url)
    if not base:
        return {"connected": False, "reason": "No Colab worker URL configured."}

    info: dict[str, Any] = {"url": base, "connected": False}
    started = time.perf_counter()
    try:
        timeout = httpx.Timeout(timeout_s, connect=min(6.0, timeout_s))
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(f"{base}/health", headers=_tunnel_headers(base))
        info["elapsed_ms"] = int((time.perf_counter() - started) * 1000)
        info["status_code"] = resp.status_code
        if resp.status_code == 200:
            try:
                data = resp.json()
            except Exception:
                info["reason"] = "Worker returned 200 but the body was not JSON (is the tunnel URL a webpage?)."
                return info
            info.update({k: v for k, v in data.items() if k not in ("connected", "url")})
            info["connected"] = True
            if data.get("ok") is False:
                info["connected"] = False
                info["reason"] = f"Worker /health reported a degraded state: {data.get('error') or 'unknown'}"
        elif resp.status_code in (502, 503, 504, 530):
            info["reason"] = f"HTTP {resp.status_code} - the tunnel is up but no worker is listening (Colab cell 5 crashed or the runtime restarted)."
        else:
            alive = _ping_alive(base, timeout_s)
            if alive is True:
                info["reason"] = (
                    f"HTTP {resp.status_code} from /health, but the worker process is alive. "
                    "Re-run Cell 4 then Cell 5 in Colab to load the hardened health check."
                )
            elif alive is False:
                info["reason"] = f"HTTP {resp.status_code} from /health (worker not responding on /ping either)."
            else:
                info["reason"] = f"HTTP {resp.status_code}"
    except httpx.ConnectTimeout:
        info["elapsed_ms"] = int((time.perf_counter() - started) * 1000)
        info["reason"] = (
            "Connect timeout - the tunnel host is not reachable. cloudflared quick tunnels die "
            "when the Colab runtime stops; re-run Cell 5 and paste the new URL."
        )
    except httpx.ReadTimeout:
        info["elapsed_ms"] = int((time.perf_counter() - started) * 1000)
        info["reason"] = "Read timeout - the worker accepted the connection but did not answer /health."
    except Exception as e:  # DNS failure, TLS, tunnel gone, etc.
        info["elapsed_ms"] = int((time.perf_counter() - started) * 1000)
        info["reason"] = f"{type(e).__name__}: {str(e)[:240]}"
    return info


def check_colab_health(url: str | None = None, timeout_s: float = 6.0) -> dict[str, Any]:
    """Direct (blocking) health check. Prefer `colab_status()` for API routes."""
    return probe_colab(url, timeout_s=timeout_s)


def _refresh_status(url: str) -> None:
    global _status_inflight
    data = probe_colab(url)
    with _status_lock:
        _status_cache.update(data=data, ts=time.time(), url=url)
        _status_inflight = False


def colab_status(url: str | None = None, wait_s: float = 2.5, force: bool = False) -> dict[str, Any]:
    """Non-blocking status: returns the cached probe (<= 15s old) or waits briefly for a fresh one.

    `checking: True` means a probe is still running in the background and the payload is stale.
    """
    global _status_inflight
    base = _base_url(url)
    if not base:
        return {"connected": False, "reason": "No Colab worker URL configured.", "checking": False}

    now = time.time()
    with _status_lock:
        fresh = (
            _status_cache["data"]
            and _status_cache["url"] == base
            and (now - _status_cache["ts"]) < _STATUS_TTL_S
        )
        if fresh and not force:
            cached = dict(_status_cache["data"])
            cached["age_s"] = round(now - _status_cache["ts"], 1)
            cached["checking"] = False
            return cached
        stale = dict(_status_cache["data"]) if _status_cache["url"] == base else {}
        started_here = not _status_inflight
        if started_here:
            _status_inflight = True

    if started_here:
        worker = threading.Thread(target=_refresh_status, args=(base,), daemon=True, name="colab-probe")
        worker.start()
        worker.join(max(0.0, wait_s))
        with _status_lock:
            if _status_cache["data"] and _status_cache["url"] == base and _status_cache["ts"] >= now:
                cached = dict(_status_cache["data"])
                cached["checking"] = False
                cached["age_s"] = round(time.time() - _status_cache["ts"], 1)
                return cached

    with _status_lock:
        checking = _status_inflight
    payload = stale or {"connected": False, "url": base, "reason": "Probing the Colab worker..."}
    payload["url"] = payload.get("url") or base
    payload["checking"] = checking
    return payload


def diagnose_colab(url: str | None = None) -> dict[str, Any]:
    """Per-phase timings so a slow/failed tunnel can be told apart from a slow backend."""
    base = _base_url(url)
    out: dict[str, Any] = {"configured": bool(base), "url": base}
    if not base:
        out["reason"] = "No Colab worker URL configured."
        return out

    timings: dict[str, Any] = {}
    host = httpx.URL(base).host
    out["host_kind"] = "cloudflare_quick_tunnel" if str(host).endswith("trycloudflare.com") else "other"

    import socket

    t0 = time.perf_counter()
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
        timings["dns_ms"] = int((time.perf_counter() - t0) * 1000)
        timings["ip_families"] = sorted({("IPv6" if i[0] == socket.AF_INET6 else "IPv4") for i in infos})
    except Exception as e:
        timings["dns_ms"] = int((time.perf_counter() - t0) * 1000)
        timings["dns_error"] = f"{type(e).__name__}: {e}"

    for family, label in ((socket.AF_INET, "IPv4"), (socket.AF_INET6, "IPv6")):
        t0 = time.perf_counter()
        try:
            sock = socket.socket(family, socket.SOCK_STREAM)
            sock.settimeout(6)
            sock.connect((host, 443))
            sock.close()
            timings[f"tcp_{label}_ms"] = int((time.perf_counter() - t0) * 1000)
        except Exception as e:
            timings[f"tcp_{label}_ms"] = int((time.perf_counter() - t0) * 1000)
            timings[f"tcp_{label}_error"] = f"{type(e).__name__}: {str(e)[:120]}"

    out["timings"] = timings
    out["health"] = probe_colab(base, timeout_s=10.0)
    return out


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
    base = _base_url(url)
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
            # First call loads the XTTS-v2 checkpoint (~2 GB) on a cold worker.
            headers=_tunnel_headers(base),
            timeout=600,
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
    concurrency: int = 0,
    url: str | None = None,
    on_progress: Callable[[float], None] | None = None,
    on_stage: Callable[[str], None] | None = None,
    composition_id: str | None = None,
    frames: list[Path] | None = None,
    engine: str | None = None,
) -> Path:
    """Upload props + audio to the Colab T4 worker via async flow:
    1) POST /render -> {"ok": true, "job_id": ...} (multipart props, audio; form scale, concurrency)
    2) Poll GET /render/{job_id} every 3s until "done" or "error"
    3) GET /render/{job_id}/result to stream the MP4 (avoids Cloudflare 100s timeout)

    strict_gpu is enforced by the caller (renderer.py) - GPU failures raise explicitly,
    NEVER silently fall back to local CPU rendering.
    """
    base = _base_url(url)
    if not base:
        raise RuntimeError("Colab GPU worker URL is not set. Configure it in the Colab GPU panel.")

    def _stage(text: str, fraction: float | None = None) -> None:
        if on_stage:
            on_stage(text)
        if on_progress and fraction is not None:
            on_progress(fraction)

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    size_mb = round((props_file.stat().st_size + audio_wav.stat().st_size) / (1024 * 1024), 1)
    _stage(f"Uploading props + audio to the Colab GPU ({size_mb} MB)", 0.05)

    # Step 1: POST /render (matches @app.post("/render") in the Colab worker.py)
    frame_files: list[tuple[int, Any]] = []
    try:
        audio_suffix = Path(audio_wav).suffix.lower() or ".wav"
        with props_file.open("rb") as pf, audio_wav.open("rb") as af:
            files: list[tuple[str, Any]] = [
                ("props", ("remotion_props.json", pf, "application/json")),
                ("audio", (f"mix{audio_suffix}", af, "audio/wav")),
            ]
            frame_uploads: list[tuple[str, Any]] = []
            for fh in [Path(f) for f in (frames or []) if Path(f).is_file()]:
                handle = fh.open("rb")
                frame_files.append((len(frame_files), handle))
                frame_uploads.append(("frames", (fh.name, handle, "application/octet-stream")))
            files.extend(frame_uploads)
            data = {"scale": str(scale), "concurrency": str(int(concurrency or 0))}
            if composition_id:
                data["composition_id"] = str(composition_id)
            # Engine selector (worker ALLOWED_ENGINES): "chupchaap-2d" switches
            # the worker to the fast-CPU SFX+render template; omitted = remotion-3d.
            if engine:
                data["engine"] = str(engine)
            start_resp = httpx.post(
                f"{base}/render",
                files=files,
                data=data,
                headers=_tunnel_headers(base),
                timeout=300,
            )
    finally:
        for _, handle in frame_files:
            try:
                handle.close()
            except Exception:
                pass

    if start_resp.status_code not in (200, 202):
        raise RuntimeError(f"Colab GPU render start failed (HTTP {start_resp.status_code}): {start_resp.text}")

    try:
        start_payload = start_resp.json()
    except Exception as e:
        raise RuntimeError(f"Colab GPU worker returned a non-JSON start response: {start_resp.text[:200]}") from e
    render_id = str(start_payload.get("job_id") or start_payload.get("render_id") or "").strip()
    if not render_id:
        raise RuntimeError("Colab GPU worker did not return a job_id.")

    _stage(f"Queued on the Colab GPU worker (job {render_id[:8]})", 0.15)

    # Step 2: Poll GET /render/{render_id} every 3s
    timeout_s = max(60, int(settings.colab_render_timeout))
    deadline = time.time() + timeout_s
    started = time.time()
    consecutive_errors = 0
    last_progress_text = ""

    while time.time() < deadline:
        try:
            st = httpx.get(
                f"{base}/render/{render_id}",
                headers=_tunnel_headers(base),
                timeout=30,
            )
        except (socket.gaierror, httpx.ConnectError, httpx.ReadTimeout) as e:  # transient tunnel/network blip; keep polling
            consecutive_errors += 1
            if consecutive_errors >= 6 or "11001" in str(e):
                raise RuntimeError(f"Colab GPU worker unreachable while polling job {render_id}.") from e
            time.sleep(3)
            continue

        consecutive_errors = 0
        if st.status_code == 404:
            raise RuntimeError("Colab GPU render job disappeared (the worker may have restarted).")
        if st.status_code != 200:
            time.sleep(3)
            continue

        info = st.json()
        status = str(info.get("status") or "")
        progress = str(info.get("progress") or info.get("stage") or "")
        error = info.get("error")

        if progress and progress != last_progress_text:
            last_progress_text = progress
            _stage(f"GPU {progress}", None)

        if status == "done":
            break
        if status == "error":
            raise RuntimeError(f"Colab GPU render failed: {error or 'unknown error'}")

        elapsed = int(time.time() - started)
        label = f"GPU rendering ({elapsed // 60}m {elapsed % 60:02d}s elapsed)"
        _stage(label, 0.2)
        time.sleep(3)
    else:
        raise RuntimeError(f"Colab GPU render timed out after {timeout_s}s (last status: {last_progress_text}).")

    # Step 3: GET /render/{render_id}/result - stream the MP4
    _stage("Downloading the rendered MP4 from Colab", 0.98)
    with httpx.stream(
        "GET",
        f"{base}/render/{render_id}/result",
        headers=_tunnel_headers(base),
        timeout=timeout_s,
    ) as resp:
        if resp.status_code != 200:
            detail = resp.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"Colab GPU result download failed (HTTP {resp.status_code}): {detail}")
        with out_mp4.open("wb") as out:
            for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                out.write(chunk)

    if not out_mp4.is_file() or out_mp4.stat().st_size < 10_000:
        raise RuntimeError("Colab GPU worker returned an empty or invalid MP4.")
    return out_mp4
