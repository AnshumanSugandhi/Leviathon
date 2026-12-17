"""Remote Render Worker compute-mode command builder: CPU-only mode must produce
`--gl=swangle` and `--concurrency=2` (concurrency configurable via env var)."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.engines import worker_client


def test_cpu_only_flags_default_concurrency_two():
    flags = worker_client.compute_mode_flags("cpu")
    assert flags == ["--gl=swangle", "--concurrency=2"]
    assert worker_client.resolve_compute_mode("cpu") == "cpu"
    assert worker_client.resolve_compute_mode("cpu-only") == "cpu"
    assert worker_client.resolve_compute_mode("gpu") == "gpu"
    assert worker_client.normalize_compute_mode("angle-egl") == "gpu"
    assert worker_client.normalize_compute_mode("swangle") == "cpu"


def test_build_render_command_cpu_mode():
    cmd = worker_client.build_render_command(
        "src/index.ts",
        "/tmp/lev/raw.mp4",
        props="/tmp/lev/remotion_props.json",
        scale=0.5,
        compute_mode="cpu",
    )
    joined = " ".join(cmd)
    assert "--gl=swangle" in joined
    assert "--concurrency=2" in joined
    assert "angle-egl" not in joined
    assert "--codec h264" in joined
    assert "--scale 0.5" in joined


def test_build_render_command_cpu_mode_concurrency_env_override(monkeypatch):
    monkeypatch.setenv("REMOTION_CONCURRENCY", "4")
    cmd = worker_client.build_render_command("src/index.ts", "/tmp/raw.mp4", compute_mode="cpu")
    joined = " ".join(cmd)
    assert "--gl=swangle" in joined
    assert "--concurrency=4" in joined


def test_build_render_command_gpu_mode():
    cmd = worker_client.build_render_command("src/index.ts", "/tmp/raw.mp4", compute_mode="gpu")
    joined = " ".join(cmd)
    assert "--gl=angle-egl" in joined
    assert "swangle" not in joined
    assert "--concurrency" not in joined


def test_default_compute_mode_is_cpu():
    with patch.object(worker_client.settings, "remote_worker_compute_mode", "cpu"):
        assert worker_client.resolve_compute_mode(None) == "cpu"
        assert worker_client.compute_mode_flags(None) == ["--gl=swangle", "--concurrency=2"]
    with patch.object(worker_client.settings, "remote_worker_compute_mode", "gpu"):
        assert worker_client.resolve_compute_mode(None) == "gpu"
        assert worker_client.compute_mode_flags(None) == ["--gl=angle-egl"]


def test_worker_compute_mode_defaults_to_cpu():
    assert worker_client.worker_compute_mode(None) in ("cpu", "gpu")
    assert worker_client.worker_compute_mode(None) == "cpu"


# --- Colab worker route alignment (POST /render, GET /render/{job_id}, GET /render/{job_id}/result)


class _FakeResponse:
    def __init__(self, status_code=200, json_data=None, text=""):
        self.status_code = status_code
        self._json_data = json_data
        self.text = text

    def json(self):
        if self._json_data is None:
            raise ValueError("no json")
        return self._json_data


class _FakeStreamResponse:
    def __init__(self, chunks):
        self.status_code = 200
        self._chunks = chunks

    def read(self):
        return b"".join(self._chunks)

    def iter_bytes(self, chunk_size=1024):
        for chunk in self._chunks:
            yield chunk


class _FakeStreamContext:
    def __init__(self, response):
        self._response = response

    def __enter__(self):
        return self._response

    def __exit__(self, *args):
        return False


class FakeHttpx:
    """Records (method, url) calls and replays scripted responses in order."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def _match(self, method, url):
        for i, item in enumerate(self.script):
            if item["method"] == method and url.startswith(item["url"]):
                return self.script.pop(i)
        raise AssertionError(f"No scripted response for {method} {url}; script={self.script}")

    def post(self, url, **kwargs):
        item = self._match("POST", url)
        self.calls.append(("POST", url, kwargs))
        return item["response"]

    def get(self, url, **kwargs):
        item = self._match("GET", url)
        self.calls.append(("GET", url, kwargs))
        return item["response"]

    def stream(self, method, url, **kwargs):
        item = self._match(method, url)
        self.calls.append((method, url, kwargs))
        return _FakeStreamContext(item["response"])


def test_colab_client_never_uses_old_render_routes():
    from backend.app.engines import colab_client

    colab_src = Path(colab_client.__file__).read_text(encoding="utf-8")
    assert "/render/start" not in colab_src
    assert "/render/status/" not in colab_src
    assert "/render/download/" not in colab_src

    worker_src = (REPO_ROOT_PATH / "backend" / "app" / "api" / "routes" / "worker.py").read_text(encoding="utf-8")
    assert '"/render/start"' not in worker_src
    assert '"/render/status/' not in worker_src
    assert '"/render/download/' not in worker_src


def test_render_on_colab_uses_colab_worker_routes(tmp_path, monkeypatch):
    import time

    from backend.app.engines import colab_client

    monkeypatch.setattr(time, "sleep", lambda _s: None)

    base = "https://worker.example"
    job_id = "job-123"
    script = [
        {
            "method": "POST",
            "url": f"{base}/render",
            "response": _FakeResponse(200, {"ok": True, "job_id": job_id, "status": "queued"}),
        },
        {
            "method": "GET",
            "url": f"{base}/render/{job_id}",
            "response": _FakeResponse(200, {"job_id": job_id, "status": "running"}),
        },
        {
            "method": "GET",
            "url": f"{base}/render/{job_id}",
            "response": _FakeResponse(200, {"job_id": job_id, "status": "done"}),
        },
        {
            "method": "GET",
            "url": f"{base}/render/{job_id}/result",
            "response": _FakeStreamResponse([b"x" * 1024] * 16),
        },
    ]
    fake = FakeHttpx(script)
    monkeypatch.setattr(colab_client, "httpx", fake)

    props = tmp_path / "props.json"
    props.write_text("{}")
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"RIFF-fake-audio")
    out_mp4 = tmp_path / "out.mp4"

    colab_client.render_on_colab(props, audio, out_mp4, url=base)

    # Route sequence: POST /render (never /render/start), poll GET /render/{job_id}, download GET /render/{job_id}/result.
    urls = [(m, u) for (m, u, _kwargs) in fake.calls]
    assert ("POST", f"{base}/render") in urls
    assert not any("/render/start" in u for (_m, u) in urls)
    poll_urls = [u for (m, u) in urls if m == "GET" and u == f"{base}/render/{job_id}"]
    assert set(poll_urls) == {f"{base}/render/{job_id}"}
    assert len(poll_urls) >= 1
    result_urls = [u for (m, u) in urls if m == "GET" and u.endswith("/result")]
    assert result_urls == [f"{base}/render/{job_id}/result"]

    # Start request is multipart with props + audio and form fields scale/concurrency.
    start_call = [c for c in fake.calls if c[0] == "POST"][0]
    files_arg = start_call[2]["files"]
    keys = {item[0] for item in files_arg}
    assert keys == {"props", "audio"}
    # Phase A: Remote GPU dispatch locked to concurrency=1 (never 0 or 2)
    assert start_call[2]["data"] == {"scale": "1.0", "concurrency": "1"}

    assert out_mp4.is_file()
    assert out_mp4.stat().st_size >= 10_000
    assert out_mp4.read_bytes() == b"x" * 16384
