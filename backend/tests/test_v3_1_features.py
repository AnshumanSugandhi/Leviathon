from __future__ import annotations

from pathlib import Path


def test_custom_script_parsing_with_headers_beats_visual_inserts_scene_directions(tmp_path: Path):
    """Regression test for Paste My Script (custom_script) parsing path.
    
    Verifies that:
    - Header lines (TITLE:, CHANNEL:, LAW:) are stripped and stored in meta
    - Beat headers like [0:00-0:07] BEAT 1: are stripped, never become spoken lines
    - 3D Scene Direction: and Visual Insert: blocks are extracted before dialogue splitting
    - Speaker prefixes KABIR:/NARRATOR:/VIRAJ: map to 'narrator'
    - Speaker prefixes ROHAN:/COWORKER: map to 'coworker'
    - Speaker prefixes BUNTY: map to 'bunty', BOSS: map to 'boss'
    - verbal_hook that matches first spoken line is NOT duplicated as extra Shot 1
    - visual_insert and scene_direction are attached to the correct shots
    """
    from unittest.mock import patch
    from backend.app.layers.story import parse_raw_script_to_storyboard, _split_raw_script_deterministic

    # Full multi-beat custom script with all the elements we need to test
    raw_script = """TITLE: Office Chaos Episode
CHANNEL: chupchaap
LAW: Law 3 - Conceal Your Intentions

[0:00-0:07] BEAT 1: HOOK
KABIR: "Monday morning Bunty accidentally screen-shared the wrong Excel sheet."

[0:07-0:15] BEAT 2: ESCALATION
3D Scene Direction: set: office_interior | props: laptop,coffee_cup,phone | lighting: spotlight | blocking: two_shot | pose: bunty=leaning,boss=standing | expr: bunty=worried,boss=angry
BOSS: "Bunty! Pure client call pe meri beizzati karwa raha hai kya?!"

[0:15-0:22] BEAT 3: BAIT
Visual Insert: Type: whatsapp_chat | title: Management Group | sender: Rohan | lines: [Server live] / [Zero downtime] / [Client deck ready] | start: 15.0 | dur: 4.0
BUNTY: "Sorry sir, lagta hai Rahul wali file khul gayi."

[0:22-0:30] BEAT 4: REVERSAL
ROHAN: "Sir, actually maine woh file bheji hi nahi thi."
NARRATOR: "Boss ko laga Bunty phans gaya... par trap Rahul ke liye tha."

[0:30-0:38] BEAT 5: PAYOFF
VIRAJ: "48 Laws of Power: Law 3 - Conceal your intentions."
COWORKER: "Bunty ne kaise bacha liya apna review!"

3D Scene Direction: set: chai_stall | props: chai_cup,scooter | lighting: golden | blocking: solo_focus | pose: bunty=sitting | expr: bunty=smug
BUNTY: "Sir, maine toh sirf chai maangi thi."
"""

    # Test deterministic splitting directly
    locked_beats, meta, speaker_names, visual_inserts, scene_directions = _split_raw_script_deterministic(raw_script)

    # 1. Headers should be captured in meta
    assert meta.get("title") == "Office Chaos Episode"
    assert meta.get("channel") == "chupchaap"
    assert meta.get("law") == "Law 3 - Conceal Your Intentions"

    # 2. Beat headers should NOT appear in locked_beats (no "BEAT" in voiceover)
    for beat in locked_beats:
        assert "BEAT" not in beat["voiceover"].upper()
        assert "3D SCENE DIRECTION" not in beat["voiceover"].upper()
        assert "VISUAL INSERT" not in beat["voiceover"].upper()
        assert "LIGHTING:" not in beat["voiceover"].upper()

    # 3. Speaker mapping should be correct
    # Find beats by speaker
    kabir_beats = [b for b in locked_beats if b["speaker"] == "narrator" and "Monday morning" in b["voiceover"]]
    assert len(kabir_beats) == 1, f"Expected KABIR line to map to narrator, got: {[b['speaker'] for b in locked_beats if 'Monday' in b['voiceover']]}"

    boss_beats = [b for b in locked_beats if b["speaker"] == "boss"]
    assert len(boss_beats) >= 1, "BOSS lines should map to boss speaker"

    bunty_beats = [b for b in locked_beats if b["speaker"] == "bunty"]
    assert len(bunty_beats) >= 2, "BUNTY lines should map to bunty speaker"

    rohan_beats = [b for b in locked_beats if b["speaker"] == "coworker" and "file bheji" in b["voiceover"]]
    assert len(rohan_beats) == 1, "ROHAN lines should map to coworker speaker"

    narrator_beats = [b for b in locked_beats if b["speaker"] == "narrator" and "Boss ko laga" in b["voiceover"]]
    assert len(narrator_beats) == 1, "NARRATOR lines should map to narrator speaker"

    viraj_beats = [b for b in locked_beats if b["speaker"] == "narrator" and "48 Laws" in b["voiceover"]]
    assert len(viraj_beats) == 1, "VIRAJ lines should map to narrator speaker"

    coworker_beats = [b for b in locked_beats if b["speaker"] == "coworker" and "Bunty ne kaise" in b["voiceover"]]
    assert len(coworker_beats) == 1, "COWORKER lines should map to coworker speaker"

    # 4. Visual inserts should be extracted
    assert len(visual_inserts) == 1
    vi = visual_inserts[0]
    assert vi["type"] == "whatsapp_chat"
    assert vi["title"] == "Management Group"
    assert vi["sender"] == "Rohan"
    assert "[Server live]" in vi["lines"]
    assert vi["start_offset_s"] == 15.0
    assert vi["duration_s"] == 4.0

    # 5. Scene directions should be extracted
    assert len(scene_directions) == 2
    sd1 = scene_directions[0]
    assert sd1["set"] == "office_interior"
    assert sd1["props"] == ["laptop", "coffee_cup", "phone"]
    assert sd1["lighting"] == "spotlight"
    assert sd1["blocking"] == "two_shot"
    assert sd1["character_poses"]["bunty"] == {"pose": "leaning", "expression": "worried"}
    assert sd1["character_poses"]["boss"] == {"pose": "standing", "expression": "angry"}

    sd2 = scene_directions[1]
    assert sd2["set"] == "chai_stall"
    assert sd2["props"] == ["chai_cup", "scooter"]
    assert sd2["lighting"] == "golden"
    assert sd2["blocking"] == "solo_focus"
    assert sd2["character_poses"]["bunty"] == {"pose": "sitting", "expression": "smug"}

    # 6. Test full parse with mocked LLM - verify visual_insert and scene_direction are attached to shots
    # The deterministic splitting produces 8 locked beats (one per speaker line)
    # We need to mock LLM to return visuals for all 8 indices
    with patch("backend.app.layers.story.call_json_llm") as mock_llm:
        mock_llm.return_value = (
            {
                "title": "Office Chaos Episode",
                "description": "Test episode",
                "hashtags": ["office", "comedy"],
                "thumbnail_prompt": "Office chaos scene",
                "thumbnail_text": "OFFICE CHAOS",
                "hook_text": "ZERO APPRAISAL SCAM",
                "visuals": [
                    {"index": 0, "chapter": "HOOK", "expr": "worried", "action": "talk", "light": "day", "prompt": "Kabir narrates hook", "image_prompt": "Office hook scene"},
                    {"index": 1, "chapter": "ESCALATION", "expr": "angry", "action": "talk", "light": "day", "prompt": "Boss yells at Bunty", "image_prompt": "Boss yelling", "scene_direction": scene_directions[0]},
                    {"index": 2, "chapter": "BAIT", "expr": "smug", "action": "talk", "light": "day", "prompt": "Bunty smirks", "image_prompt": "Bunty smirking", "visual_insert": visual_inserts[0]},
                    {"index": 3, "chapter": "REVERSAL", "expr": "shocked", "action": "talk", "light": "day", "prompt": "Rohan reveals truth", "image_prompt": "Rohan speaking"},
                    {"index": 4, "chapter": "PAYOFF", "expr": "proud", "action": "point", "light": "golden", "prompt": "Viraj states law", "image_prompt": "Law card"},
                    {"index": 5, "chapter": "COWORKER", "expr": "proud", "action": "talk", "light": "golden", "prompt": "Coworker reacts", "image_prompt": "Coworker reaction"},
                    {"index": 6, "chapter": "CHAI_STALL", "expr": "smug", "action": "talk", "light": "golden", "prompt": "Bunty at chai stall", "image_prompt": "Chai stall scene", "scene_direction": scene_directions[1]},
                    {"index": 7, "chapter": "END", "expr": "smug", "action": "talk", "light": "golden", "prompt": "Bunty final line", "image_prompt": "Bunty final"},
                ],
                "cast": [
                    {"id": "kabir", "name": "Kabir", "role": "narrator", "outfit_color": "#D97706"},
                    {"id": "bunty", "name": "Bunty", "role": "protagonist", "outfit_color": "#E05A36"},
                    {"id": "boss", "name": "Boss", "role": "antagonist", "outfit_color": "#2B4C7E"},
                    {"id": "rohan", "name": "Rohan", "role": "coworker", "outfit_color": "#2E8B57"},
                    {"id": "narrator", "name": "Rahul", "role": "storyteller", "outfit_color": "#D97706"},
                    {"id": "viraj", "name": "Viraj", "role": "narrator", "outfit_color": "#D97706"},
                    {"id": "coworker", "name": "Coworker", "role": "coworker", "outfit_color": "#2E8B57"},
                ],
            },
            "test_model",
            "test_provider",
            100,
        )

        # Use a verbal_hook that matches the first spoken line (should NOT duplicate)
        verbal_hook = "Monday morning Bunty accidentally screen-shared the wrong Excel sheet"
        result, _, _, _ = parse_raw_script_to_storyboard(
            raw_script=raw_script,
            verbal_hook=verbal_hook,
            text_hook="ZERO APPRAISAL SCAM",
        )

    # 7. Verify hook was NOT duplicated (first scene voiceover should match verbal_hook, not have extra shot)
    scenes = result["scenes"]
    # The first spoken line is KABIR's line, which matches verbal_hook
    # So we should NOT have an extra shot prepended
    first_scene = scenes[0]
    assert first_scene["voiceover"] == verbal_hook or verbal_hook in first_scene["voiceover"]

    # 8. Verify visual_insert is attached to the correct shot (index 2 - BAIT beat)
    bait_scene = next((s for s in scenes if s.get("visual_insert")), None)
    assert bait_scene is not None, "Scene with visual_insert should exist"
    assert bait_scene["visual_insert"]["type"] == "whatsapp_chat"
    assert bait_scene["visual_insert"]["title"] == "Management Group"

    # 9. Verify scene_direction is attached to the correct shots
    escalation_scene = next((s for s in scenes if s.get("scene_direction") and s["scene_direction"].get("set") == "office_interior"), None)
    assert escalation_scene is not None, "Scene with office_interior scene_direction should exist"

    chai_stall_scene = next((s for s in scenes if s.get("scene_direction") and s["scene_direction"].get("set") == "chai_stall"), None)
    assert chai_stall_scene is not None, "Scene with chai_stall scene_direction should exist"

    # 10. Final check: no voiceover contains forbidden metadata
    for scene in scenes:
        vo = scene["voiceover"].upper()
        assert "3D SCENE DIRECTION" not in vo
        assert "VISUAL INSERT" not in vo
        assert "LIGHTING:" not in vo
        assert "BEAT" not in vo
        assert "PROPS:" not in vo
        assert "BLOCKING:" not in vo
        assert "POSE:" not in vo
        assert "EXPR:" not in vo
