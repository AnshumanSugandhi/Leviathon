"""Sprint 3: modular stage archetype schema validation.

Verifies STAGE_ARCHETYPES / STAGE_PALETTES, normalize_stage_config (defaults,
speed clamping, wall_text truncation, invalid archetype -> None) and
validate_blueprint round-trip, plus backward compatibility when stage_config is
omitted.

Run from the repo root:
    $env:PYTHONUTF8="1"; python -m pytest backend/tests/test_sprint3_stages.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.engines.remotion_3d.schema import (
    ASSET_CATALOG,
    DEFAULT_STAGE_PALETTE,
    DEFAULT_STAGE_SPEED,
    STAGE_ARCHETYPES,
    STAGE_PALETTES,
    normalize_stage_config,
    validate_blueprint,
)

CAST: list[dict[str, Any]] = [
    {
        "id": "bunty",
        "name": "Bunty",
        "role": "protagonist",
        "outfit_style": "tshirt",
        "outfit_color": "#3B82F6",
        "accent_color": "#60A5FA",
        "hair_style": "short",
        "hair_color": "#1F2937",
        "hat": "none",
        "accessories": [],
        "voice_id": "default",
        "scale": 1.0,
    },
    {
        "id": "boss",
        "name": "Boss",
        "role": "authority",
        "outfit_style": "coat",
        "outfit_color": "#2B4C7E",
        "accent_color": "#C83E3B",
        "hair_style": "short",
        "hair_color": "#2c303a",
        "hat": "short",
        "accessories": ["tie"],
        "scale": 1.06,
    },
]

BASE_SHOT: dict[str, Any] = {
    "id": "shot_01",
    "set_id": "office_interior",
    "light": "day",
    "camera_preset": "medium_two_shot",
    "actors": [
        {
            "cast_id": "bunty",
            "anchor": "conference_table",
            "expression": "neutral",
            "action": "talk",
            "facing": "camera",
        }
    ],
    "sfx": [],
    "beat_note": "",
}


def _bp(shots: list[dict[str, Any]], total_duration: float = 6.0) -> dict[str, Any]:
    return {"title": "Sprint 3 Test", "set_id": "office_interior", "cast": CAST, "shots": shots}


def test_stage_archetypes_cataloged() -> None:
    assert STAGE_ARCHETYPES == (
        "reskinnable_room",
        "transit_strip",
        "iso_minimap",
        "metaphor_void",
    )
    assert STAGE_PALETTES == (
        "office",
        "courtroom",
        "cafe",
        "home",
        "dark_thriller",
        "golden",
    )
    assert ASSET_CATALOG["stage_archetypes"] == list(STAGE_ARCHETYPES)
    assert ASSET_CATALOG["stage_palettes"] == list(STAGE_PALETTES)


def test_normalize_stage_config_all_archetypes_preserved() -> None:
    for archetype in STAGE_ARCHETYPES:
        spec = normalize_stage_config({"archetype": archetype})
        assert spec is not None, f"{archetype} was dropped"
        assert spec["archetype"] == archetype
        assert spec["palette"] == DEFAULT_STAGE_PALETTE
        assert spec["speed"] == DEFAULT_STAGE_SPEED


def test_normalize_stage_config_defaults() -> None:
    spec = normalize_stage_config({"archetype": "reskinnable_room"})
    assert spec == {
        "archetype": "reskinnable_room",
        "palette": "office",
        "speed": DEFAULT_STAGE_SPEED,
    }


def test_normalize_stage_config_full_spec() -> None:
    spec = normalize_stage_config(
        {
            "archetype": "transit_strip",
            "palette": "dark_thriller",
            "accent": "#22D3EE",
            "wall_text": "METRO LINE 9",
            "speed": 1.5,
        },
    )
    assert spec is not None
    assert spec["archetype"] == "transit_strip"
    assert spec["palette"] == "dark_thriller"
    assert spec["accent"] == "#22D3EE"
    assert spec["wall_text"] == "METRO LINE 9"
    assert spec["speed"] == 1.5


def test_normalize_stage_config_speed_clamping() -> None:
    assert normalize_stage_config({"archetype": "iso_minimap", "speed": 10.0})["speed"] == 3.0
    assert normalize_stage_config({"archetype": "iso_minimap", "speed": -1.0})["speed"] == 0.0
    assert normalize_stage_config({"archetype": "metaphor_void", "speed": 0.0})["speed"] == 0.0
    assert normalize_stage_config({"archetype": "metaphor_void", "speed": 3.0})["speed"] == 3.0
    # Non-numeric speed falls back to default.
    assert normalize_stage_config({"archetype": "reskinnable_room", "speed": "fast"})["speed"] == DEFAULT_STAGE_SPEED


def test_normalize_stage_config_wall_text_truncation() -> None:
    spec = normalize_stage_config(
        {
            "archetype": "reskinnable_room",
            "wall_text": "W" * 200,
            "accent": "#FACC15" + "X" * 50,
        },
    )
    assert spec is not None
    assert len(spec["wall_text"]) <= 64
    assert len(spec["accent"]) <= 16


def test_normalize_stage_config_palette_fallback() -> None:
    # Invalid palette falls back to the default (use a valid archetype).
    spec = normalize_stage_config({"archetype": "reskinnable_room", "palette": "not_a_palette"})
    assert spec is not None
    assert spec["palette"] == DEFAULT_STAGE_PALETTE


def test_normalize_stage_config_invalid_archetype_none() -> None:
    assert normalize_stage_config({"archetype": "not_a_stage"}) is None
    assert normalize_stage_config({"archetype": ""}) is None
    assert normalize_stage_config(None) is None
    assert normalize_stage_config("not a dict") is None
    assert normalize_stage_config(42) is None


def test_stage_config_all_archetypes_round_trip() -> None:
    for idx, archetype in enumerate(STAGE_ARCHETYPES):
        shot = {
            **BASE_SHOT,
            "id": f"shot_{idx+1:02d}",
            "stage_config": {"archetype": archetype, "palette": "golden", "wall_text": "STAGE"},
        }
        bp = validate_blueprint(_bp([shot]), total_duration=6.0)
        got = bp["shots"][0]["stage_config"]
        assert got is not None, f"{archetype} was dropped"
        assert got["archetype"] == archetype
        assert got["palette"] == "golden"
        assert got["wall_text"] == "STAGE"


def test_stage_config_invalid_archetype_dropped_in_blueprint() -> None:
    shot = {**BASE_SHOT, "stage_config": {"archetype": "mystery_stage", "wall_text": "X"}}
    bp = validate_blueprint(_bp([shot]), total_duration=6.0)
    assert bp["shots"][0]["stage_config"] is None


def test_stage_config_omitted_backward_compatible() -> None:
    bp = validate_blueprint(_bp([BASE_SHOT]), total_duration=6.0)
    shot = bp["shots"][0]
    assert shot.get("stage_config") is None
    # All existing fields still survive unchanged.
    assert shot["camera_preset"] == BASE_SHOT["camera_preset"]
    assert shot["light"] == BASE_SHOT["light"]
    assert shot["actors"][0]["cast_id"] == "bunty"
