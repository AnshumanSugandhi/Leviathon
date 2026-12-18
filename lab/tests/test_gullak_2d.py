"""Tests for the Gullak 2D style pack, director, and morning batch deliverables.

Covers:
- style spec + style bible contracts (both variants + 16:9 & 9:16)
- reference keyframe artifacts
- director.py timing, cast, camera, expression, TopCard, parallax, validation
- 9:16 vs 16:9 overlay config adjustment
- CLI generation + validation exit codes
- pilot blueprint + morning batch markdown presence
"""
from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from lab.engines.gullak_2d import director as gd

REPO_ROOT = Path(__file__).resolve().parents[2]
SPEC_PATH = REPO_ROOT / "lab" / "style_bibles" / "gullak_2d_spec.json"
BIBLE_PATH = REPO_ROOT / "lab" / "style_bibles" / "gullak_2d_style_bible.md"
FRAMES_DIR = REPO_ROOT / "lab" / "references" / "gullak_frames"
ENGINE_DIR = REPO_ROOT / "lab" / "engines" / "gullak_2d"
MORNING_DIR = REPO_ROOT / "lab" / "morning_batch"
DIRECTOR_PATH = ENGINE_DIR / "director.py"


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------


def sample_script() -> dict:
    return {
        "episode_id": "test-ep-01",
        "title": "Test Law: The Quiet Move",
        "channel": "chupchaap",
        "meta": {"hook_type": "counter_intuitive"},
        "beats": [
            {
                "speaker": "narrator",
                "text": "Meeting mein jo sabse pehle bolta hai, wohi apna leverage kho deta hai.",
                "visual": "Kabir stands by the office glass wall with a lamp on the desk.",
            },
            {
                "speaker": "narrator",
                "text": "Log tab react nahi karte, seedha attack karte hain.",
                "visual": "Stack of files on the conference table in evening light.",
            },
            {
                "speaker": "narrator",
                "text": "Har room mein ek hidden hierarchy hoti hai.",
                "visual": "Kabir looks across the office meeting desk.",
            },
            {
                "speaker": "narrator",
                "text": "Jo sunta hai, woh poori game padh leta hai.",
                "visual": "Kabir narrows his eyes calmly in the lamp light.",
            },
            {
                "speaker": "narrator",
                "text": "Jab confusion badhta hai, tab final verdict aapki line ban jaati hai.",
                "visual": "Meeting room clock ticks slowly while Kabir waits.",
            },
            {
                "speaker": "narrator",
                "text": "Darwaza achanak khul gaya, aur andhera saaya peeche khada dikha.",
                "visual": "Office door opens slowly in the dark corridor.",
            },
            {
                "speaker": "narrator",
                "text": "Kam bolna kamzori nahi hai, sahi waqt pe bolna hi leverage hai.",
                "visual": "Kabir nods with a quiet smile beside the warm lamp.",
            },
            {
                "speaker": "narrator",
                "text": "Pehle suno, phir jeeto — Law 9 ke liye follow karo chupchaap!",
                "visual": "Kabir taps the desk once and holds the frame.",
            },
        ],
        "top_card_receipts": [
            {"beat_index": 0, "text": "Sabse pehle bolta hai"},
            {"beat_index": 2, "text": "Hidden hierarchy hoti hai"},
        ],
    }


def synth_words(script: dict, step: float = 0.3) -> list[dict]:
    words: list[dict] = []
    cursor = 0.0
    for beat in script["beats"]:
        for token in beat["text"].split():
            clean = gd._strip_outer_punct(token)
            if not clean:
                continue
            words.append({"w": clean, "s": round(cursor, 3), "e": round(cursor + step * 0.82, 3)})
            cursor += step
    return words


@pytest.fixture(scope="module")
def spec() -> dict:
    return gd.load_spec()


@pytest.fixture(scope="module")
def base_film_blueprint() -> dict:
    return gd.build_blueprint(sample_script(), variant="chupchaap_2d_film", aspect="9:16")


# ---------------------------------------------------------------------------
# Spec / style bible / reference artifact contracts
# ---------------------------------------------------------------------------


def test_spec_has_required_sections_and_variants(spec):
    for key in (
        "variants",
        "shot_pacing_curves",
        "camera_motion_presets",
        "parallax_depths",
        "overlay_rules",
        "expression_rig",
        "sets",
    ):
        assert key in spec, f"missing spec section {key}"
    assert set(spec["variants"]) == {"deadlock_gullak_horror", "chupchaap_2d_film"}
    assert spec["variants"]["deadlock_gullak_horror"]["allowed_aspects"] == ["9:16"]
    assert set(spec["variants"]["chupchaap_2d_film"]["allowed_aspects"]) == {"9:16", "16:9"}
    for variant in spec["variants"].values():
        assert variant["palette"]["ink"].startswith("#")
        assert variant["typography"]["caption_font"]
        assert variant["caption_config"]["wordsPerLine"] <= 4
        assert variant["top_card_config"]["maxWords"] <= 6
        assert "lighting" in variant and "lighting" in variant


def test_spec_has_all_camera_presets_expressions_and_parallax_ladder(spec):
    assert set(spec["camera_motion_presets"]) == {
        "slow_dread_push",
        "parallax_pan",
        "whip_cut",
        "handheld_tension",
        "establishing_hold",
    }
    assert set(spec["expression_rig"]) == {
        "calm",
        "smug",
        "stern",
        "composed",
        "shocked",
        "dread",
        "angry",
        "warm",
        "whisper",
    }
    planes = spec["parallax_depths"]["planes"]
    ladder = spec["parallax_depths"]["depth_ladder"]
    depths = [planes[p]["depth"] for p in ladder if p != "overlay"]
    assert depths == sorted(depths)
    assert len(set(depths)) == len(depths)
    assert planes["sky"]["depth"] == pytest.approx(0.06)
    assert planes["foreground_frame"]["depth"] == pytest.approx(0.88)
    assert planes["overlay"]["depth"] == 0.0


def test_style_bible_documents_both_variants_and_aspects():
    text = BIBLE_PATH.read_text(encoding="utf-8")
    for needle in (
        "deadlock_gullak_horror",
        "chupchaap_2d_film",
        "9:16",
        "16:9",
        "slow_dread_push",
        "parallax_pan",
        "whip_cut",
        "handheld_tension",
        "establishing_hold",
        "TopCard",
    ):
        assert needle in text, f"style bible missing {needle}"


def test_reference_keyframes_and_analysis_manifest_exist():
    frames = sorted(FRAMES_DIR.glob("kf_*.png"))
    assert len(frames) == 16
    assert all(f.stat().st_size > 10_000 for f in frames)
    manifest = json.loads((FRAMES_DIR / "keyframes_manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["keyframes"]) == 16
    analysis = json.loads((FRAMES_DIR / "reference_analysis.json").read_text(encoding="utf-8"))
    assert analysis["clip_count"] == 4
    assert (FRAMES_DIR / "keyframes_contact_sheet.png").is_file()
    for clip in analysis["clips"]:
        assert clip["width"] == 720 and clip["height"] == 1280
        assert clip["duration_s"] > 60
        assert "scene_cuts_t35" in clip


# ---------------------------------------------------------------------------
# Engine prototype structural checks (pure 2D, no Three.js)
# ---------------------------------------------------------------------------


def test_engine_source_files_are_pure_2d_and_decoupled():
    required = [
        "src/types.ts",
        "src/spec.ts",
        "src/Stage.tsx",
        "src/CharacterRig.tsx",
        "src/CameraRig.tsx",
        "src/Overlays.tsx",
        "src/ShotDirectorStrip.tsx",
        "src/Gullak2DShort.tsx",
        "src/Root.tsx",
        "src/index.ts",
        "package.json",
        "tsconfig.json",
    ]
    for rel in required:
        assert (ENGINE_DIR / rel).is_file(), f"missing engine file {rel}"
    all_src = "\n".join(
        p.read_text(encoding="utf-8") for p in (ENGINE_DIR / "src").glob("*.ts*")
    )
    assert "from \"three\"" not in all_src
    assert "@react-three" not in all_src
    assert "WebGL" not in all_src
    overlays = (ENGINE_DIR / "src" / "Overlays").with_suffix(".tsx").read_text(encoding="utf-8")
    for symbol in ("TopCard", "Captions", "FxLayer", "OverlayStack", "topCardConfig", "captionConfig", "fxConfig"):
        assert symbol in overlays
    rig = (ENGINE_DIR / "src" / "CharacterRig.tsx").read_text(encoding="utf-8")
    for expr in ("calm", "smug", "stern", "composed", "shocked", "dread", "angry", "warm", "whisper"):
        assert expr in (ENGINE_DIR / "src" / "spec.ts").read_text(encoding="utf-8")
    assert "Math.random" not in rig


# ---------------------------------------------------------------------------
# Director builder behavior
# ---------------------------------------------------------------------------


def test_build_film_9x16_blueprint_is_valid_and_deterministic(spec):
    script = sample_script()
    bp1 = gd.build_blueprint(script, variant="chupchaap_2d_film", aspect="9:16", spec=spec)
    bp2 = gd.build_blueprint(copy.deepcopy(script), variant="chupchaap_2d_film", aspect="9:16", spec=spec)
    assert bp1 == bp2
    assert gd.validate_blueprint(bp1, spec) == []
    assert bp1["schema_version"] == "gullak_2d/v1"
    assert bp1["engine"] == "gullak_2d"
    assert bp1["variant"] == "chupchaap_2d_film"
    assert bp1["aspect"] == "9:16"
    assert bp1["width"] == 1080 and bp1["height"] == 1920
    assert bp1["fps"] == 30
    assert len(bp1["shots"]) == 8
    assert bp1["shots"][0]["a"] == 0
    assert bp1["shots"][-1]["b"] == bp1["total_frames"]
    assert bp1["duration_sec"] == pytest.approx(bp1["total_frames"] / bp1["fps"], abs=1e-3)
    # 48-56s target envelope for chupchaap_2d_film.
    assert 47.5 <= bp1["duration_sec"] <= 56.5
    # JSON serializable.
    roundtrip = json.loads(json.dumps(bp1))
    assert roundtrip == bp1
    assert bp1["meta"]["validation"]["valid"] is True


def test_film_16x9_blueprint_adjusts_dimensions_and_overlay_safe_zones(spec):
    bp = gd.build_blueprint(sample_script(), variant="chupchaap_2d_film", aspect="16:9", spec=spec)
    assert gd.validate_blueprint(bp, spec) == []
    assert bp["width"] == 1920 and bp["height"] == 1080
    assert bp["topCardConfig"]["topPct"] == 7
    assert bp["captionConfig"]["bottomPct"] == 12
    assert bp["topCardConfig"]["fontSize"] == 46
    assert bp["captionConfig"]["fontSize"] == 46

    bp916 = gd.build_blueprint(sample_script(), variant="chupchaap_2d_film", aspect="9:16", spec=spec)
    assert bp916["topCardConfig"]["topPct"] == 8
    assert bp916["captionConfig"]["bottomPct"] == 18


def test_deadlock_variant_only_allows_9x16_and_has_horror_defaults(spec):
    bp = gd.build_blueprint(sample_script(), variant="deadlock_gullak_horror", aspect="9:16", spec=spec)
    assert gd.validate_blueprint(bp, spec) == []
    assert bp["variant"] == "deadlock_gullak_horror"
    assert bp["channel"] == "deadlock"
    assert all(s["set_id"] in gd._sets_for_variant(spec, "deadlock_gullak_horror") for s in bp["shots"])
    assert bp["fxConfig"]["flashOnCuts"] is True
    assert bp["fxConfig"]["impactShake"] is True
    assert bp["fxConfig"]["zoomPunch"] is True
    assert bp["fxConfig"]["fog"] is True
    assert bp["topCardConfig"]["variant"] == "horror"
    with pytest.raises(ValueError, match="16:9"):
        gd.build_blueprint(sample_script(), variant="deadlock_gullak_horror", aspect="16:9", spec=spec)


def test_variant_auto_detection_from_channel_and_style(spec):
    script = sample_script()
    script["channel"] = "deadlock"
    script["episode_id"] = "deadlock_pilot_01"
    bp = gd.build_blueprint(script, spec=spec)
    assert bp["variant"] == "deadlock_gullak_horror"
    script2 = sample_script()
    script2["style"] = "chupchaap_2d_film"
    bp2 = gd.build_blueprint(script2, spec=spec)
    assert bp2["variant"] == "chupchaap_2d_film"


def test_input_words_drive_shot_timing_and_caption_timings(spec):
    script = sample_script()
    words = synth_words(script, step=0.25)
    bp = gd.build_blueprint(script, words, variant="chupchaap_2d_film", aspect="9:16", spec=spec)
    assert gd.validate_blueprint(bp, spec) == []
    assert len(bp["words"]) == len(words)
    assert bp["meta"]["pacing"]["timing_source"] == "words.json"
    assert bp["duration_sec"] >= words[-1]["e"] - 1e-6
    assert abs(bp["duration_sec"] - words[-1]["e"]) <= 0.05
    triggers = [s["trigger_word_index"] for s in bp["shots"]]
    assert triggers == sorted(triggers)
    assert triggers[0] == 0
    assert [w["s"] for w in bp["words"]] == sorted(w["s"] for w in bp["words"])
    # Every word should carry a valid shot_index.
    assert all(0 <= w["shot_index"] < len(bp["shots"]) for w in bp["words"])
    # The script's door/shadow beat should use the shocked/dread expression.
    door_shot = next(s for s in bp["shots"] if "Darwaza" in s["beat_text"])
    exprs = [e["expression"] for e in door_shot["expression_sequence"]]
    assert "shocked" in exprs or "dread" in exprs


def test_top_card_rules_spoken_only_max_six_words_no_jargon(spec):
    script = sample_script()
    # Invalid receipt (contains non-spoken 3D jargon) must be replaced with spoken text.
    script["top_card_receipts"] = [
        {"beat_index": 0, "text": "Sabse pehle bolta hai"},
        {"beat_index": 2, "text": "3D render engine blueprint"},
    ]
    bp = gd.build_blueprint(script, variant="chupchaap_2d_film", aspect="9:16", spec=spec)
    shot0 = bp["shots"][0]
    assert shot0["top_card"]["text"] == "Sabse pehle bolta hai"
    for shot in bp["shots"]:
        card = shot["top_card"]
        if not card:
            continue
        words = card["text"].split()
        assert 1 <= len(words) <= 6
        assert not gd.FORBIDDEN_TOP_CARD_RE.search(card["text"])
        spoken = gd._spoken_tokens(shot["beat_text"])
        assert all(gd._norm_token(w) in spoken for w in words), (card, shot["beat_text"])
    # Auto receipts only appear on scheduled beats / valid receipt beats.
    assert bp["shots"][0]["top_card"] is not None
    assert bp["shots"][1]["top_card"] is None
    assert bp["shots"][7]["top_card"] is not None


def test_explicit_expression_and_sequence_overrides(spec):
    script = sample_script()
    script["beats"][1]["expression"] = "smug"
    script["beats"][1]["expression_end"] = "angry"
    script["beats"][3]["expression_sequence"] = [
        {"at_pct": 0.6, "expression": "whisper"},
        {"at_pct": 0.1, "expression": "calm"},
    ]
    bp = gd.build_blueprint(script, variant="chupchaap_2d_film", aspect="9:16", spec=spec)
    assert gd.validate_blueprint(bp, spec) == []
    seq1 = bp["shots"][1]["expression_sequence"]
    assert seq1[0] == {"at_pct": 0.0, "expression": "smug"}
    assert {"at_pct": 0.55, "expression": "angry"} in seq1
    seq3 = bp["shots"][3]["expression_sequence"]
    assert seq3 == [
        {"at_pct": 0.0, "expression": "calm"},
        {"at_pct": 0.6, "expression": "whisper"},
    ]
    # Primary actor expression matches start of expression_sequence.
    for shot in bp["shots"]:
        assert shot["actors"][0]["expression"] == shot["expression_sequence"][0]["expression"]


def test_camera_sequence_uses_valid_presets_and_first_last_rules(spec):
    bp = gd.build_blueprint(sample_script(), variant="deadlock_gullak_horror", aspect="9:16", spec=spec)
    valid = set(spec["camera_motion_presets"])
    presets = [s["camera_preset"] for s in bp["shots"]]
    assert all(p in valid for p in presets)
    assert presets[0] == spec["variants"]["deadlock_gullak_horror"]["open_camera"]
    assert presets[-1] == spec["variants"]["deadlock_gullak_horror"]["cta_camera"]
    assert all(s["camera"]["preset"] == s["camera_preset"] for s in bp["shots"])
    assert bp["meta"]["camera_sequence"] == presets


def test_layers_follow_parallax_ladder_and_monotonic_depths(spec):
    bp = gd.build_blueprint(sample_script(), variant="chupchaap_2d_film", aspect="9:16", spec=spec)
    planes = spec["parallax_depths"]["planes"]
    for shot in bp["shots"]:
        depths = [layer["parallax_depth"] for layer in shot["layers"]]
        assert depths == sorted(depths)
        assert len(set(depths)) == len(depths)
        for layer in shot["layers"]:
            assert layer["parallax_depth"] == pytest.approx(planes[layer["plane"]]["depth"])
            assert layer["asset"].startswith(f"proc:{layer['plane']}:")
        assert [l["plane"] for l in shot["layers"]] == [
            "sky",
            "far_backdrop",
            "mid_architecture",
            "set_floor",
            "foreground_frame",
        ]


def test_cast_aliases_and_custom_cast_normalization(spec):
    script = sample_script()
    script["cast"] = [
        {"id": "kabir", "name": "Kabir", "role": "narrator", "outfit_color": "#112233"},
        {"id": "boss", "name": "Boss", "role": "supporting", "outfit_style": "shirt"},
    ]
    script["beats"][1]["speaker"] = "narrator"
    script["beats"][2]["speaker"] = "Boss"
    bp = gd.build_blueprint(script, variant="chupchaap_2d_film", aspect="9:16", spec=spec)
    assert gd.validate_blueprint(bp, spec) == []
    cast_by_id = {c["id"]: c for c in bp["cast"]}
    assert set(cast_by_id) == {"kabir", "boss"}
    assert cast_by_id["kabir"]["outfit_color"] == "#112233"
    assert cast_by_id["kabir"]["role"] == "narrator"
    assert bp["shots"][0]["actors"][0]["cast_id"] == "kabir"
    assert bp["shots"][2]["actors"][0]["cast_id"] == "boss"


def test_validation_catches_broken_blueprints(base_film_blueprint, spec):
    bp = copy.deepcopy(base_film_blueprint)

    # 1) non-contiguous shots
    bad = copy.deepcopy(bp)
    bad["shots"][1]["a"] = bad["shots"][0]["a"]
    assert any("contiguous" in e for e in gd.validate_blueprint(bad, spec))

    # 2) unknown expression
    bad = copy.deepcopy(bp)
    bad["shots"][0]["actors"][0]["expression"] = "confused"
    assert any("expression" in e for e in gd.validate_blueprint(bad, spec))

    # 3) TopCard too many words
    bad = copy.deepcopy(bp)
    bad["shots"][0]["top_card"] = {"text": "one two three four five six seven", "variant": "law"}
    assert any("max is" in e for e in gd.validate_blueprint(bad, spec))

    # 4) TopCard jargon
    bad = copy.deepcopy(bp)
    bad["shots"][0]["top_card"] = {"text": "3D render", "variant": "law"}
    assert any("forbidden" in e for e in gd.validate_blueprint(bad, spec))

    # 5) TopCard non-spoken word
    bad = copy.deepcopy(bp)
    bad["shots"][0]["top_card"] = {"text": "Banana rocket", "variant": "law"}
    assert any("spoken words only" in e for e in gd.validate_blueprint(bad, spec))

    # 6) deadlock 16:9
    bad = copy.deepcopy(bp)
    bad["variant"] = "deadlock_gullak_horror"
    bad["aspect"] = "16:9"
    bad["width"], bad["height"] = 1920, 1080
    bad["shots"][0]["set_id"] = "deserted_classroom_night"
    assert any("not allowed for variant" in e for e in gd.validate_blueprint(bad, spec))

    # 7) non-monotonic parallax depth
    bad = copy.deepcopy(bp)
    bad["shots"][0]["layers"][1]["parallax_depth"] = 0.01
    assert any("depth must increase" in e for e in gd.validate_blueprint(bad, spec))

    # 8) bad word timing
    bad = copy.deepcopy(bp)
    bad["words"][0]["e"] = -1.0
    assert any("e must be >= s" in e for e in gd.validate_blueprint(bad, spec))

    # 9) missing caption config
    bad = copy.deepcopy(bp)
    bad["captionConfig"]["wordsPerLine"] = 9
    assert any("wordsPerLine" in e for e in gd.validate_blueprint(bad, spec))

    # 10) bad variant
    bad = copy.deepcopy(bp)
    bad["variant"] = "not_a_variant"
    assert any("variant" in e for e in gd.validate_blueprint(bad, spec))


def test_validation_rejects_non_dict_and_bad_shot_bounds(spec):
    assert gd.validate_blueprint([], spec)
    bp = gd.build_blueprint(sample_script(), variant="chupchaap_2d_film", aspect="9:16", spec=spec)
    bad = copy.deepcopy(bp)
    bad["shots"][0]["b"] = 0
    assert any("b > a" in e for e in gd.validate_blueprint(bad, spec))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def test_cli_generates_and_validates_blueprint(tmp_path):
    script_path = tmp_path / "script.json"
    out_path = tmp_path / "blueprint.json"
    script_path.write_text(json.dumps(sample_script()), encoding="utf-8")
    env = dict(os.environ, PYTHONUTF8="1")

    proc = subprocess.run(
        [
            sys.executable,
            str(DIRECTOR_PATH),
            "--script",
            str(script_path),
            "--out",
            str(out_path),
            "--variant",
            "chupchaap_2d_film",
            "--aspect",
            "9:16",
        ],
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 0, proc.stderr
    assert out_path.is_file()
    bp = json.loads(out_path.read_text(encoding="utf-8"))
    assert gd.validate_blueprint(bp) == []

    ok = subprocess.run(
        [sys.executable, str(DIRECTOR_PATH), "--validate", str(out_path)],
        capture_output=True,
        text=True,
        env=env,
    )
    assert ok.returncode == 0, ok.stderr
    assert json.loads(ok.stdout)["valid"] is True

    bad_path = tmp_path / "bad.json"
    bad = copy.deepcopy(bp)
    bad["shots"][0]["top_card"] = {"text": "seven words is too many words now", "variant": "law"}
    bad_path.write_text(json.dumps(bad), encoding="utf-8")
    fail = subprocess.run(
        [sys.executable, str(DIRECTOR_PATH), "--validate", str(bad_path)],
        capture_output=True,
        text=True,
        env=env,
    )
    assert fail.returncode == 1


def test_cli_help_and_show_spec():
    env = dict(os.environ, PYTHONUTF8="1")
    help_proc = subprocess.run(
        [sys.executable, str(DIRECTOR_PATH), "--help"], capture_output=True, text=True, env=env
    )
    assert help_proc.returncode == 0
    assert "--validate" in help_proc.stdout
    spec_proc = subprocess.run(
        [sys.executable, str(DIRECTOR_PATH), "--show-spec"], capture_output=True, text=True, env=env
    )
    assert spec_proc.returncode == 0
    summary = json.loads(spec_proc.stdout)
    assert "deadlock_gullak_horror" in summary["variants"]


# ---------------------------------------------------------------------------
# Morning batch deliverables
# ---------------------------------------------------------------------------


def test_deadlock_pilot_blueprint_is_valid_and_complete():
    bp_path = MORNING_DIR / "deadlock_gullak_pilot_01_blueprint.json"
    md_path = MORNING_DIR / "deadlock_gullak_pilot_01.md"
    assert bp_path.is_file()
    assert md_path.is_file()
    bp = json.loads(bp_path.read_text(encoding="utf-8"))
    spec = gd.load_spec()
    assert gd.validate_blueprint(bp, spec) == []
    assert bp["variant"] == "deadlock_gullak_horror"
    assert bp["aspect"] == "9:16"
    assert bp["width"] == 1080 and bp["height"] == 1920
    assert len(bp["shots"]) == 8
    assert 47.0 <= bp["duration_sec"] <= 58.5
    md = md_path.read_text(encoding="utf-8")
    for needle in ("Kabir:", "deadlock_gullak_horror", "ShotDirectorStrip", "follow karo"):
        assert needle in md
    assert md.count("Kabir:") == 8


def test_chupchaap_batch_days_9_to_11_has_three_complete_days():
    md_path = MORNING_DIR / "chupchaap_batch_days_9_to_11.md"
    assert md_path.is_file()
    md = md_path.read_text(encoding="utf-8")
    for needle in ("Day 9", "Day 10", "Day 11", "Law #9", "Law #10", "Law #11", "ShotDirectorStrip"):
        assert needle in md, f"batch doc missing {needle}"
    # 3 days x 8 spoken Kabir lines each.
    assert md.count("Kabir:") == 24
    # Devanagari TTS lines present (at least 3 x 8 lines) + CTA.
    devanagari_lines = [ln for ln in md.splitlines() if any("\u0900" <= ch <= "\u097f" for ch in ln)]
    assert len(devanagari_lines) >= 24
    assert "follow karo" in md
    # Every day should have a fenced Devanagari Google AI Studio TTS block.
    assert md.count("```text") >= 3
