"""Sprint 4: Director v3 & 6-Beat Narrative Engine (+ MP4 Kabir / non-spoiler receipts).

Covers:
1. infer_beat_roles on a 10-scene salary negotiation / Law 8 script.
2. enrich_cinematography emitting valid camera_move, non-spoiler ui_card receipts
   (<=6-word headers, only on proof/receipt or Law reveal beats), hero_prop limited
   to the high-contrast trio (smartphone / document_slab / clock_pie), and
   stage_config (metaphor_void on Law beat, office_mood on office stages).
3. Density caps: max 3 ui_card and max 3 hero_prop per episode.
4. Full round-trip passing validate_blueprint with zero errors.
5. MP4 canonical KABIR narrator / outro identity (never RAHUL).
6. MP4.6 non-spoiler receipts: "3D" / visual-prompt metadata and engine jargon
   never leak into _receipt_header / ui_card copy (Day 8 Shot 8 hotfix).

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
        "name": "Kabir",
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


def test_enrich_ui_card_non_spoiler_short_headers_on_proof_and_law_beats_only() -> None:
    """MP4: cards spawn ONLY on real proof/receipt or Law reveal beats, and their copy is a
    punchy <=6-word receipt header — never the full spoken dialogue."""
    scenes = [dict(s) for s in SCENES_10]
    shots = [_shot(i, scenes[i].get("voiceover", ""), scenes[i].get("chapter", ""), speaker=scenes[i]["speaker"]) for i in range(10)]
    bp = enrich_cinematography(_bp(shots), scenes)
    card_count = 0
    for i, s in enumerate(bp["shots"]):
        card = s.get("ui_card")
        if not card:
            continue
        card_count += 1
        role = str(scenes[i].get("beat_role") or "")
        assert role in ("planted_receipt", "payoff_law"), f"ui_card on non-proof beat ({role}): {card}"
        for field in ("title", "body"):
            words = str(card.get(field) or "").split()
            if str(card.get("variant")) == "law":
                # MP4.5: Law titles are proper nouns — the full official clause must display
                # (never chopped mid-phrase), so the 6-word receipt cap only guards the
                # email/chat receipt cards. The catalog's longest title clause is 16 words.
                assert 0 < len(words) <= 16, f"law card {field} too long: {card}"
            else:
                assert 0 < len(words) <= 6, f"card {field} must be a <=6-word receipt header, got: {card}"
    assert card_count >= 2, f"expected receipt + law cards in SCENES_10, got {card_count}"
    # MP4.5: SCENES_10 scene 7 cites Law 8 — the title must be the FULL phrase
    # "LAW #8 · MAKE OTHER PEOPLE COME TO YOU", never "LAW #8 · MAKE OTHER PEOPLE".
    law_cards = [
        s["ui_card"]
        for s in bp["shots"]
        if s.get("ui_card") and s["ui_card"].get("variant") == "law"
    ]
    assert law_cards, "expected a law card in SCENES_10"
    for c in law_cards:
        assert "MAKE OTHER PEOPLE COME TO YOU" in str(c.get("title")), f"Law 8 title chopped mid-phrase: {c}"


def test_receipt_header_percent_formats_clean_without_duplicates() -> None:
    """MP4.5: '40 percent' must format as '40%' and repeated numeric facts must collapse —
    Day 8 rendered 'APPRAISAL: 40 40 LETTER' because the voiceover and scene text each
    carried '40 percent' and the bare number never picked up its '%' sign."""
    from backend.app.engines.remotion_3d.director import _receipt_header

    header = _receipt_header(
        "yeh raha tumhara 40 percent appraisal letter! 40 percent hike. 40 percent."
    )
    assert "40 40" not in header, f"duplicated bare number in header: {header}"
    assert header.count("40%") == 1, f"expected exactly one 40% fact: {header}"

    header2 = _receipt_header("offer letter with 40% hike and 40 percent appraisal")
    assert header2.count("40%") == 1, f"mixed '40%' + '40 percent' must dedupe: {header2}"


def test_enrich_closed_loop_cta_outro_stays_in_metaphor_void() -> None:
    """MP4.5: the closing Law/CTA outro renders in the clean dark cyclorama — never the
    golden office room with street props sticking in beside Kabir (Day 8, 0:48-0:51)."""
    scenes = [dict(s) for s in SCENES_10]
    shots = [
        _shot(i, scenes[i].get("voiceover", ""), scenes[i].get("chapter", ""), speaker=scenes[i]["speaker"])
        for i in range(10)
    ]
    bp = enrich_cinematography(_bp(shots), scenes)
    last_stage = bp["shots"][-1].get("stage_config")
    assert last_stage is not None and last_stage.get("archetype") == "metaphor_void", (
        f"outro stage must be a clean metaphor_void, got: {last_stage}"
    )


def test_enrich_hero_prop_auto_spawn_limited_to_contrast_trio() -> None:
    """MP4: auto-spawned hero props are limited to {smartphone, document_slab, clock_pie};
    cash_tube / impact_blocks stay valid in schema.py but are never auto-spawned."""
    scenes = [dict(s) for s in SCENES_10]
    shots = [_shot(i, scenes[i].get("voiceover", ""), scenes[i].get("chapter", ""), speaker=scenes[i]["speaker"]) for i in range(10)]
    bp = enrich_cinematography(_bp(shots), scenes)
    props = [s.get("hero_prop") for s in bp["shots"] if s.get("hero_prop")]
    types = {str(p.get("type")) for p in props if p}
    assert types <= {"smartphone", "document_slab", "clock_pie"}, f"non-trio hero_prop auto-spawned: {types}"
    assert "document_slab" in types, f"expected document_slab hero_prop, types={types}"
    assert "clock_pie" in types, f"expected clock_pie hero_prop, types={types}"
    assert "cash_tube" not in types, f"cash_tube must never be auto-spawned, types={types}"
    assert "impact_blocks" not in types, f"impact_blocks must never be auto-spawned, types={types}"
    for p in props:
        assert p is not None
        assert p.get("type") in ("smartphone", "document_slab", "clock_pie")


def test_enrich_stage_config_metaphor_void_on_law_beat() -> None:
    scenes = [dict(s) for s in SCENES_10]
    shots = [_shot(i, scenes[i].get("voiceover", ""), scenes[i].get("chapter", ""), speaker=scenes[i]["speaker"]) for i in range(10)]
    bp = enrich_cinematography(_bp(shots), scenes)
    stages = [s.get("stage_config") for s in bp["shots"] if s.get("stage_config")]
    assert any(str(st.get("archetype")) == "metaphor_void" for st in stages if st), f"expected metaphor_void stage, got {stages}"
    for st in stages:
        assert st is not None
        assert st.get("archetype") in ("reskinnable_room", "transit_strip", "iso_minimap", "metaphor_void")
        # MP3: the locked 6-palette tuple is untouched — office_mood rides along as `mood`.
        assert st.get("palette") in ("office", "courtroom", "cafe", "home", "dark_thriller", "golden")
        if st.get("palette") == "office":
            assert st.get("mood") in ("day", "evening"), f"office stage must carry office_mood: {st}"


def test_enrich_stage_config_respects_blueprint_office_mood() -> None:
    """MP3/MP4: enrich_cinematography stamps the blueprint office_mood (default 'evening' for
    ChupChaap) onto office stage configs without touching the palette tuple."""
    scenes = [dict(s) for s in SCENES_10]
    shots = [_shot(i, scenes[i].get("voiceover", ""), scenes[i].get("chapter", ""), speaker=scenes[i]["speaker"]) for i in range(10)]
    bp_day = _bp([dict(s) for s in shots])
    bp_day["office_mood"] = "day"
    out_day = enrich_cinematography(bp_day, scenes)
    office_moods_day = {
        str(s.get("stage_config", {}).get("mood"))
        for s in out_day["shots"]
        if s.get("stage_config") and s["stage_config"].get("palette") == "office"
    }
    assert office_moods_day and office_moods_day <= {"day"}, f"office_mood=day not respected: {office_moods_day}"

    bp_evening = _bp([dict(s) for s in shots])
    out_evening = enrich_cinematography(bp_evening, scenes)
    office_moods_ev = {
        str(s.get("stage_config", {}).get("mood"))
        for s in out_evening["shots"]
        if s.get("stage_config") and s["stage_config"].get("palette") == "office"
    }
    assert office_moods_ev and office_moods_ev <= {"evening"}, f"default office_mood must be evening: {office_moods_ev}"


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
            # MP4: auto-spawned props are limited to the high-contrast trio.
            assert hp.get("type") in ("smartphone", "document_slab", "clock_pie")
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


# ------------------------------------------------------------------
# 5. MP4: canonical KABIR narrator / outro identity (never RAHUL)
# ------------------------------------------------------------------

def test_speaker_map_routes_every_narrator_alias_to_kabir() -> None:
    from backend.app.layers.story import _map_speaker_name

    for label in ("Rahul", "rahul", "NARRATOR", "Kabir", "KABIR", "Viraj"):
        assert _map_speaker_name(label) == ("narrator", "Kabir"), f"{label} must map to KABIR narrator"


def test_kabir_narrator_and_outro_identity_offline_director(tmp_path: Path) -> None:
    """Day 8+ contract: the narrator slot and the Law payoff / outro beat always render KABIR,
    and omniscient narration beats keep the scene characters on-screen instead of Kabir."""
    from backend.app.core.llm import LLMError
    from backend.app.engines.remotion_3d.director import direct_episode

    scenes = [
        {"chapter": "HOOK", "speaker": "narrator", "voiceover": "Monday subah Bunty ne galat Excel sheet screen-share kar di.", "expr": "deadpan", "action": "talk", "duration": 4.0},
        {"chapter": "BAIT", "speaker": "bunty", "voiceover": "Sorry sir, sab control mein hai.", "expr": "smug", "action": "talk", "duration": 3.0},
        {"chapter": "LAW 8 PAYOFF", "speaker": "narrator", "voiceover": "Law 8: Make them come. Follow for part 2.", "expr": "proud", "action": "point", "duration": 4.0},
    ]
    script: dict[str, Any] = {"title": "Kabir Identity Check", "scenes": scenes, "cast": []}
    with patch("backend.app.engines.remotion_3d.director.call_json_llm", side_effect=LLMError("offline")):
        bp = direct_episode(script, [], 11.0, tmp_path)

    narrator_members = [
        c for c in bp["cast"]
        if str(c.get("id") or "").strip().lower() in ("narrator", "viraj", "rahul", "kabir")
    ]
    assert narrator_members, "narrator must exist in the cast for narrator/outro shots"
    for member in narrator_members:
        assert str(member.get("name") or "").strip().lower() == "kabir", f"narrator identity must be KABIR, got {member}"

    # Outro / Law payoff beat cuts to Kabir on camera.
    outro = bp["shots"][-1]
    assert any(
        str(a.get("cast_id") or "").strip().lower() in ("narrator", "viraj", "rahul", "kabir")
        for a in outro["actors"]
    ), f"Law payoff / outro beat must cut to Kabir, got {outro['actors']}"

    # Omniscient narration beat keeps the scene character (Bunty) on-screen, not Kabir.
    opening = bp["shots"][0]
    opening_ids = {str(a.get("cast_id") or "").strip().lower() for a in opening["actors"]}
    assert opening_ids & {"bunty", "boss", "coworker"}, f"omniscient narration beat must keep scene characters on-screen, got {opening_ids}"


# ------------------------------------------------------------------
# 6. MP4.6: visual metadata ("3D" / engine jargon) never leaks into TopCard copy
# ------------------------------------------------------------------

_JARGON_WORDS = frozenset(
    "3D 2D CGI CG HD FPS SFX VO REMOTION SHOT CAMERA SCENE".split()
)


def test_ui_card_never_leaks_3d_visual_metadata_from_scene_prompt() -> None:
    """Day 8 Shot 8 hotfix: the scene VISUAL prompt ("3D letter ... camera push-in") used to
    be pasted into the receipt header, rendering "APPRAISAL: 40% 3D LETTER" on the TopCard
    ("3D" even qualified as a numeric fact). Receipt tokens must come STRICTLY from the
    spoken voiceover/chapter, and engine jargon is filtered even from spoken text."""
    scenes: list[dict[str, Any]] = [
        {
            "chapter": "Appraisal Receipt",
            "voiceover": "Sir, 40 percent appraisal letter mil gayi.",
            "speaker": "bunty",
            "expr": "proud",
            "action": "talk",
            "beat_role": "planted_receipt",
            "prompt": "3D appraisal letter glowing over the desk, CGI particles, camera push-in on shot 8",
            "image_prompt": "cinematic 3D render, HD close-up of the letter, scene lit by rim light",
        },
        {
            "chapter": "Law 8 Payoff",
            "voiceover": "Law 8: Conceal intentions, keep receipts ready.",
            "speaker": "narrator",
            "expr": "proud",
            "action": "point",
            "beat_role": "payoff_law",
            "prompt": "3D kabir on the street, golden CGI haze, camera low_hero shot",
        },
    ]
    shots = [
        _shot(
            i,
            voiceover=scenes[i].get("voiceover", ""),
            chapter=scenes[i].get("chapter", ""),
            speaker=scenes[i]["speaker"],
        )
        for i in range(2)
    ]
    bp = enrich_cinematography(_bp(shots), scenes)
    cards = [s.get("ui_card") for s in bp["shots"] if s.get("ui_card")]
    assert cards, "expected receipt + law cards for planted_receipt / payoff_law beats"
    for card in cards:
        assert card is not None
        for field in ("title", "body"):
            words = [w.strip(".:#'-").upper() for w in str(card.get(field) or "").split()]
            leaked = sorted(w for w in words if w in _JARGON_WORDS)
            assert not leaked, f"ui_card {field} leaked visual/engine jargon {leaked}: {card}"
    receipt_cards = [c for c in cards if c is not None and c.get("variant") != "law"]
    assert receipt_cards, "expected an email/chat receipt card on the planted_receipt beat"
    for c in receipt_cards:
        title = str(c.get("title") or "")
        assert "APPRAISAL:" in title, f"receipt header must lead with the APPRAISAL keyword: {c}"
        assert "40%" in title, f"receipt header must carry the spoken 40% fact: {c}"
        assert "3D" not in title, f"3D leaked into the receipt header: {c}"


def test_receipt_header_and_facts_filter_engine_jargon() -> None:
    """Unit-level guard: _receipt_header / _receipt_facts strip engine jargon tokens
    (3D/2D/CGI/CG/HD/FPS/SFX/VO/REMOTION/SHOT/CAMERA/SCENE) even when they ride along in
    the input text, so "APPRAISAL: 40% 3D LETTER" can never be emitted."""
    from backend.app.engines.remotion_3d.director import _receipt_facts, _receipt_header

    header = _receipt_header("3D appraisal letter with 40% hike, CGI camera shot")
    header_words = [w.strip(".:#'-").upper() for w in header.split()]
    assert not (set(header_words) & _JARGON_WORDS), f"jargon token survived in header: {header}"
    assert "40%" in header, f"numeric fact lost while filtering jargon: {header}"

    facts = _receipt_facts(["40", "percent", "3D", "LETTER"])
    assert facts == ["40%"], f"_receipt_facts must drop jargon tokens: {facts}"
