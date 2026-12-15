"""Sprint 4: Director v3 & 6-Beat Narrative Engine.

Covers:
1. infer_beat_roles on a 10-scene salary negotiation / Law 8 script.
2. enrich_cinematography emitting valid camera_move, ui_card (email + law),
   hero_prop (document_slab / cash_tube), and stage_config (metaphor_void on Law beat).
3. Density caps: max 3 ui_card and max 3 hero_prop per episode.
4. Full round-trip passing validate_blueprint with zero errors.

Run from the repo root:
    $env:PYTHONUTF8="1"; python -m pytest backend/tests/test_sprint4_director_v3.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.engines.remotion_3d.director import enrich_cinematography
from backend.app.engines.remotion_3d.schema import validate_blueprint
from backend.app.layers.story import infer_beat_roles


CAST: list[dict[str, Any]] = [
    {
        "id": "bunty",
        "name": "Bunty",
        "role": "protagonist",
        "outfit_style": "tshirt",
        "outfit_color": "#E05A36",
        "accent_color": "#FACC15",
        "hair_style": "messy",
        "hair_color": "#2b2229",
        "hat": "curly",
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
        "hat": "bald",
        "accessories": ["tie"],
        "scale": 1.06,
    },
    {
        "id": "coworker",
        "name": "Coworker",
        "role": "coworker",
        "outfit_style": "shirt",
        "outfit_color": "#2E8B57",
        "accent_color": "#F8FAFC",
        "hair_style": "short",
        "hair_color": "#4a3228",
        "hat": "short",
        "accessories": ["lanyard"],
        "scale": 0.98,
    },
    {
        "id": "narrator",
        "name": "Rahul",
        "role": "storyteller",
        "outfit_style": "coat",
        "outfit_color": "#D97706",
        "accent_color": "#F8FAFC",
        "hair_style": "short",
        "hair_color": "#1c1917",
        "hat": "short",
        "accessories": ["glasses"],
        "scale": 1.0,
    },
]


def _shot(
    idx: int,
    beat_role: str = "sparring",
    voiceover: str = "dialogue here",
    chapter: str = "BEAT",
    set_id: str = "office_interior",
    speaker: str = "bunty",
) -> dict[str, Any]:
    return {
        "id": f"shot_{idx + 1:02d}",
        "start_sec": float(idx * 5),
        "end_sec": float((idx + 1) * 5),
        "set_id": set_id,
        "light": "day",
        "camera_preset": "medium_two_shot",
        "actors": [
            {
                "cast_id": speaker,
                "anchor": "bunty_desk",
                "expression": "neutral",
                "action": "talk",
                "facing": "camera",
            }
        ],
        "sfx": [],
        "beat_note": chapter,
        "chapter": chapter,
        "voiceover": voiceover,
    }


def _bp(shots: list[dict[str, Any]], total_duration: float = 50.0) -> dict[str, Any]:
    return {
        "title": "Sprint 4 Test",
        "set_id": "office_interior",
        "cast": CAST,
        "shots": shots,
    }


# ------------------------------------------------------------------
# 1. infer_beat_roles on a 10-scene script
# ------------------------------------------------------------------

SCENES_10: list[dict[str, Any]] = [
    {"chapter": "Monday Screen-Share Blunder", "voiceover": "Bunty ne galat Excel sheet screen-share kar di.", "speaker": "narrator", "expr": "deadpan", "action": "talk"},
    {"chapter": "Boss Explodes on Client Call", "voiceover": "Bunty! Pure client call pe meri beizzati karwa raha hai kya?!", "speaker": "boss", "expr": "angry", "action": "talk"},
    {"chapter": "Salary Squeeze", "voiceover": "Sir, meri salary kategi? Rent EMI deadline sab phans gaya.", "speaker": "bunty", "expr": "worried", "action": "talk"},
    {"chapter": "Bunty's Deadpan Trap", "voiceover": "Sorry sir, lagta hai Rahul wali file khul gayi.", "speaker": "bunty", "expr": "smug", "action": "talk"},
    {"chapter": "Boss Counters", "voiceover": "Yeh trap mera tha, tumne sirf chai mangayi.", "speaker": "boss", "expr": "angry", "action": "talk"},
    {"chapter": "Coworker Confesses", "voiceover": "Sir, maine woh file bheji nahi, mail check kijiye.", "speaker": "coworker", "expr": "worried", "action": "talk"},
    {"chapter": "CC'd Appraisal Mail Receipt", "voiceover": "Sir, client appraisal mail mere CC par 11:47 PM par thi.", "speaker": "bunty", "expr": "proud", "action": "talk"},
    {"chapter": "Law 8 Payoff", "voiceover": "Law 8: Conceal intentions, keep receipts ready.", "speaker": "narrator", "expr": "proud", "action": "point"},
    {"chapter": "Callback to Monday Screen Share", "voiceover": "Excel sheet phodi thi, par receipt mil gayi. Follow karo.", "speaker": "narrator", "expr": "deadpan", "action": "talk"},
    {"chapter": "Follow CTA", "voiceover": "Law 8 yaad rakho, receipts hamesha taiyar rakho. Follow for part 2.", "speaker": "narrator", "expr": "proud", "action": "point"},
]


def test_infer_beat_roles_assigns_all_six_roles() -> None:
    scenes = [dict(s) for s in SCENES_10]
    for s in scenes:
        s.pop("beat_role", None)
    out = infer_beat_roles(scenes)
    assert len(out) == 10
    roles = [str(s.get("beat_role")) for s in out]
    assert roles[0] == "sensory_cold_open", f"scene 0 should be sensory_cold_open, got {roles[0]}"
    assert roles[9] == "closed_loop_cta", f"scene 9 should be closed_loop_cta, got {roles[9]}"
    assert "planted_receipt" in roles, f"expected a planted_receipt beat, got {roles}"
    assert "payoff_law" in roles, f"expected a payoff_law beat, got {roles}"
    assert "sparring" in roles, f"expected sparring beats, got {roles}"
    assert "personal_cost" in roles, f"expected a personal_cost beat, got {roles}"


def test_infer_beat_roles_preserves_existing_roles() -> None:
    scenes = [dict(s) for s in SCENES_10]
    scenes[2]["beat_role"] = "custom_role"
    out = infer_beat_roles(scenes)
    assert out[2]["beat_role"] == "custom_role", "existing beat_role must be preserved"


def test_infer_beat_roles_empty_list() -> None:
    assert infer_beat_roles([]) == []


# ------------------------------------------------------------------
# 2. enrich_cinematography emits valid directives
# ------------------------------------------------------------------

def test_enrich_camera_move_by_beat_role() -> None:
    scenes = [dict(s) for s in SCENES_10]
    shots = [_shot(i, scenes[i].get("voiceover", ""), scenes[i].get("chapter", ""), speaker=scenes[i]["speaker"]) for i in range(10)]
    bp = enrich_cinematography(_bp(shots), scenes)
    cm = [s.get("camera_move") for s in bp["shots"]]
    assert cm[0] == "prop_pullback", f"cold open should be prop_pullback, got {cm[0]}"
    assert cm[6] == "punch_in", f"receipt beat should be punch_in, got {cm[6]}"
    assert all(m in ("static", "prop_pullback", "ots_sparring", "punch_in", "parallax_track", "iso_sweep") for m in cm), f"invalid camera moves: {cm}"


def test_enrich_ui_card_email_and_law() -> None:
    scenes = [dict(s) for s in SCENES_10]
    shots = [_shot(i, scenes[i].get("voiceover", ""), scenes[i].get("chapter", ""), speaker=scenes[i]["speaker"]) for i in range(10)]
    bp = enrich_cinematography(_bp(shots), scenes)
    cards = [s.get("ui_card") for s in bp["shots"] if s.get("ui_card")]
    variants = {str(c.get("variant")) for c in cards if c}
    assert "email" in variants, f"expected email ui_card, variants={variants}"
    assert "law" in variants, f"expected law ui_card, variants={variants}"
    for c in cards:
        assert c is not None
        assert c.get("variant") in ("email", "chat", "law")
        assert c.get("title"), f"card missing title: {c}"
        assert c.get("body"), f"card missing body: {c}"
        assert c.get("badge"), f"card missing badge: {c}"


def test_enrich_hero_prop_document_slab_and_cash_tube() -> None:
    scenes = [dict(s) for s in SCENES_10]
    shots = [_shot(i, scenes[i].get("voiceover", ""), scenes[i].get("chapter", ""), speaker=scenes[i]["speaker"]) for i in range(10)]
    bp = enrich_cinematography(_bp(shots), scenes)
    props = [s.get("hero_prop") for s in bp["shots"] if s.get("hero_prop")]
    types = {str(p.get("type")) for p in props if p}
    assert "document_slab" in types, f"expected document_slab hero_prop, types={types}"
    assert "cash_tube" in types, f"expected cash_tube hero_prop, types={types}"
    for p in props:
        assert p is not None
        assert p.get("type") in ("smartphone", "document_slab", "impact_blocks", "clock_pie", "cash_tube")


def test_enrich_stage_config_metaphor_void_on_law_beat() -> None:
    scenes = [dict(s) for s in SCENES_10]
    shots = [_shot(i, scenes[i].get("voiceover", ""), scenes[i].get("chapter", ""), speaker=scenes[i]["speaker"]) for i in range(10)]
    bp = enrich_cinematography(_bp(shots), scenes)
    stages = [s.get("stage_config") for s in bp["shots"] if s.get("stage_config")]
    assert any(str(st.get("archetype")) == "metaphor_void" for st in stages if st), f"expected metaphor_void stage, got {stages}"
    for st in stages:
        assert st is not None
        assert st.get("archetype") in ("reskinnable_room", "transit_strip", "iso_minimap", "metaphor_void")
        assert st.get("palette") in ("office", "courtroom", "cafe", "home", "dark_thriller", "golden")


# ------------------------------------------------------------------
# 3. Density caps
# ------------------------------------------------------------------

def test_density_caps_ui_card_and_hero_prop_max_3() -> None:
    # 20 scenes, all mentioning receipt keywords to force many cards/props
    scenes: list[dict[str, Any]] = []
    for i in range(20):
        scenes.append({
            "chapter": f"BEAT {i+1}",
            "voiceover": "email appraisal letter receipt document proof",
            "speaker": "narrator",
            "expr": "proud",
            "action": "point",
        })
    shots = [_shot(i, scenes[i]["voiceover"], scenes[i]["chapter"], speaker="narrator") for i in range(20)]
    bp = enrich_cinematography(_bp(shots), scenes)
    card_count = sum(1 for s in bp["shots"] if s.get("ui_card"))
    prop_count = sum(1 for s in bp["shots"] if s.get("hero_prop"))
    assert card_count <= 3, f"ui_card cap violated: {card_count} cards"
    assert prop_count <= 3, f"hero_prop cap violated: {prop_count} props"


# ------------------------------------------------------------------
# 4. Full round-trip through validate_blueprint with zero errors
# ------------------------------------------------------------------

def test_full_round_trip_validate_blueprint_zero_errors() -> None:
    scenes = [dict(s) for s in SCENES_10]
    shots = [_shot(i, scenes[i].get("voiceover", ""), scenes[i].get("chapter", ""), speaker=scenes[i]["speaker"]) for i in range(10)]
    bp = enrich_cinematography(_bp(shots), scenes)
    validated = validate_blueprint(
        bp,
        total_duration=50.0,
        words=[],
        aspect="9:16",
        fps=30,
    )
    shots_out = validated["shots"]
    assert len(shots_out) == 10
    for s in shots_out:
        assert s.get("camera_move") in ("static", "prop_pullback", "ots_sparring", "punch_in", "parallax_track", "iso_sweep")
        uc = s.get("ui_card")
        if uc is not None:
            assert uc.get("variant") in ("email", "chat", "law")
            assert uc.get("title") and uc.get("body")
        hp = s.get("hero_prop")
        if hp is not None:
            assert hp.get("type") in ("smartphone", "document_slab", "impact_blocks", "clock_pie", "cash_tube")
        sc = s.get("stage_config")
        if sc is not None:
            assert sc.get("archetype") in ("reskinnable_room", "transit_strip", "iso_minimap", "metaphor_void")
            assert sc.get("palette") in ("office", "courtroom", "cafe", "home", "dark_thriller", "golden")
    card_count = sum(1 for s in shots_out if s.get("ui_card"))
    prop_count = sum(1 for s in shots_out if s.get("hero_prop"))
    assert card_count <= 3
    assert prop_count <= 3


def test_enrich_backward_compatible_when_no_scenes() -> None:
    shots = [_shot(i) for i in range(3)]
    bp = _bp(shots)
    result = enrich_cinematography(bp, [])
    assert len(result["shots"]) == 3
    for s in result["shots"]:
        assert s.get("camera_move") in ("static", "prop_pullback", "ots_sparring", "punch_in", "parallax_track", "iso_sweep")


def test_enrich_no_shots_returns_unchanged() -> None:
    bp = {"title": "Empty", "set_id": "office_interior", "cast": CAST, "shots": []}
    result = enrich_cinematography(bp, [])
    assert result["shots"] == []


def test_director_imports_enrich_cinematography() -> None:
    from backend.app.engines.remotion_3d.director import direct_episode  # noqa: F401
    assert callable(enrich_cinematography)
