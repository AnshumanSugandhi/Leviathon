"""ChupChaap 2D production integration: engine registration beside remotion-3d /
cel-anime, caption_style plumbing, the chupchaap_2d/v1 blueprint builder +
validator, the fast-CPU worker render command template, and the Studio
Layer-3 endpoint wiring."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

import pytest

from backend.app.core.jobs import (
    CHUPCHAAP_2D_MODE,
    VISUAL_RENDER_MODES,
    job_visual_render_mode,
    normalize_visual_render_mode,
)
from backend.app.engines.chupchaap_2d import blueprint as chupchaap_bp
from backend.app.engines.chupchaap_2d import renderer as chupchaap_renderer
from backend.app.engines.remotion_3d import renderer as remotion_renderer
from backend.app.services.render_queue import _queue_composition_for

REPO_ROOT = Path(__file__).resolve().parents[2]
NOTEBOOK = REPO_ROOT / "colab" / "leviathon_final_t4_gpu_worker.ipynb"


def _fake_words(seconds: float = 30.0, step: float = 0.4) -> list[dict]:
    words = []
    t = 0.1
    i = 0
    while t < seconds:
        words.append({"w": f"shabd{i}", "s": round(t, 2), "e": round(t + step * 0.8, 2)})
        t += step
        i += 1
    return words


def _fake_script(scenes: int = 6) -> dict:
    lines = [
        "Bunty ne Monday meeting mein apna naya proposal khola.",
        "Boss ne sirf 5 percent hike offer kiya aur hasa.",
        "Bunty ka phone baja — client ka urgent email aa gaya.",
        "Deadline sirf 3 din door thi, hisaab seedha table par.",
        "Bunty ne resignation letter dustbin mein phenk diya.",
        "Law 9 samajh lo toh office ka khel palat dena.",
    ]
    return {
        "title": "Law 9: Bunty office trap",
        "scenes": [{"dialogue": lines[i % len(lines)], "duration": 5.0} for i in range(scenes)],
    }


# --------------------------------------------------------------------------------------
# Engine registration (next to remotion-3d / 2d_frames)
# --------------------------------------------------------------------------------------


def test_chupchaap_registered_as_visual_render_mode():
    assert CHUPCHAAP_2D_MODE in VISUAL_RENDER_MODES
    assert normalize_visual_render_mode("chupchaap-2d") == "chupchaap-2d"
    assert normalize_visual_render_mode("chupchaap_2d") == "chupchaap-2d"
    assert normalize_visual_render_mode("chupchaap2d") == "chupchaap-2d"
    # Existing modes untouched.
    assert normalize_visual_render_mode("3d_cartoon") == "3d_cartoon"
    assert normalize_visual_render_mode("2d_frames") == "2d_frames"
    assert normalize_visual_render_mode(None, channel_id="chupchaap") == "3d_cartoon"


def test_job_visual_render_mode_chupchaap():
    job = {"render_mode": "chupchaap-2d", "options": {}}
    assert job_visual_render_mode(job) == "chupchaap-2d"


def test_composition_for_visual_mode_chupchaap():
    assert remotion_renderer.composition_for_visual_mode("chupchaap-2d") == "ChupChaap2DShort"
    assert remotion_renderer.composition_for_visual_mode(None, {"visual_render_mode": "chupchaap_2d"}) == "ChupChaap2DShort"
    # Regression: existing mappings unchanged.
    assert remotion_renderer.composition_for_visual_mode("2d_frames") == "Deadlock2DShort"
    assert remotion_renderer.composition_for_visual_mode("3d_cartoon") == "Cartoon3DShort"
    assert remotion_renderer.composition_for_visual_mode(None) == "Cartoon3DShort"


def test_queue_composition_routes_chupchaap_before_generic_2d():
    # "chupchaap-2d" contains "2d" — it must win the generic substring check.
    assert _queue_composition_for({"visual_render_mode": "chupchaap-2d"}) == "ChupChaap2DShort"
    assert _queue_composition_for({"visual_render_mode": "2d_frames"}) == "Deadlock2DShort"
    assert _queue_composition_for({"visual_render_mode": "3d_cartoon"}) == "Cartoon3DShort"
    assert _queue_composition_for({}) == "Cartoon3DShort"


# --------------------------------------------------------------------------------------
# caption_style
# --------------------------------------------------------------------------------------


def test_normalize_caption_style():
    assert chupchaap_bp.normalize_caption_style(None) == "punch_pills"
    assert chupchaap_bp.normalize_caption_style("") == "punch_pills"
    assert chupchaap_bp.normalize_caption_style("punch_pills") == "punch_pills"
    assert chupchaap_bp.normalize_caption_style("Karaoke-Gold") == "karaoke_gold"
    assert chupchaap_bp.normalize_caption_style("comic minimal") == "comic_minimal"
    assert chupchaap_bp.normalize_caption_style("none") == "none"
    assert chupchaap_bp.normalize_caption_style("bogus") == "punch_pills"
    assert chupchaap_bp.CAPTION_STYLES == ("punch_pills", "karaoke_gold", "comic_minimal", "none")


# --------------------------------------------------------------------------------------
# Blueprint builder + validator
# --------------------------------------------------------------------------------------


def test_derive_law_title():
    assert chupchaap_bp.derive_law_title("Law 9 ke liye follow karo") == "LAW #9"
    assert chupchaap_bp.derive_law_title("LAW #12 office politics") == "LAW #12"
    assert chupchaap_bp.derive_law_title("random topic") == ""


def test_build_chupchaap_blueprint_is_valid():
    script = _fake_script()
    words = _fake_words(30.0)
    bp = chupchaap_bp.build_chupchaap_blueprint(
        script=script,
        words=words,
        total_duration=30.0,
        episode_id="ep-test",
        channel="chupchaap",
        law_title="LAW #9",
        caption_style="karaoke_gold",
    )
    errors = chupchaap_bp.validate_chupchaap_blueprint(bp)
    assert errors == [], "\n".join(errors)

    assert bp["schema_version"] == "chupchaap_2d/v1"
    assert bp["engine"] == "chupchaap_2d"
    assert bp["width"] == 1080 and bp["height"] == 1920 and bp["fps"] == 30
    assert bp["meta"]["caption_style"] == "karaoke_gold"
    assert bp["meta"]["law"] == "LAW #9"

    beats = bp["beats"]
    assert beats[0]["a"] == 0
    assert beats[-1]["b"] == bp["total_frames"]
    # Contiguous + 1.5-3.0s beats.
    prev = 0
    for beat in beats:
        assert beat["a"] == prev
        assert 45 <= beat["b"] - beat["a"] <= 90
        prev = beat["b"]
    # Cold open scene, law_title card finale.
    assert beats[0]["kind"] == "scene"
    assert beats[-1]["kind"] == "info_card" and beats[-1]["layout"] == "law_title"
    assert beats[-1]["card"]["title"] == "LAW #9"
    # Words preserved verbatim.
    assert [w["w"] for w in bp["words"]] == [w["w"] for w in words]
    # Every scene beat: explicit boss prop, 180° lock anchors, coded set/camera.
    for beat in beats:
        if beat["kind"] != "scene":
            continue
        assert beat["set"] in ("boss_cabin", "worli_rooftop")
        assert beat["camera"] in chupchaap_bp.CAMERAS
        actors = {a["cast_id"]: a for a in beat["actors"]}
        assert "prop" in actors["boss"]  # explicit, never inferred
        assert actors["bunty"]["anchor"]["x"] < actors["boss"]["anchor"]["x"]
        if beat.get("punch_text"):
            assert 1 <= len(beat["punch_text"].split()) <= 3


def test_blueprint_uses_generic_macros_and_specs():
    script = _fake_script()
    words = _fake_words(45.0)
    bp = chupchaap_bp.build_chupchaap_blueprint(script=script, words=words, total_duration=45.0, law_title="LAW #9")
    assert chupchaap_bp.validate_chupchaap_blueprint(bp) == []
    macros = [b.get("prop_macro") for b in bp["beats"] if b["kind"] == "prop_macro"]
    assert macros, "expected at least one prop_macro beat"
    for macro in macros:
        assert macro in chupchaap_bp.PROP_MACROS
    # Law-agnostic episode: generic macros carry blueprint text overrides,
    # no hardcoded Law #8 strings required.
    for beat in bp["beats"]:
        if beat["kind"] == "prop_macro":
            spec = beat.get("prop_macro_spec") or {}
            assert isinstance(spec, dict)
            if beat["prop_macro"] in ("document_sheet", "phone_alert", "email_screen", "calendar_grid", "dustbin_file"):
                assert spec.get("caption")


def test_validator_catches_180_lock_violation():
    bp = chupchaap_bp.build_chupchaap_blueprint(script=_fake_script(), words=_fake_words(20.0), total_duration=20.0)
    # Swap anchors so Boss lands screen-left of Bunty.
    for beat in bp["beats"]:
        if beat["kind"] == "scene" and len(beat.get("actors") or []) >= 2:
            for actor in beat["actors"]:
                if actor["cast_id"] == "boss":
                    actor["anchor"]["x"] = 0.2
                elif actor["cast_id"] == "bunty":
                    actor["anchor"]["x"] = 0.8
            break
    errors = chupchaap_bp.validate_chupchaap_blueprint(bp)
    assert any("180-deg lock" in e for e in errors)


def test_validator_catches_gap_and_bad_beat_length():
    bp = chupchaap_bp.build_chupchaap_blueprint(script=_fake_script(), words=_fake_words(20.0), total_duration=20.0)
    bp["beats"][1]["a"] += 5  # gap
    bp["beats"][2]["b"] = bp["beats"][2]["a"] + 20  # too short
    errors = chupchaap_bp.validate_chupchaap_blueprint(bp)
    assert any("gap/overlap" in e for e in errors)
    assert any("outside 45-90" in e for e in errors)


# --------------------------------------------------------------------------------------
# Props writer + render command templates
# --------------------------------------------------------------------------------------


def test_write_chupchaap_props_shape(tmp_path):
    bp = chupchaap_bp.build_chupchaap_blueprint(script=_fake_script(), words=_fake_words(20.0), total_duration=20.0)
    props_file = chupchaap_renderer.write_chupchaap_props(
        bp, tmp_path, caption_style="comic_minimal", audio_rel="job123.wav", sfx_rel="job123_sfx.wav"
    )
    props = json.loads(props_file.read_text(encoding="utf-8"))
    assert props["captionStyle"] == "comic_minimal"
    assert props["audioFile"] == "job123.wav"
    assert props["sfxFile"] == "job123_sfx.wav"
    assert props["muteSfx"] is False
    assert props["engine"] == "chupchaap-2d"
    assert props["compositionId"] == "ChupChaap2DShort"
    # Blueprint audio fields stamped; caller's blueprint untouched.
    assert props["blueprint"]["audio"] == "job123.wav"
    assert props["blueprint"]["sfx_audio"] == "job123_sfx.wav"
    assert bp["audio"] == "" and bp["sfx_audio"] == ""


def test_chupchaap_render_command_fast_cpu_template():
    cmd = chupchaap_renderer.build_chupchaap_render_command("/w/props.json", "/w/raw.mp4")
    assert cmd[1:4] == ["remotion", "render", "src/index.ts"]
    assert "ChupChaap2DShort" in cmd
    # Exact fast-CPU flag set.
    for flag in chupchaap_renderer.CHUPCHAAP_RENDER_FLAGS:
        assert flag in cmd, f"missing {flag}"
    assert "--codec=h264" in cmd
    assert "--crf=21" in cmd
    assert "--scale=1" in cmd
    assert "--x264-preset=ultrafast" in cmd
    assert "--chrome-mode=headless-shell" in cmd
    assert "--image-format=jpeg" in cmd
    assert "--jpeg-quality=88" in cmd
    assert "--concurrency=2" in cmd
    assert "--timeout=120000" in cmd
    # Hard exclusions: NO --gl, NO EGL env, NO --chromium-options.
    assert not any(a.startswith("--gl") for a in cmd)
    assert "--chromium-options" not in cmd
    assert not any("angle" in a or "egl" in a.lower() for a in cmd)


def test_chupchaap_sfx_command_flags():
    cmd = chupchaap_renderer.build_chupchaap_sfx_command("/w/bp.json", "/w/sfx.wav")
    assert cmd[1].endswith("make_sfx_track.mjs")
    assert "--blueprint" in cmd and "/w/bp.json" in cmd
    assert "--out" in cmd and "/w/sfx.wav" in cmd


def test_worker_client_render_passes_engine(tmp_path, monkeypatch):
    from backend.app.engines import colab_client, worker_client

    captured: dict = {}

    def fake_render_on_colab(**kwargs):
        captured.update(kwargs)
        return tmp_path / "out.mp4"

    monkeypatch.setattr(colab_client, "render_on_colab", fake_render_on_colab)
    monkeypatch.setattr(worker_client, "get_worker_url", lambda: "https://worker.example")
    props = tmp_path / "p.json"
    props.write_text("{}")
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"x")
    worker_client.render(
        props, audio, tmp_path / "o.mp4",
        composition_id="ChupChaap2DShort", engine="chupchaap-2d",
    )
    assert captured["engine"] == "chupchaap-2d"
    assert captured["composition_id"] == "ChupChaap2DShort"


class _ScriptedHttpx:
    """Minimal recorder/replayer for colab_client's POST /render + poll + result flow."""

    def __init__(self):
        self.data_calls: list[dict] = []

    def post(self, url, files=None, data=None, headers=None, timeout=None):
        self.data_calls.append(dict(data or {}))

        class Resp:
            status_code = 200
            text = ""

            def json(self):
                return {"ok": True, "job_id": "j1", "status": "queued"}

        return Resp()

    def get(self, url, headers=None, timeout=None):
        class Resp:
            status_code = 200
            text = ""

            def json(self):
                return {"job_id": "j1", "status": "done", "stage": "Ready"}

        return Resp()

    def stream(self, method, url, headers=None, timeout=None):
        payload = b"x" * 16_384  # >= 10_000 byte MP4 sanity floor

        class Ctx:
            status_code = 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return payload

            def iter_bytes(self, chunk_size=1024):
                return iter([payload])

        return Ctx()


def test_render_on_colab_sends_engine_form_field_only_when_set(tmp_path, monkeypatch):
    import time

    from backend.app.engines import colab_client

    fake = _ScriptedHttpx()
    monkeypatch.setattr(colab_client, "httpx", fake)
    monkeypatch.setattr(time, "sleep", lambda _s: None)

    props = tmp_path / "p.json"
    props.write_text("{}")
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"RIFF-fake")

    colab_client.render_on_colab(
        props, audio, tmp_path / "o.mp4", url="https://w.example",
        composition_id="ChupChaap2DShort", engine="chupchaap-2d",
    )
    assert fake.data_calls[-1].get("engine") == "chupchaap-2d"
    assert fake.data_calls[-1].get("composition_id") == "ChupChaap2DShort"

    colab_client.render_on_colab(props, audio, tmp_path / "o.mp4", url="https://w.example")
    assert "engine" not in fake.data_calls[-1]  # omitted -> worker defaults to remotion-3d


# --------------------------------------------------------------------------------------
# Colab worker notebook template alignment
# --------------------------------------------------------------------------------------


def _notebook_cell_sources() -> dict[int, str]:
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    return {i: "".join(c.get("source") or []) for i, c in enumerate(nb.get("cells") or [])}


def test_notebook_registers_chupchaap_engine():
    cells = _notebook_cell_sources()
    worker_src = next(src for src in cells.values() if "ALLOWED_ENGINES" in src)
    assert '"chupchaap-2d"' in worker_src.split("ALLOWED_ENGINES")[1].split("\n")[0]

    # Cell 2 installs the engine on the worker.
    install_src = next(src for src in cells.values() if "ENGINE_CANDIDATES" in src)
    assert "chupchaap-2d" in install_src.split("ENGINE_CANDIDATES")[1].split("\n")[0]

    # Fast-CPU flag list on the worker matches the backend template exactly.
    m = re.search(r"CHUPCHAAP_FLAGS\s*=\s*\[(.*?)\]", worker_src, re.DOTALL)
    assert m, "CHUPCHAAP_FLAGS missing from worker"
    worker_flags = re.findall(r'"([^"]+)"', m.group(1))
    assert worker_flags == chupchaap_renderer.CHUPCHAAP_RENDER_FLAGS

    # SFX synthesis runs first with --blueprint/--out.
    assert "make_sfx_track.mjs" in worker_src
    assert "--blueprint" in worker_src and "--out" in worker_src

    # The chupchaap render branch uses the flag template (no --gl / chromium-options
    # inside CHUPCHAAP_FLAGS) and skips the ffmpeg mux (engine embeds audio).
    assert "*CHUPCHAAP_FLAGS" in worker_src
    assert "audio embedded by engine" in worker_src
    assert not any(f.startswith("--gl") or f == "--chromium-options" for f in worker_flags)


# --------------------------------------------------------------------------------------
# Studio Layer-3 endpoint wiring
# --------------------------------------------------------------------------------------


def _make_job(job_store, tmp_path, job_id: str, caption_style: str | None = None) -> dict:
    jdir = tmp_path / job_id
    jdir.mkdir(parents=True, exist_ok=True)
    (jdir / "script.json").write_text(json.dumps(_fake_script()), encoding="utf-8")
    (jdir / "words.json").write_text(json.dumps(_fake_words(30.0)), encoding="utf-8")
    job = {
        "id": job_id,
        "dir": str(jdir),
        "channel_id": "chupchaap",
        "status": "draft",
        "stage": "Draft",
        "title": "Law 9: Bunty office trap",
        "options": {"topic": "Law 9: Bunty office trap"},
        "layers": {"story": {}, "voice": {}, "visuals": {}, "thumbnail": {}, "publish": {}},
        "blueprint": None,
        "voiceovers": [],
        "script": None,
        "error": None,
    }
    if caption_style:
        job["options"]["caption_style"] = caption_style
    job_store._jobs[job_id] = job
    return job


def test_layer3_direct_chupchaap_builds_validated_blueprint(tmp_path, monkeypatch):
    from backend.app.api.routes import studio
    from backend.app.core.jobs import job_store

    job = _make_job(job_store, tmp_path, "test-chup-direct", caption_style="karaoke_gold")
    req = studio.Layer3DirectRequest(visual_render_mode="chupchaap-2d")
    resp = studio.api_layer3_direct("test-chup-direct", req)

    assert resp["ok"] is True
    assert resp["visual_render_mode"] == "chupchaap-2d"
    bp = resp["blueprint"]
    assert bp["schema_version"] == "chupchaap_2d/v1"
    assert bp["meta"]["caption_style"] == "karaoke_gold"  # persisted from job options
    assert bp["meta"]["law"] == "LAW #9"  # derived from the topic
    assert chupchaap_bp.validate_chupchaap_blueprint(bp) == []
    assert resp["shots"] == []
    assert resp["total_frames"] == bp["total_frames"]
    # Episode file + job state persisted.
    assert (tmp_path / "test-chup-direct" / "chupchaap_episode.json").is_file()
    assert job["options"]["caption_style"] == "karaoke_gold"
    assert job["render_mode"] == "chupchaap-2d"
    assert job["layers"]["visuals"]["status"] == "done"


def test_layer3_direct_chupchaap_request_caption_style_wins(tmp_path, monkeypatch):
    from backend.app.api.routes import studio
    from backend.app.core.jobs import job_store

    _make_job(job_store, tmp_path, "test-chup-style", caption_style="punch_pills")
    req = studio.Layer3DirectRequest(visual_render_mode="chupchaap-2d", caption_style="none")
    resp = studio.api_layer3_direct("test-chup-style", req)
    assert resp["caption_style"] == "none"
    assert resp["blueprint"]["meta"]["caption_style"] == "none"


def test_layer3_render_chupchaap_dispatches_chupchaap_renderer(tmp_path, monkeypatch):
    from backend.app.api.routes import studio
    from backend.app.core.jobs import job_store
    from backend.app.engines.chupchaap_2d import renderer as chup_renderer

    job = _make_job(job_store, tmp_path, "test-chup-render", caption_style="comic_minimal")
    # Pre-persist a blueprint so the endpoint reuses it (no rebuild).
    bp = chupchaap_bp.build_chupchaap_blueprint(
        script=_fake_script(), words=_fake_words(30.0), total_duration=30.0, law_title="LAW #9"
    )
    (tmp_path / "test-chup-render" / "chupchaap_episode.json").write_text(
        json.dumps(bp), encoding="utf-8"
    )

    captured: dict = {}

    def fake_render(**kwargs):
        captured.update(kwargs)
        return {
            "final_mp4": str(tmp_path / "test-chup-render" / "clips" / "final.mp4"),
            "engine": "chupchaap_2d",
            "render_mode": "local",
            "composition_id": "ChupChaap2DShort",
            "visual_render_mode": "chupchaap-2d",
            "scale": 1.0,
            "voice_duration": 30.0,
            "blueprint": kwargs["blueprint"],
        }

    monkeypatch.setattr(chup_renderer, "render_chupchaap_episode", fake_render)
    req = studio.Layer3RenderRequest(
        visual_render_mode="chupchaap-2d", render_mode="local", caption_style="none"
    )
    resp = studio.api_layer3_render("test-chup-render", req)

    assert resp["ok"] is True
    assert resp["visual_render_mode"] == "chupchaap-2d"
    assert resp["composition_id"] == "ChupChaap2DShort"
    assert resp["caption_style"] == "none"
    assert captured["caption_style"] == "none"  # request beats persisted option
    assert captured["render_mode"] == "local"
    assert job["layers"]["visuals"]["engine"] == "chupchaap_2d"
    assert job["options"]["caption_style"] == "none"


def test_layer3_render_chupchaap_rejects_invalid_episode(tmp_path, monkeypatch):
    from backend.app.api.routes import studio
    from backend.app.core.jobs import job_store
    from fastapi import HTTPException

    _make_job(job_store, tmp_path, "test-chup-bad")
    bad_ep = {
        "schema_version": "chupchaap_2d/v1",
        "engine": "chupchaap_2d",
        "width": 1080,
        "height": 1920,
        "fps": 30,
        "total_frames": 100,
        "cast": [{"id": "bunty"}],
        "beats": [{"id": "b1", "index": 0, "a": 0, "b": 30, "start_sec": 0, "end_sec": 1, "kind": "scene"}],
        "words": [{"w": "x", "s": 0.0, "e": 0.5}],
    }
    req = studio.Layer3RenderRequest(
        visual_render_mode="chupchaap-2d", episode=bad_ep, render_mode="local"
    )
    with pytest.raises(HTTPException) as exc_info:
        studio.api_layer3_render("test-chup-bad", req)
    assert exc_info.value.status_code == 500
    assert "chupchaap_2d/v1 blueprint" in str(exc_info.value.detail)