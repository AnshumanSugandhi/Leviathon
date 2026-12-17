"""ChupChaap Day polish guards.

1. Explicit ``day`` / ``golden`` light precedence is never overridden to a night/evening office.
2. Perspective-contrast expressions: a shocked/panicked speaker does NOT make the listener
   shocked — the leverage holder stays composed, and the map is populated for every actor.

Run from the repo root:
    $env:PYTHONUTF8="1"; uv run pytest backend/tests -q
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.engines.remotion_3d.director import (  # noqa: E402
    _infer_beat_expression,
    _infer_reaction_expression,
    enrich_cinematography,
)
from backend.app.engines.remotion_3d.schema import (  # noqa: E402
    normalize_char_expressions,
    resolve_office_mood_from_light,
    validate_blueprint,
)


def test_day_light_precedence_is_not_overridden_to_night() -> None:
    """An explicit day/golden light wins over a persisted lamp-lit 'evening' default."""
    # The ChupChaap Day render: explicit 'day' must stay sunlit, never flip to night/evening.
    assert resolve_office_mood_from_light("day", "evening", None) == "day"
    assert resolve_office_mood_from_light("golden", "evening", None) == "day"
    # Only an explicit 'night' resolves to the midnight office.
    assert resolve_office_mood_from_light("night", "day", None) == "evening"
    # No explicit light keeps the persisted mood (backward compatible).
    assert resolve_office_mood_from_light("", "evening", None) == "evening"
    assert resolve_office_mood_from_light("", "day", None) == "day"
    # A directly chosen office_mood still wins over the derived value.
    assert resolve_office_mood_from_light("night", "evening", "day") == "day"


def test_perspective_contrast_expression_assignment() -> None:
    """A panicked/shocked Boss gets a composed (smug/calm) Bunty — never a shock mirror."""
    for cue in ("Rival company?!", "Arey ruko Bunty!", "Kya? Busted!"):
        speaker_expr = _infer_beat_expression(cue, "boss", 0)
        assert speaker_expr in ("shocked", "panicked", "angry"), (cue, speaker_expr)
        listener = _infer_reaction_expression(cue, "bunty", speaker_expr, 0, speaker="boss")
        assert listener in ("smug", "calm"), (cue, listener)
        assert listener != "shocked"

    # A confident rival counter-offer flips the dynamic: the authority is caught off guard.
    twist = "0%, 40% hike rival offer"
    speaker_expr = _infer_beat_expression(twist, "bunty", 1)
    boss = _infer_reaction_expression(twist, "boss", speaker_expr, 1, speaker="bunty")
    assert boss in ("shocked", "panicked"), boss

    # The final enrich pass paints a char_expressions map for EVERY visible character.
    blueprint: dict[str, Any] = {
        "shots": [{
            "id": "shot_01",
            "light": "day",
            "camera_preset": "medium_two_shot",
            "speaker": "boss",
            "actors": [
                {"cast_id": "boss", "anchor": "boss_cabin", "expression": "shocked", "action": "talk", "facing": "left"},
                {"cast_id": "bunty", "anchor": "bunty_desk", "expression": "neutral", "action": "idle", "facing": "right"},
            ],
        }]
    }
    scenes: list[dict[str, Any]] = [
        {"speaker": "boss", "voiceover": "Rival company?!", "beat_role": "sparring"},
    ]
    enriched = enrich_cinematography(blueprint, scenes)
    char_expr = enriched["shots"][0].get("char_expressions") or {}
    assert set(char_expr) >= {"boss", "bunty"}, char_expr
    assert char_expr["bunty"] in ("smug", "calm"), char_expr
    assert char_expr["bunty"] != "shocked"

    # Invalid map values are dropped; valid per-character entries survive normalize/validate.
    assert normalize_char_expressions({"boss": "shocked", "bunty": "bogus"}) == {"boss": "shocked"}

    # A Shot Director strip edit survives the saveBlueprint validation round trip.
    raw: dict[str, Any] = {
        "title": "ChupChaap Day",
        "set_id": "office_interior",
        "shots": [{
            "id": "shot_01",
            "a": 0,
            "b": 90,
            "light": "day",
            "camera_preset": "medium_two_shot",
            "actors": [
                {"cast_id": "boss", "anchor": "boss_cabin", "expression": "shocked", "action": "talk"},
                {"cast_id": "bunty", "anchor": "bunty_desk", "expression": "neutral", "action": "idle"},
            ],
            "char_expressions": {"boss": "shocked", "bunty": "calm"},
        }],
    }
    validated = validate_blueprint(raw, total_duration=3.0, fps=30)
    assert validated["shots"][0]["char_expressions"] == {"boss": "shocked", "bunty": "calm"}
