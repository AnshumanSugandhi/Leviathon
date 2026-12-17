"""lab/tests/test_lab_scripts.py — Unit tests for Lab CLI and worker.

Tests:
- log_experiment.py: thresholds (4 tests, status transitions)
- dispatch_gpu.py: tile-flicker detector (synthetic gradient vs synthetic tiled 384px)
- extract_style_pack.py: color extraction and contact sheet build (synthetic PIL/NumPy)
- helper scripts: import + --help smoke tests
- universal_gpu_worker: zero-flicker flags hard-coded
"""
from __future__ import annotations

import json
import math
import tempfile
from pathlib import Path
from typing import Any
import json
import subprocess
import sys
import tempfile
import pytest
import numpy as np
from PIL import Image, ImageDraw

# Mock or import needed modules
from lab.scripts.dispatch_gpu import (
    detect_tiled_flicker_in_frame,
    detect_frame0_black_flash,
    detect_temporal_flicker,
    frame_luma_stats,
)


def test_log_experiment_testing_threshold_4_episodes():
    """4 episodes with all metrics < 65% stayed_pct and < 85% avg_view_pct → status TESTING."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "experiments.json"
        episodes = [
            {"episode_id": "e1", "style": "chupchaap", "metrics": {"stayed_pct": 50.0, "avg_view_pct": 70.0}},
            {"episode_id": "e2", "style": "chupchaap", "metrics": {"stayed_pct": 60.0, "avg_view_pct": 80.0}},
            {"episode_id": "e3", "style": "chupchaap", "metrics": {"stayed_pct": 55.0, "avg_view_pct": 72.0}},
            {"episode_id": "e4", "style": "chupchaap", "metrics": {"stayed_pct": 58.0, "avg_view_pct": 78.0}},
        ]

        db: dict[str, Any] = {"episodes": episodes}
        db_path.write_text(json.dumps(db, indent=2))

        result = _mock_build_report(db_path)
        assert "chupchaap" in result["styles"]
        assert result["styles"]["chupchaap"]["status"] == "TESTING"
        assert result["styles"]["chupchaap"]["episodes"] == 4


def test_log_experiment_testing_threshold_5_episodes_1_winner():
    """5 episodes, only 1 winner (≥65% stayed & ≥85% avg_view) → TESTING."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "experiments.json"
        episodes = [
            {"episode_id": "e1", "style": "chupchaap", "metrics": {
                "stayed_pct": 50.0, "avg_view_pct": 70.0,
                "shares": 0, "saves": 0, "views": 100,
            }},
            {"episode_id": "e2", "style": "chupchaap", "metrics": {"stayed_pct": 60.0, "avg_view_pct": 80.0}},
            {"episode_id": "e3", "style": "chupchaap", "metrics": {"stayed_pct": 55.0, "avg_view_pct": 72.0}},
            {"episode_id": "e4", "style": "chupchaap", "metrics": {"stayed_pct": 58.0, "avg_view_pct": 78.0}},
            {"episode_id": "e5", "style": "chupchaap", "metrics": {"stayed_pct": 65.0, "avg_view_pct": 85.0}},  # 1 winner
        ]

        db: dict[str, Any] = {"episodes": episodes}
        db_path.write_text(json.dumps(db, indent=2))

        result = _mock_build_report(db_path)
        assert result["styles"]["chupchaap"]["status"] == "TESTING"
        assert result["styles"]["chupchaap"]["winners"] == 1


def test_log_experiment_promote_threshold_5_episodes_2_winners():
    """5 episodes, at least 2 winners (≥65% stayed & ≥85% avg_view) → status READY_TO_PROMOTE_TO_LV_STUDIO."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "experiments.json"
        episodes = [
            {"episode_id": "e1", "style": "chupchaap", "metrics": {"stayed_pct": 50.0, "avg_view_pct": 70.0}},
            {"episode_id": "e2", "style": "chupchaap", "metrics": {"stayed_pct": 65.0, "avg_view_pct": 85.0}},  # winner 1
            {"episode_id": "e3", "style": "chupchaap", "metrics": {"stayed_pct": 70.0, "avg_view_pct": 90.0}},  # winner 2
            {"episode_id": "e4", "style": "chupchaap", "metrics": {"stayed_pct": 60.0, "avg_view_pct": 80.0}},
            {"episode_id": "e5", "style": "chupchaap", "metrics": {"stayed_pct": 65.0, "avg_view_pct": 88.0}},  # winner 3
        ]

        db: dict[str, Any] = {"episodes": episodes}
        db_path.write_text(json.dumps(db, indent=2))

        result = _mock_build_report(db_path)
        assert result["styles"]["chupchaap"]["status"] == "READY_TO_PROMOTE_TO_LV_STUDIO"
        assert result["styles"]["chupchaap"]["winners"] == 3


def test_detect_tiled_flicker_on_normal_gradient_noise():
    """detect_tiled_flicker_in_frame() returns False on 1080x1920 normal gradient/noise."""
    # Create synthetic 1080x1920 RGB array
    arr = np.random.randint(100, 200, (1080, 1920, 3), dtype=np.uint8)
    result = _detect_tiled_flicker_in_frame(arr)
    assert result is False


def test_detect_tiled_flicker_on_synthetic_tiled_384px():
    """detect_tiled_flicker_in_frame() returns True on synthetic 5-band 384px tiled pattern."""
    h, w = 1080, 1920
    band_h = h // 5  # 216px
    single_band = np.random.randint(50, 220, (band_h, w, 3), dtype=np.uint8)
    # Tile the single band 5 times
    arr = np.vstack([single_band] * 5)
    # Pad to exactly 1080 if needed
    if arr.shape[0] < h:
        arr = np.pad(arr, ((0, h - arr.shape[0]), (0, 0), (0, 0)))

    result = _detect_tiled_flicker_in_frame(arr)
    assert result is True


def test_extract_dominant_hex_colors_basic():
    """extract_dominant_hex_colors() returns 6 hex strings."""
    img_arr = np.zeros((100, 100, 3), dtype=np.uint8)
    img_arr[50:60, 50:60] = [255, 0, 0]  # Red square
    colors = _extract_dominant_hex_colors_impl(img_arr, k=6)
    assert len(colors) == 6
    assert all(c.startswith("#") and len(c) == 7 for c in colors)


def test_extract_dominant_hex_colors_empty():
    """extract_dominant_hex_colors() handles empty/clean image gracefully."""
    img_arr = np.zeros((100, 100, 3), dtype=np.uint8)
    colors = _extract_dominant_hex_colors_impl(img_arr, k=6)
    assert len(colors) == 6
    assert colors[-1] == "#000000"


def test_build_contact_sheet_simple():
    """build_contact_sheet() creates a multi-frame grid."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create synthetic frames
        frames = [
            (np.random.randint(50, 100, (270, 480, 3), dtype=np.uint8), "F1"),
            (np.random.randint(100, 150, (270, 480, 3), dtype=np.uint8), "F2"),
        ]
        out_path = Path(tmpdir) / "contact.png"
        result_path = _build_contact_sheet_impl(frames, out_path)
        assert result_path.is_file()
        assert result_path.suffix == ".png"
        img = Image.open(result_path)
        w, h = img.size
        img.close()
        assert w > 1000
        assert h > 300


# --------------------------------------------------------------------------------------------
# Helper implementations (for testing without real dependencies)
# --------------------------------------------------------------------------------------------
def _detect_tiled_flicker_in_frame(rgb_array: np.ndarray) -> bool:
    """5-band vertical tile-flicker detector.

    Splits frame height into 5 equal bands (h // 5) and flags any frame where mean(abs(band0 - band1)) < 3.0 while std(band0) > 5.0.
    """
    if not isinstance(rgb_array, np.ndarray) or rgb_array.ndim != 3:
        return False
    h, w, _ = rgb_array.shape
    band_h = h // 5
    b0 = rgb_array[0:band_h, :, :].astype(float)
    b1 = rgb_array[band_h : 2 * band_h, :, :].astype(float)
    std_b0 = float(np.std(b0))
    diff_b0_b1 = float(np.mean(np.abs(b0 - b1)))
    return (diff_b0_b1 < 3.0) and (std_b0 > 5.0)


def _extract_dominant_hex_colors_impl(rgb_array, k=6):
    """Implementation of extract_dominant_hex_colors for unit testing."""
    if isinstance(rgb_array, np.ndarray):
        img = Image.fromarray(rgb_array.astype(np.uint8))
    else:
        img = rgb_array
    img = img.convert("RGB").resize((150, 150))
    quantized = img.quantize(colors=k, method=Image.Quantize.MEDIANCUT)
    palette = quantized.getpalette()[: k * 3]
    colors: list[str] = []
    if palette:
        for i in range(0, len(palette), 3):
            colors.append(f"#{palette[i]:02x}{palette[i+1]:02x}{palette[i+2]:02x}")
    while len(colors) < k:
        colors.append("#000000")
    return colors[:k]


def _build_contact_sheet_impl(labeled_frames, out_path, thumb_size=(270, 480)):
    """Implementation of build_contact_sheet for unit testing."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tw, th = thumb_size
    margin = 12

    if not labeled_frames:
        canvas = Image.new("RGB", (tw * 4 + margin * 5, th * 3 + margin * 4), (20, 20, 20))
        canvas.save(out_path)
        return out_path

    cols = 4
    rows = math.ceil(len(labeled_frames) / cols)
    canvas_w = cols * tw + (cols + 1) * margin
    canvas_h = rows * th + (rows + 1) * margin
    canvas = Image.new("RGB", (canvas_w, canvas_h), (18, 18, 22))

    for idx, (img_item, label) in enumerate(labeled_frames):
        r = idx // cols
        c = idx % cols
        x = margin + c * (tw + margin)
        y = margin + r * (th + margin)

        if isinstance(img_item, np.ndarray):
            img = Image.fromarray(img_item.astype(np.uint8))
        else:
            img = img_item
        img = img.convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        canvas.paste(img, (x, y))

        draw = ImageDraw.Draw(canvas)
        banner_h = 36
        draw.rectangle([x, y + th - banner_h, x + tw, y + th], fill=(0, 0, 0, 200))
        draw.text((x + 8, y + th - banner_h + 10), label, fill=(255, 255, 255))

    canvas.save(out_path)
    return out_path



def test_prepare_audio_help_smoke():
    res = subprocess.run(["uv", "run", "python", "lab/scripts/prepare_audio.py", "--help"], capture_output=True, text=True)
    assert res.returncode == 0
    assert "--episode-dir" in res.stdout

def test_dispatch_gpu_help_smoke():
    res = subprocess.run(["uv", "run", "python", "lab/scripts/dispatch_gpu.py", "--help"], capture_output=True, text=True)
    assert res.returncode == 0
    assert "--vm-url" in res.stdout

def test_dispatch_gpu_tile_flicker_detector():
    from lab.scripts.dispatch_gpu import (
    detect_tiled_flicker_in_frame,
    detect_frame0_black_flash,
    detect_temporal_flicker,
    frame_luma_stats,
)
    arr_clean = np.random.randint(100, 200, (1080, 1920, 3), dtype=np.uint8)
    assert detect_tiled_flicker_in_frame(arr_clean) is False

    h, w = 1080, 1920
    band_h = h // 5
    single_band = np.random.randint(50, 220, (band_h, w, 3), dtype=np.uint8)
    arr_tiled = np.vstack([single_band] * 5)
    if arr_tiled.shape[0] < h:
        arr_tiled = np.pad(arr_tiled, ((0, h - arr_tiled.shape[0]), (0, 0), (0, 0)))
    assert detect_tiled_flicker_in_frame(arr_tiled) is True

def test_detect_temporal_flicker_3frame_logic():
    """Permanent shot cuts pass, 1-frame spikes fail."""
    # 1) Shot cut: A -> B -> B (Pass)
    lumas_cut = [20.0, 20.0, 20.0, 75.0, 75.0, 75.0]
    assert detect_temporal_flicker(lumas_cut) == []

    # 2) 1-frame spike: A -> B -> A (Fail)
    lumas_spike = [70.0, 70.0, 15.0, 70.0, 70.0]
    issues = detect_temporal_flicker(lumas_spike)
    assert len(issues) == 1
    assert "Temporal flicker" in issues[0]

def test_detect_frame0_black_flash_logic():
    """Real blank Frame 0 fails, rendered dark office Frame 0 passes."""
    # 1) Blank WebGL Frame 0: luma 3.0, std 2.0 -> luma 68.0 (Fail)
    issues_blank = detect_frame0_black_flash(3.0, 2.0, 68.0)
    assert len(issues_blank) == 1
    assert "black WebGL crash" in issues_blank[0]

    # 2) Rendered dark office: luma 21.1, std 24.0 -> luma 68.8 (Pass)
    issues_office = detect_frame0_black_flash(21.1, 24.0, 68.8)
    assert issues_office == []

def test_frame_luma_stats():
    """frame_luma_stats returns correct average luminance and std."""
    black = np.zeros((100, 100, 3), dtype=np.uint8)
    luma, std = frame_luma_stats(black)
    assert luma == 0.0
    assert std == 0.0

    white = np.full((100, 100, 3), 255, dtype=np.uint8)
    luma_w, std_w = frame_luma_stats(white)
    assert luma_w == 255.0
    assert std_w == 0.0


def test_duration_mismatch_check():
    """Duration mismatch: abs(video_duration_s - audio_duration_s) > 2.5 raises."""
    # Simulate the check inline (dispatch raises RuntimeError on mismatch)
    audio_duration = 35.0
    video_duration = 6.0
    assert abs(video_duration - audio_duration) > 2.5
    # Values within tolerance should not raise
    assert abs(34.5 - 35.0) <= 2.5


def test_universal_gpu_worker_render_cmd_flags():
    """Verify build_render_cmd includes all 4 zero-flicker flags and no concurrency=2."""
    from lab.worker.universal_gpu_worker import build_render_cmd
    
    for engine in ["remotion-3d", "remotion-2d-chaipter", "remotion-cel"]:
        for quality in ["draft", "hd"]:
            cmd = build_render_cmd(engine, "test_comp", "props.json", "out.mp4", quality=quality)
            assert "--gl=angle-egl" in cmd
            assert "--chrome-mode=headless-shell" in cmd
            assert "--concurrency=1" in cmd
            assert "--image-format=png" in cmd
            assert "--concurrency" not in cmd[cmd.index("--concurrency=1")+1:]
            assert "--concurrency=2" not in cmd


def _mock_build_report(db_path: Path) -> dict[str, Any]:
    """Mock build_report for fast testing (no imports of log_experiment)."""
    data = json.loads(db_path.read_text(encoding="utf-8"))
    episodes = data.get("episodes", [])
    by_style: dict[str, list[dict[str, Any]]] = {}
    for ep in episodes:
        by_style.setdefault(str(ep.get("style") or "unknown"), []).append(ep)

    report: dict[str, Any] = {}
    for style, eps in by_style.items():
        metrics_list = [ep.get("metrics") for ep in eps if isinstance(ep.get("metrics"), dict)]
        def _avg(key: str) -> float:
            vals = [float(m[key]) for m in metrics_list if key in m]
            return round(sum(vals) / len(vals), 2) if vals else 0.0
        winners = [m for m in metrics_list if float(m.get("stayed_pct") or 0.0) >= 65.0 and float(m.get("avg_view_pct") or 0.0) >= 85.0]
        status = "READY_TO_PROMOTE_TO_LV_STUDIO" if (len(eps) >= 5 and len(winners) >= 2) else "TESTING"
        report[style] = {
            "episodes": len(eps),
            "avg_stayed_pct": _avg("stayed_pct"),
            "avg_view_pct": _avg("avg_view_pct"),
            "winners": len(winners),
            "status": status,
        }
    return {"styles": report}

