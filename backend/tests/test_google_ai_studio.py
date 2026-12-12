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
