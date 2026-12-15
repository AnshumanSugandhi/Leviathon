"""Sprint 2: 5 parametric 3D hero props schema validation.

Verifies HERO_PROP_TYPES, normalize_hero_prop (defaults, clamping, truncation,
invalid type -> None) and validate_blueprint round-trip, plus backward
compatibility when hero_prop is omitted.

Run from the repo root:
    $env:PYTHONUTF8="1"; python -m pytest backend/tests/test_sprint2_hero_props.py -q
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
    DEFAULT_HERO_PROP_COUNT,
    HERO_PROP_TYPES,
    normalize_hero_prop,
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
    return {"title": "Sprint 2 Test", "set_id": "office_interior", "cast": CAST, "shots": shots}


def test_hero_prop_types_cataloged() -> None:
    assert HERO_PROP_TYPES == (
        "smartphone",
        "document_slab",
        "impact_blocks",
        "clock_pie",
        "cash_tube",
    )
    assert ASSET_CATALOG["hero_prop_types"] == list(HERO_PROP_TYPES)


def test_normalize_hero_prop_all_types_preserved() -> None:
    for prop_type in HERO_PROP_TYPES:
        spec = normalize_hero_prop({"type": prop_type})
        assert spec is not None, f"{prop_type} was dropped"
        assert spec["type"] == prop_type


def test_normalize_hero_prop_defaults() -> None:
    spec = normalize_hero_prop({"type": "smartphone"})
    assert spec == {
        "type": "smartphone",
        "progress": 0.0,
        "count": DEFAULT_HERO_PROP_COUNT,
        "scale": 1.0,
    }


def test_normalize_hero_prop_full_spec() -> None:
    spec = normalize_hero_prop(
        {
            "type": "cash_tube",
            "title": "Revenue",
            "value": "₹12.5L",
            "subtitle": "Q3 close",
            "accent": "#22D3EE",
            "progress": 0.75,
            "count": 6,
            "position": [1, 2, 3],
            "scale": 1.5,
        },
    )
    assert spec is not None
    assert spec["type"] == "cash_tube"
    assert spec["title"] == "Revenue"
    assert spec["value"] == "₹12.5L"
    assert spec["subtitle"] == "Q3 close"
    assert spec["accent"] == "#22D3EE"
    assert spec["progress"] == 0.75
    assert spec["count"] == 6
    assert spec["position"] == [1.0, 2.0, 3.0]
    assert spec["scale"] == 1.5


def test_normalize_hero_prop_clamping() -> None:
    # progress clamps to [0, 1]
    assert normalize_hero_prop({"type": "clock_pie", "progress": 2.5})["progress"] == 1.0
    assert normalize_hero_prop({"type": "clock_pie", "progress": -0.5})["progress"] == 0.0
    # count clamps to [1, 8]
    assert normalize_hero_prop({"type": "impact_blocks", "count": 100})["count"] == 8
    assert normalize_hero_prop({"type": "impact_blocks", "count": 0})["count"] == 1
    assert normalize_hero_prop({"type": "impact_blocks", "count": -3})["count"] == 1
    # scale clamps to [0.4, 2.5]
    assert normalize_hero_prop({"type": "cash_tube", "scale": 10})["scale"] == 2.5
    assert normalize_hero_prop({"type": "cash_tube", "scale": 0.01})["scale"] == 0.4


def test_normalize_hero_prop_text_truncation() -> None:
    spec = normalize_hero_prop(
        {
            "type": "document_slab",
            "title": "T" * 200,
            "value": "V" * 200,
            "subtitle": "S" * 200,
            "accent": "#FACC15" + "X" * 50,
        },
    )
    assert spec is not None
    assert len(spec["title"]) <= 48
    assert len(spec["value"]) <= 48
    assert len(spec["subtitle"]) <= 48
    assert len(spec["accent"]) <= 16


def test_normalize_hero_prop_invalid_type_none() -> None:
    assert normalize_hero_prop({"type": "not_a_prop"}) is None
    assert normalize_hero_prop({"type": ""}) is None
    assert normalize_hero_prop(None) is None
    assert normalize_hero_prop("not a dict") is None
    assert normalize_hero_prop(42) is None


def test_normalize_hero_prop_bad_position_dropped() -> None:
    spec = normalize_hero_prop({"type": "smartphone", "position": [1, 2]})
    assert spec is not None
    assert "position" not in spec
    spec = normalize_hero_prop({"type": "smartphone", "position": ["a", "b", "c"]})
    assert spec is not None
    assert "position" not in spec


def test_hero_prop_all_types_round_trip() -> None:
    for idx, prop_type in enumerate(HERO_PROP_TYPES):
        shot = {**BASE_SHOT, "id": f"shot_{idx+1:02d}", "hero_prop": {"type": prop_type, "title": "T", "value": "V"}}
        bp = validate_blueprint(_bp([shot]), total_duration=6.0)
        got = bp["shots"][0]["hero_prop"]
        assert got is not None, f"{prop_type} was dropped"
        assert got["type"] == prop_type
        assert got["title"] == "T"
        assert got["value"] == "V"


def test_hero_prop_invalid_type_dropped_in_blueprint() -> None:
    shot = {**BASE_SHOT, "hero_prop": {"type": "mystery_prop", "title": "X"}}
    bp = validate_blueprint(_bp([shot]), total_duration=6.0)
    assert bp["shots"][0]["hero_prop"] is None


def test_hero_prop_omitted_backward_compatible() -> None:
    bp = validate_blueprint(_bp([BASE_SHOT]), total_duration=6.0)
    shot = bp["shots"][0]
    assert shot.get("hero_prop") is None
    # All existing fields still survive unchanged.
    assert shot["camera_preset"] == BASE_SHOT["camera_preset"]
    assert shot["light"] == BASE_SHOT["light"]
    assert shot["actors"][0]["cast_id"] == "bunty"


def test_normalize_hero_prop_units() -> None:
    assert normalize_hero_prop({"type": "smartphone"})["count"] == 4
    assert normalize_hero_prop({"type": "smartphone"})["scale"] == 1.0
    assert normalize_hero_prop({"type": "smartphone"})["progress"] == 0.0
