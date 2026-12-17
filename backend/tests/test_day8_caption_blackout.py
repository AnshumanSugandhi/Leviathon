"""Day 8 job *81a3db2a* ("Salary Negotiation Trap", 51.5s) caption/lip-sync regression.

The rendered MP4 lost captions between 0:19 and 0:40: Shots 4-7 crammed their words into
19s-26s and 27s-40s rendered with an empty caption track (and therefore a frozen mouth),
because Scenes 5-8 came back from Whisper in Devanagari, matched no Roman Layer-01 token
and each fell back to a *fixed 1.0s* window instead of their real share of the timeline.

The fixture is the exact bug shape: 10 scenes, a consecutive run of Devanagari-only scenes
(Scenes 5-8) and spoken numbers (``5%`` / ``40%`` / ``0%`` / ``8``) that Whisper writes as
digits while the script spells them out.

Run: $env:PYTHONUTF8="1"; python -m pytest backend/tests/test_day8_caption_blackout.py -q

Each test here was checked against the pre-fix implementation (`git show HEAD:...`) and fails
on it, so these are real regression guards and not just descriptions of current behaviour:
Layer-01 mapping (legacy `_map_whisper_words_to_scenes` starves Scenes 5-7) and the renderer
caption track (legacy `_sync_words_to_shots` leaves a 4.25s hole) are asserted separately.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.engines.remotion_3d import renderer, schema  # noqa: E402
from backend.app.layers import voice  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "day8_salary_negotiation"
TOTAL_DUR = 51.5
FPS = 30
MAX_GAP = 2.0


def _load() -> tuple[dict, list[dict], list[dict]]:
    script = json.loads((FIXTURE / "script.json").read_text(encoding="utf-8"))
    words = json.loads((FIXTURE / "words.json").read_text(encoding="utf-8"))
    return script, words, script["scenes"]


def _build_pipeline() -> tuple[dict, list[dict]]:
    """script.json + Whisper words.json -> fully synced blueprint + exported caption words."""
    script, whisper_words, scenes = _load()
    audio_path = Path("nonexistent.wav")  # _silence_midpoints swallows the ffmpeg failure
    voiceovers, tagged = voice._map_whisper_words_to_scenes(
        whisper_words, scenes, audio_path, TOTAL_DUR
    )
    windows = schema.build_scene_windows(script, voiceovers=voiceovers, total_duration=TOTAL_DUR)
    blueprint = {
        "title": script["title"],
        "fps": FPS,
        "total_frames": int(round((TOTAL_DUR + renderer.EPISODE_TAIL_SEC) * FPS)),
        "aspect": "9:16",
        "shots": schema.build_scene_shots(windows, words=tagged, total_duration=TOTAL_DUR),
    }
    blueprint = renderer.sync_episode_to_voiceovers(
        blueprint, voiceovers, TOTAL_DUR, aligner="groq-whisper", words=tagged
    )
    exported = renderer._sync_words_to_shots(blueprint, tagged)
    return blueprint, exported


def _words_of_shot(words: list[dict], idx: int) -> list[dict]:
    return [w for w in words if int(w.get("shot_index", -1)) == idx]


def test_every_shot_gets_captions_across_the_full_episode():
    blueprint, exported = _build_pipeline()
    shots = blueprint["shots"]

    assert len(shots) == 10, f"expected the 10 Day 8 shots, got {len(shots)}"

    # Windows are contiguous and cover the whole 51.5s episode.
    assert shots[0]["start_sec"] == pytest.approx(0.0, abs=0.01)
    assert shots[-1]["end_sec"] == pytest.approx(TOTAL_DUR + renderer.EPISODE_TAIL_SEC, abs=0.05)
    for prev, cur in zip(shots, shots[1:]):
        assert cur["a"] == prev["b"], "shot cuts must stay frame-contiguous"

    # EVERY shot with dialogue owns caption words inside its own window.
    for idx, shot in enumerate(shots):
        assert str(shot.get("dialogue") or "").strip(), f"shot {idx} lost its dialogue"
        ws = _words_of_shot(exported, idx)
        assert ws, (
            f"shot {idx} ({shot['start_sec']:.1f}s-{shot['end_sec']:.1f}s, "
            f"'{shot['dialogue']}') rendered with ZERO caption words"
        )
        for word in ws:
            assert shot["start_sec"] - 0.01 <= float(word["s"]) < shot["end_sec"] + 0.01, word
            assert float(word["s"]) < float(word["e"]), word

    # The caption track has no empty gap longer than 2s anywhere in 0s-51s (the 0:19-0:40
    # blackout would show up here immediately).
    for start, end in ((0.0, TOTAL_DUR),):
        track = sorted(exported, key=lambda w: float(w["s"]))
        cursor = start
        for word in track:
            ws = float(word["s"])
            if ws > end:
                break
            assert ws - cursor <= MAX_GAP, (
                f"{cursor:.2f}s -> {ws:.2f}s is a {ws - cursor:.2f}s caption blackout"
            )
            cursor = max(cursor, min(end, float(word["e"])))
        assert end - cursor <= MAX_GAP, f"{cursor:.2f}s -> {end:.2f}s caption blackout at the end"


def test_former_blackout_window_is_dense():
    """The 19s-40s window each of Shots 4-7 owns real, non-crammed words."""
    blueprint, exported = _build_pipeline()
    shots = blueprint["shots"]
    for idx in (4, 5, 6, 7):
        start, end = float(shots[idx]["start_sec"]), float(shots[idx]["end_sec"])
        ws = _words_of_shot(exported, idx)
        assert ws, f"shot {idx} starved"
        lo = min(float(w["s"]) for w in ws)
        hi = max(float(w["e"]) for w in ws)
        # Words must be spread over the shot, not crammed into its first second.
        assert hi - lo >= 0.5 * (end - start), (
            f"shot {idx} words crammed into {lo:.2f}s-{hi:.2f}s of a "
            f"{start:.2f}s-{end:.2f}s window"
        )
        assert start - 0.01 <= lo and hi <= end + 0.01


def test_devanagari_scene_run_never_collapses_to_one_second():
    """Scenes 5-8 (Devanagari) each keep a real multi-second window, not a 1.0s stub."""
    _, _, scenes = _load()
    _, whisper_words, _ = _load()
    voiceovers, tagged = voice._map_whisper_words_to_scenes(
        whisper_words, scenes, Path("nonexistent.wav"), TOTAL_DUR
    )
    by_scene = {}
    for word in tagged:
        by_scene.setdefault(int(word["scene_index"]), []).append(word)

    for idx in (5, 6, 7, 8):
        vo = voiceovers[idx - 1]
        assert vo["duration"] >= 2.5, (
            f"scene {idx} window collapsed to {vo['duration']:.2f}s "
            f"({vo['start_s']:.2f}-{vo['end_s']:.2f})"
        )
        assert by_scene.get(idx), f"scene {idx} (Devanagari transcript) got no words"
        # The inverse of the bug: this scene's words are inside its own window, not the
        # previous scene's.
        for word in by_scene[idx]:
            assert vo["start_s"] - 0.01 <= float(word["s"]) <= vo["end_s"] + 0.01, word


def test_voice_layer_gives_every_scene_its_own_words():
    """Layer-01 mapping: all 10 scenes keep a real window AND own their own Whisper words.

    This is the regression that produced the 0:19-0:40 blackout: Scenes 5-8 (Devanagari)
    matched no Roman token, so their words were re-attributed to earlier scenes and three
    consecutive shots started life with an empty caption track.
    """
    _, whisper_words, scenes = _load()
    voiceovers, tagged = voice._map_whisper_words_to_scenes(
        whisper_words, scenes, Path("nonexistent.wav"), TOTAL_DUR
    )
    assert len(voiceovers) == len(scenes) == 10

    assert voiceovers[0]["start_s"] == pytest.approx(0.0, abs=0.01)
    assert voiceovers[-1]["end_s"] == pytest.approx(TOTAL_DUR, abs=0.05)
    for prev, cur in zip(voiceovers, voiceovers[1:]):
        assert cur["start_s"] == pytest.approx(prev["end_s"], abs=0.01), "windows must be contiguous"

    total_words = len(tagged)
    by_scene: dict[int, list[dict]] = {}
    for word in tagged:
        by_scene.setdefault(int(word.get("scene_index", 0)), []).append(word)

    for idx, vo in enumerate(voiceovers, start=1):
        span = float(vo["end_s"]) - float(vo["start_s"])
        # 10 scenes over 51.5s => ~5.15s fair share; no scene may collapse below half that.
        assert span >= 2.5, f"scene {idx} collapsed to a {span:.2f}s window"
        owned = by_scene.get(idx, [])
        assert owned, f"scene {idx} owns ZERO caption words -> empty captions for {span:.2f}s"
        for word in owned:
            assert float(vo["start_s"]) - 0.01 <= float(word["s"]) <= float(vo["end_s"]) + 0.01, word
        # And no scene absorbs its neighbours' words (the cramming half of the bug).
        expected = total_words * span / TOTAL_DUR
        assert len(owned) <= 2.0 * expected + 3, (
            f"scene {idx} absorbed {len(owned)} words into {span:.2f}s "
            f"(fair share {expected:.1f})"
        )


def test_renderer_repairs_crammed_caption_windows():
    """Words crammed into the first second of a 5s shot must be re-spread, not left as a
    multi-second caption blackout (the 0:19-0:40 failure)."""
    shots = [
        {
            "id": f"shot_{i + 1:02d}", "scene_index": i + 1, "speaker": "bunty",
            "dialogue": f"Line {i + 1} ka poora dialogue yahan hai",
            "start_sec": i * 5.0, "end_sec": (i + 1) * 5.0,
        }
        for i in range(4)
    ]
    # Every shot owns its words, but they all land inside the first 0.8s of its window.
    words = []
    for i in range(4):
        for k in range(6):
            words.append({
                "w": "x",
                "s": round(i * 5.0 + 0.10 + k * 0.12, 3),
                "e": round(i * 5.0 + 0.20 + k * 0.12, 3),
                "scene_index": i + 1,
            })
    exported = renderer._sync_words_to_shots({"fps": FPS, "shots": shots}, words)

    for idx, shot in enumerate(shots):
        ws = _words_of_shot(exported, idx)
        assert ws, f"shot {idx} starved"
        start, end = shot["start_sec"], shot["end_sec"]
        hole = renderer._caption_hole_sec(ws, start, end)
        assert hole <= MAX_GAP, f"shot {idx} still has a {hole:.2f}s caption blackout"
        # And the shot's own dialogue is what renders.
        assert [w["w"] for w in ws] == shot["dialogue"].split()


def test_spoken_numbers_and_dashes_never_break_caption_text():
    blueprint, exported = _build_pipeline()

    # Em/en dashes are script beat markers: they must never reach a caption word.
    for word in exported:
        text = str(word["w"])
        assert "\u2014" not in text and "\u2013" not in text, word
        assert text.strip(), "empty caption word"

    # Every shot still shows its own Layer-01 wording, including the numbers.
    shot_by_index = {idx: s for idx, s in enumerate(blueprint["shots"])}
    scene4 = [w["w"] for w in _words_of_shot(exported, 3)]
    assert "40" in scene4 or any("40" in w for w in scene4), scene4
    scene7 = [w["w"] for w in _words_of_shot(exported, 6)]
    assert any("8" in w for w in scene7), scene7
    scene10 = [w["w"] for w in _words_of_shot(exported, 9)]
    assert scene10 and not any(w in {"—", "–"} for w in scene10), scene10
    assert shot_by_index[9]["dialogue"].count("—") == 1


# --------------------------------------------------------------------------------------------
# MP2: Shot 2 (0:11-0:15) and Shot 4 (0:21-0:27) caption word-skip regression.
#
# The rendered "Salary Negotiation Ke Beech Boss Ne Maanga Discount" Short (job *20261215-103938*,
# 51.5s) is the bug shape: the director blueprint carries NO per-shot `dialogue`, so the caption
# track was rebuilt straight from Whisper - and Whisper heard
#   * Shot 2: "Bilkul sir, company ki" ... "bhi extra nahi chahiye"
#     (dropped "halat samajhta hoon, ek rupiya"),
#   * Shot 4: "Nahi sir" ... "notice period ki"
#     (dropped "zero percent. Bas ... rival company ne 40 percent hike offer kiya hai").
# Shot 4 then flashed "NAHI SIR NOTICE" twice: the 1.3s hole blanked the chunk and the next word
# of the same chunk brought it straight back. Both shots must now contain 100% of their Romanized
# line, in order, with no repeated chunk.
# --------------------------------------------------------------------------------------------
MP2_SHOTS: list[dict] = [
    {
        "id": "shot_01", "scene_index": 1, "speaker": "narrator",
        "start_sec": 0.0, "end_sec": 5.47,
        "voiceover": "Salary negotiation ke beech Boss ne kaha Mujhe discount chahiye",
    },
    {
        "id": "shot_02", "scene_index": 2, "speaker": "boss",
        "start_sec": 5.47, "end_sec": 11.267,
        "voiceover": "Market slow hai Bunty Tumhe already zyada mil raha hai thoda kam mein adjust karo",
    },
    {
        # Shot 2 of the render (0:11-0:15): Whisper dropped the middle of the line.
        "id": "shot_03", "scene_index": 3, "speaker": "bunty",
        "start_sec": 11.267, "end_sec": 16.1,
        "voiceover": "Bilkul sir, company ki halat samajhta hoon. Ek rupaya bhi extra nahi chahiye.",
    },
    {
        "id": "shot_04", "scene_index": 4, "speaker": "boss",
        "start_sec": 16.1, "end_sec": 21.033,
        "voiceover": "Good boy! Mujhe pata tha tum loyal ho. Toh 5 percent hike final?",
    },
    {
        # Shot 4 of the render (0:21-0:27): only "Nahi sir ... notice period ki" was transcribed.
        "id": "shot_05", "scene_index": 5, "speaker": "bunty",
        "start_sec": 21.033, "end_sec": 28.4,
        "voiceover": (
            "Nahi sir, zero percent. Bas notice period ki date sign kar dijiye — "
            "rival company ne 40 percent hike offer kiya hai."
        ),
    },
]

# Verbatim Whisper tokens of those two shots (job words.json), including the dropped phrases.
MP2_WHISPER_WORDS: list[dict] = [
    *({"w": w, "s": 0.2 + i * 0.4, "e": 0.55 + i * 0.4, "scene_index": 1}
      for i, w in enumerate(["Salary", "negotiation", "ke", "beech", "Boss", "ne", "Bunty"])),
    *({"w": w, "s": 5.8 + i * 0.5, "e": 6.2 + i * 0.5, "scene_index": 2}
      for i, w in enumerate(["Market", "slow", "hai", "Bunty", "Tumhe", "already", "zyada"])),
    {"w": "Bilkul", "s": 11.4, "e": 12.4, "scene_index": 3},
    {"w": "sir,", "s": 12.4, "e": 12.78, "scene_index": 3},
    {"w": "company", "s": 12.78, "e": 13.18, "scene_index": 3},
    {"w": "ki", "s": 13.18, "e": 13.44, "scene_index": 3},
    {"w": "bhi", "s": 15.1, "e": 15.28, "scene_index": 3},
    {"w": "extra", "s": 15.28, "e": 15.52, "scene_index": 3},
    {"w": "nahi", "s": 15.52, "e": 15.7, "scene_index": 3},
    {"w": "chahiye.", "s": 15.7, "e": 16.1, "scene_index": 3},
    *({"w": w, "s": 16.4 + i * 0.5, "e": 16.8 + i * 0.5, "scene_index": 4}
      for i, w in enumerate(["Good", "boy!", "Mujhe", "pata", "tha", "tum", "loyal", "ho."])),
    {"w": "Nahi", "s": 21.18, "e": 22.3, "scene_index": 5},
    {"w": "sir", "s": 22.3, "e": 22.84, "scene_index": 5},
    {"w": "notice", "s": 24.14, "e": 24.54, "scene_index": 5},
    {"w": "period", "s": 24.54, "e": 24.88, "scene_index": 5},
    {"w": "ki", "s": 24.88, "e": 25.02, "scene_index": 5},
]

MP2_SHOT_INDICES = (2, 4)


def _mp2_blueprint(with_dialogue: bool = False) -> dict:
    shots = []
    for shot in MP2_SHOTS:
        entry = {k: v for k, v in shot.items() if k != "voiceover"}
        if with_dialogue:
            entry["dialogue"] = shot["voiceover"]
        shots.append(entry)
    return {
        "title": "Salary Negotiation Ke Beech Boss Ne Maanga Discount | Law 8",
        "fps": FPS,
        "total_frames": int(round((TOTAL_DUR + renderer.EPISODE_TAIL_SEC) * FPS)),
        "aspect": "9:16",
        "shots": shots,
    }


def _assert_full_line_no_repeat(exported: list[dict], shots: list[dict]) -> None:
    """The heart of MP2: every spoke word renders once, in order, inside its own shot."""
    for idx in MP2_SHOT_INDICES:
        shot = shots[idx]
        start, end = float(shot["start_sec"]), float(shot["end_sec"])
        expected = renderer._dialogue_tokens(shot, MP2_SHOTS[idx]["voiceover"])
        got = [str(w["w"]) for w in _words_of_shot(exported, idx)]

        assert got == expected, (
            f"shot {idx} ({start:.2f}s-{end:.2f}s) renders {got!r}, "
            f"expected its FULL Roman line {expected!r}"
        )
        assert len(expected) >= 10, "fixture shot must be a full sentence"

        # Strictly monotonic, non-overlapping: no word may be skipped back to or re-flashed.
        starts = [float(w["s"]) for w in _words_of_shot(exported, idx)]
        ends = [float(w["e"]) for w in _words_of_shot(exported, idx)]
        assert starts == sorted(starts), f"shot {idx} words are not monotonic: {starts}"
        for prev_end, cur_start in zip(ends, starts[1:]):
            assert cur_start >= prev_end - 0.001, f"shot {idx} words overlap: {prev_end} > {cur_start}"
        for word_s, word_e in zip(starts, ends):
            assert start - 0.01 <= word_s < end + 0.01, (idx, word_s)
            assert word_s < word_e, (idx, word_s, word_e)
        assert renderer._caption_hole_sec(_words_of_shot(exported, idx), start, end) <= MAX_GAP

        # "NAHI SIR NOTICE" twice: no run of words may render back-to-back twice.
        lowered = [w.lower() for w in got]
        for size in range(2, len(lowered) // 2 + 1):
            repeated = [
                lowered[i:i + size]
                for i in range(len(lowered) - 2 * size + 1)
                if lowered[i:i + size] == lowered[i + size:i + 2 * size]
            ]
            assert not repeated, f"shot {idx} repeats chunk {repeated[0]!r}"

    # And the exported track itself never carries the same word twice at the same moment.
    keys = [(str(w["w"]).lower(), round(float(w["s"]), 2)) for w in exported]
    assert len(keys) == len(set(keys)), "duplicate caption word at the same timestamp"


def test_shots_two_and_four_keep_100_percent_of_their_line():
    """`_sync_words_to_shots` restores the full Roman line for `dialogue`-less blueprints."""
    blueprint = _mp2_blueprint(with_dialogue=False)
    scene_texts = [shot["voiceover"] for shot in MP2_SHOTS]
    exported = renderer._sync_words_to_shots(blueprint, MP2_WHISPER_WORDS, scene_texts=scene_texts)
    _assert_full_line_no_repeat(exported, blueprint["shots"])


def test_props_rebuild_the_full_line_from_the_layer_script(tmp_path):
    """The production path: shots hold no `dialogue`, the Layer-01 script.json is on disk."""
    blueprint = _mp2_blueprint(with_dialogue=False)
    script = {
        "title": blueprint["title"],
        "scenes": [
            {"speaker": shot["speaker"], "voiceover": shot["voiceover"]}
            for shot in MP2_SHOTS
        ],
    }
    (tmp_path / "script.json").write_text(json.dumps(script, ensure_ascii=False), encoding="utf-8")

    renderer._write_props(
        blueprint, [dict(w) for w in MP2_WHISPER_WORDS], tmp_path, add_sfx=False, bgm=False
    )
    props = json.loads((tmp_path / "remotion_props.json").read_text(encoding="utf-8"))
    exported = props["words"]

    # The recovered Layer-01 line is now on the shot, so later re-syncs stay complete too.
    for idx in MP2_SHOT_INDICES:
        assert props["blueprint"]["shots"][idx]["dialogue"] == MP2_SHOTS[idx]["voiceover"]
    _assert_full_line_no_repeat(exported, props["blueprint"]["shots"])
