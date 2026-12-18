"""Unit tests for Instagram credential resolution (per-channel + global fallback)."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.core.config import settings
from backend.app.services.instagram_publisher import _credentials


class TestInstagramCredentials:
    """Instagram credential resolution: per-channel -> env fallback -> global."""

    def test_credentials_chupchaap_from_settings(self):
        with patch.object(settings, "ig_access_token_chupchaap", "tok_chupchaap"):
            with patch.object(settings, "ig_user_id_chupchaap", "17841465466693292"):
                token, user_id = _credentials("chupchaap")
        assert token == "tok_chupchaap"
        assert user_id == "17841465466693292"

    def test_credentials_deadlock_from_settings(self):
        with patch.object(settings, "ig_access_token_deadlock", "tok_deadlock"):
            with patch.object(settings, "ig_user_id_deadlock", "17841452824113647"):
                token, user_id = _credentials("deadlock")
        assert token == "tok_deadlock"
        assert user_id == "17841452824113647"

    def test_credentials_case_insensitive_channel(self):
        """Channel id is normalized (case-insensitive + trimmed)."""
        with patch.object(settings, "ig_access_token_chupchaap", "tok_chupchaap"):
            with patch.object(settings, "ig_user_id_chupchaap", "17841465466693292"):
                token, user_id = _credentials("  ChupChaap  ")
        assert token == "tok_chupchaap"
        assert user_id == "17841465466693292"

    def test_credentials_global_fallback(self):
        """Unknown channel falls back to global IG credentials."""
        with patch.object(settings, "ig_access_token", "tok_global"):
            with patch.object(settings, "ig_user_id", "user_global"):
                token, user_id = _credentials("chitraverse")
        assert token == "tok_global"
        assert user_id == "user_global"

    def test_credentials_missing_raise_error(self, monkeypatch: pytest.MonkeyPatch):
        for var in (
            "IG_ACCESS_TOKEN_CHUPCHAAP",
            "IG_TOKEN_CHUPCHAAP",
            "IG_ACCESS_TOKEN",
            "IG_TOKEN",
            "IG_USER_ID_CHUPCHAAP",
            "IG_USER_ID",
        ):
            monkeypatch.delenv(var, raising=False)
        with patch.object(settings, "ig_access_token_chupchaap", ""):
            with patch.object(settings, "ig_user_id_chupchaap", ""):
                with patch.object(settings, "ig_access_token", ""):
                    with patch.object(settings, "ig_user_id", ""):
                        with pytest.raises(RuntimeError) as exc:
                            _credentials("chupchaap")
        assert "not configured" in str(exc.value).lower()
