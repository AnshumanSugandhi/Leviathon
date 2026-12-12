"""Google AI Studio (Gemini TTS) provider: per-character voice resolution from Cast Studio,
key collection (GEMINI_API_KEY / GOOGLE_API_KEY), request building, and the voice-layer wiring."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.core import providers as tts_providers
from backend.app.layers import voice as voice_layer


def test_provider_registry_and_model_defaults():
    assert tts_providers.normalize_provider("google_ai_studio") == "google_ai_studio"
    assert tts_providers.normalize_provider("googleai") == "google_ai_studio"
    assert tts_providers.normalize_provider("edge-tts") == "edge"
    assert tts_providers.normalize_provider("elevenlabs") == "elevenlabs"
    assert tts_providers.normalize_provider_token("sarvam") == "sarvam"
    assert tts_providers.GOOGLE_AI_STUDIO_MODELS["default"] == "gemini-3.8-flash-lite-tts"
    assert tts_providers.GOOGLE_AI_STUDIO_MODELS["full"] == "gemini-3.8-flash-tts"
    assert tts_providers.google_ai_studio_model() == "gemini-3.8-flash-lite-tts"
    assert tts_providers.google_ai_studio_model("gemini-3.8-flash-tts") == "gemini-3.8-flash-tts"
    for name in ("Fenrir", "Puck", "Charon", "Zephyr", "Kore"):
        assert name in tts_providers.GOOGLE_AI_STUDIO_VOICE_NAMES


def test_resolve_voice_spec_from_cast_studio_record():
    roster = {
        "bunty": {
            "id": "bunty",
            "voice_name": "Puck",
            "provider": "google_ai_studio",
            "style_prompt": "Playful, street-smart delivery.",
        },
    }
    spec = tts_providers.resolve_voice_spec({"canonical_id": "bunty"}, cast_roster=roster)
    assert spec["voice_name"] == "Puck"
    assert spec["style_prompt"] == "Playful, street-smart delivery."
    assert spec["model"] == "gemini-3.8-flash-lite-tts"

    # No Cast Studio record: prebuilt per-canonical-id defaults apply.
    spec_default = tts_providers.resolve_voice_spec({"canonical_id": "boss"})
    assert spec_default["voice_name"] == "Fenrir"
    assert spec_default["model"] == "gemini-3.8-flash-lite-tts"


def test_resolve_speaker_voice_google_ai_studio_per_character():
    roster = {
        "bunty": {
            "id": "bunty",
            "voice_name": "Puck",
            "provider": "google_ai_studio",
            "style_prompt": "Playful, street-smart delivery.",
        },
        "boss": {"id": "boss", "provider": "google_ai_studio"},
    }
    with patch.object(voice_layer, "get_channel_voices", return_value={}):
        bunty = voice_layer.resolve_speaker_voice("bunty", cast_roster=roster)
        boss = voice_layer.resolve_speaker_voice("boss", cast_roster=roster)
    assert bunty["provider"] == "google_ai_studio"
    assert bunty["voice_name"] == "Puck"
    assert bunty["style_prompt"] == "Playful, street-smart delivery."
    assert bunty["model"] == "gemini-3.8-flash-lite-tts"
    # boss has no voice_name override: the prebuilt default (Fenrir) applies.
    assert boss["voice_name"] == "Fenrir"
    assert boss["style_prompt"] == ""


def test_resolve_speaker_voice_google_via_cast_voices_entry():
    cast_voices = {
        "rohan": {"voice_name": "Charon", "provider": "google_ai_studio", "style_prompt": "Pragmatic."},
    }
    with (
        patch.object(voice_layer, "get_channel_voices", return_value={}),
        patch.object(voice_layer, "get_persisted_cast_map", return_value={}),
    ):
        resolved = voice_layer.resolve_speaker_voice("rohan", cast_voices=cast_voices)
    assert resolved["provider"] == "google_ai_studio"
    assert resolved["voice_name"] == "Charon"
    assert resolved["style_prompt"] == "Pragmatic."


def test_google_ai_studio_request_preserves_mixed_unicode():
    text = "Bunty ne boss ki deadline pe promotion discuss kar di, aur salary bhi badalna tha."
    body = tts_providers.build_google_ai_studio_request(
        text, "Puck", model="gemini-3.8-flash-lite-tts", style_prompt="Playful.",
    )
    sent = body["contents"][0]["parts"][0]["text"]
    assert sent == text
    assert "deadline" in sent and "promotion" in sent
    assert body["generationConfig"]["speechConfig"]["voiceConfig"]["voice"] == "Puck"
    assert body["contents"][0]["parts"][0]["speech_metadata"]["style"] == "Playful."
    assert body["generationConfig"]["responseModalities"] == ["AUDIO"]
    assert tts_providers.google_ai_studio_tts_url("gemini-3.8-flash-lite-tts").endswith(
        "/gemini-3.8-flash-lite-tts:generateContent"
    )


def test_prepare_tts_text_keeps_unicode():
    text = "नमस्ते दुनिया, promotion और deadline clear हैं।"
    assert voice_layer.prepare_tts_text(text) == text
    assert voice_layer.prepare_tts_text("  hi  ") == "hi"
    assert voice_layer.prepare_tts_text("") == ""


def test_google_ai_studio_tts_writes_wav_and_uses_key(monkeypatch, tmp_path):
    import base64
    from types import SimpleNamespace

    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None, **kwargs):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        wav = b"RIFF-fake-wav" + b"\x00" * 32
        payload = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "inlineData": {
                                    "mimeType": "audio/wav",
                                    "data": base64.b64encode(wav).decode("ascii"),
                                }
                            }
                        ]
                    }
                }
            ]
        }
        return SimpleNamespace(status_code=200, json=lambda: payload)

    monkeypatch.setenv("GEMINI_API_KEY", "gemini-key")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    out = tmp_path / "line_001_raw.wav"
    with (
        patch.object(tts_providers, "google_ai_studio_keys", return_value=["gemini-key"]),
        patch.object(voice_layer.httpx, "post", side_effect=fake_post),
    ):
        ok, reason = voice_layer._google_ai_studio_tts(
            "Namaste doston", "Kore", out, style_prompt="Calm narrator.",
        )
    assert ok is True and reason is None
    assert captured["url"].endswith("/gemini-3.8-flash-lite-tts:generateContent")
    assert captured["headers"]["x-goog-api-key"] == "gemini-key"
    assert captured["json"]["generationConfig"]["speechConfig"]["voiceConfig"]["voice"] == "Kore"
    assert out.is_file() and out.read_bytes()[:4] == b"RIFF"
    # No keys configured -> clean no_keys failure (no HTTP call).
    with patch.object(tts_providers, "google_ai_studio_keys", return_value=[]):
        ok2, reason2 = voice_layer._google_ai_studio_tts("text", "Kore", out)
    assert ok2 is False and reason2 == "no_keys"


# --- Key pool, 429 rotation/backoff, and consecutive same-speaker merging ---

def _clear_google_env(monkeypatch):
    from backend.app.core import config as app_config

    for name in (
        "GOOGLE_API_KEYS", "GEMINI_API_KEYS", "GOOGLE_API_KEY", "GEMINI_API_KEY",
        *[f"GOOGLE_API_KEY_{i}" for i in range(1, 11)],
        *[f"GEMINI_API_KEY_{i}" for i in range(1, 11)],
    ):
        monkeypatch.delenv(name, raising=False)
    return app_config


def test_google_key_pool_loading_from_env_and_numbered_vars(monkeypatch):
    app_config = _clear_google_env(monkeypatch)
    monkeypatch.setenv("GOOGLE_API_KEYS", "pool-a,pool-b\npool-a, pool-c")
    monkeypatch.setenv("GEMINI_API_KEYS", "pool-d")
    monkeypatch.setenv("GOOGLE_API_KEY_2", "pool-e")
    monkeypatch.setenv("GOOGLE_API_KEY_10", "pool-f")
    monkeypatch.setenv("GEMINI_API_KEY_3", "pool-g")
    monkeypatch.setenv("GOOGLE_API_KEY", "pool-a")  # duplicate of pool entry
    settings_patches = [
        patch.object(app_config.settings, attr, "")
        for attr in (
            "google_ai_studio_api_key", "google_ai_api_key", "google_api_keys",
            "gemini_api_keys", "google_api_key", "gemini_api_key",
        )
    ]
    for p in settings_patches:
        p.start()
    try:
        with patch.object(app_config, "get_channel_api_key", return_value="chan-a,chan-b"):
            keys = tts_providers.google_ai_studio_keys("chupchaap")
    finally:
        for p in settings_patches:
            p.stop()
    assert keys[:2] == ["chan-a", "chan-b"]
    assert len(keys) == len(set(keys))
    for expected in ("pool-a", "pool-b", "pool-c", "pool-d", "pool-e", "pool-f", "pool-g"):
        assert expected in keys


def test_gemini_key_pool_round_robin_and_cooldown():
    pool = tts_providers.GeminiKeyPool(["k1", "k2", "k3", "k1"])
    assert pool.keys == ["k1", "k2", "k3"]
    assert len(pool) == 3
    assert [pool.next_key(), pool.next_key(), pool.next_key(), pool.next_key()] == ["k1", "k2", "k3", "k1"]
    assert pool.key_index("k2") == 2
    assert pool.next_available_wait() == 0.0

    pool.mark_rate_limited("k2", cooldown_sec=22.0)
    assert not pool.is_available("k2")
    assert pool.next_key() == "k3"

    pool.mark_rate_limited("k1", cooldown_sec=22.0, error_body="Quota exceeded: 100 requests per day")
    pool.mark_rate_limited("k3", cooldown_sec=22.0)
    assert pool.next_key() is None
    wait = pool.next_available_wait()
    assert 0 < wait <= 22.0
    assert pool.rpd_exhausted["k1"] is True
    assert pool.rpd_exhausted["k2"] is False
    assert all("key" not in str(entry) or entry["index"] in (1, 2, 3) for entry in pool.describe())


def _gemini_ok_response():
    import base64
    from types import SimpleNamespace

    wav = b"RIFF-fake-wav" + b"\x00" * 32
    payload = {"candidates": [{"content": {"parts": [{"inlineData": {"data": base64.b64encode(wav).decode("ascii")}}]}}]}
    return SimpleNamespace(status_code=200, text="", json=lambda: payload)


def test_google_tts_429_fails_over_to_key2_without_sleeping(tmp_path):
    from types import SimpleNamespace

    seen_keys: list[str] = []

    def fake_post(url, headers=None, json=None, timeout=None, **kwargs):
        seen_keys.append(headers["x-goog-api-key"])
        if len(seen_keys) == 1:
            return SimpleNamespace(status_code=429, text="RESOURCE_EXHAUSTED rate limit")
        return _gemini_ok_response()

    pool = tts_providers.GeminiKeyPool(["key-one", "key-two"])
    sleeps: list[float] = []
    out = tmp_path / "line.wav"
    with (
        patch.object(voice_layer.httpx, "post", side_effect=fake_post),
        patch.object(voice_layer.time, "sleep", side_effect=lambda s: sleeps.append(s)),
    ):
        ok, reason = voice_layer._google_ai_studio_tts("hello", "Kore", out, pool=pool)
    assert ok is True and reason is None
    assert seen_keys == ["key-one", "key-two"]
    assert sleeps == []
    assert not pool.is_available("key-one")
    assert pool.key_index("key-two") == 2
    assert out.is_file()


def test_google_tts_all_429_backoff_retries_then_succeeds(tmp_path):
    from types import SimpleNamespace

    seen_keys: list[str] = []

    def fake_post(url, headers=None, json=None, timeout=None, **kwargs):
        seen_keys.append(headers["x-goog-api-key"])
        if len(seen_keys) <= 2:
            return SimpleNamespace(status_code=429, text="RESOURCE_EXHAUSTED")
        return _gemini_ok_response()

    pool = tts_providers.GeminiKeyPool(["key-one", "key-two"])
    sleeps: list[float] = []
    out = tmp_path / "line.wav"
    with (
        patch.object(voice_layer.httpx, "post", side_effect=fake_post),
        patch.object(voice_layer.time, "sleep", side_effect=lambda s: sleeps.append(s)),
    ):
        ok, reason = voice_layer._google_ai_studio_tts("hello", "Kore", out, pool=pool)
    assert ok is True and reason is None
    assert seen_keys == ["key-one", "key-two", "key-one"]
    assert len(sleeps) == 1
    assert 0 < sleeps[0] <= 22.0


def test_google_tts_all_429_exhausts_three_pool_cycles(tmp_path):
    from types import SimpleNamespace

    calls: list[str] = []

    def fake_post(url, headers=None, json=None, timeout=None, **kwargs):
        calls.append(headers["x-goog-api-key"])
        return SimpleNamespace(status_code=429, text="RESOURCE_EXHAUSTED rate limit")

    pool = tts_providers.GeminiKeyPool(["key-one", "key-two"])
    sleeps: list[float] = []
    out = tmp_path / "line.wav"
    with (
        patch.object(voice_layer.httpx, "post", side_effect=fake_post),
        patch.object(voice_layer.time, "sleep", side_effect=lambda s: sleeps.append(s)),
    ):
        ok, reason = voice_layer._google_ai_studio_tts("hello", "Kore", out, pool=pool)
    assert ok is False and reason == "http_429"
    assert calls == ["key-one", "key-two"] * 3
    assert len(sleeps) == 2
    assert all(0 < s <= 22.0 for s in sleeps)


def test_group_consecutive_same_speaker_and_char_weighted_boundaries():
    narrator_key = ("kabir", "Kore", "gemini-3.8-flash-lite-tts", "")
    other_key = ("bunty", "Puck", "gemini-3.8-flash-lite-tts", "")
    scenes = [
        {"speaker": "narrator", "voiceover": "one"},
        {"speaker": "kabir", "voiceover": "two two"},
        {"speaker": "narrator", "voiceover": "three"},
        {"speaker": "bunty", "voiceover": "four"},
        {"speaker": "narrator", "voiceover": "five"},
        {"speaker": "boss", "voiceover": ""},
    ]
    keys = [narrator_key, narrator_key, narrator_key, other_key, narrator_key, None]
    groups = voice_layer.group_consecutive_same_speaker_groups(scenes, keys)
    assert groups == [[0, 1, 2], [3], [4], [5]]

    bounds = voice_layer._compute_merge_boundaries(["aaaa", "bb", "cccccc"], 12.0)
    assert bounds[0][0] == 0.0 and bounds[-1][1] == 12.0
    assert bounds[0][1] == bounds[1][0] and bounds[1][1] == bounds[2][0]
    assert bounds[0][1] == 4.0  # 4/(4+2+6) of 12s
    assert bounds[1][1] == 6.0


def test_consecutive_same_speaker_merging_reduces_google_calls(tmp_path):
    from types import SimpleNamespace

    calls: list[tuple[str, str]] = []
    ffmpeg_calls: list[list[str]] = []

    def fake_google(text, voice_name, out_wav, channel_id=None, style_prompt="", model=None, pool=None, **kwargs):
        calls.append((text, voice_name))
        Path(out_wav).parent.mkdir(parents=True, exist_ok=True)
        Path(out_wav).write_bytes(b"RIFF-fake-wav-bytes")
        return True, None

    def fake_ffmpeg(args):
        ffmpeg_calls.append(list(args))
        out = Path(args[-1])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"RIFF-fake-wav-bytes")
        return SimpleNamespace(returncode=0, stderr="")

    durations = {
        "merged_001_003_raw.wav": 6.0,
        "line_001.wav": 2.0, "line_002.wav": 2.0, "line_003.wav": 2.0,
    }

    def fake_probe(path):
        return {"duration": durations.get(Path(path).name, 2.0)}

    scenes = [
        {"speaker": "narrator", "voiceover": "Narrator beat one", "expr": "neutral", "duration": 2.0},
        {"speaker": "narrator", "voiceover": "Narrator beat two", "expr": "neutral", "duration": 2.0},
        {"speaker": "narrator", "voiceover": "Narrator beat three", "expr": "neutral", "duration": 2.0},
        {"speaker": "bunty", "voiceover": "Bunty line four", "expr": "smug", "duration": 2.0},
        {"speaker": "boss", "voiceover": "Boss line five", "expr": "angry", "duration": 2.0},
        {"speaker": "bunty", "voiceover": "Bunty line six", "expr": "smug", "duration": 2.0},
        {"speaker": "boss", "voiceover": "Boss line seven", "expr": "angry", "duration": 2.0},
        {"speaker": "female", "voiceover": "Female line eight", "expr": "neutral", "duration": 2.0},
        {"speaker": "narrator", "voiceover": "Narrator closing line", "expr": "neutral", "duration": 2.0},
    ]
    job_dir = tmp_path / "job"
    with (
        patch.object(voice_layer, "_google_ai_studio_tts", side_effect=fake_google),
        patch.object(voice_layer, "run_ffmpeg", side_effect=fake_ffmpeg),
        patch.object(voice_layer, "probe", side_effect=fake_probe),
        patch.object(voice_layer, "get_channel_voices", return_value={}),
    ):
        result = voice_layer.synthesize(
            scenes, job_dir, channel_id="chupchaap", cast_roster={}, tts_engine="google_ai_studio",
        )

    # 9 scenes: first 3 consecutive Narrator scenes collapse into 1 call -> 7 calls total.
    assert len(calls) == 7
    assert calls[0][0] == "Narrator beat one\n\nNarrator beat two\n\nNarrator beat three"
    assert calls[0][1] == "Kore"
    assert [(c[0]) for c in calls[1:]] == [s["voiceover"] for s in scenes[3:]]

    assets = job_dir / "assets"
    for i in range(1, 10):
        assert (assets / f"line_{i:03d}.wav").is_file(), i
        assert (assets / f"scene_{i:02d}_norm.wav").is_file(), i
    vos = result["voiceovers"]
    assert len(vos) == 9
    assert all(v["provider"] == "google_ai_studio" for v in vos)
    assert [v["duration"] for v in vos] == [2.0] * 9
    assert result["provider_used"] == "google_ai_studio"
    # Merged audio was sliced with -ss/-to before per-scene polish.
    assert any("-ss" in c and "-to" in c for c in ffmpeg_calls)
