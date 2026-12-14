"""Director v2 regression tests.

Covers:
1. A 13-beat Devanagari Hinglish script (with ``।``, ``—`` and mixed English
   words) produces exactly 13 scenes with zero mid-sentence cuts.
2. A 3D shot with duplicate actors or an off-camera speaker is auto-repaired
   with no stacked nametags (``lint_and_repair_storyboard``).
3. Word-based duration estimation, sentence-safe splitting, camera variety,
   2D ``on_screen_text`` population, and pipeline enforcement.
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.engines.remotion_3d.schema import lint_and_repair_storyboard, validate_blueprint
from backend.app.layers.story import (
    _split_raw_script_deterministic,
    _split_text_into_beats,
    estimate_duration_sec,
    estimate_shot_duration,
    parse_raw_script_to_storyboard,
)

# 13 Chitraverse Ep-1-style beats: Devanagari Hinglish, danda terminators,
# em-dash pauses, and mixed English words. Every paragraph is 10-25 words, so
# the old 10-17 word splitter would have sliced several of them mid-sentence.
BEATS_13: list[tuple[str, str]] = [
    ("NARRATOR", "सुबह office में Bunty ने गलत Excel sheet screen-share कर दी।"),
    ("BOSS", "Bunty! Pure client call पर Boss की बेइज़्ज़ती करवा रहा है क्या?"),
    ("BUNTY", "Sorry sir, lagta है Rahul वाली file खुल गई — मैं तुरंत fix करता हूँ।"),
    ("NARRATOR", "Boss को लगा Bunty फँस गया — पर trap दरअसल Rahul के लिए था।"),
    ("COWORKER", "Sir, actually मैंने वह file भेजी ही नहीं थी, mail check कर लीजिए।"),
    ("BOSS", "Deadline कल सुबह नौ बजे है — अगर deck ready नहीं हुआ तो salary कटेगी!"),
    ("BUNTY", "Sir, client deck मैंने रात को ही mail कर दिया था, timestamp देखिए।"),
    ("NARRATOR", "Mail का timestamp 11:47 PM था — यानी काम deadline से पहले हो गया था।"),
    ("BOSS", "यह PPT deck किसने बनाया? Formula और charts दोनों perfect हैं आज तो।"),
    ("COWORKER", "Sir, यह सब Bunty ने बनाया है — मैंने तो सिर्फ chai मँगाई थी।"),
    ("BUNTY", "Sir, credit मुझे नहीं चाहिए — बस अगली बार appraisal सही कीजिएगा।"),
    ("NARRATOR", "जिसने चुपचाप काम किया, उसी को आखिर में respect मिली — यही असली power है।"),
    ("NARRATOR", "Law याद रखिए — intentions conceal कीजिए, receipts हमेशा तैयार रखिए। Follow कीजिए!"),
]

RAW_13 = "\n\n".join(f"[{sp}] {text}" for sp, text in BEATS_13)

CAST_3D = [
    {"id": "bunty", "name": "Bunty", "role": "protagonist", "outfit_color": "#E05A36"},
    {"id": "boss", "name": "Boss", "role": "authority", "outfit_color": "#2B4C7E"},
    {"id": "coworker", "name": "Coworker", "role": "coworker", "outfit_color": "#2E8B57"},
    {"id": "narrator", "name": "Rahul", "role": "storyteller", "outfit_color": "#D97706"},
]


def _actor_ids(shot: dict[str, Any]) -> list[str]:
    return [str(a.get("cast_id") or a.get("id") or "") for a in shot.get("actors") or []]


def _assert_no_mid_sentence_cuts(original_paras: list[str], beats: list[str]) -> None:
    # Word-for-word preservation: rejoining the beats reproduces every paragraph.
    rejoined = " ".join(beats)
    for para in original_paras:
        assert para in rejoined, f"paragraph text was altered/sliced: {para!r}"
    for beat in beats:
        assert len(beat.split()) >= 4, f"dangling fragment under 4 words: {beat!r}"
        assert not beat.rstrip().endswith((",", "—", "–", "-")), f"beat cut mid-sentence: {beat!r}"


# --------------------------------------------------------------------------------------
# 1. Devanagari 13-beat script: exactly 13 scenes, zero mid-sentence cuts
# --------------------------------------------------------------------------------------


def test_thirteen_beat_devanagari_script_yields_exactly_thirteen_beats() -> None:
    paras = [text for _, text in BEATS_13]
    assert all(10 <= len(p.split()) <= 26 for p in paras), "fixture paragraphs must each fit one 1-to-1 beat"

    locked_beats, _meta, _names, _vi, _sd = _split_raw_script_deterministic(RAW_13)
    assert len(locked_beats) == 13, f"expected exactly 13 beats, got {len(locked_beats)}"
    assert [b["voiceover"] for b in locked_beats] == paras
    _assert_no_mid_sentence_cuts(paras, [b["voiceover"] for b in locked_beats])
    for beat in locked_beats:
        assert 1.8 <= beat["duration"] <= 10.0
        assert beat["duration"] == estimate_duration_sec(len(beat["voiceover"].split()))


def test_thirteen_beat_script_storyboard_keeps_thirteen_scenes() -> None:
    visuals = [
        {
            "index": i,
            "chapter": f"BEAT {i + 1}",
            "expr": "neutral",
            "action": "talk",
            "light": "day",
            "prompt": "Character speaks on screen",
            "image_prompt": "Character speaks on screen",
        }
        for i in range(13)
    ]
    payload = {
        "title": "Chitraverse Ep 1",
        "description": "test",
        "hashtags": [],
        "thumbnail_prompt": "poster",
        "thumbnail_text": "TRAP EXPOSED",
        "hook_text": "TRAP EXPOSED",
        "visuals": visuals,
    }
    with patch("backend.app.layers.story.call_json_llm", return_value=(payload, "m", "p", 1)):
        result, _model, _provider, _tokens = parse_raw_script_to_storyboard(RAW_13)

    scenes = result["scenes"]
    assert len(scenes) == 13, f"expected exactly 13 scenes, got {len(scenes)}"
    assert [s["voiceover"] for s in scenes] == [text for _, text in BEATS_13]
    _assert_no_mid_sentence_cuts([t for _, t in BEATS_13], [s["voiceover"] for s in scenes])
    assert isinstance(result.get("director_warnings"), list)


def test_word_based_duration_ignores_devanagari_combining_marks() -> None:
    # Few whitespace words but many code points (matras): a char-based estimate
    # would blow past 10s, the word-based estimate must stay small.
    text = "कुमार ने विद्यालय में परीक्षा की तैयारी अत्यंत मेहनत से पूर्ण की।"
    assert len(text) / 2.6 > 10.0  # char-based estimate would be nonsense here
    assert estimate_shot_duration(text) == estimate_duration_sec(len(text.split()))
    assert estimate_shot_duration(text) < 5.0
    assert estimate_duration_sec(1) == 1.8
    assert estimate_duration_sec(5) == round(5 / 2.6, 2)
    assert estimate_duration_sec(100) == 10.0


def test_oversized_paragraph_splits_only_at_sentence_boundaries() -> None:
    sent1 = " ".join(["alpha"] * 19 + ["।"])
    sent2 = " ".join(["bravo"] * 19 + ["।"])
    tail = "अंतिम तीन शब्द।"
    text = f"{sent1} {sent2} {tail}"
    beats = _split_text_into_beats(text)
    assert len(beats) == 2
    assert beats[0].endswith("।")
    assert beats[1].endswith("।")
    assert all(len(b.split()) >= 4 for b in beats), "no dangling fragment under 4 words"
    assert " ".join(beats) == text


def test_single_long_sentence_is_never_sliced_mid_sentence() -> None:
    text = " ".join(["word"] * 39 + ["end।"])
    beats = _split_text_into_beats(text)
    assert beats == [text]


def test_pipeline_enforce_splits_sentence_safely_at_10s() -> None:
    from backend.app.pipeline import _enforce_max_scene_duration

    sent = lambda w: " ".join([w] * 19 + ["।"])  # noqa: E731
    script = {
        "scenes": [
            {"speaker": "narrator", "voiceover": f"{sent('alpha')} {sent('bravo')} अंतिम तीन शब्द।"},
            {"speaker": "bunty", "voiceover": "छोटा वाक्य है यह केवल एक ही scene रहेगा।"},
        ]
    }
    out = _enforce_max_scene_duration(script, max_sec=10.0)
    scenes = out["scenes"]
    assert len(scenes) == 3  # oversized scene -> 2 sentence-safe scenes; small scene untouched
    assert scenes[0]["voiceover"].endswith("।")
    assert all(len(s["voiceover"].split()) >= 4 for s in scenes)
    assert all(1.8 <= float(s["duration"]) <= 10.0 for s in scenes)
    assert [s["scene_number"] for s in scenes] == [1, 2, 3]


# --------------------------------------------------------------------------------------
# 2. 3D auto-repair: duplicate actors, off-camera speaker, stacked slots
# --------------------------------------------------------------------------------------


def test_lint_repairs_duplicate_actors_and_offcamera_speaker() -> None:
    bp = {
        "title": "Repair Me",
        "set_id": "office_interior",
        "cast": copy.deepcopy(CAST_3D),
        "shots": [
            {
                "id": "shot_01",
                "speaker": "boss",
                "set_id": "office_interior",
                "camera_preset": "closeup_eyes",
                "actors": [
                    {"cast_id": "bunty", "anchor": "bunty_desk", "expression": "neutral", "action": "idle", "facing": "camera"},
                    {"cast_id": "bunty", "anchor": "bunty_desk", "expression": "neutral", "action": "idle", "facing": "camera"},
                ],
            }
        ],
    }
    repaired = lint_and_repair_storyboard(copy.deepcopy(bp))
    shot = repaired["shots"][0]
    ids = _actor_ids(shot)
    assert len(ids) == len(set(ids)), f"duplicate actors remain (stacked nametags): {ids}"
    assert "boss" in ids, "off-camera/missing speaker was not auto-assigned into the shot"
    assert shot["camera_preset"] in ("medium_two_shot", "medium", "two_shot")
    assert repaired["director_warnings"], "expected director_warnings to report the repairs"
    assert any("shot_01" in w for w in repaired["director_warnings"])


def test_lint_reframes_closeup_aimed_at_wrong_actor() -> None:
    bp = {
        "title": "Closeup Fix",
        "set_id": "office_interior",
        "cast": copy.deepcopy(CAST_3D),
        "shots": [
            {
                "id": "shot_01",
                "speaker": "boss",
                "set_id": "office_interior",
                "camera_preset": "closeup_eyes",
                "actors": [
                    {"cast_id": "bunty", "anchor": "bunty_desk", "expression": "neutral", "action": "talk", "facing": "right"},
                    {"cast_id": "boss", "anchor": "bunty_desk", "expression": "angry", "action": "talk", "facing": "left"},
                ],
            }
        ],
    }
    repaired = lint_and_repair_storyboard(copy.deepcopy(bp))
    shot = repaired["shots"][0]
    assert shot["camera_preset"] == "medium_two_shot"
    assert "boss" in _actor_ids(shot)


def test_lint_separates_stacked_actor_slots_and_anchors() -> None:
    bp = {
        "title": "Stacked",
        "set_id": "office_interior",
        "cast": copy.deepcopy(CAST_3D),
        "shots": [
            {
                "id": "shot_01",
                "set_id": "office_interior",
                "camera_preset": "closeup_eyes",
                "actors": [
                    {"cast_id": "bunty", "anchor": "bunty_desk", "x_pct": 0.50},
                    {"cast_id": "boss", "anchor": "bunty_desk", "x_pct": 0.52},
                ],
            }
        ],
    }
    repaired = lint_and_repair_storyboard(copy.deepcopy(bp))
    actors = repaired["shots"][0]["actors"]
    xs = sorted(float(a["x_pct"]) for a in actors)
    assert xs[1] - xs[0] >= 0.18, f"actor slots still stacked: {xs}"


def test_lint_varies_middle_of_three_identical_cameras() -> None:
    bp = {
        "title": "Camera Run",
        "set_id": "office_interior",
        "cast": copy.deepcopy(CAST_3D),
        "shots": [
            {"id": f"shot_0{i + 1}", "set_id": "office_interior", "camera_preset": "establishing_wide",
             "actors": [{"cast_id": "bunty", "anchor": "bunty_desk"}]}
            for i in range(3)
        ],
    }
    repaired = lint_and_repair_storyboard(copy.deepcopy(bp))
    cams = [s["camera_preset"] for s in repaired["shots"]]
    assert not (cams[0] == cams[1] == cams[2]), f"3 consecutive identical cameras remain: {cams}"
    assert cams[1] != "establishing_wide"
    assert any("camera" in w.lower() for w in repaired["director_warnings"])


def test_lint_preserves_count_and_populates_2d_on_screen_text() -> None:
    bp = {
        "title": "2D Episode",
        "visual_render_mode": "2d_frames",
        "cast": copy.deepcopy(CAST_3D),
        "shots": [
            {"id": "shot_01", "dialogue": "Alpha beta gamma delta epsilon zeta eta theta", "on_screen_text": ""},
            {"id": "shot_02", "dialogue": "Short hook line here", "on_screen_text": "ONE TWO THREE FOUR FIVE SIX SEVEN"},
            {"id": "shot_03", "dialogue": "Law number three says conceal your intentions always", "on_screen_text": ""},
        ],
    }
    repaired = lint_and_repair_storyboard(copy.deepcopy(bp))
    assert len(repaired["shots"]) == 3, "2D mode must preserve exact 1-to-1 scene count"
    for shot in repaired["shots"]:
        assert shot["on_screen_text"], "blank 2D on_screen_text was not auto-populated"
        assert len(shot["on_screen_text"].split()) <= 6


def test_validate_blueprint_attaches_director_warnings() -> None:
    bp = validate_blueprint(
        {
            "title": "Warnings Surface",
            "set_id": "office_interior",
            "cast": copy.deepcopy(CAST_3D),
            "shots": [
                {"id": "shot_01", "start_sec": 0.0, "end_sec": 5.0, "set_id": "office_interior", "light": "day",
                 "camera_preset": "medium_two_shot",
                 "actors": [{"cast_id": "bunty", "anchor": "bunty_desk", "expression": "neutral", "action": "talk"}]},
                {"id": "shot_02", "start_sec": 5.0, "end_sec": 10.0, "set_id": "office_interior", "light": "day",
                 "camera_preset": "medium_two_shot",
                 "actors": [{"cast_id": "bunty", "anchor": "bunty_desk", "expression": "neutral", "action": "talk"}]},
                {"id": "shot_03", "start_sec": 10.0, "end_sec": 15.0, "set_id": "office_interior", "light": "day",
                 "camera_preset": "medium_two_shot",
                 "actors": [{"cast_id": "bunty", "anchor": "bunty_desk", "expression": "neutral", "action": "talk"}]},
            ],
        },
        total_duration=15.0,
        words=[],
        scene_windows=[
            {"scene": 1, "start_sec": 0.0, "end_sec": 5.0, "speaker": "boss", "expr": "angry", "action": "talk", "voiceover": "boss line here"},
            {"scene": 2, "start_sec": 5.0, "end_sec": 10.0, "speaker": "bunty", "expr": "neutral", "action": "talk", "voiceover": "bunty line here"},
            {"scene": 3, "start_sec": 10.0, "end_sec": 15.0, "speaker": "bunty", "expr": "neutral", "action": "talk", "voiceover": "bunty again here"},
        ],
    )
    assert isinstance(bp.get("director_warnings"), list)
    assert "boss" in _actor_ids(bp["shots"][0])
    for shot in bp["shots"]:
        ids = _actor_ids(shot)
        assert len(ids) == len(set(ids)), "stacked duplicate actors survive validation"


def test_director_lint_is_reexported_and_idempotent() -> None:
    from backend.app.engines.remotion_3d.director import lint_and_repair_storyboard as director_lint

    bp = {
        "set_id": "office_interior",
        "cast": copy.deepcopy(CAST_3D),
        "shots": [
            {"id": "shot_01", "speaker": "boss", "camera_preset": "closeup_eyes", "set_id": "office_interior",
             "actors": [{"cast_id": "bunty", "anchor": "bunty_desk", "expression": "neutral", "action": "idle", "facing": "camera"}]}
        ],
    }
    once = director_lint(copy.deepcopy(bp))
    twice = director_lint(copy.deepcopy(once))
    assert twice["director_warnings"] == once["director_warnings"], "re-linting must not duplicate warnings"
    assert _actor_ids(twice["shots"][0]) == ["boss"]
