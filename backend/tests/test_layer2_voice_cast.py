"""Layer 2 voice upgrade tests: Cast Studio voice resolution, per-speaker provider routing,
per-line caching, FFmpeg polish/stitch command assembly, and BGM ducking (external TTS mocked)."""
from __future__ import annotations

import base64
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

import pytest

from backend.app.layers import voice as voice_layer


def _fake_ffmpeg(calls: list[list[str]]):
    def fake(args: list[str]):
        calls.append(list(args))
        out = Path(args[-1])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"RIFF-fake-wav-bytes")
        return SimpleNamespace(returncode=0, stderr="")

    return fake


def _fake_probe(durations: dict[str, float]):
    def fake_probe(path: Path):
        return {"duration": durations.get(Path(path).name, 2.0)}

    return fake_probe


def _fake_elevenlabs(calls: list[tuple[str, str]]):
    def fake(text: str, voice_id: str, out_mp3: Path, channel_id: str | None = None):
        calls.append((text, voice_id))
        Path(out_mp3).parent.mkdir(parents=True, exist_ok=True)
        Path(out_mp3).write_bytes(b"fake-mp3-bytes")
        return True, None

    return fake


def _fake_edge(calls: list[tuple[str, str]]):
    def fake(text: str, voice: str, out_mp3: Path) -> bool:
        calls.append((text, voice))
        Path(out_mp3).parent.mkdir(parents=True, exist_ok=True)
        Path(out_mp3).write_bytes(b"fake-edge-bytes" * 16)
        return True

    return fake


def test_seeded_defaults_and_canonical_aliases():
    assert voice_layer.DEFAULT_CAST_VOICES["kabir"] == "P1bg08DkjqiVEzOn76yG"
    assert voice_layer.DEFAULT_CAST_VOICES["narrator"] == "P1bg08DkjqiVEzOn76yG"
    assert voice_layer.DEFAULT_CAST_VOICES["viraj"] == "P1bg08DkjqiVEzOn76yG"
    assert voice_layer.DEFAULT_CAST_VOICES["bunty"] == "FZkK3TvQ0pjyDmT8fzIW"
    assert voice_layer.DEFAULT_CAST_VOICES["boss"] == "ypnkIsDASPgHZuanrF0q"
    assert voice_layer.DEFAULT_CAST_VOICES["coworker"] == "OiDq2PXwmZTgNDudiUEo"
    assert voice_layer.DEFAULT_CAST_VOICES["rohan"] == "OiDq2PXwmZTgNDudiUEo"

    assert voice_layer.canonical_speaker_id("narrator") == "kabir"
    assert voice_layer.canonical_speaker_id("viraj") == "kabir"
    assert voice_layer.canonical_speaker_id("Rahul") == "kabir"
    assert voice_layer.canonical_speaker_id("rohan") == "coworker"
    assert voice_layer.canonical_speaker_id("coworker") == "coworker"

    with patch.object(voice_layer, "get_channel_voices", return_value={}):
        resolved = voice_layer.resolve_speaker_voice("rohan", cast_roster={})
    assert resolved == {
        "speaker": "rohan",
        "canonical_id": "coworker",
        "voice_id": "OiDq2PXwmZTgNDudiUEo",
        "provider": "elevenlabs",
    }


def test_cast_studio_roster_resolution_and_loader():
    roster = {
        "viraj": {"id": "viraj", "voice_id": "roster-kabir-voice", "provider": "elevenlabs"},
        "boss": {"id": "boss", "voice_id": "vijay", "provider": "sarvam"},
    }
    with patch.object(voice_layer, "get_channel_voices", return_value={}):
        # Narrator aliases onto the Cast Studio `viraj` record.
        kabir = voice_layer.resolve_speaker_voice("narrator", cast_roster=roster)
        boss = voice_layer.resolve_speaker_voice("boss", cast_roster=roster)
        # Default path loads the persisted Cast Studio roster via get_persisted_cast_map.
        with patch.object(voice_layer, "get_persisted_cast_map", return_value=roster):
            loaded = voice_layer.resolve_speaker_voice("kabir")
    assert kabir["voice_id"] == "roster-kabir-voice"
    assert kabir["canonical_id"] == "kabir"
    assert boss["voice_id"] == "vijay"
    assert boss["provider"] == "sarvam"
    assert loaded["voice_id"] == "roster-kabir-voice"


def test_voice_precedence_explicit_roster_channel_seeded():
    roster = {"bunty": {"id": "bunty", "voice_id": "roster-bunty"}}
    with patch.object(
        voice_layer,
        "get_channel_voices",
        return_value={"boss": "channel-boss", "bunty": "channel-bunty"},
    ):
        explicit = voice_layer.resolve_speaker_voice(
            "boss", cast_roster=roster, cast_voices={"boss": "explicit-boss"},
        )
        roster_win = voice_layer.resolve_speaker_voice("bunty", cast_roster=roster)
        seeded = voice_layer.resolve_speaker_voice("narrator", cast_roster=roster)
    assert explicit["voice_id"] == "explicit-boss"
    assert roster_win["voice_id"] == "roster-bunty"
    assert seeded["voice_id"] == "P1bg08DkjqiVEzOn76yG"


def test_elevenlabs_multi_key_failover(tmp_path: Path):
    seen_keys: list[str] = []

    def fake_post(url: str, headers=None, json=None, timeout=None, **kwargs):
        seen_keys.append(headers["xi-api-key"])
        if len(seen_keys) == 1:
            return SimpleNamespace(status_code=401, content=b"denied")
        return SimpleNamespace(status_code=200, content=b"x" * 900)

    out = tmp_path / "line.mp3"
    with (
        patch.object(voice_layer, "get_channel_api_key", return_value="key-one,key-two"),
        patch.object(voice_layer.settings, "elevenlabs_api_key", ""),
        patch.object(voice_layer.httpx, "post", side_effect=fake_post),
    ):
        ok, _reason = voice_layer._elevenlabs_tts("hello line", "anyVoiceId1234567890", out, channel_id="chupchaap")
    assert ok is True
    assert seen_keys == ["key-one", "key-two"]
    assert out.is_file() and out.stat().st_size == 900


def test_elevenlabs_selection_and_visible_fallback_reason(tmp_path: Path):
    el_calls: list[tuple[str, str]] = []
    edge_calls: list[tuple[str, str]] = []
    ffmpeg_calls: list[list[str]] = []
    durations = {"line_001.wav": 2.0}

    def failing_elevenlabs(text: str, voice_id: str, out_mp3: Path, channel_id: str | None = None):
        el_calls.append((text, voice_id))
        return False, "http_401"

    scenes = [
        {"speaker": "kabir", "voiceover": "Kabir speaks here", "expr": "neutral", "duration": 2.0},
    ]
    job_dir = tmp_path / "job"
    with (
        patch.object(voice_layer, "_elevenlabs_tts", side_effect=failing_elevenlabs),
        patch.object(voice_layer, "_edge_tts", side_effect=_fake_edge(edge_calls)),
        patch.object(voice_layer, "run_ffmpeg", side_effect=_fake_ffmpeg(ffmpeg_calls)),
        patch.object(voice_layer, "probe", side_effect=_fake_probe(durations)),
        patch.object(voice_layer, "get_channel_voices", return_value={}),
    ):
        result = voice_layer.synthesize(
            scenes, job_dir, channel_id="chupchaap", cast_roster={}, tts_engine="elevenlabs",
        )

    # ElevenLabs was selected and attempted for the resolved cast voice.
    assert el_calls == [("Kabir speaks here", "P1bg08DkjqiVEzOn76yG")]
    # The silent Edge-TTS fallback must now be visible.
    assert edge_calls == [("Kabir speaks here", "hi-IN-MadhurNeural")]
    assert result["provider_used"] == "edge-tts"
    assert result["engine"] == "edge-tts"
    assert result["fallback_reason"] == "http_401"
    vo = result["voiceovers"][0]
    assert vo["provider"] == "edge-tts"
    assert vo["engine"] == "edge-tts"
    assert vo["fallback_reason"] == "http_401"
    assert vo["voice_id"] == "P1bg08DkjqiVEzOn76yG"


def test_sarvam_tts_decodes_audio_and_maps_speaker(tmp_path: Path):
    captured: dict = {}
    audio_bytes = b"y" * 800

    def fake_post(url: str, headers=None, json=None, timeout=None, **kwargs):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        return SimpleNamespace(
            status_code=200,
            json=lambda: {"audios": [base64.b64encode(audio_bytes).decode("ascii")]},
        )

    out = tmp_path / "sarvam_raw.mp3"
    with (
        patch.object(voice_layer, "get_channel_api_key", return_value="sarvam-key"),
        patch.object(voice_layer.httpx, "post", side_effect=fake_post),
    ):
        ok = voice_layer._sarvam_tts(
            "Namaste duniya", "", out, channel_id="chupchaap", lang="hinglish", canonical_id="boss",
        )
    assert ok is True
    assert captured["url"] == voice_layer.SARVAM_TTS_URL
    assert captured["headers"]["api-subscription-key"] == "sarvam-key"
    assert captured["json"]["speaker"] == "vijay"
    assert captured["json"]["target_language_code"] == "hi-IN"
    assert out.read_bytes() == audio_bytes


def test_ffmpeg_polish_concat_and_gap_assembly():
    polish = voice_layer.build_polish_command(Path("in.mp3"), Path("out.wav"))
    joined = " ".join(polish)
    assert (
        "silenceremove=start_periods=1:start_threshold=-45dB:"
        "stop_periods=-1:stop_duration=0.12:stop_threshold=-45dB"
    ) in joined
    assert "loudnorm=I=-14:TP=-1.5:LRA=11" in joined
    assert "-ar" in polish and polish[polish.index("-ar") + 1] == "44100"
    assert "-ac" in polish and polish[polish.index("-ac") + 1] == "2"

    concat = voice_layer.build_concat_command(
        [Path("line_001.wav"), Path("line_002.wav"), Path("line_003.wav")],
        [0.10, 0.05],
        Path("voice_master.wav"),
    )
    joined = " ".join(concat)
    assert joined.count("anullsrc=r=44100:cl=stereo") == 2
    assert "concat=n=5:v=0:a=1[aout]" in joined
    assert "-t" in concat and "0.100" in concat and "0.050" in concat

    bunty = {"speaker": "bunty", "voiceover": "one"}
    boss = {"speaker": "boss", "voiceover": "two"}
    boss_fast = {"speaker": "boss", "voiceover": "three", "interruption": True}
    assert voice_layer._gap_seconds(bunty, boss) == 0.10
    assert voice_layer._gap_seconds(boss, boss_fast) == 0.05
    assert voice_layer._gap_seconds(boss, {"speaker": "boss", "voiceover": "again"}) == 0.05
    assert voice_layer._gap_seconds(bunty, {**boss, "gap_ms": 250}) == 0.25
    assert voice_layer._gap_seconds(None, boss) == 0.0


def test_per_speaker_generation_line_cache_and_exact_timestamps(tmp_path: Path):
    el_calls: list[tuple[str, str]] = []
    edge_calls: list[tuple[str, str]] = []
    ffmpeg_calls: list[list[str]] = []
    durations = {"line_001.wav": 2.0, "line_002.wav": 3.0, "line_003.wav": 1.5}
    scenes = [
        {"speaker": "bunty", "voiceover": "Bunty first line", "expr": "smug", "duration": 2.0},
        {"speaker": "boss", "voiceover": "Boss reply line", "expr": "angry", "duration": 3.0},
        {"speaker": "boss", "voiceover": "Boss continues here", "expr": "angry", "duration": 1.5},
    ]
    job_dir = tmp_path / "job"

    with (
        patch.object(voice_layer, "_elevenlabs_tts", side_effect=_fake_elevenlabs(el_calls)),
        patch.object(voice_layer, "_edge_tts", side_effect=_fake_edge(edge_calls)),
        patch.object(voice_layer, "run_ffmpeg", side_effect=_fake_ffmpeg(ffmpeg_calls)),
        patch.object(voice_layer, "probe", side_effect=_fake_probe(durations)),
        patch.object(voice_layer, "get_channel_voices", return_value={}),
    ):
        result = voice_layer.synthesize(scenes, job_dir, channel_id="chupchaap", cast_roster={})

    assert el_calls == [
        ("Bunty first line", "FZkK3TvQ0pjyDmT8fzIW"),
        ("Boss reply line", "ypnkIsDASPgHZuanrF0q"),
        ("Boss continues here", "ypnkIsDASPgHZuanrF0q"),
    ]
    assert edge_calls == []
    assets = job_dir / "assets"
    for name in ("line_001.wav", "line_002.wav", "line_003.wav", "scene_01_norm.wav", "voice_master.wav"):
        assert (assets / name).is_file(), name

    vos = result["voiceovers"]
    assert [(v["start_s"], v["end_s"], v["duration"]) for v in vos] == [
        (0.0, 2.0, 2.0),
        (2.1, 5.1, 3.0),
        (5.15, 6.65, 1.5),
    ]
    assert [v["gap_before_s"] for v in vos] == [0.0, 0.1, 0.05]
    assert [v["voice_id"] for v in vos] == [
        "FZkK3TvQ0pjyDmT8fzIW", "ypnkIsDASPgHZuanrF0q", "ypnkIsDASPgHZuanrF0q",
    ]
    assert result["duration"] == pytest.approx(6.65)
    assert result["words"][0]["s"] >= 0.0
    bunty_words = [w for w in result["words"] if w["speaker"] == "bunty"]
    assert bunty_words[-1]["e"] <= 2.0

    # Every generated clip went through the polish filter chain.
    polish_args = [" ".join(c) for c in ffmpeg_calls if any("silenceremove" in a for a in c)]
    assert len(polish_args) == 3
    assert all("loudnorm=I=-14:TP=-1.5:LRA=11" in c for c in polish_args)

    # Second run hits the per-line cache: no provider is charged again for unchanged lines.
    with (
        patch.object(voice_layer, "_elevenlabs_tts", side_effect=_fake_elevenlabs(el_calls)),
        patch.object(voice_layer, "_edge_tts", side_effect=_fake_edge(edge_calls)),
        patch.object(voice_layer, "run_ffmpeg", side_effect=_fake_ffmpeg(ffmpeg_calls)),
        patch.object(voice_layer, "probe", side_effect=_fake_probe(durations)),
        patch.object(voice_layer, "get_channel_voices", return_value={}),
    ):
        again = voice_layer.synthesize(scenes, job_dir, channel_id="chupchaap", cast_roster={})
    assert len(el_calls) == 3
    assert all(v["cache_hit"] for v in again["voiceovers"])

    # Editing one line re-spends credits on that line only.
    edited = [dict(s) for s in scenes]
    edited[1]["voiceover"] = "Boss reply rewritten"
    with (
        patch.object(voice_layer, "_elevenlabs_tts", side_effect=_fake_elevenlabs(el_calls)),
        patch.object(voice_layer, "_edge_tts", side_effect=_fake_edge(edge_calls)),
        patch.object(voice_layer, "run_ffmpeg", side_effect=_fake_ffmpeg(ffmpeg_calls)),
        patch.object(voice_layer, "probe", side_effect=_fake_probe(durations)),
        patch.object(voice_layer, "get_channel_voices", return_value={}),
    ):
        voice_layer.synthesize(edited, job_dir, channel_id="chupchaap", cast_roster={})
    assert el_calls[3:] == [("Boss reply rewritten", "ypnkIsDASPgHZuanrF0q")]


def test_sarvam_roster_provider_mixing(tmp_path: Path):
    el_calls: list[tuple[str, str]] = []
    sarvam_calls: list[tuple[str, str]] = []
    ffmpeg_calls: list[list[str]] = []

    def fake_sarvam(text, voice_id, out_wav, channel_id=None, lang="hinglish", canonical_id=""):
        sarvam_calls.append((text, voice_id))
        Path(out_wav).parent.mkdir(parents=True, exist_ok=True)
        Path(out_wav).write_bytes(b"sarvam-bytes")
        return True

    roster = {"boss": {"id": "boss", "voice_id": "vijay", "provider": "sarvam"}}
    scenes = [
        {"speaker": "boss", "voiceover": "Boss speaks via Sarvam", "expr": "angry", "duration": 2.0},
        {"speaker": "bunty", "voiceover": "Bunty speaks via ElevenLabs", "expr": "smug", "duration": 2.0},
    ]
    durations = {"line_001.wav": 2.0, "line_002.wav": 2.0}
    with (
        patch.object(voice_layer, "_sarvam_tts", side_effect=fake_sarvam),
        patch.object(voice_layer, "_elevenlabs_tts", side_effect=_fake_elevenlabs(el_calls)),
        patch.object(voice_layer, "run_ffmpeg", side_effect=_fake_ffmpeg(ffmpeg_calls)),
        patch.object(voice_layer, "probe", side_effect=_fake_probe(durations)),
        patch.object(voice_layer, "get_channel_voices", return_value={}),
    ):
        result = voice_layer.synthesize(
            scenes, tmp_path / "job", channel_id="chupchaap", cast_roster=roster,
        )

    assert sarvam_calls == [("Boss speaks via Sarvam", "vijay")]
    assert el_calls == [("Bunty speaks via ElevenLabs", "FZkK3TvQ0pjyDmT8fzIW")]
    assert [v["provider"] for v in result["voiceovers"]] == ["sarvam", "elevenlabs"]
    assert result["engine"] == "sarvam+elevenlabs"


def test_retake_regenerates_only_one_line(tmp_path: Path):
    el_calls: list[tuple[str, str]] = []
    ffmpeg_calls: list[list[str]] = []
    durations = {"line_001.wav": 2.0, "line_002.wav": 3.0}
    scenes = [
        {"speaker": "bunty", "voiceover": "Keep this line", "expr": "smug", "duration": 2.0},
        {"speaker": "boss", "voiceover": "Old boss line", "expr": "angry", "duration": 3.0},
    ]
    job_dir = tmp_path / "job"
    with (
        patch.object(voice_layer, "_elevenlabs_tts", side_effect=_fake_elevenlabs(el_calls)),
        patch.object(voice_layer, "run_ffmpeg", side_effect=_fake_ffmpeg(ffmpeg_calls)),
        patch.object(voice_layer, "probe", side_effect=_fake_probe(durations)),
        patch.object(voice_layer, "get_channel_voices", return_value={}),
    ):
        voice_layer.synthesize(scenes, job_dir, channel_id="chupchaap", cast_roster={})
        assert len(el_calls) == 2
        scenes[1]["voiceover"] = "New boss line"
        result = voice_layer.retake_scene(
            scenes, 1, job_dir, channel_id="chupchaap", cast_roster={},
        )

    assert el_calls[2:] == [("New boss line", "ypnkIsDASPgHZuanrF0q")]
    assert result["retake_index"] == 1
    assert result["voiceovers"][0]["start_s"] == 0.0
    assert result["voiceovers"][1]["start_s"] == pytest.approx(2.1)


def test_bgm_ducking_command_and_mix(tmp_path: Path):
    voice_wav = tmp_path / "voice_master.wav"
    voice_wav.write_bytes(b"voice")
    bgm = tmp_path / "bgm.mp3"
    bgm.write_bytes(b"bgm")

    cmd = voice_layer.build_bgm_duck_command(voice_wav, bgm, tmp_path / "mixed.wav", duration=10.0)
    joined = " ".join(cmd)
    assert "sidechaincompress" in joined
    assert "ratio=12" in joined
    assert "asplit=2[voice][sc]" in joined

    ffmpeg_calls: list[list[str]] = []
    with patch.object(voice_layer, "run_ffmpeg", side_effect=_fake_ffmpeg(ffmpeg_calls)):
        mixed = voice_layer.mix_bgm_under_voice(voice_wav, bgm, duration=10.0)
    assert mixed is not None and mixed.is_file()
    assert mixed.name == "voice_master_with_bgm.wav"

    with patch.object(voice_layer, "run_ffmpeg", side_effect=_fake_ffmpeg(ffmpeg_calls)):
        assert voice_layer.mix_bgm_under_voice(voice_wav, tmp_path / "missing.mp3") is None

    # synthesize() wires a present BGM track into a ducked mix next to the pure-voice master.
    el_calls: list[tuple[str, str]] = []
    ffmpeg_calls = []
    durations = {"line_001.wav": 2.0}
    scenes = [{"speaker": "narrator", "voiceover": "Kabir opens the story", "expr": "proud", "duration": 2.0}]
    with (
        patch.object(voice_layer, "_elevenlabs_tts", side_effect=_fake_elevenlabs(el_calls)),
        patch.object(voice_layer, "run_ffmpeg", side_effect=_fake_ffmpeg(ffmpeg_calls)),
        patch.object(voice_layer, "probe", side_effect=_fake_probe(durations)),
        patch.object(voice_layer, "get_channel_voices", return_value={}),
    ):
        result = voice_layer.synthesize(
            scenes, tmp_path / "job", channel_id="chupchaap", cast_roster={}, bgm_path=str(bgm),
        )
    assert result["bgm_ducked"] is True
    assert Path(result["bgm_mix_wav"]).is_file()


def test_cast_record_provider_roundtrip():
    from backend.app.api.routes.assets import CastMemberPayload, _normalize_cast_record

    record = _normalize_cast_record({"id": "Boss", "name": "Boss", "voice_id": "v1", "provider": "sarvam"})
    assert record["provider"] == "sarvam"
    assert record["voice_id"] == "v1"

    fallback = _normalize_cast_record({"id": "bunty", "provider": "not-a-provider"})
    assert fallback["provider"] == "elevenlabs"

    payload = CastMemberPayload(name="Boss", voice_id="v1", provider="sarvam")
    assert _normalize_cast_record(payload.model_dump())["provider"] == "sarvam"


# --- New tests for upgrades ---

def test_clip_stitcher_normalize_and_concat_commands(tmp_path: Path):
    from backend.app.layers import clip_stitcher as cs

    src = tmp_path / "input.mp4"
    dst = tmp_path / "output_norm.mp4"
    src.write_bytes(b"fake")

    # Test normalize command structure
    norm_cmd = cs.build_normalize_command(src, dst)
    joined = " ".join(norm_cmd)
    assert f"scale={cs.TARGET_WIDTH}:{cs.TARGET_HEIGHT}" in joined
    assert f"pad={cs.TARGET_WIDTH}:{cs.TARGET_HEIGHT}" in joined
    assert f"fps={cs.TARGET_FPS}" in joined
    assert f"format={cs.TARGET_PIX_FMT}" in joined
    assert f"-r {cs.TARGET_FPS}" in joined
    assert "-c:v" in norm_cmd and norm_cmd[norm_cmd.index("-c:v") + 1] == cs.TARGET_VIDEO_CODEC
    assert "-c:a" in norm_cmd and norm_cmd[norm_cmd.index("-c:a") + 1] == cs.TARGET_AUDIO_CODEC
    assert "-ar" in norm_cmd and norm_cmd[norm_cmd.index("-ar") + 1] == str(cs.TARGET_AUDIO_RATE)
    assert "-ac" in norm_cmd and norm_cmd[norm_cmd.index("-ac") + 1] == str(cs.TARGET_AUDIO_CHANNELS)

    # Test concat command structure (copy mode)
    clip1 = tmp_path / "clip1_norm.mp4"
    clip2 = tmp_path / "clip2_norm.mp4"
    clip1.write_bytes(b"x")
    clip2.write_bytes(b"x")
    out = tmp_path / "stitched.mp4"
    concat_cmd = cs.build_concat_command([clip1, clip2], out)
    joined = " ".join(concat_cmd)
    assert "-f concat" in joined
    assert "-safe 0" in joined
    assert "-c copy" in joined

    # Test concat re-encode fallback
    reencode_cmd = cs.build_concat_reencode_command([clip1, clip2], out)
    joined = " ".join(reencode_cmd)
    assert "-c:v" in reencode_cmd
    assert "-c:a" in reencode_cmd


def test_seo_metadata_generator_structure():
    from backend.app.layers import publish as pub

    # Test sanitize_publish_pack produces all new fields
    raw_pack = {
        "youtube": {"title": "Test Title", "description": "Test Desc", "tags": ["tag1", "tag2"]},
        "youtube_shorts": {
            "title": "Shorts Title",
            "description": "Shorts Desc",
            "tags": ["shorts1", "shorts2"],
            "hashtags": ["shorts", "viral", "trending"],
        },
        "instagram": {"first_line": "IG Hook", "caption": "IG Body", "hashtags": ["ig1", "ig2"]},
        "instagram_reels": {
            "first_line": "Reels Hook",
            "caption": "Reels Body",
            "hashtags": ["reels1", "reels2", "reels3", "reels4", "reels5"],
            "audio_name": "Trending Audio",
            "cover_text": "COVER TEXT",
        },
        "pinned_comment": "Pinned comment here",
    }

    sanitized = pub.sanitize_publish_pack(raw_pack, fallback_title="Fallback")

    # Verify YouTube fields
    assert sanitized["youtube"]["title"] == "Test Title"
    assert sanitized["youtube"]["description"] == "Test Desc"
    assert sanitized["youtube"]["tags"] == ["tag1", "tag2"]

    # Verify YouTube Shorts fields
    assert sanitized["youtube_shorts"]["title"] == "Shorts Title"
    assert sanitized["youtube_shorts"]["description"] == "Shorts Desc"
    assert sanitized["youtube_shorts"]["tags"] == ["shorts1", "shorts2"]
    assert sanitized["youtube_shorts"]["hashtags"] == ["shorts", "viral", "trending"]

    # Verify Instagram fields
    assert sanitized["instagram"]["first_line"] == "IG Hook"
    assert sanitized["instagram"]["caption"] == "IG Body"
    assert sanitized["instagram"]["hashtags"] == ["ig1", "ig2"]

    # Verify Instagram Reels fields
    assert sanitized["instagram_reels"]["first_line"] == "Reels Hook"
    assert sanitized["instagram_reels"]["caption"] == "Reels Body"
    assert sanitized["instagram_reels"]["hashtags"] == ["reels1", "reels2", "reels3", "reels4", "reels5"]
    assert sanitized["instagram_reels"]["audio_name"] == "Trending Audio"
    assert sanitized["instagram_reels"]["cover_text"] == "COVER TEXT"

    # Verify pinned comment
    assert sanitized["pinned_comment"] == "Pinned comment here"


def test_seo_fallback_includes_new_fields():
    from backend.app.layers import publish as pub

    # Test fallback path includes all new fields
    fallback = pub.sanitize_publish_pack(
        {
            "youtube": {"title": "Fallback Title", "description": "Fallback Desc", "tags": ["fallback"]},
            "instagram": {"first_line": "Fallback IG", "caption": "Fallback IG Body", "hashtags": ["fallback"]},
        },
        fallback_title="Fallback Title",
    )

    # All new fields should exist with empty/derived values
    assert "youtube_shorts" in fallback
    assert "instagram_reels" in fallback
    assert fallback["youtube_shorts"]["title"] == "Fallback Title"
    assert fallback["youtube_shorts"]["hashtags"] == ["fallback"]
    assert fallback["instagram_reels"]["first_line"] == "Fallback IG"  # falls back to IG first_line
    assert fallback["instagram_reels"]["hashtags"] == ["fallback"]
    assert fallback["instagram_reels"]["audio_name"] == ""
    assert fallback["instagram_reels"]["cover_text"] == ""


def test_scene_wise_audio_upload_normalizes_updates_duration_and_rebuilds_master(tmp_path: Path):
    scenes = [
        {"speaker": "narrator", "voiceover": "Scene one line", "expr": "neutral", "duration": 2.0},
        {"speaker": "boss", "voiceover": "Scene two line", "expr": "angry", "duration": 1.0},
        {"speaker": "boss", "voiceover": "Scene three line", "expr": "angry", "duration": 4.0},
    ]
    job_dir = tmp_path / "job"
    assets = job_dir / "assets"
    assets.mkdir(parents=True)
    (assets / "line_001.wav").write_bytes(b"clip-one")
    raw = tmp_path / "scene-two.mp3"
    raw.write_bytes(b"fake mp3 bytes")

    ffmpeg_calls: list[list[str]] = []
    durations = {"line_001.wav": 2.0, "line_002.wav": 1.5}

    with (
        patch.object(voice_layer, "run_ffmpeg", side_effect=_fake_ffmpeg(ffmpeg_calls)),
        patch.object(voice_layer, "probe", side_effect=_fake_probe(durations)),
    ):
        result = voice_layer.upload_scene_audio(scenes, 1, job_dir, raw)

    # Scene 2 was normalized into its standard slot line_002.wav (48kHz stereo PCM wav).
    assert (assets / "line_002.wav").is_file()
    norm_calls = [c for c in ffmpeg_calls if any(str(a).endswith("line_002.wav") for a in c)]
    assert norm_calls, ffmpeg_calls
    norm_args = norm_calls[0]
    assert norm_args[norm_args.index("-ar") + 1] == "48000"
    assert norm_args[norm_args.index("-ac") + 1] == "2"
    assert norm_args[norm_args.index("-c:a") + 1] == "pcm_s16le"
    filt = norm_args[norm_args.index("-af") + 1]
    assert "silenceremove" in filt
    assert "start_duration=0.05" in filt
    assert "stop_duration=0.05" in filt

    # Scene metadata updated from the probed normalized wav.
    assert scenes[1]["provider"] == "custom_scene_upload"
    assert scenes[1]["audio_filename"] == "line_002.wav"
    assert scenes[1]["duration"] == 1.5

    # voice_master.wav rebuilt from the available scene clips (scene 3 has no audio yet).
    assert (assets / "voice_master.wav").is_file()
    concat_calls = [c for c in ffmpeg_calls if any(str(a).endswith("voice_master.wav") for a in c)]
    assert concat_calls
    concat_joined = " ".join(concat_calls[0])
    assert "line_001.wav" in concat_joined
    assert "line_002.wav" in concat_joined
    assert (job_dir / "words.json").is_file()

    vos = result["voiceovers"]
    assert [v["scene"] for v in vos] == [1, 2]
    assert vos[0]["start_s"] == 0.0
    assert vos[0]["end_s"] == 2.0
    # inter-scene gap (narrator -> boss = 0.10s) then scene 2 span [2.1, 3.6]
    assert vos[1]["start_s"] == pytest.approx(2.1)
    assert vos[1]["end_s"] == pytest.approx(3.6)
    assert vos[1]["duration"] == 1.5
    assert vos[1]["provider"] == "custom_scene_upload"
    assert vos[1]["engine"] == "custom_scene_upload"
    assert result["duration"] == pytest.approx(3.6)
