"""Regression tests for Blueprint / Shot-Building invariants.

Covers the two critical behaviors:
- Strict 1-to-1: each scene window produces exactly ONE shot (no _b, _c splits).
- Multi-action support: actions[] array with legacy action fallback and mirroring.

Run from the repo root: python -m pytest backend/tests/test_blueprint_shots.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.engines.remotion_3d.schema import (
    build_scene_shots,
    build_scene_windows,
    validate_blueprint,
)

# Multi-speaker script: Narrator, Bunty, Boss, Rohan
# One long 9s scene (Bunty) to verify NO auto-split happens.
SCENES: list[dict[str, Any]] = [
    {"chapter": "HOOK", "speaker": "narrator", "voiceover": "नरमान सबसे पहले बात करता है", "duration": 2.0},
    {"chapter": "SHOCK", "speaker": "bunty", "voiceover": "Bunty checks the appraisal score zero quickly", "duration": 2.0},
    {"chapter": "LAW", "speaker": "boss", "voiceover": "Boss says the client dashboard data is unreliable", "duration": 2.0},
    {"chapter": "AUDIT", "speaker": "rohan", "voiceover": "Rohan points at the audit log on the live screen", "duration": 2.0},
    {"chapter": "BREAK", "speaker": "bunty", "voiceover": "Bunty walks outside to the chai stall while the evening break continues", "duration": 9.0},
]
TOTAL_DURATION = 17.0


def _words_for_scene(text: str, start: float, dur: float) -> list[dict[str, Any]]:
    toks = text.split()
    step = dur / len(toks) if toks else dur
    return [
        {"w": t, "s": round(start + step * i, 3), "e": round(start + step * (i + 1), 3), "speaker": ""}
        for i, t in enumerate(toks)
    ]


def _build_words() -> list[dict[str, Any]]:
    windows = build_scene_windows({"scenes": SCENES}, total_duration=TOTAL_DURATION)
    words: list[dict[str, Any]] = []
    for w in windows:
        seg = _words_for_scene(str(w.get("voiceover") or ""), float(w["start_sec"]), float(w["end_sec"]) - float(w["start_sec"]))
        for x in seg:
            x["speaker"] = str(w.get("speaker") or "narrator")
        words.extend(seg)
    return words


def _assert_shot_invariants(shots: list[dict[str, Any]], total_duration: float) -> None:
    assert shots, "no shots built"
    # Every shot has a single speaker bound to its owning scene.
    for sh in shots:
        assert sh.get("scene_index") is not None, f"shot {sh.get('id')} missing scene_index"
        assert sh.get("speaker"), f"shot {sh.get('id')} missing speaker"
        assert sh.get("dialogue") is not None, f"shot {sh.get('id')} missing dialogue"
    # No zero/negative duration shots.
    for sh in shots:
        assert float(sh["end_sec"]) > float(sh["start_sec"]), f"shot {sh['id']} has end_sec <= start_sec"
    # Timeline starts at 0.0, is strictly contiguous with no gaps, ends at total.
    assert abs(float(shots[0]["start_sec"])) < 1e-6 or float(shots[0]["start_sec"]) == 0.0
    for prev, cur in zip(shots, shots[1:]):
        assert abs(float(cur["start_sec"]) - float(prev["end_sec"])) < 1e-6, (
            f"gap/overlap between {prev['id']} and {cur['id']}: {prev['end_sec']} -> {cur['start_sec']}"
        )
    assert abs(float(shots[-1]["end_sec"]) - total_duration) < 1e-6
    # No two consecutive shots share identical dialogue.
    for prev, cur in zip(shots, shots[1:]):
        assert str(prev["dialogue"]).strip() != str(cur["dialogue"]).strip(), (
            f"consecutive shots {prev['id']} and {cur['id']} repeat dialogue"
        )


def test_build_scene_shots_strict_1_to_1() -> None:
    """Each scene window produces exactly ONE shot (no _b/_c splits)."""
    words = _build_words()
    windows = build_scene_windows({"scenes": SCENES}, total_duration=TOTAL_DURATION)
    shots = build_scene_shots(windows, words=words, total_duration=TOTAL_DURATION)

    _assert_shot_invariants(shots, TOTAL_DURATION)

    # STRICT 1-TO-1: exactly 5 scenes = exactly 5 shots (no splits)
    assert len(shots) == 5, f"expected 5 shots (1 per scene), got {len(shots)}"
    for i, sh in enumerate(shots):
        assert sh["id"] == f"shot_{i+1:02d}", f"shot {i} has id {sh['id']}, expected shot_{i+1:02d}"
        assert not sh["id"].endswith("_b"), f"shot {sh['id']} has _b suffix (split detected)"

    # Every shot's dialogue comes only from its owning scene.
    win_by_scene = {int(w["scene"]): w for w in windows}
    for sh in shots:
        win = win_by_scene[sh["scene_index"]]
        win_tokens = str(win["voiceover"]).split()
        sh_tokens = sh["dialogue"].split()
        assert sh_tokens == win_tokens, f"shot {sh['id']} dialogue {sh['dialogue']!r} != scene text {win['voiceover']!r}"


def test_validate_blueprint_strict_1_to_1() -> None:
    """validate_blueprint enforces strict 1-to-1 shot mapping."""
    words = _build_words()
    windows = build_scene_windows({"scenes": SCENES}, total_duration=TOTAL_DURATION)
    bp = validate_blueprint(
        {"title": "Blueprint Shot Invariants", "set_id": "office_interior", "shots": []},
        total_duration=TOTAL_DURATION,
        words=words,
        scene_windows=windows,
    )
    shots = bp["shots"]
    assert shots
    # 5 scenes = 5 shots exactly
    assert len(shots) == 5, f"expected 5 shots, got {len(shots)}"
    for i, sh in enumerate(shots):
        assert sh["id"] == f"shot_{i+1:02d}"
        assert not sh["id"].endswith("_b")
        assert sh.get("scene_index") is not None
        assert sh.get("speaker")
        assert sh.get("dialogue") is not None
        assert float(sh["b"]) > float(sh["a"])
    # Frame timeline contiguous
    fps = bp["fps"]
    total_frames = bp["total_frames"]
    assert shots[0]["a"] == 0
    assert shots[-1]["b"] == total_frames
    for prev, cur in zip(shots, shots[1:]):
        assert cur["a"] == prev["b"], f"frame gap between {prev['id']} and {cur['id']}"


def test_multi_action_normalization() -> None:
    """validate_blueprint normalizes actions[] and mirrors action from actions[0]."""
    words = _build_words()
    # Pass empty windows so validate_blueprint uses the provided shots only
    windows = []
    
    # Blueprint with multi-actions array
    bp_input = {
        "title": "Multi-Action Test",
        "set_id": "office_interior",
        "shots": [{
            "id": "shot_01",
            "a": 0,
            "b": 30,
            "set_id": "office_interior",
            "light": "day",
            "camera_preset": "medium_two_shot",
            "actors": [{
                "cast_id": "bunty",
                "anchor": "center",
                "expression": "neutral",
                "actions": ["talk", "pointing", "nod"],
                "facing": "camera"
            }],
            "sfx": [],
            "beat_note": "Test multi-action",
        }],
        "cast": [{"id": "bunty", "name": "Bunty", "role": "protagonist", "outfit_style": "tshirt", "outfit_color": "#3B82F6", "accent_color": "#60A5FA", "hair_style": "short", "hair_color": "#1F2937", "hat": "none", "accessories": [], "voice_id": "default", "scale": 1.0}],
    }
    
    bp = validate_blueprint(bp_input, total_duration=1.0, words=words, scene_windows=windows)
    shots = bp["shots"]
    assert len(shots) == 1
    actor = shots[0]["actors"][0]
    # actions[] should be preserved
    assert "actions" in actor
    assert actor["actions"] == ["talk", "pointing", "nod"]
    # action should mirror actions[0]
    assert actor["action"] == "talk"
    
    # Test legacy action fallback
    bp_legacy = {
        "title": "Legacy Action Test",
        "set_id": "office_interior",
        "shots": [{
            "id": "shot_01",
            "a": 0,
            "b": 30,
            "set_id": "office_interior",
            "light": "day",
            "camera_preset": "medium_two_shot",
            "actors": [{
                "cast_id": "bunty",
                "anchor": "center",
                "expression": "neutral",
                "action": "wave",
                "facing": "camera"
            }],
            "sfx": [],
            "beat_note": "Test legacy action",
        }],
        "cast": [{"id": "bunty", "name": "Bunty", "role": "protagonist", "outfit_style": "tshirt", "outfit_color": "#3B82F6", "accent_color": "#60A5FA", "hair_style": "short", "hair_color": "#1F2937", "hat": "none", "accessories": [], "voice_id": "default", "scale": 1.0}],
    }
    
    bp2 = validate_blueprint(bp_legacy, total_duration=1.0, words=words, scene_windows=windows)
    actor2 = bp2["shots"][0]["actors"][0]
    # Should normalize to actions[] and mirror
    assert "actions" in actor2
    assert actor2["actions"] == ["wave"]
    assert actor2["action"] == "wave"


def test_action_filtering_invalid_actions() -> None:
    """Invalid actions in actions[] are filtered out."""
    words = _build_words()
    windows = []
    
    bp_input = {
        "title": "Invalid Action Test",
        "set_id": "office_interior",
        "shots": [{
            "id": "shot_01",
            "a": 0,
            "b": 30,
            "set_id": "office_interior",
            "light": "day",
            "camera_preset": "medium_two_shot",
            "actors": [{
                "cast_id": "bunty",
                "anchor": "center",
                "expression": "neutral",
                "actions": ["talk", "invalid_action_xyz", "pointing"],
                "facing": "camera"
            }],
            "sfx": [],
            "beat_note": "Test invalid action filtering",
        }],
        "cast": [{"id": "bunty", "name": "Bunty", "role": "protagonist", "outfit_style": "tshirt", "outfit_color": "#3B82F6", "accent_color": "#60A5FA", "hair_style": "short", "hair_color": "#1F2937", "hat": "none", "accessories": [], "voice_id": "default", "scale": 1.0}],
    }
    
    bp = validate_blueprint(bp_input, total_duration=1.0, words=words, scene_windows=windows)
    actor = bp["shots"][0]["actors"][0]
    # Invalid action should be filtered out
    assert "invalid_action_xyz" not in actor["actions"]
    assert actor["actions"] == ["talk", "pointing"]
    assert actor["action"] == "talk"


def test_on_screen_text_survives_validation_and_props(tmp_path, monkeypatch) -> None:
    """Per-shot kinetic text survives validate_blueprint and serializes into remotion_props.json."""
    import json

    from backend.app.engines.remotion_3d import renderer

    words = _build_words()
    cast = [{"id": "bunty", "name": "Bunty", "role": "protagonist", "outfit_style": "tshirt", "outfit_color": "#3B82F6", "accent_color": "#60A5FA", "hair_style": "short", "hair_color": "#1F2937", "hat": "none", "accessories": [], "voice_id": "default", "scale": 1.0}]
    base_shot = {
        "set_id": "office_interior",
        "light": "day",
        "camera_preset": "medium_two_shot",
        "actors": [{"cast_id": "bunty", "anchor": "conference_table", "expression": "neutral", "action": "talk", "facing": "camera"}],
        "sfx": [],
        "beat_note": "",
    }
    bp_input = {
        "title": "Kinetic Text Test",
        "set_id": "office_interior",
        "cast": cast,
        "shots": [
            {
                **base_shot,
                "id": "shot_01",
                "on_screen_text": "SECOND 1 -> INTERNET: READ",
                "text_animation": "glitch",
                "text_position": "center",
            },
            {
                **base_shot,
                "id": "shot_02",
                "text_animation": "bogus_animation",
                "text_position": "bottom",
            },
        ],
    }

    bp = validate_blueprint(bp_input, total_duration=6.0, words=words, scene_windows=[])
    shots = bp["shots"]
    assert len(shots) == 2
    assert shots[0]["on_screen_text"] == "SECOND 1 -> INTERNET: READ"
    assert shots[0]["text_animation"] == "glitch"
    assert shots[0]["text_position"] == "center"
    # Invalid animation/position fall back to defaults; missing text stays empty.
    assert shots[1]["on_screen_text"] == ""
    assert shots[1]["text_animation"] == "bold_bounce"
    assert shots[1]["text_position"] == "top"

    # Scene-window (1-to-1) path also carries the fields from the matched raw shot.
    windows = build_scene_windows({"scenes": SCENES}, total_duration=TOTAL_DURATION)
    bp_scene_input = {
        "title": "Kinetic Text Scene Test",
        "set_id": "office_interior",
        "cast": cast,
        "shots": [{**base_shot, "id": "shot_01", "on_screen_text": "SIGNAL LOST", "text_animation": "typewriter", "text_position": "top"}],
    }
    bp_scene = validate_blueprint(bp_scene_input, total_duration=TOTAL_DURATION, words=words, scene_windows=windows)
    assert bp_scene["shots"][0]["on_screen_text"] == "SIGNAL LOST"
    assert bp_scene["shots"][0]["text_animation"] == "typewriter"
    assert bp_scene["shots"][0]["text_position"] == "top"
    # A raw shot reused for later windows must not duplicate its headline.
    assert bp_scene["shots"][1]["on_screen_text"] == ""

    # Serialize into remotion_props.json (silent shot: no words, text must still ship).
    monkeypatch.setattr(renderer, "_mix_audio", lambda *args, **kwargs: None)
    props_file = renderer._write_props(bp, [], tmp_path)
    props = json.loads(props_file.read_text(encoding="utf-8"))
    prop_shots = props["blueprint"]["shots"]
    assert prop_shots[0]["on_screen_text"] == "SECOND 1 -> INTERNET: READ"
    assert prop_shots[0]["text_animation"] == "glitch"
    assert prop_shots[0]["text_position"] == "center"
    assert prop_shots[1]["on_screen_text"] == ""
    assert prop_shots[1]["text_animation"] == "bold_bounce"
    assert prop_shots[1]["text_position"] == "top"


def test_beat1_stretched_words_clamped_to_shot_window(tmp_path, monkeypatch) -> None:
    """Beat #1 Whisper words stretched to 8.0s must not bleed past their 0-4.3s shot."""
    import json

    from backend.app.engines.remotion_3d import renderer

    blueprint = {
        "fps": 30,
        "shots": [
            {"id": "shot_01", "scene_index": 1, "speaker": "narrator", "dialogue": "ने DATA CRUNCH", "start_sec": 0.0, "end_sec": 4.3},
            {"id": "shot_02", "scene_index": 2, "speaker": "rohan", "dialogue": "मेरा है! ROHAN", "start_sec": 4.3, "end_sec": 8.6},
        ],
    }
    words = [
        {"w": "ने", "s": 0.0, "e": 2.7, "scene_index": 1, "speaker": "narrator"},
        {"w": "DATA", "s": 2.7, "e": 5.4, "scene_index": 1, "speaker": "narrator"},
        {"w": "CRUNCH", "s": 5.4, "e": 8.0, "scene_index": 1, "speaker": "narrator"},
        {"w": "मेरा", "s": 9.0, "e": 10.0, "scene_index": 2, "speaker": "rohan"},
        {"w": "है!", "s": 10.0, "e": 11.0, "scene_index": 2, "speaker": "rohan"},
        {"w": "ROHAN", "s": 11.0, "e": 12.0, "scene_index": 2, "speaker": "rohan"},
    ]

    synced = renderer._sync_words_to_shots(blueprint, words)
    assert words[2]["e"] == 8.0, "sync must not mutate the input Whisper words"

    beat1_tokens = ["ने", "DATA", "CRUNCH"]
    beat2_tokens = ["मेरा", "है!", "ROHAN"]
    beat1 = [w for w in synced if w["w"] in beat1_tokens]
    beat2 = [w for w in synced if w["w"] in beat2_tokens]
    assert [w["w"] for w in beat1] == beat1_tokens
    assert [w["w"] for w in beat2] == beat2_tokens
    assert len(synced) == 6, f"expected exactly the 6 dialogue words, got {len(synced)}"
    for w in beat1:
        assert 0.0 <= float(w["s"]) < float(w["e"]) <= 4.3, f"Beat #1 word leaked outside [0.0, 4.3]: {w}"
    for w in beat2:
        assert 4.3 <= float(w["s"]) < float(w["e"]) <= 8.6, f"Beat #2 word leaked outside [4.3, 8.6]: {w}"
    assert max(float(w["e"]) for w in beat1) <= min(float(w["s"]) for w in beat2)

    monkeypatch.setattr(renderer, "_mix_audio", lambda *args, **kwargs: None)
    props_file = renderer._write_props(blueprint, words, tmp_path)
    props_words = json.loads(props_file.read_text(encoding="utf-8"))["words"]
    props_beat1 = [w for w in props_words if w["w"] in beat1_tokens]
    assert [w["w"] for w in props_beat1] == beat1_tokens
    assert len(props_words) == 6
    for w in props_beat1:
        assert 0.0 <= float(w["s"]) < float(w["e"]) <= 4.3, f"props Beat #1 word leaked outside [0.0, 4.3]: {w}"