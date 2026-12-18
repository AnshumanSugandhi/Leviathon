"""Unit tests for the Instagram credential env aliases and config-status parity.

Covers the bug found in docs/MORNING_BRIEFING.md:
- `IG_TOKEN_<CHANNEL>` / `IG_ACCESS_TOKEN_<CHANNEL>` (token) and `IG_USER_ID_<CHANNEL>`
  (user id) must resolve for a channel, with case-insensitive channel matching and
  engine-suffixed channel ids ("deadlock_2d" -> "deadlock").
- `GET /api/instagram/config-status` (api_instagram_config_status) must use the exact
  same resolver as `instagram_publisher._credentials()` and report accurate
  `missing_env_vars` (never hardcoded `[]`, never secret values).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.core.config import settings
from backend.app.services import instagram_publisher
from backend.app.api.routes.instagram import api_instagram_config_status

IG_ENV_VARS = (
    "IG_ACCESS_TOKEN_CHUPCHAAP",
    "IG_TOKEN_CHUPCHAAP",
    "IG_ACCESS_TOKEN_DEADLOCK",
    "IG_TOKEN_DEADLOCK",
    "IG_ACCESS_TOKEN",
    "IG_TOKEN",
    "IG_USER_ID_CHUPCHAAP",
    "IG_USER_ID_DEADLOCK",
    "IG_USER_ID",
)

SETTINGS_ATTRS = (
    "ig_access_token",
    "ig_user_id",
    "ig_access_token_chupchaap",
    "ig_user_id_chupchaap",
    "ig_access_token_deadlock",
    "ig_user_id_deadlock",
)


@pytest.fixture()
def clean_ig_env(monkeypatch: pytest.MonkeyPatch):
    """Isolate the test from the real .env: no IG env vars, no IG settings values."""
    for var in IG_ENV_VARS:
        monkeypatch.delenv(var, raising=False)
    for attr in SETTINGS_ATTRS:
        monkeypatch.setattr(settings, attr, "")
    yield


def test_ig_token_alias_resolves_chupchaap(clean_ig_env: pytest.MonkeyPatch, monkeypatch: pytest.MonkeyPatch):
    """IG_TOKEN_CHUPCHAAP + IG_USER_ID_CHUPCHAAP must resolve for channel chupchaap."""
    monkeypatch.setenv("IG_TOKEN_CHUPCHAAP", "token-chupchaap")
    monkeypatch.setenv("IG_USER_ID_CHUPCHAAP", "17841465466693292")

    token, user_id = instagram_publisher._credentials("chupchaap")
    assert token == "token-chupchaap"
    assert user_id == "17841465466693292"


def test_ig_access_token_alias_also_resolves(clean_ig_env: pytest.MonkeyPatch, monkeypatch: pytest.MonkeyPatch):
    """The canonical IG_ACCESS_TOKEN_<CHANNEL> alias must work too."""
    monkeypatch.setenv("IG_ACCESS_TOKEN_CHUPCHAAP", "token-canonical")
    monkeypatch.setenv("IG_USER_ID_CHUPCHAAP", "uid-canonical")

    token, user_id = instagram_publisher._credentials("chupchaap")
    assert token == "token-canonical"
    assert user_id == "uid-canonical"


def test_deadlock_engine_suffixed_channel_id(clean_ig_env: pytest.MonkeyPatch, monkeypatch: pytest.MonkeyPatch):
    """deadlock_2d / deadlock both resolve to the deadlock channel env vars."""
    monkeypatch.setenv("IG_TOKEN_DEADLOCK", "token-deadlock")
    monkeypatch.setenv("IG_USER_ID_DEADLOCK", "uid-deadlock")

    for channel in ("deadlock", "deadlock_2d", "  Deadlock_2D  "):
        token, user_id = instagram_publisher._credentials(channel)
        assert token == "token-deadlock", channel
        assert user_id == "uid-deadlock", channel


def test_channel_id_matching_is_case_insensitive(clean_ig_env: pytest.MonkeyPatch, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("IG_TOKEN_CHUPCHAAP", "token-chupchaap")
    monkeypatch.setenv("IG_USER_ID_CHUPCHAAP", "uid-chupchaap")

    token, user_id = instagram_publisher._credentials("  ChupChaap  ")
    assert token == "token-chupchaap"
    assert user_id == "uid-chupchaap"


def test_config_status_uses_ig_token_alias(clean_ig_env: pytest.MonkeyPatch, monkeypatch: pytest.MonkeyPatch):
    """GET /api/instagram/config-status must report configured: true with no missing vars."""
    monkeypatch.setenv("IG_TOKEN_CHUPCHAAP", "token-chupchaap")
    monkeypatch.setenv("IG_USER_ID_CHUPCHAAP", "17841465466693292")

    status = api_instagram_config_status("chupchaap")
    assert status["configured"] is True
    assert status["missing_env_vars"] == []
    assert status["token_key"] == "IG_TOKEN_CHUPCHAAP"
    assert status["user_id_key"] == "IG_USER_ID_CHUPCHAAP"


def test_config_status_reports_missing_env_vars(clean_ig_env: pytest.MonkeyPatch):
    """With no credentials, missing_env_vars must be populated (not hardcoded [])."""
    status = api_instagram_config_status("chupchaap")
    assert status["configured"] is False
    assert status["missing_env_vars"], status
    for name in ("IG_ACCESS_TOKEN_CHUPCHAAP", "IG_TOKEN_CHUPCHAAP", "IG_USER_ID_CHUPCHAAP"):
        assert name in status["missing_env_vars"]
    # Never leak secret values.
    assert status["token_key"] is None
    assert status["user_id_key"] is None


def test_config_status_normalizes_engine_suffixed_channel(clean_ig_env: pytest.MonkeyPatch, monkeypatch: pytest.MonkeyPatch):
    """channel_id=deadlock_2d is normalized to the deadlock channel for config-status."""
    monkeypatch.setenv("IG_TOKEN_DEADLOCK", "token-deadlock")
    monkeypatch.setenv("IG_USER_ID_DEADLOCK", "uid-deadlock")

    status = api_instagram_config_status("deadlock_2d")
    assert status["channel"] == "deadlock"
    assert status["configured"] is True
    assert status["missing_env_vars"] == []
    assert status["token_key"] == "IG_TOKEN_DEADLOCK"
    assert status["user_id_key"] == "IG_USER_ID_DEADLOCK"


def test_config_status_partial_credentials(clean_ig_env: pytest.MonkeyPatch, monkeypatch: pytest.MonkeyPatch):
    """Token set but user id missing -> configured false, only the user id var is missing."""
    monkeypatch.setenv("IG_TOKEN_CHUPCHAAP", "token-chupchaap")

    status = api_instagram_config_status("chupchaap")
    assert status["configured"] is False
    assert status["missing_env_vars"] == ["IG_USER_ID_CHUPCHAAP"]


def test_global_ig_token_alias_fallback(clean_ig_env: pytest.MonkeyPatch, monkeypatch: pytest.MonkeyPatch):
    """Global fallbacks IG_TOKEN / IG_USER_ID resolve for unknown channels."""
    monkeypatch.setenv("IG_TOKEN", "token-global")
    monkeypatch.setenv("IG_USER_ID", "uid-global")

    token, user_id = instagram_publisher._credentials("chittraverse")
    assert token == "token-global"
    assert user_id == "uid-global"


def test_config_status_unknown_channel_raises():
    from fastapi import HTTPException

    with pytest.raises(HTTPException):
        api_instagram_config_status("nope-channel")
