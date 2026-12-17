"""Regression tests for the narration/timeline guardrails (AUDIT.md 1.1).

Covers:
- Custom VO uploads keep their pauses by default (`trim_pauses=False`) and the opt-in
  `silenceremove` gate is conservative enough to preserve dramatic beats.
- Every Layer-3 pass re-probes `voice_master.wav`, so a stale short `total_frames` cannot survive
  a Draft->HD / restyle render, and the audio bus is never `-t`-trimmed below the narration.
- Shot cuts align to the first aligned word (-0.12s lead-in), stay contiguous/ordered, keep the
  0.35s episode tail, and every exported caption word carries its exact `shot_index`.
- QA hard-fails when the rendered MP4 is more than 0.5s shorter than the voiceover.

Run from the repo root: python -m pytest backend/tests/test_audio_sync_guardrails.py -q
"""
from __future__ import annotations

import inspect
import json
import math
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

import pytest

from backend.app.core.media import NO_WINDOW, probe
from backend.app.engines.remotion_3d import qa as remotion_qa
from backend.app.engines.remotion_3d import renderer
from backend.app.engines.remotion_3d.renderer import EPISODE_TAIL_SEC

RATE = 48000


# --------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------


def _write_wav(path: Path, segments: list[tuple[float, float]], rate: int = RATE) -> Path:
    """Write a 16-bit mono WAV from (seconds, amplitude) segments (amplitude 0.0 = silence)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = bytearray()
    cursor = 0
    for seconds, amp in segments:
        n = int(round(seconds * rate))
        for i in range(n):
            value = 0 if amp <= 0.0 else int(amp * 32767 * math.sin(2 * math.pi * 180 * (cursor + i) / rate))
            frames += struct.pack("<h", value)
        cursor += n
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(bytes(frames))
    return path


def _duration(path: Path) -> float:
    return float(probe(path).get("duration") or 0.0)


def _make_mp4(path: Path, seconds: float) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"testsrc2=size=320x240:rate=24:duration={seconds:.2f}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={seconds:.2f}",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest", str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW)
    assert res.returncode == 0 and path.is_file(), f"FFmpeg MP4 failed: {res.stderr}"
    return path


def _shot(shot_id: str, scene: int, a: int, b: int, dialogue: str) -> dict[str, Any]:
    return {
        "id": shot_id,
        "scene_index": scene,
        "speaker": "narrator",
        "dialogue": dialogue,
        "set_id": "office_interior",
        "light": "day",
        "camera_preset": "medium_two_shot",
        "actors": [],
        "sfx": [],
        "a": a,
        "b": b,
        "start_sec": round(a / 30, 3),
        "end_sec": round(b / 30, 3),
    }


# --------------------------------------------------------------------------------------
# (a) Custom VO upload: pauses are kept by default, trimming is opt-in and conservative
# --------------------------------------------------------------------------------------


@pytest.fixture()
def vo_client(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from backend.app.api.routes import studio

    job_dir = tmp_path / "jobvo"
    (job_dir / "assets").mkdir(parents=True)
    script = {
        "title": "Pause Upload",
        "scenes": [
            {"chapter": "HOOK", "speaker": "bunty", "voiceover": "Pehla line yahan hai", "duration": 1.0},
            {"chapter": "END", "speaker": "boss", "voiceover": "Doosra line yahan hai", "duration": 1.0},
        ],
    }
    (job_dir / "script.json").write_text(json.dumps(script), encoding="utf-8")
    job = {
        "id": "jobvo",
        "dir": str(job_dir),
        "status": "draft",
        "stage": "Draft",
        "title": "Pause Upload",
        "channel_id": "chupchaap",
        "options": {},
        "layers": {"voice": {}, "visuals": {}},
        "script": script,
    }

    class _FakeStore:
        def get(self, job_id):
            return job if job_id == "jobvo" else None

        def save(self, _job):
            return None

    monkeypatch.setattr(studio, "job_store", _FakeStore())
    fake_words = [
        {"w": "Pehla", "s": 0.0, "e": 0.4, "speaker": "bunty"},
        {"w": "line", "s": 0.4, "e": 0.8, "speaker": "bunty"},
        {"w": "Doosra", "s": 1.2, "e": 1.6, "speaker": "boss"},
        {"w": "line", "s": 1.6, "e": 2.0, "speaker": "boss"},
    ]
    monkeypatch.setattr(
        studio.voice,
        "align_custom_vo",
        lambda master_wav, scenes, total_dur: (
            [
                {"scene": 1, "speaker": "bunty", "emotion": "neutral", "path": str(master_wav),
                 "start_s": 0.0, "end_s": 1.0, "duration": 1.0},
                {"scene": 2, "speaker": "boss", "emotion": "neutral", "path": str(master_wav),
                 "start_s": 1.0, "end_s": 2.0, "duration": 1.0},
            ],
            fake_words,
            "custom-vo (stub)",
        ),
    )
    app = FastAPI()
    app.include_router(studio.router)
    return TestClient(app), studio, job_dir


def test_layer2_upload_vo_default_is_no_trim(vo_client, tmp_path, monkeypatch):
    """Default upload must transcode the master verbatim (no silenceremove)."""
    client, studio, job_dir = vo_client
    calls: list[list[str]] = []
    real_run_ffmpeg = studio.run_ffmpeg

    def _spy(cmd, *args, **kwargs):
        calls.append([str(part) for part in cmd])
        return real_run_ffmpeg(cmd, *args, **kwargs)

    monkeypatch.setattr(studio, "run_ffmpeg", _spy)

    # 0.5s speech, 1.0s dramatic pause, 0.5s speech: the old default carved ~0.46s out of this.
    src = _write_wav(tmp_path / "upload.wav", [(0.5, 0.5), (1.0, 0.0), (0.5, 0.5)])
    with src.open("rb") as handle:
        res = client.post(
            "/api/jobs/jobvo/layer2-upload-vo",
            files={"file": ("custom.wav", handle, "audio/wav")},
        )
    assert res.status_code == 200, res.text

    assert calls, "no ffmpeg call recorded"
    assert not any("silenceremove" in " ".join(cmd) for cmd in calls), "default upload must not trim pauses"
    assert _duration(job_dir / "assets" / "voice_master.wav") == pytest.approx(2.0, abs=0.05)
    assert res.json()["duration"] == pytest.approx(2.0, abs=0.05)


def test_layer2_upload_vo_explicit_trim_is_conservative(vo_client, tmp_path, monkeypatch):
    """Opt-in trimming only collapses near-silence: a 1.0s dramatic pause survives."""
    client, studio, job_dir = vo_client
    calls: list[list[str]] = []
    real_run_ffmpeg = studio.run_ffmpeg

    def _spy(cmd, *args, **kwargs):
        calls.append([str(part) for part in cmd])
        return real_run_ffmpeg(cmd, *args, **kwargs)

    monkeypatch.setattr(studio, "run_ffmpeg", _spy)

    src = _write_wav(tmp_path / "upload2.wav", [(0.5, 0.5), (1.0, 0.0), (0.5, 0.5)])
    with src.open("rb") as handle:
        res = client.post(
            "/api/jobs/jobvo/layer2-upload-vo",
            data={"trim_pauses": "true"},
            files={"file": ("custom.wav", handle, "audio/wav")},
        )
    assert res.status_code == 200, res.text

    trim_cmds = [cmd for cmd in calls if any("silenceremove" in str(part) for part in cmd)]
    assert trim_cmds, "trim_pauses=true must apply silenceremove"
    applied = " ".join(trim_cmds[0])
    assert "stop_threshold=-55dB" in applied and "stop_duration=0.80" in applied
    assert "-42dB" not in applied
    # Old -42dB/0.30s gate collapsed this pause to ~1.54s; the conservative gate keeps it whole.
    assert _duration(job_dir / "assets" / "voice_master.wav") >= 1.95


def test_custom_vo_trim_defaults_and_filter_constant():
    from backend.app.api.routes import studio

    sig = inspect.signature(studio.api_layer2_upload_vo)
    assert sig.parameters["trim_pauses"].default.default is False
    assert "-55dB" in studio.CUSTOM_VO_TRIM_FILTER
    assert "stop_duration=0.80" in studio.CUSTOM_VO_TRIM_FILTER
    assert "-42dB" not in studio.CUSTOM_VO_TRIM_FILTER


# --------------------------------------------------------------------------------------
# (b) Draft->HD re-probe: a stale short total_frames must never survive
# --------------------------------------------------------------------------------------


def test_draft_to_hd_reprobes_full_voice_duration(tmp_path, monkeypatch):
    job_dir = tmp_path / "jobup"
    (job_dir / "assets").mkdir(parents=True)
    voice_dur = 4.0
    _write_wav(job_dir / "assets" / "voice_master.wav", [(voice_dur, 0.4)])
    # Stale mix + stale 2s blueprint from the earlier (broken) Draft render.
    _write_wav(job_dir / "mix.wav", [(2.0, 0.4)])
    stale = {
        "title": "Stale",
        "fps": 30,
        "total_frames": 60,
        "shots": [
            _shot("shot_01", 1, 0, 30, "Pehla line"),
            _shot("shot_02", 2, 30, 60, "Doosra line"),
        ],
    }
    words = [
        {"w": "Pehla", "s": 0.20, "e": 0.6, "scene_index": 1, "speaker": "narrator"},
        {"w": "line", "s": 0.6, "e": 1.0, "scene_index": 1, "speaker": "narrator"},
        {"w": "Doosra", "s": 2.20, "e": 2.6, "scene_index": 2, "speaker": "narrator"},
        {"w": "line", "s": 2.6, "e": 3.0, "scene_index": 2, "speaker": "narrator"},
    ]
    (job_dir / "episode.json").write_text(json.dumps(stale), encoding="utf-8")
    (job_dir / "remotion_props.json").write_text(
        json.dumps({"blueprint": stale, "words": words, "aspectRatio": "9:16"}), encoding="utf-8"
    )

    calls: list[list[str]] = []

    class _Done:
        returncode = 0
        stderr = ""
        stdout = ""

    def _fake_ffmpeg(cmd, *_args, **_kwargs):
        calls.append([str(part) for part in cmd])
        out = Path(cmd[-1])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"\x00" * 64)
        return _Done()

    def _fake_local_render(props_file, props_dir, raw_mp4, scale, composition_id=""):
        Path(raw_mp4).write_bytes(b"raw")
        calls.append(["local_render", str(props_file)])

    monkeypatch.setattr(renderer, "synthesize_shot_sfx_track", lambda *a, **k: None)
    monkeypatch.setattr(renderer, "run_ffmpeg", _fake_ffmpeg)
    monkeypatch.setattr(renderer, "_local_render", _fake_local_render)
    monkeypatch.setattr(renderer.qa, "run_full_qa", lambda *a, **k: {"ok": True})

    result = renderer.render_from_props(job_dir=job_dir, quality="hd", render_mode="local")
    blueprint = result["blueprint"]
    expected_frames = math.ceil((voice_dur + EPISODE_TAIL_SEC) * 30)

    assert blueprint["total_frames"] == expected_frames
    assert blueprint["shots"][-1]["b"] == expected_frames
    assert blueprint["shots"][-1]["end_sec"] == round(voice_dur + EPISODE_TAIL_SEC, 3)
    # Contiguous + ordered after the re-snap.
    assert blueprint["shots"][0]["a"] == 0
    for prev, cur in zip(blueprint["shots"], blueprint["shots"][1:]):
        assert cur["a"] == prev["b"]
        assert cur["start_sec"] >= prev["start_sec"]

    # Persisted so the next pass (and the UI) cannot fall back to the stale length.
    on_disk = json.loads((job_dir / "episode.json").read_text(encoding="utf-8"))
    assert on_disk["total_frames"] == expected_frames
    props_on_disk = json.loads((job_dir / "remotion_props.json").read_text(encoding="utf-8"))
    assert props_on_disk["blueprint"]["total_frames"] == expected_frames

    # The audio bus was grown to the real narration instead of being `-t`-trimmed to 2s.
    apad = [cmd for cmd in calls if "apad=whole_dur" in " ".join(cmd)]
    assert apad, "voice never re-padded from voice_master.wav"
    padded_cmd = apad[0]
    trim_to = float(padded_cmd[padded_cmd.index("-t") + 1])
    assert trim_to >= voice_dur
    assert "assets" in padded_cmd[padded_cmd.index("-i") + 1].replace("\\", "/")


# --------------------------------------------------------------------------------------
# (c) Shot starts align to the first word, stay contiguous, and words carry shot_index
# --------------------------------------------------------------------------------------


def test_shots_align_to_first_word_and_stay_contiguous():
    shots = [
        _shot("shot_01", 1, 0, 60, "Hello there"),
        _shot("shot_02", 2, 60, 120, "Second line"),
        _shot("shot_03", 3, 120, 180, "Third line"),
    ]
    words = [
        {"w": "Hello", "s": 0.30, "e": 0.60, "scene_index": 1},
        {"w": "there", "s": 0.62, "e": 0.90, "scene_index": 1},
        {"w": "Second", "s": 2.40, "e": 2.70, "scene_index": 2},
        {"w": "line", "s": 2.72, "e": 3.00, "scene_index": 2},
        {"w": "Third", "s": 4.60, "e": 4.90, "scene_index": 3},
        {"w": "line", "s": 4.92, "e": 5.20, "scene_index": 3},
    ]
    audio_dur = 5.6
    ep = renderer.sync_episode_to_voiceovers({"fps": 30, "shots": shots}, [], audio_dur, words=words)

    fps = 30
    assert ep["total_frames"] == math.ceil((audio_dur + EPISODE_TAIL_SEC) * fps)
    assert ep["shots"][0]["a"] == 0 and ep["shots"][0]["start_sec"] == 0.0
    assert ep["shots"][-1]["b"] == ep["total_frames"]
    assert ep["shots"][-1]["end_sec"] == round(audio_dur + EPISODE_TAIL_SEC, 3)

    for prev, cur in zip(ep["shots"], ep["shots"][1:]):
        assert cur["a"] == prev["b"], "shots must stay frame-contiguous"
        assert cur["start_sec"] >= prev["end_sec"] - 0.001, "shots must stay ordered"
    # Shot 2 starts 0.12s before its first word (2.40 -> 2.28 + frame rounding).
    assert ep["shots"][1]["start_sec"] <= 2.40
    assert ep["shots"][1]["start_sec"] >= 2.40 - renderer.SHOT_LEAD_IN_SEC - 0.05
    assert ep["shots"][2]["start_sec"] <= 4.60

    # Every exported word carries the exact index of the shot it renders in.
    synced = renderer._sync_words_to_shots(ep, words)
    assert len(synced) == len(words)
    by_word = {(w["w"], w["s"]): w for w in synced}
    for word in words:
        exported = by_word.get((word["w"], word["s"]))
        assert exported is not None, f"word {word} missing from the export"
        expected_index = int(word["scene_index"]) - 1
        assert exported["shot_index"] == expected_index, exported
        shot = ep["shots"][expected_index]
        assert shot["start_sec"] <= exported["s"] < shot["end_sec"]

    # A word that lands exactly on a cut still gets exactly one shot index (never a stale one).
    silent_blueprint = {
        "fps": 30,
        "total_frames": 120,
        "shots": [
            {"id": "s1", "a": 0, "b": 60, "start_sec": 0.0, "end_sec": 2.0},
            {"id": "s2", "a": 60, "b": 120, "start_sec": 2.0, "end_sec": 4.0},
        ],
    }
    words_at_cut = [
        {"w": "before", "s": 1.90, "e": 1.99},
        {"w": "atcut", "s": 2.00, "e": 2.10},
    ]
    tagged = renderer._sync_words_to_shots(silent_blueprint, words_at_cut)
    assert [w["shot_index"] for w in tagged] == [0, 1], tagged


def test_props_export_tags_every_word_with_shot_index(tmp_path, monkeypatch):
    monkeypatch.setattr(renderer, "_mix_audio", lambda *args, **kwargs: None)
    blueprint = {
        "fps": 30,
        "total_frames": 120,
        "shots": [
            _shot("shot_01", 1, 0, 60, "Alpha beta"),
            _shot("shot_02", 2, 60, 120, "Gamma delta"),
        ],
    }
    words = [
        {"w": "Alpha", "s": 0.10, "e": 0.40},
        {"w": "beta", "s": 0.42, "e": 0.80},
        {"w": "Gamma", "s": 2.10, "e": 2.40},
        {"w": "delta", "s": 2.42, "e": 2.80},
    ]
    props_file = renderer._write_props(blueprint, words, tmp_path)
    props_words = json.loads(props_file.read_text(encoding="utf-8"))["words"]
    assert len(props_words) == 4
    assert [w["shot_index"] for w in props_words] == [0, 0, 1, 1]


# --------------------------------------------------------------------------------------
# (d) QA duration guard: a truncated MP4 must fail
# --------------------------------------------------------------------------------------


def test_qa_fails_when_mp4_is_shorter_than_voiceover(tmp_path):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not available")
    job_dir = tmp_path / "jobqa"
    (job_dir / "assets").mkdir(parents=True)
    voice = _write_wav(job_dir / "assets" / "voice_master.wav", [(3.0, 0.3)])
    mp4 = _make_mp4(job_dir / "clips" / "final.mp4", 2.0)

    report = remotion_qa.check_rendered_animation(mp4, {"fps": 30, "shots": []}, voice_wav=voice)
    assert report["ok"] is False
    assert report["duration_shortfall_s"] > 0.5
    assert any("shorter than the voiceover" in msg for msg in report["hard_failures"]), report

    # Auto-discovery from <job>/clips/final.mp4 must find the same voice master.
    auto = remotion_qa.check_rendered_animation(mp4, {"fps": 30, "shots": []})
    assert auto["ok"] is False
    assert auto["voice_duration_s"] == pytest.approx(3.0, abs=0.05)


def test_qa_passes_when_mp4_covers_voiceover(tmp_path):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not available")
    job_dir = tmp_path / "jobqa2"
    (job_dir / "assets").mkdir(parents=True)
    _write_wav(job_dir / "assets" / "voice_master.wav", [(2.0, 0.3)])
    mp4 = _make_mp4(job_dir / "clips" / "final.mp4", 2.6)

    report = remotion_qa.check_rendered_animation(mp4, {"fps": 30, "shots": []})
    assert report["ok"] is True, report
    assert report["duration_shortfall_s"] <= 0
    assert report["voice_duration_s"] == pytest.approx(2.0, abs=0.05)
