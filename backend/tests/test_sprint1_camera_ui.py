"""Sprint 1: camera_move + ui_card schema validation.

Verifies the Sprint 1 shot fields validate cleanly through validate_blueprint and
stay backward compatible when omitted.

Run from the repo root:
    $env:PYTHONUTF8="1"; python -m pytest backend/tests/test_sprint1_camera_ui.py -q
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
    CAMERA_MOVES,
    CARD_VARIANTS,
    DEFAULT_CAMERA_MOVE,
    normalize_camera_move,
    normalize_ui_card,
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
    return {"title": "Sprint 1 Test", "set_id": "office_interior", "cast": CAST, "shots": shots}


def test_camera_move_catalog_listed() -> None:
    assert CAMERA_MOVES == ("static", "prop_pullback", "ots_sparring", "punch_in", "parallax_track", "iso_sweep")
    assert ASSET_CATALOG["camera_moves"] == list(CAMERA_MOVES)


def test_card_variants_cataloged() -> None:
    assert CARD_VARIANTS == ("chat", "email", "law")
    assert ASSET_CATALOG["card_variants"] == list(CARD_VARIANTS)


def test_camera_move_all_presets_preserved() -> None:
    for preset in CAMERA_MOVES:
        shot = {**BASE_SHOT, "id": f"shot_{CAMERA_MOVES.index(preset) + 1:02d}", "camera_move": preset}
        bp = validate_blueprint(_bp([shot]), total_duration=6.0)
        assert bp["shots"][0]["camera_move"] == preset, f"{preset} did not survive validation"


def test_camera_move_defaults_to_static_when_omitted() -> None:
    bp = validate_blueprint(_bp([BASE_SHOT]), total_duration=6.0)
    assert bp["shots"][0]["camera_move"] == DEFAULT_CAMERA_MOVE
    assert bp["shots"][0]["camera_move"] == "static"


def test_camera_move_invalid_falls_back_to_static() -> None:
    shot = {**BASE_SHOT, "camera_move": "not_a_real_move"}
    bp = validate_blueprint(_bp([shot]), total_duration=6.0)
    assert bp["shots"][0]["camera_move"] == DEFAULT_CAMERA_MOVE


def test_camera_move_is_case_insensitive() -> None:
    shot = {**BASE_SHOT, "camera_move": "PROP_PULLBACK"}
    bp = validate_blueprint(_bp([shot]), total_duration=6.0)
    assert bp["shots"][0]["camera_move"] == "prop_pullback"


def test_ui_card_all_variants_preserved() -> None:
    cards: dict[str, dict[str, Any]] = {
        "chat": {
            "variant": "chat",
            "title": "Rahul Mehta",
            "subtitle": "Delivered 2:14 PM",
            "body": "Can you share the appraisal deck before the 4 PM review?",
            "badge": "14:12",
            "accent": "#22D3EE",
        },
        "email": {
            "variant": "email",
            "title": "Performance Review - Q3",
            "subtitle": "boss@merchmail.in",
            "body": "Your Q3 numbers are in the shared drive. Please sign off by EOD.",
            "badge": "INBOX",
            "accent": "#3B82F6",
        },
        "law": {
            "variant": "law",
            "title": "Confidentiality clause",
            "body": "No employee shall disclose client data to any third party without written consent.",
            "badge": "SEC. 35",
            "accent": "#FACC15",
        },
    }
    for variant, card in cards.items():
        shot = {**BASE_SHOT, "ui_card": card}
        bp = validate_blueprint(_bp([shot]), total_duration=6.0)
        got = bp["shots"][0]["ui_card"]
        assert got is not None, f"{variant} card was dropped"
        assert got["variant"] == variant
        assert got["title"] == card["title"]
        assert got["body"] == card["body"]
        assert got["badge"] == card["badge"]
        assert got["accent"] == card["accent"]
        if variant == "email":
            assert got["subtitle"] == card["subtitle"]


def test_ui_card_invalid_variant_dropped() -> None:
    shot = {**BASE_SHOT, "ui_card": {"variant": "memo", "title": "X", "body": "Y"}}
    bp = validate_blueprint(_bp([shot]), total_duration=6.0)
    assert bp["shots"][0]["ui_card"] is None

    shot = {**BASE_SHOT, "ui_card": {"variant": "chat", "title": "", "body": "Y"}}
    bp = validate_blueprint(_bp([shot]), total_duration=6.0)
    assert bp["shots"][0]["ui_card"] is None


def test_ui_card_omitted_backward_compatible() -> None:
    bp = validate_blueprint(_bp([BASE_SHOT]), total_duration=6.0)
    shot = bp["shots"][0]
    # Both new fields are present but neutral when omitted.
    assert shot["camera_move"] == DEFAULT_CAMERA_MOVE
    assert shot.get("ui_card") is None
    # All existing fields still survive unchanged (two-shot camera preset may stage a
    # second actor, so we only assert the lead actor is untouched).
    assert shot["camera_preset"] == BASE_SHOT["camera_preset"]
    assert shot["light"] == BASE_SHOT["light"]
    assert shot["actors"][0]["cast_id"] == "bunty"


def test_ui_card_truncation_and_defaults() -> None:
    shot = {
        **BASE_SHOT,
        "ui_card": {
            "variant": "law",
            "title": "T" * 200,
            "body": "B" * 500,
            "badge": "LAW 8 " + "X" * 50,
            "accent": "#FACC15",
        },
    }
    bp = validate_blueprint(_bp([shot]), total_duration=6.0)
    card = bp["shots"][0]["ui_card"]
    assert card is not None
    assert len(card["title"]) <= 96
    assert len(card["body"]) <= 220
    assert len(card["badge"]) <= 40
    # Body defaults to title when missing.
    shot2 = {**BASE_SHOT, "ui_card": {"variant": "chat", "title": "Hello"}}
    bp2 = validate_blueprint(_bp([shot2]), total_duration=6.0)
    assert bp2["shots"][0]["ui_card"]["body"] == "Hello"


def test_normalize_camera_move_and_ui_card_units() -> None:
    assert normalize_camera_move("ots_sparring") == "ots_sparring"
    assert normalize_camera_move(None) == DEFAULT_CAMERA_MOVE
    assert normalize_camera_move("garbage") == DEFAULT_CAMERA_MOVE
    assert normalize_ui_card(None) is None
    assert normalize_ui_card("not a dict") is None
    card = normalize_ui_card({"variant": "email", "title": "Receipt", "body": "Paid ₹2,500.00"})
    assert card == {"variant": "email", "title": "Receipt", "body": "Paid ₹2,500.00"}
