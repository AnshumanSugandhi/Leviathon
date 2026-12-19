"""Unit tests for YouTube account binding, health status, scope check & token refresh handling.

Covers the Publish-modal regression: YouTube accounts must surface a clear status
(connected / token_expired / missing_upload_scope / reconnect_required) instead of
silently reporting "No YouTube account connected.", and the OAuth redirect URI must
follow PUBLIC_BASE_URL with a clean backend-localhost default.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.core import social_accounts as sa
from backend.app.core.config import settings

YT_UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
YT_READONLY_SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
YT_ANALYTICS_SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"


@pytest.fixture()
def social_dir(tmp_path, monkeypatch):
    """Isolate the account/app store in a temp dir so tests never touch real data."""
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    sa._apps_seen.update(at=None, data={})
    yield tmp_path / "social"
    sa._apps_seen.update(at=None, data={})


def _write_accounts(directory: Path, accounts: list[dict]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "accounts.json").write_text(json.dumps(accounts), encoding="utf-8")


def _yt_account(**over) -> dict:
    acc = {
        "id": "yt_UCchupchaap",
        "platform": "youtube",
        "name": "ChupChaap",
        "added": time.time(),
        "refresh_token": "rt_fake",
        "access_token": "at_fake",
        "expires": time.time() + 3000,
        "scopes": [YT_UPLOAD_SCOPE, YT_READONLY_SCOPE, YT_ANALYTICS_SCOPE],
    }
    acc.update(over)
    return acc


class _FakeResp:
    def __init__(self, status_code: int = 200, payload: dict | None = None, text: str = ""):
        self.status_code = status_code
        self._payload = payload or {}
        self.text = text or json.dumps(self._payload)

    def json(self):
        return self._payload


def _listing_status(account_id: str) -> tuple[str, str]:
    listing = sa.list_accounts()
    acc = next(a for a in listing["accounts"] if a["id"] == account_id)
    return acc.get("status", ""), acc.get("status_note", "")


# ------------------------------------------------------------------ health status


class TestYouTubeAccountStatus:
    def test_status_connected(self, social_dir):
        _write_accounts(social_dir, [_yt_account()])
        status, note = _listing_status("yt_UCchupchaap")
        assert status == "connected"
        assert note == ""

    def test_status_missing_upload_scope(self, social_dir):
        _write_accounts(
            social_dir,
            [_yt_account(scopes=[YT_READONLY_SCOPE, YT_ANALYTICS_SCOPE])],
        )
        status, note = _listing_status("yt_UCchupchaap")
        assert status == "missing_upload_scope"
        assert "upload" in note.lower()

    def test_status_reconnect_required_without_refresh_token(self, social_dir):
        acc = _yt_account()
        acc.pop("refresh_token")
        _write_accounts(social_dir, [acc])
        status, _note = _listing_status("yt_UCchupchaap")
        assert status == "reconnect_required"

    def test_status_token_expired_after_refresh_error(self, social_dir):
        _write_accounts(social_dir, [_yt_account(refresh_error="invalid_grant", refresh_error_at=time.time())])
        status, note = _listing_status("yt_UCchupchaap")
        assert status == "token_expired"
        assert "invalid_grant" in note

    def test_env_instagram_account_reports_connected(self, social_dir, monkeypatch):
        """Guardrail: env-based IG binding (used by chupchaap today) keeps working."""
        monkeypatch.setenv("IG_USER_ID_CHUPCHAAP", "17841465466693292")
        monkeypatch.setenv("IG_TOKEN_CHUPCHAAP", "EAAfake")
        monkeypatch.setenv("IG_USER_ID", "")
        monkeypatch.setenv("IG_TOKEN", "")
        monkeypatch.setenv("IG_ACCESS_TOKEN", "")
        monkeypatch.setenv("IG_ACCESS_TOKEN_CHUPCHAAP", "")
        monkeypatch.setenv("IG_USER_ID_DEADLOCK", "")
        monkeypatch.setenv("IG_TOKEN_DEADLOCK", "")
        _write_accounts(social_dir, [])
        listing = sa.list_accounts()
        ig = [a for a in listing["accounts"] if a["platform"] == "instagram"]
        assert ig and ig[0]["status"] == "connected"
        assert listing["bindings"]["chupchaap"]["instagram"] == ig[0]["id"]


# ------------------------------------------------------------------ token refresh


class TestYouTubeTokenRefresh:
    def test_refresh_success_rotates_and_clears_error(self, social_dir, monkeypatch):
        _write_accounts(social_dir, [_yt_account(expires=time.time() - 10, refresh_error="stale")])
        monkeypatch.setattr(
            sa, "app_keys", lambda name: ("cid_fake", "secret_fake")
        )
        calls: list[dict] = []

        def fake_post(url, **kwargs):
            calls.append(kwargs)
            return _FakeResp(200, {"access_token": "at_new", "expires_in": 3600, "refresh_token": "rt_rotated"})

        monkeypatch.setattr(sa.httpx, "post", fake_post)
        acc = sa.get("yt_UCchupchaap")
        assert acc is not None
        token = sa._yt_token(acc)
        assert token == "at_new"
        assert calls and calls[0]["data"]["grant_type"] == "refresh_token"
        stored = sa.get("yt_UCchupchaap")
        assert stored["access_token"] == "at_new"
        assert stored["refresh_token"] == "rt_rotated"
        assert "refresh_error" not in stored
        status, _ = _listing_status("yt_UCchupchaap")
        assert status == "connected"

    def test_refresh_failure_marks_account_and_raises_actionable_error(self, social_dir, monkeypatch):
        _write_accounts(social_dir, [_yt_account(expires=time.time() - 10)])
        monkeypatch.setattr(sa, "app_keys", lambda name: ("cid_fake", "secret_fake"))
        monkeypatch.setattr(
            sa.httpx,
            "post",
            lambda url, **kw: _FakeResp(400, {"error": "invalid_grant"}, text='{"error": "invalid_grant"}'),
        )
        acc = sa.get("yt_UCchupchaap")
        assert acc is not None
        with pytest.raises(RuntimeError, match="[Rr]econnect"):
            sa._yt_token(acc)
        stored = sa.get("yt_UCchupchaap")
        assert stored.get("refresh_error")
        status, note = _listing_status("yt_UCchupchaap")
        assert status == "token_expired"
        assert note  # surfaced for the UI badge

    def test_missing_refresh_token_raises_without_http_call(self, social_dir, monkeypatch):
        acc = _yt_account(expires=time.time() - 10)
        acc.pop("refresh_token")
        _write_accounts(social_dir, [acc])
        monkeypatch.setattr(
            sa.httpx, "post", lambda *a, **kw: pytest.fail("must not call Google without a refresh token")
        )
        with pytest.raises(RuntimeError, match="[Rr]econnect"):
            sa._yt_token(acc)


# ------------------------------------------------------------------ binding


class TestChannelBinding:
    def test_bind_youtube_account_to_chupchaap(self, social_dir):
        _write_accounts(social_dir, [_yt_account()])
        updated = sa.bind_account("yt_UCchupchaap", "chupchaap", bind=True)
        assert "chupchaap" in updated["channels"]
        assert sa.channel_bindings()["chupchaap"]["youtube"] == "yt_UCchupchaap"
        acc = sa.account_for_channel("chupchaap", "youtube")
        assert acc is not None and acc["id"] == "yt_UCchupchaap"

    def test_second_youtube_account_takes_over_binding(self, social_dir):
        _write_accounts(social_dir, [_yt_account(), _yt_account(id="yt_UCsecond", name="Second")])
        sa.bind_account("yt_UCchupchaap", "chupchaap", bind=True)
        sa.bind_account("yt_UCsecond", "chupchaap", bind=True)
        bindings = sa.channel_bindings()
        assert bindings["chupchaap"]["youtube"] == "yt_UCsecond"
        first = sa.get("yt_UCchupchaap")
        assert "chupchaap" not in (first.get("channels") or [])

    def test_bind_unknown_channel_rejected(self, social_dir):
        _write_accounts(social_dir, [_yt_account()])
        with pytest.raises(ValueError):
            sa.bind_account("yt_UCchupchaap", "not_a_channel")


# ------------------------------------------------------------------ redirect URI & OAuth URL


class TestRedirectUriAndScopes:
    def test_redirect_uri_follows_public_base_url_env(self, social_dir, monkeypatch):
        monkeypatch.setattr(settings, "public_base_url", "https://pounce-sleeve-aqua.ngrok-free.dev")
        assert (
            sa.redirect_for("youtube")
            == "https://pounce-sleeve-aqua.ngrok-free.dev/api/publish/callback/youtube"
        )

    def test_redirect_uri_default_points_at_backend_port(self, social_dir, monkeypatch):
        """Clean default when no PUBLIC_BASE_URL: the backend serves /api/publish/callback/*."""
        monkeypatch.setattr(settings, "public_base_url", "")
        for var in ("PUBLIC_BASE_URL", "PUBLIC_URL"):
            monkeypatch.delenv(var, raising=False)
        expected = f"http://localhost:{settings.port}/api/publish/callback/youtube"
        assert sa.redirect_for("youtube") == expected

    def test_connect_url_requests_upload_scope_offline_consent(self, social_dir, monkeypatch):
        monkeypatch.setattr(sa, "app_keys", lambda name: ("cid_fake", "secret_fake"))
        url = sa.connect_url("youtube", "chupchaap")
        assert YT_UPLOAD_SCOPE.replace("https://www.googleapis.com/auth/", "") in url or "youtube.upload" in url
        assert "access_type=offline" in url
        assert "prompt=consent" in url
        assert "redirect_uri=" in url
        assert "state=" in url
        assert "yt-analytics.readonly" in url

    def test_connect_url_without_app_keys_raises(self, social_dir, monkeypatch):
        monkeypatch.setattr(sa, "app_keys", lambda name: ("", ""))
        with pytest.raises(ValueError, match="not configured"):
            sa.connect_url("youtube", "chupchaap")