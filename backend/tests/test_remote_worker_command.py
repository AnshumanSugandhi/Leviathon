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
