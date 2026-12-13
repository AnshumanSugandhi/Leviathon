"""2D Frame Upload mode: per-channel defaults, frame->shot mapping, bed-audio mixing,
composition/container selection for the remote worker, and the Studio upload endpoints."""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

import pytest

from backend.app.core.jobs import (
    default_visual_render_mode,
    job_visual_render_mode,
    normalize_visual_render_mode,
)
from backend.app.engines import worker_client
from backend.app.engines.remotion_3d import renderer


# --------------------------------------------------------------------------------------
# Visual-mode normalization / channel defaults
# --------------------------------------------------------------------------------------


def test_channel_defaults():
    assert default_visual_render_mode("deadlock") == "2d_frames"
    assert default_visual_render_mode("chitraverse") == "2d_frames"
    assert default_visual_render_mode("chupchaap") == "3d_cartoon"
    assert default_visual_render_mode("clipper") == "3d_cartoon"
    assert default_visual_render_mode(None) == "3d_cartoon"


def test_normalize_visual_render_mode_aliases():
    assert normalize_visual_render_mode("2d_frames") == "2d_frames"
    assert normalize_visual_render_mode("2D") == "2d_frames"
    assert normalize_visual_render_mode("deadlock_2d") == "2d_frames"
    assert normalize_visual_render_mode("3d_cartoon") == "3d_cartoon"
    assert normalize_visual_render_mode("cartoon3d") == "3d_cartoon"
    # Unknown/empty falls back to the channel default, never to a worker mode.
    assert normalize_visual_render_mode("auto", channel_id="deadlock") == "2d_frames"
    assert normalize_visual_render_mode(None, channel_id="chupchaap") == "3d_cartoon"


def test_job_visual_render_mode_reads_top_level_then_options():
    assert job_visual_render_mode({"render_mode": "2d_frames", "options": {"render_mode": "colab"}}) == "2d_frames"
    assert job_visual_render_mode({"options": {"visual_render_mode": "2d_frames", "render_mode": "auto"}}) == "2d_frames"
    assert job_visual_render_mode({"channel_id": "chitraverse", "options": {}}) == "2d_frames"
    assert job_visual_render_mode({"channel_id": "chupchaap", "options": {"render_mode": "kaggle"}}) == "3d_cartoon"
    assert job_visual_render_mode(None) == "3d_cartoon"


# --------------------------------------------------------------------------------------
# Composition selection + remote-worker command
# --------------------------------------------------------------------------------------


def test_composition_for_visual_mode():
    assert renderer.composition_for_visual_mode("2d_frames") == "Deadlock2DShort"
    assert renderer.composition_for_visual_mode("2d") == "Deadlock2DShort"
    assert renderer.composition_for_visual_mode("3d_cartoon") == "Cartoon3DShort"
    assert renderer.composition_for_visual_mode(None) == "Cartoon3DShort"
    assert renderer.composition_for_visual_mode(None, {"visual_render_mode": "2d_frames"}) == "Deadlock2DShort"
    assert renderer.composition_for_visual_mode(None, {"visualRenderMode": "3d_cartoon"}) == "Cartoon3DShort"


def test_build_render_command_inserts_composition_id():
    cmd_2d = worker_client.build_render_command(
        "src/index.ts", "/tmp/raw.mp4", composition_id="Deadlock2DShort", compute_mode="cpu"
    )
    assert cmd_2d[:4] == ["npx", "remotion", "render", "src/index.ts"]
    assert cmd_2d[4] == "Deadlock2DShort"
    assert cmd_2d[5] == "/tmp/raw.mp4"

    # Legacy shape (no composition) is unchanged for existing 3D callers/tests.
    cmd_3d = worker_client.build_render_command("src/index.ts", "/tmp/raw.mp4", compute_mode="cpu")
    assert cmd_3d[:5] == ["npx", "remotion", "render", "src/index.ts", "/tmp/raw.mp4"]


# --------------------------------------------------------------------------------------
# Frame ordering / shot mapping / props stamping
# --------------------------------------------------------------------------------------


def test_map_frames_to_shots_natural_order():
    mapping = renderer.map_frames_to_shots(
        ["10.png", "2.png", "01.png", "shot_a.jpg"],
        ["shot_01", "shot_02", "shot_03", "shot_04"],
    )
    assert mapping == {
        "shot_01": "01.png",
        "shot_02": "2.png",
        "shot_03": "10.png",
        "shot_04": "shot_a.jpg",
    }


def _write_frames(job_dir: Path, names: list[str]) -> None:
    frames_dir = job_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for name in names:
        (frames_dir / name).write_bytes(b"fake-image")


def test_stamp_frame_sources_maps_by_shot_time_order(tmp_path):
    job_dir = tmp_path / "job42"
    _write_frames(job_dir, ["02.png", "01.png", "notes.txt"])
    (job_dir / "frames" / "03.webp").write_bytes(b"fake-image")

    props = {
        "blueprint": {
            "shots": [
                {"id": "late", "a": 300, "b": 450},
                {"id": "early", "a": 0, "b": 150},
                {"id": "mid", "a": 150, "b": 300},
                {"id": "overflow", "a": 450, "b": 600},
            ]
        }
    }
    renderer.stamp_frame_sources(props, job_dir)
    shots = {s["id"]: s for s in props["blueprint"]["shots"]}
    assert shots["early"]["frame_src"] == "jobs/job42/frames/01.png"
    assert shots["mid"]["frame_src"] == "jobs/job42/frames/02.png"
    assert shots["late"]["frame_src"] == "jobs/job42/frames/03.webp"
    # More shots than frames: the overflow shot carries no still (player holds the last frame).
    assert "frame_src" not in shots["overflow"]
    assert props["jobId"] == "job42"


def test_sorted_frame_files_ignores_non_images(tmp_path):
    job_dir = tmp_path / "job7"
    _write_frames(job_dir, ["b.jpg", "a.png", "c.txt", "d.mp4"])
    names = [p.name for p in renderer.sorted_frame_files(job_dir)]
    assert names == ["a.png", "b.jpg"]


# --------------------------------------------------------------------------------------
# Bed audio detection + mixing
# --------------------------------------------------------------------------------------


def test_detect_bed_audio(tmp_path):
    assert renderer.detect_bed_audio(tmp_path) is None
    (tmp_path / "bed.mp3").write_bytes(b"fake")
    assert renderer.detect_bed_audio(tmp_path) == tmp_path / "bed.mp3"
    (tmp_path / "bed.mp3").unlink()
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "bed.wav").write_bytes(b"fake")
    assert renderer.detect_bed_audio(tmp_path) == assets / "bed.wav"


def test_mix_bed_under_voice(tmp_path):
    import shutil
    import subprocess

    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not available")

    def _tone(path: Path, freq: int) -> Path:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration=2",
             "-ar", "48000", str(path)],
            check=True,
        )
        return path

    voice = _tone(tmp_path / "voice.wav", 440)
    bed = _tone(tmp_path / "bed.wav", 220)
    out = tmp_path / "mix.wav"
    result = renderer.mix_bed_under_voice(voice, bed, out)
    assert result == out
    assert out.is_file() and out.stat().st_size > 1000
    from backend.app.core.media import probe

    # _mix_audio pads to a 5s floor, so duration may exceed the 2s clips — the voice must not clip.
    assert float(probe(out).get("duration") or 0) >= 1.9


# --------------------------------------------------------------------------------------
# Studio upload endpoints (frames bulk/single, bed, frame serving)
# --------------------------------------------------------------------------------------


@pytest.fixture()
def studio_client(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from backend.app.api.routes import studio

    job_dir = tmp_path / "job99"
    job_dir.mkdir(parents=True)
    (job_dir / "episode.json").write_text(
        '{"title": "t", "fps": 30, "total_frames": 900, "shots": ['
        '{"id": "shot_01", "a": 0, "b": 300},'
        '{"id": "shot_02", "a": 300, "b": 600},'
        '{"id": "shot_03", "a": 600, "b": 900}]}'
    )
    job = {
        "id": "job99",
        "dir": str(job_dir),
        "status": "draft",
        "title": "Test",
        "channel_id": "deadlock",
        "options": {},
        "layers": {"visuals": {}},
    }

    class _FakeStore:
        def get(self, job_id):
            return job if job_id == "job99" else None

        def save(self, _job):
            return None

    monkeypatch.setattr(studio, "job_store", _FakeStore())
    app = FastAPI()
    app.include_router(studio.router)
    return TestClient(app), job, job_dir


def test_bulk_frame_upload_maps_to_shots(studio_client):
    client, job, job_dir = studio_client
    resp = client.post(
        "/api/jobs/job99/frames",
        files=[
            ("files", ("02.png", b"img2", "image/png")),
            ("files", ("01.png", b"img1", "image/png")),
            ("files", ("03.jpg", b"img3", "image/jpeg")),
        ],
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["visual_render_mode"] == "2d_frames"
    assert job["render_mode"] == "2d_frames"
    assert job["options"]["visual_render_mode"] == "2d_frames"
    by_shot = {f["shot_id"]: f["filename"] for f in data["frames"]}
    assert by_shot == {"shot_01": "01.png", "shot_02": "02.png", "shot_03": "03.jpg"}
    assert (job_dir / "frames" / "01.png").read_bytes() == b"img1"

    preview = client.get("/api/jobs/job99/frames/02.png")
    assert preview.status_code == 200
    assert preview.content == b"img2"


def test_single_frame_upload_replaces_slot(studio_client):
    client, job, job_dir = studio_client
    client.post("/api/jobs/job99/frames", files=[("files", ("01.png", b"old", "image/png"))])
    resp = client.post(
        "/api/jobs/job99/frames",
        files=[("files", ("replacement.webp", b"new", "image/webp"))],
        data={"shot_index": "0", "shot_id": "shot_01"},
    )
    assert resp.status_code == 200, resp.text
    frames_dir = job_dir / "frames"
    # Same slot, new extension: the old file for that slot is gone, exactly one frame remains.
    assert sorted(p.name for p in frames_dir.iterdir()) == ["shot_01.webp"]
    assert resp.json()["frames"][0]["shot_id"] == "shot_01"


def test_frame_upload_rejects_bad_extension_and_empty(studio_client):
    client, _job, _job_dir = studio_client
    bad = client.post("/api/jobs/job99/frames", files=[("files", ("anim.gif", b"x", "image/gif"))])
    assert bad.status_code == 400
    empty = client.post("/api/jobs/job99/frames", files=[("files", ("01.png", b"", "image/png"))])
    assert empty.status_code == 400
    missing_job = client.post("/api/jobs/nope/frames", files=[("files", ("01.png", b"x", "image/png"))])
    assert missing_job.status_code == 404


def test_bed_upload_and_serve(studio_client):
    client, _job, job_dir = studio_client
    resp = client.post("/api/jobs/job99/bed", files=[("file", ("my-bed.mp3", b"audio-bytes", "audio/mpeg"))])
    assert resp.status_code == 200, resp.text
    assert resp.json()["filename"] == "bed.mp3"
    assert (job_dir / "bed.mp3").read_bytes() == b"audio-bytes"

    served = client.get("/api/jobs/job99/bed")
    assert served.status_code == 200
    assert served.content == b"audio-bytes"

    bad = client.post("/api/jobs/job99/bed", files=[("file", ("song.txt", b"x", "text/plain"))])
    assert bad.status_code == 400
