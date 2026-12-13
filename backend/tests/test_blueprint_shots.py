"""Regression tests for Blueprint / Shot-Building invariants.

Covers the two critical bugs:
- Bug A: consecutive shots (e.g. `shot_01` & `shot_01_b`) must never repeat
  the same dialogue line.
- Bug B: a shot may only contain dialogue of its own single speaker/scene;
  lines from two different characters must never be concatenated.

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

# Multi-speaker Devanagari + English script: Narrator, Bunty, Boss, Rohan,
# plus one long 9s scene (Bunty) to exercise the `_b` split.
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


def test_build_scene_shots_invariants() -> None:
    words = _build_words()
    windows = build_scene_windows({"scenes": SCENES}, total_duration=TOTAL_DURATION)
    shots = build_scene_shots(windows, words=words, total_duration=TOTAL_DURATION)

    _assert_shot_invariants(shots, TOTAL_DURATION)

    # The long 9s scene (> 6.5s) is split into base + `_b` parts only.
    long_scene_shots = [s for s in shots if s["scene_index"] == 5]
    assert len(long_scene_shots) == 2, f"long scene should split into 2 shots, got {len(long_scene_shots)}"
    assert long_scene_shots[0]["id"] == "shot_05"
    assert long_scene_shots[1]["id"] == "shot_05_b"
    for sh in shots:
        if sh["scene_index"] == 5:
            assert sh["speaker"] == "bunty"

    # Every shot's dialogue comes only from its owning scene.
    win_by_scene = {int(w["scene"]): w for w in windows}
    for sh in shots:
        win = win_by_scene[sh["scene_index"]]
        # dialogue must be a slice of the owning scene text (word-aligned)
        win_tokens = str(win["voiceover"]).split()
        sh_tokens = sh["dialogue"].split()
        if len(shots) and sh not in long_scene_shots:
            assert sh_tokens == win_tokens, f"shot {sh['id']} dialogue {sh['dialogue']!r} != scene text {win['voiceover']!r}"
    # Split scene: the two parts' dialogue together reconstruct the scene text.
    joined = " ".join(s["dialogue"] for s in long_scene_shots)
    assert joined.split() == str(win_by_scene[5]["voiceover"]).split()

    # Print the rebuilt shot table: shot_id | start-end | speaker | dialogue
    for sh in shots:
        print(f"{sh['id']} | {sh['start_sec']}-{sh['end_sec']} | {sh['speaker']} | {sh['dialogue']}")


def test_validate_blueprint_binds_shots_to_scenes() -> None:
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
    for sh in shots:
        assert sh.get("scene_index") is not None
        assert sh.get("speaker")
        assert sh.get("dialogue") is not None
        assert float(sh["b"]) > float(sh["a"]), f"shot {sh['id']} has b <= a"
    # Frame timeline contiguous: first starts at 0, each next a == prev b, ends at total_frames.
    fps = bp["fps"]
    total_frames = bp["total_frames"]
    assert shots[0]["a"] == 0
    assert shots[-1]["b"] == total_frames
    for prev, cur in zip(shots, shots[1:]):
        assert cur["a"] == prev["b"], f"frame gap between {prev['id']} and {cur['id']}"
    # No two consecutive shots repeat dialogue.
    for prev, cur in zip(shots, shots[1:]):
        assert str(prev.get("dialogue") or "").strip() != str(cur.get("dialogue") or "").strip(), (
            f"consecutive shots {prev['id']} and {cur['id']} repeat dialogue"
        )
    # The long scene split: one shot_05 + one shot_05_b.
    ids = [sh["id"] for sh in shots]
    assert "shot_05" in ids and "shot_05_b" in ids
    for sh in shots:
        # every shot's dialogue must belong to its own scene speaker
        win = next((w for w in windows if int(w["scene"]) == sh["scene_index"]), None)
        assert win is not None
        if sh["id"] not in ("shot_05_b",):
            assert sh["speaker"] == str(win["speaker"])
