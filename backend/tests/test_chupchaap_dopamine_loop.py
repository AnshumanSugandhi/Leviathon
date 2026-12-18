"""ChupChaap Layer 01 story prompt must carry the 4-Step Dopamine Loop (2 Cascading Loops).

The Layer 01 (storyboard generation) prompt must instruct every generated ChupChaap
script to follow Hooks + the 4-Step Dopamine Loop (2 Cascading Loops) in 8-10 tight
spoken lines, while the output JSON/storyboard schema stays unchanged.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.layers import story

# Tokens that must appear in the injected CHUPCHAAP_DOPAMINE_LOOP_PROMPT block.
DOPAMINE_LOOP_TOKENS = (
    "4-Step Dopamine Loop",
    "2 Cascading Loops",
    "8-10 tight spoken lines",
    "Stakes",
    "Big Question",
    "Head Fake #1",
    "Head Fake #2",
    "Loop 2",
    "Law Payoff",
    "Open-Loop CTA",
)

# Extra tokens that must appear in the generated storyboard prompt (rule 3 restates the arc).
PROMPT_ONLY_TOKENS = ("STRICT 8-SHOT DOPAMINE LOOP ARC",)

REQUIRED_PROMPT_TOKENS = DOPAMINE_LOOP_TOKENS + PROMPT_ONLY_TOKENS


def _fake_llm(layer, prompt, temperature=0.5, max_tokens=4096, **kw):
    return {
        "title": "Credit Trap in the Monday Meeting",
        "description": "d",
        "hashtags": [],
        "thumbnail_prompt": "p",
        "thumbnail_text": "CREDIT TRAP",
        "scenes": [
            {
                "chapter": f"SCENE {i + 1}",
                "prompt": "Bunty talks to boss in the office",
                "image_prompt": "office key art",
                "voiceover": f"Line number {i + 1} of the tight spoken script.",
                "speaker": "narrator",
                "expr": "deadpan",
                "action": "talk",
                "light": "day",
                "duration": 5.0,
            }
            for i in range(4)
        ],
    }, "mock-model", "mock-provider", 10


def test_dopamine_loop_prompt_constant_present():
    block = story.CHUPCHAAP_DOPAMINE_LOOP_PROMPT
    for token in DOPAMINE_LOOP_TOKENS:
        assert token in block, token


def test_generate_storyboard_prompt_injects_dopamine_loop():
    captured: dict[str, str] = {}

    def capture_llm(layer, prompt, temperature=0.5, max_tokens=4096, **kw):
        captured["prompt"] = prompt
        return _fake_llm(layer, prompt, temperature=temperature, max_tokens=max_tokens, **kw)

    with patch.object(story, "call_json_llm", side_effect=capture_llm):
        story.generate_storyboard(
            topic="Bunty credit trap in the Monday meeting",
            scenes=4,
            channel_id="chupchaap",
            recent_jobs=[],
        )
    prompt = captured["prompt"]
    for token in REQUIRED_PROMPT_TOKENS:
        assert token in prompt, token


def test_generate_storyboard_output_schema_unchanged():
    """The JSON schema of the storyboard payload is untouched by the dopamine-loop upgrade."""
    captured: dict[str, object] = {}

    def capture_llm(layer, prompt, temperature=0.5, max_tokens=4096, **kw):
        out = _fake_llm(layer, prompt, temperature=temperature, max_tokens=max_tokens, **kw)
        captured["payload"] = out[0]
        captured["prompt"] = prompt
        return out

    with patch.object(story, "call_json_llm", side_effect=capture_llm):
        story.generate_storyboard(
            topic="Bunty credit trap in the Monday meeting",
            scenes=4,
            channel_id="chupchaap",
            recent_jobs=[],
        )
    payload = captured["payload"]
    assert set(payload.keys()) >= {"title", "description", "hashtags", "thumbnail_prompt", "thumbnail_text", "scenes"}
    for scene in payload["scenes"]:
        assert set(scene.keys()) >= {"chapter", "prompt", "image_prompt", "voiceover", "speaker", "expr", "action", "light", "duration"}
    # The prompt still documents the same output JSON contract.
    for key in ("title", "description", "hashtags", "thumbnail_prompt", "thumbnail_text", "scenes"):
        assert f'"{key}"' in captured["prompt"], key


def test_storyboard_prompt_keeps_no_next_num_leak_with_dopamine_block():
    """The dopamine block must not introduce brace placeholders into the prompt."""
    captured: dict[str, str] = {}

    def capture_llm(layer, prompt, temperature=0.5, max_tokens=4096, **kw):
        captured["prompt"] = prompt
        return _fake_llm(layer, prompt, temperature=temperature, max_tokens=max_tokens, **kw)

    with patch.object(story, "call_json_llm", side_effect=capture_llm):
        story.generate_storyboard(
            topic="Bunty credit trap",
            scenes=4,
            channel_id="chupchaap",
            recent_jobs=[],
        )
    assert "{next_num}" not in captured["prompt"]
    for token in REQUIRED_PROMPT_TOKENS:
        assert token in captured["prompt"], token
