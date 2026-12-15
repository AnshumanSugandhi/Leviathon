"""Regression test for job *81a3db2a*: scene-to-Whisper alignment must never
starve shots due to repeated tokens (40% / percent / numbers) or Devanagari
Whisper transcripts jumping ahead.

Reproduces the 10-scene script where Shots 4-7 (0:20-0:40) previously:
  - crammed Shots 4-6's words into 0:20-0:25
  - left Shots 5-6 (0:26-0:34) empty (killing captions & lip-sync)
  - left Shot 7 (0:35-0:40) displaying only "8"

Run: $env:PYTHONUTF8="1"; python -m pytest backend/tests/test_alignment_regression.py -q
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.app.layers import voice


def _write_words(path: Path, words: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(words, indent=2), encoding="utf-8")


def _make_scenes() -> list[dict]:
    """10-scene script. Scenes 4-7 (0:20-0:40) carry repeated numeric tokens."""
    return [
        {"chapter": "HOOK", "speaker": "bunty", "voiceover": "Hello everyone", "expr": "curious", "emotion": "curious", "duration": 4.0},
        {"chapter": "SETUP", "speaker": "boss", "voiceover": "The report is ready", "expr": "smug", "emotion": "smug", "duration": 4.0},
        {"chapter": "BEAT", "speaker": "bunty", "voiceover": "Forty percent growth this quarter", "expr": "proud", "emotion": "proud", "duration": 5.0},
        {"chapter": "SCENE4", "speaker": "boss", "voiceover": "We hit 40 percent on the dot", "expr": "smug", "emotion": "smug", "duration": 5.0},
        {"chapter": "SCENE5", "speaker": "bunty", "voiceover": "The boss said numbers never lie", "expr": "curious", "emotion": "curious", "duration": 4.0},
        {"chapter": "SCENE6", "speaker": "boss", "voiceover": "Another 40 percent target for next year", "expr": "smug", "emotion": "smug", "duration": 5.0},
        {"chapter": "SCENE7", "speaker": "bunty", "voiceover": "I saw the number 8 on the dashboard", "expr": "proud", "emotion": "proud", "duration": 5.0},
        {"chapter": "SCENE8", "speaker": "coworker", "voiceover": "Great work team", "expr": "proud", "emotion": "proud", "duration": 4.0},
        {"chapter": "SCENE9", "speaker": "boss", "voiceover": "Lets keep this momentum", "expr": "smug", "emotion": "smug", "duration": 4.0},
        {"chapter": "OUTRO", "speaker": "narrator", "voiceover": "Thanks for watching", "expr": "determined", "emotion": "determined", "duration": 3.0},
    ]


def _make_whisper_words() -> list[dict]:
    """Whisper output with repeated "40"/"percent"/"8" tokens at their real positions.

    Scene 4 "40 percent" at ~20-22s, Scene 6 "40 percent" at ~30-32s,
    Scene 7 "8" at ~36s. With the buggy LCS matcher, scene 4's "40%" could
    match scene 6's whisper "40%", jumping ahead and starving scenes 5-6.
    """
    return [
        # Scene 1 (0.0-4.0)
        {"w": "Hello", "s": 0.10, "e": 0.5},
        {"w": "everyone", "s": 0.55, "e": 1.0},
        # Scene 2 (4.0-8.0)
        {"w": "The", "s": 4.10, "e": 4.4},
        {"w": "report", "s": 4.45, "e": 5.0},
        {"w": "is", "s": 5.05, "e": 5.3},
        {"w": "ready", "s": 5.35, "e": 5.8},
        # Scene 3 (8.0-13.0)
        {"w": "Forty", "s": 8.10, "e": 8.6},
        {"w": "percent", "s": 8.65, "e": 9.2},
        {"w": "growth", "s": 9.25, "e": 9.8},
        {"w": "this", "s": 9.85, "e": 10.2},
        {"w": "quarter", "s": 10.25, "e": 10.8},
        # Scene 4 (13.0-18.0): "We hit 40 percent on the dot"
        {"w": "We", "s": 13.10, "e": 13.4},
        {"w": "hit", "s": 13.45, "e": 13.8},
        {"w": "40", "s": 13.85, "e": 14.2},
        {"w": "percent", "s": 14.25, "e": 14.8},
        {"w": "on", "s": 14.85, "e": 15.2},
        {"w": "the", "s": 15.25, "e": 15.6},
        {"w": "dot", "s": 15.65, "e": 16.0},
        # Scene 5 (18.0-22.0): "The boss said numbers never lie"
        {"w": "The", "s": 18.10, "e": 18.4},
        {"w": "boss", "s": 18.45, "e": 18.9},
        {"w": "said", "s": 18.95, "e": 19.4},
        {"w": "numbers", "s": 19.45, "e": 20.1},
        {"w": "never", "s": 20.15, "e": 20.6},
        {"w": "lie", "s": 20.65, "e": 21.0},
        # Scene 6 (22.0-27.0): "Another 40 percent target for next year"
        {"w": "Another", "s": 22.10, "e": 22.7},
        {"w": "40", "s": 22.75, "e": 23.2},   # repeated "40" - must NOT jump scene 4 ahead
        {"w": "percent", "s": 23.25, "e": 23.9},
        {"w": "target", "s": 23.95, "e": 24.5},
        {"w": "for", "s": 24.55, "e": 24.9},
        {"w": "next", "s": 24.95, "e": 25.4},
        {"w": "year", "s": 25.45, "e": 26.0},
        # Scene 7 (27.0-32.0): "I saw the number 8 on the dashboard"
        {"w": "I", "s": 27.10, "e": 27.4},
        {"w": "saw", "s": 27.45, "e": 27.9},
        {"w": "the", "s": 27.95, "e": 28.3},
        {"w": "number", "s": 28.35, "e": 28.9},
        {"w": "8", "s": 28.95, "e": 29.3},    # single-digit token - must NOT swallow the scene
        {"w": "on", "s": 29.35, "e": 29.7},
        {"w": "the", "s": 29.75, "e": 30.1},
        {"w": "dashboard", "s": 30.15, "e": 31.0},
        # Scene 8 (32.0-36.0)
        {"w": "Great", "s": 32.10, "e": 32.6},
        {"w": "work", "s": 32.65, "e": 33.1},
        {"w": "team", "s": 33.15, "e": 33.6},
        # Scene 9 (36.0-40.0)
        {"w": "Lets", "s": 36.10, "e": 36.5},
        {"w": "keep", "s": 36.55, "e": 37.0},
        {"w": "this", "s": 37.05, "e": 37.5},
        {"w": "momentum", "s": 37.55, "e": 38.4},
        # Scene 10 (40.0-43.0)
        {"w": "Thanks", "s": 40.10, "e": 40.6},
        {"w": "for", "s": 40.65, "e": 41.0},
        {"w": "watching", "s": 41.05, "e": 42.0},
    ]


def _alignment_dry_check(scenes, whisper_words, total_dur):
    """Run _map_whisper_words_to_scenes and return (voiceovers, tagged_words)."""
    audio_path = Path("nonexistent.wav")  # _silence_midpoints catches ffmpeg errors gracefully
    return voice._map_whisper_words_to_scenes(whisper_words, scenes, audio_path, total_dur)


def test_alignment_no_starved_shots_regression():
    """Every shot 0-9 receives aligned words inside its [start_s, end_s] window."""
    scenes = _make_scenes()
    whisper_words = _make_whisper_words()
    total_dur = 43.0

    voiceovers, tagged_words = _alignment_dry_check(scenes, whisper_words, total_dur)

    # Exactly one voiceover per scene.
    assert len(voiceovers) == len(scenes), f"expected {len(scenes)} voiceovers, got {len(voiceovers)}"

    # Build per-shot [start_s, end_s] windows.
    windows = [(float(v["start_s"]), float(v["end_s"])) for v in voiceovers]

    # Windows must be contiguous and ordered.
    assert windows[0][0] == 0.0, f"shot 0 must start at 0, got {windows[0][0]}"
    for prev, cur in zip(windows, windows[1:]):
        assert cur[0] >= prev[1] - 0.01, f"windows not ordered/contiguous: {prev} -> {cur}"

    # Group tagged words by scene.
    words_by_scene: dict[int, list[dict]] = {}
    for w in tagged_words:
        si = int(w.get("scene_index", 0)) - 1
        words_by_scene.setdefault(si, []).append(w)

    # Zero starved shots: every spoken shot must receive at least one word.
    for idx, sc in enumerate(scenes):
        if not str(sc.get("voiceover") or "").strip():
            continue
        ws = words_by_scene.get(idx, [])
        assert len(ws) > 0, f"Shot {idx} ('{sc['voiceover'][:40]}') is STARVED - no words assigned"

    # Monotonicity: every word in scene N must start before every word in scene N+1.
    all_scene_words = sorted(
        [(float(w["s"]), si) for si, wlist in words_by_scene.items() for w in wlist]
    )
    last_s = -1.0
    last_si = -1
    for s, si in all_scene_words:
        if si == last_si:
            assert s >= last_s - 0.01, f"non-monotonic within scene {si}"
        else:
            assert s >= last_s - 0.01, f"scene {si} starts before scene {last_si} ended (jump ahead)"
        last_s = s
        last_si = si

    # Each word must fall inside its scene's [start_s, end_s] window (with small tolerance).
    for idx, (start_s, end_s) in enumerate(windows):
        for w in words_by_scene.get(idx, []):
            ws = float(w["s"])
            we = float(w["e"])
            assert ws >= start_s - 0.05, f"Scene {idx} word {w['w']!r} starts {ws:.2f}s before window {start_s:.2f}s"
            assert we <= end_s + 0.05, f"Scene {idx} word {w['w']!r} ends {we:.2f}s after window {end_s:.2f}s"

    # Specific: Shot 7 (index 6) must show more than just "8" - it must have its full dialogue.
    scene7_words = words_by_scene.get(6, [])
    scene7_texts = [w["w"] for w in scene7_words]
    assert len(scene7_words) > 1, f"Shot 7 collapsed to {len(scene7_words)} word(s): {scene7_texts}"
    assert "8" in scene7_texts or any("8" in w.get("w", "") for w in scene7_words), scene7_texts

    # Specific: Shot 4 (index 3) and Shot 6 (index 5) both contain "40"/"percent" but
    # neither steals the other's tokens. Scene 6 must keep its own "40" + "percent".
    scene6_words = words_by_scene.get(5, [])
    scene6_texts = [w["w"] for w in scene6_words]
    assert "40" in scene6_texts, f"Shot 6 lost its '40' token: {scene6_texts}"
    assert "percent" in scene6_texts, f"Shot 6 lost its 'percent' token: {scene6_texts}"

    print(f"[regression] {len(scenes)} scenes, {len(tagged_words)} words, zero starved shots")


def test_alignment_devanagari_whisper_no_cross_scene_leak():
    """Devanagari Whisper tokens must not match Roman script tokens across scenes,
    which would otherwise cause the matcher to jump ahead."""
    scenes = [
        {"chapter": "S1", "speaker": "bunty", "voiceover": "Hello there friend", "expr": "neutral", "emotion": "neutral", "duration": 3.0},
        {"chapter": "S2", "speaker": "boss", "voiceover": "The meeting starts now", "expr": "neutral", "emotion": "neutral", "duration": 3.0},
    ]
    # Whisper returns Devanagari for scene 1, then Roman words for scene 2.
    # The Devanagari tokens won't match Roman script, so scene 1 falls back to
    # proportional estimate and scene 2 keeps its real Whisper words.
    whisper_words = [
        {"w": "नमस्ते", "s": 0.1, "e": 0.8},      # Devanagari - won't match "Hello"
        {"w": "दोस्त", "s": 0.9, "e": 1.5},        # Devanagari - won't match "there"
        {"w": "The", "s": 3.1, "e": 3.5},          # Scene 2
        {"w": "meeting", "s": 3.55, "e": 4.1},
        {"w": "starts", "s": 4.15, "e": 4.6},
        {"w": "now", "s": 4.65, "e": 5.0},
    ]
    audio_path = Path("nonexistent.wav")
    voiceovers, tagged_words = voice._map_whisper_words_to_scenes(whisper_words, scenes, audio_path, 6.0)

    words_by_scene: dict[int, list[dict]] = {}
    for w in tagged_words:
        si = int(w.get("scene_index", 0)) - 1
        words_by_scene.setdefault(si, []).append(w)

    # Scene 2 (index 1) must keep its real Whisper words, not be starved.
    assert len(words_by_scene.get(1, [])) >= 2, f"Scene 2 starved by Devanagari leak: {words_by_scene.get(1)}"
    # Scene 1 must NOT contain scene 2's words.
    scene1_texts = [w["w"] for w in words_by_scene.get(0, [])]
    assert "The" not in scene1_texts, f"Scene 1 leaked scene 2's word: {scene1_texts}"

    # Monotonicity across scenes.
    s1_last = max((float(w["e"]) for w in words_by_scene.get(0, [])), default=0.0)
    s2_first = min((float(w["s"]) for w in words_by_scene.get(1, [])), default=999.0)
    assert s2_first >= s1_last - 0.01, f"Scene 2 ({s2_first}) jumps ahead of scene 1 ({s1_last})"

