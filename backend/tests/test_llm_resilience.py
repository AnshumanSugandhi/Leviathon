"""LLM-Router resilience: Groq 8K TPM clamping, transient retry pass,
and zero-crash `direct_episode()` fallback when every provider fails."""
from __future__ import annotations

import inspect
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

import pytest

from backend.app.core import llm
from backend.app.engines.remotion_3d.director import direct_episode


class _FakeResponse:
    def __init__(self, status_code: int, text: str, json_body: dict | None = None):
        self.status_code = status_code
        self.text = text
        self._json = json_body or {}

    def json(self):
        return self._json


def _payload(content: str = '{"title": "X"}') -> dict[str, Any]:
    return {"choices": [{"message": {"content": content}}], "usage": {"total_tokens": 10}}


# ------------------------------------------------------------------ 1a. Groq 8K TPM max_tokens clamping


def test_groq_max_tokens_clamped_under_8k_tpm() -> None:
    """max_tokens capped so est_input + max_tokens <= 7200 (floor 1024)."""
    captured: dict[str, Any] = {}

    def fake_post(url, *, headers, json, timeout):
        captured["max_tokens"] = json["max_tokens"]
        return _FakeResponse(200, "", _payload())

    long_prompt = "x" * 3000  # est_input ~1000; budget 6200 -> min(4096, 6200) = 4096
    with patch("httpx.post", side_effect=fake_post):
        with patch.object(llm, "get_channel_api_key", return_value="key"):
            llm._call_groq(long_prompt, "openai/gpt-oss-120b", 0.3, 4096)

    assert captured["max_tokens"] == 4096, captured


def test_groq_max_tokens_clamped_to_budget_floor_1024() -> None:
    """Huge prompt: budget below max_tokens -> capped at floor 1024, never below."""
    captured: dict[str, Any] = {}

    def fake_post(url, *, headers, json, timeout):
        captured["max_tokens"] = json["max_tokens"]
        return _FakeResponse(200, "", _payload())

    huge_prompt = "x" * 30000  # est_input 10000; budget -2800 -> floor 1024
    with patch("httpx.post", side_effect=fake_post):
        with patch.object(llm, "get_channel_api_key", return_value="key"):
            llm._call_groq(huge_prompt, "openai/gpt-oss-120b", 0.3, 4096)

    assert captured["max_tokens"] == 1024, captured


def test_groq_qwen38_27b_in_fallback_chain() -> None:
    """qwen/qwen3.8-27b in the Groq fallback chain, after both gpt-oss models."""
    src = inspect.getsource(llm.call_json_llm)
    assert "qwen/qwen3.8-27b" in src, "qwen/qwen3.8-27b missing from Groq fallback chain"
    block_start = src.index("# Core fallback chain")
    gpt120 = src.index('("groq", "openai/gpt-oss-120b")', block_start)
    gpt20 = src.index('("groq", "openai/gpt-oss-20b")', block_start)
    qwen = src.index('("groq", "qwen/qwen3.8-27b")', block_start)
    assert gpt120 < gpt20 < qwen


# ------------------------------------------------------------------ 1b. Expand fallback chain + transient retry


def test_secondary_gemini_in_fallback_chain() -> None:
    src = inspect.getsource(llm.call_json_llm)
    assert "gemini-2.5-flash-lite" in src
    block_start = src.index("# Core fallback chain")
    lite_idx = src.index('("gemini", "gemini-3.5-flash-lite")', block_start)
    secondary_idx = src.index('("gemini", "gemini-2.5-flash-lite")', block_start)
    assert lite_idx < secondary_idx


def test_env_configured_tail_providers_sit_last() -> None:
    src = inspect.getsource(llm.call_json_llm)
    block_start = src.index("# Core fallback chain")
    openrouter_idx = src.index('("openrouter",', block_start)
    nvidia_idx = src.index("nvidia", block_start)
    ollama_idx = src.index("ollama", block_start)
    assert openrouter_idx < nvidia_idx < ollama_idx, "env-configured tail providers must be last"


def _once_then_succeed_side_effect(error_msg: str):
    """Each (provider, model) fails once with error_msg, then succeeds."""
    counters: dict[str, int] = {}

    def _call(prompt: str, model: str, temperature: float, max_tokens: int):
        counters[model] = counters.get(model, 0) + 1
        if counters[model] == 1:
            raise llm.LLMError(error_msg)
        return ({"title": "ok"}, 5)

    return _call


def _patch_all_providers(side_effect):
    """Patch every provider so chain composition (env vars from other tests) can't break the retry logic."""
    from contextlib import ExitStack

    stack = ExitStack()
    for name in ("_call_groq", "_call_gemini", "_call_openrouter", "_call_nvidia", "_call_ollama"):
        stack.enter_context(patch.object(llm, name, side_effect=side_effect))
    return stack


def test_transient_503_retry_recovers_on_second_pass() -> None:
    """First pass: every provider 503s with retry-after: 2 -> sleep once -> retry passes."""
    side = _once_then_succeed_side_effect("Groq HTTP 503: retry-after: 2")
    with _patch_all_providers(side), patch.object(llm.time, "sleep") as sleep_mock:
        data, model, provider, tokens = llm.call_json_llm("director", '{"ok": true}', max_tokens=4096)

    assert data == {"title": "ok"}, data
    # one cross-provider retry pass, sleeping min(2 + 0.5, 15) = 2.5s
    assert sleep_mock.call_count == 1, sleep_mock.call_args_list
    assert sleep_mock.call_args[0][0] == 2.5, sleep_mock.call_args


def test_transient_429_try_again_in_parsing() -> None:
    """Groq-style 'please try again in 4.0s' parsed; sleep min(4.0 + 0.5, 15) = 4.5s."""
    side = _once_then_succeed_side_effect("Groq HTTP 429: please try again in 4.0s")
    with _patch_all_providers(side), patch.object(llm.time, "sleep") as sleep_mock:
        data, _, _, _ = llm.call_json_llm("director", '{"ok": true}', max_tokens=4096)

    assert data == {"title": "ok"}, data
    assert sleep_mock.call_count == 1
    assert sleep_mock.call_args[0][0] == 4.5, sleep_mock.call_args


def test_non_transient_error_raises_without_retry() -> None:
    """A non-503/429 error must not trigger a retry pass or sleep."""
    def _call(prompt: str, model: str, temperature: float, max_tokens: int):
        raise llm.LLMError("Groq HTTP 400: bad request")

    with _patch_all_providers(_call), patch.object(llm.time, "sleep") as sleep_mock:
        with pytest.raises(llm.LLMError, match="All LLM providers failed"):
            llm.call_json_llm("director", '{"ok": true}', max_tokens=4096)

    sleep_mock.assert_not_called()


def test_transient_no_window_retries_immediately_then_raises() -> None:
    """Transient status with no advertised window -> sleep 0.5 (0+0.5), one retry, then raise."""
    def _call(prompt: str, model: str, temperature: float, max_tokens: int):
        raise llm.LLMError("Groq HTTP 503: overloaded")

    with _patch_all_providers(_call), patch.object(llm.time, "sleep") as sleep_mock:
        with pytest.raises(llm.LLMError, match="All LLM providers failed"):
            llm.call_json_llm("director", '{"ok": true}', max_tokens=4096)

    assert sleep_mock.call_count == 1, sleep_mock.call_args_list
    assert sleep_mock.call_args[0][0] == 0.5, sleep_mock.call_args


# ------------------------------------------------------------------ 3. Zero-crash director fallback


def _scenes(n: int = 3) -> list[dict[str, Any]]:
    return [
        {
            "chapter": f"BEAT {i + 1}",
            "speaker": "bunty" if i % 2 == 0 else "boss",
            "voiceover": f"Scene {i + 1} line here.",
            "expr": "neutral",
            "action": "talk",
            "light": "day",
            "duration": 5.0,
        }
        for i in range(n)
    ]


def test_direct_episode_falls_back_to_deterministic_blueprint(tmp_path: Path) -> None:
    """When call_json_llm raises All LLM providers failed, direct_episode still
    produces a Sprint 1-4 enriched blueprint (no crash, logged warning)."""
    script = {"title": "Resilience Test", "scenes": _scenes(3)}
    words = []
    ep_dir = tmp_path / "ep"
    ep_dir.mkdir()

    with patch(
        "backend.app.engines.remotion_3d.director.call_json_llm",
        side_effect=llm.LLMError("All LLM providers failed"),
    ) as mock_llm:
        bp = direct_episode(script, words, 15.0, ep_dir)

    mock_llm.assert_called_once()
    assert bp["shots"], "must still produce shots"
    assert len(bp["shots"]) == 3, f"expected 3 shots (1 per scene), got {len(bp['shots'])}"
    valid_moves = ("static", "prop_pullback", "ots_sparring", "punch_in", "parallax_track", "iso_sweep")
    for s in bp["shots"]:
        assert s.get("camera_move") in valid_moves, s
        assert s.get("set_id") in ("office_interior", "indian_street_view")
        assert isinstance(s.get("actors"), list) and len(s["actors"]) >= 1
    assert bp["_meta"]["provider"] == "local"
    assert bp["_meta"]["model"] == "deterministic"
    assert (ep_dir / "episode.json").is_file()
