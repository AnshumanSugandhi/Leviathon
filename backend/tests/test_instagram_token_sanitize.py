"""Token sanitization, malformed-token fail-fast, host matching & Test Connection.

Regression for the queued-Reel failure
"Instagram API error: Invalid OAuth access token - Cannot parse access token":
the scheduler publisher hardcoded graph.instagram.com while the resolved channel
token was a Facebook Login (EAA...) token, which Meta only accepts on
graph.facebook.com. Also locks in: quote/whitespace/'Bearer ' sanitization,
fail-fast validation before any HTTP call, and Bearer-header auth (the token
must never travel in URLs/query params where httpx exception strings — which
get persisted to the SQLite queue — could leak it).
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT_PATH = Path(__file__).resolve().parents[2]
if str(REPO_ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT_PATH))

from backend.app.core import social_accounts as sa
from backend.app.core.config import (
    ig_graph_host,
    ig_token_kind,
    ig_token_problem,
    resolve_ig_credentials,
    sanitize_ig_token,
    settings,
)
from backend.app.services import instagram_publisher

EAA_TOKEN = "EAA" + "a1B2c3D4e5F6" * 8  # Facebook Login token shape (fake, 100 chars)
IG_LOGIN_TOKEN = "IG" + "z9Y8x7W6v5U4" * 8  # Instagram Login token shape (fake)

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


# ------------------------------------------------------------------ sanitization


class TestSanitizeIgToken:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (EAA_TOKEN, EAA_TOKEN),  # already clean
            (f'"{EAA_TOKEN}"', EAA_TOKEN),  # double quotes (pasted from JSON)
            (f"'{EAA_TOKEN}'", EAA_TOKEN),  # single quotes
            (f"  {EAA_TOKEN}  \n", EAA_TOKEN),  # surrounding whitespace/newlines
            (f"Bearer {EAA_TOKEN}", EAA_TOKEN),  # accidental Bearer prefix
            (f"bearer {EAA_TOKEN}", EAA_TOKEN),  # ...case-insensitive
            (f"bearer\t{EAA_TOKEN}", EAA_TOKEN),  # ...with tab separator
            (f'Bearer "{EAA_TOKEN}"', EAA_TOKEN),  # Bearer + quotes combo
            (f"{EAA_TOKEN[:40]}\n{EAA_TOKEN[40:]}", EAA_TOKEN),  # newline pasted mid-token
            ("", ""),
            (None, ""),
            ("   \n ", ""),
        ],
    )
    def test_sanitize(self, raw, expected):
        assert sanitize_ig_token(raw) == expected


class TestIgTokenProblem:
    def test_empty_is_a_problem(self):
        assert ig_token_problem("") == "empty"
        assert ig_token_problem(None) == "empty"

    def test_too_short_is_a_problem(self):
        assert "short" in ig_token_problem("EAAb")

    def test_invalid_characters_are_a_problem(self):
        # A quote survived sanitization (e.g. doubled quotes) or percent-encoding leaked in.
        assert "characters" in ig_token_problem('""' + EAA_TOKEN + '""')
        assert "characters" in ig_token_problem(EAA_TOKEN[:50] + "%20" + EAA_TOKEN[50:])

    def test_clean_token_has_no_problem(self):
        assert ig_token_problem(EAA_TOKEN) == ""
        assert ig_token_problem(f'Bearer {EAA_TOKEN}') == ""  # sanitized first


class TestTokenKindAndHost:
    def test_eaa_token_is_facebook(self):
        assert ig_token_kind(EAA_TOKEN) == "facebook"
        assert ig_graph_host(EAA_TOKEN) == "https://graph.facebook.com"

    def test_ig_login_token_is_instagram(self):
        assert ig_token_kind(IG_LOGIN_TOKEN) == "instagram"
        assert ig_graph_host(IG_LOGIN_TOKEN) == "https://graph.instagram.com"

    def test_kind_survives_dirty_wrapping(self):
        assert ig_token_kind(f'"{EAA_TOKEN}"') == "facebook"


class TestResolveSanitizes:
    def test_resolve_strips_quotes_bearer_and_spaces(self, monkeypatch: pytest.MonkeyPatch):
        for var in IG_ENV_VARS:
            monkeypatch.delenv(var, raising=False)
        monkeypatch.setattr(settings, "ig_access_token_chupchaap", "")
        monkeypatch.setattr(settings, "ig_user_id_chupchaap", "")
        monkeypatch.setenv("IG_TOKEN_CHUPCHAAP", f'  Bearer "{EAA_TOKEN}" \n')
        monkeypatch.setenv("IG_USER_ID_CHUPCHAAP", "17841465466693292")

        token, user_id = resolve_ig_credentials("chupchaap")
        assert token == EAA_TOKEN
        assert user_id == "17841465466693292"


# ------------------------------------------------------------------ publisher host & auth


class _FakeResp:
    def __init__(self, payload: dict[str, Any], status_code: int = 200):
        self._payload = payload
        self.status_code = status_code
        self.is_error = status_code >= 400
        self.text = str(payload)

    def json(self) -> dict[str, Any]:
        return self._payload


def _fake_publisher(monkeypatch: pytest.MonkeyPatch, token: str, uid: str = "17841465466693292"):
    """Wire publish_reel with fake credentials, tunnel and httpx; return the call log."""
    calls: list[tuple[str, str, dict[str, Any]]] = []
    responses = [
        {"id": "container-1"},
        {"status_code": "FINISHED", "status": "Finished"},
        {"id": "published-1"},
    ]

    monkeypatch.setattr(instagram_publisher, "resolve_ig_credentials", lambda _ch: (token, uid))
    monkeypatch.setattr(instagram_publisher, "check_public_tunnel", lambda: "https://studio.example")
    monkeypatch.setattr(instagram_publisher.time, "sleep", lambda _s: None)

    def fake_request(method: str, url: str, **kwargs: Any) -> _FakeResp:
        calls.append((method, url, kwargs))
        return _FakeResp(responses.pop(0))

    monkeypatch.setattr(instagram_publisher.httpx, "request", fake_request)
    return calls


class TestPublishReelHostMatching:
    def test_eaa_token_goes_to_graph_facebook_with_bearer_header(self, monkeypatch):
        calls = _fake_publisher(monkeypatch, EAA_TOKEN)
        media_id = instagram_publisher.publish_reel(
            video_path=Path("test.mp4"), media_token="opaque", caption="cap", channel_id="chupchaap"
        )
        assert media_id == "published-1"
        assert calls[0][1] == f"https://graph.facebook.com/v21.0/17841465466693292/media"
        assert calls[2][1] == "https://graph.facebook.com/v21.0/17841465466693292/media_publish"
        # Token travels only in the Authorization header...
        assert calls[0][2]["headers"]["Authorization"] == f"Bearer {EAA_TOKEN}"
        # ...never in URLs, form data or query params (leak path into SQLite error_message).
        for _method, url, kwargs in calls:
            assert EAA_TOKEN not in url
            assert EAA_TOKEN not in str(kwargs.get("data", {}))
            assert EAA_TOKEN not in str(kwargs.get("params", {}))
            assert "access_token" not in kwargs.get("data", {})
            assert "access_token" not in kwargs.get("params", {})

    def test_ig_login_token_goes_to_graph_instagram(self, monkeypatch):
        calls = _fake_publisher(monkeypatch, IG_LOGIN_TOKEN, uid="12345")
        instagram_publisher.publish_reel(
            video_path=Path("test.mp4"), media_token="opaque", caption="cap", channel_id="chupchaap"
        )
        assert calls[0][1] == "https://graph.instagram.com/v21.0/12345/media"

    def test_malformed_token_fails_before_any_http_call(self, monkeypatch):
        def boom(*_a: Any, **_k: Any):
            pytest.fail("must not call Meta with a malformed token")

        monkeypatch.setattr(instagram_publisher, "resolve_ig_credentials", lambda _ch: ('""bad""', "uid"))
        monkeypatch.setattr(instagram_publisher.httpx, "request", boom)
        with pytest.raises(RuntimeError, match="malformed"):
            instagram_publisher.publish_reel(
                video_path=Path("test.mp4"), media_token="opaque", caption="cap", channel_id="chupchaap"
            )


# ------------------------------------------------------------------ Test Connection


class _SeqGet:
    """Fake httpx.get returning queued responses (or raising queued exceptions)."""

    def __init__(self, *items: Any):
        self.items = list(items)
        self.calls: list[dict[str, Any]] = []

    def __call__(self, url: str, **kwargs: Any) -> Any:
        self.calls.append({"url": url, **kwargs})
        item = self.items.pop(0) if self.items else _FakeResp({})
        if isinstance(item, Exception):
            raise item
        return item


class TestConnectionCheck:
    def _acc(self, token: str = EAA_TOKEN, **over) -> dict[str, Any]:
        acc = {
            "id": "ig_env_17841465466693292",
            "platform": "instagram",
            "name": "@17841465466693292",
            "user_id": "17841465466693292",
            "token": token,
            "token_time": 0.0,
        }
        acc.update(over)
        return acc

    def test_malformed_token_fails_fast_without_http(self, monkeypatch):
        fake = _SeqGet()
        monkeypatch.setattr(sa.httpx, "get", fake)
        result = sa.test_connection(self._acc(token='""broken""'))
        assert result["ok"] is False
        assert "malformed" in result["error"].lower() or "unusable" in result["error"].lower()
        assert fake.calls == []

    def test_ok_with_username(self, monkeypatch):
        fake = _SeqGet(_FakeResp({"id": "17841465466693292", "username": "chupchaap.official"}))
        monkeypatch.setattr(sa.httpx, "get", fake)
        result = sa.test_connection(self._acc())
        assert result["ok"] is True
        assert result["username"] == "chupchaap.official"
        assert result["user_id"] == "17841465466693292"
        assert fake.calls[0]["url"] == "https://graph.facebook.com/v21.0/me"
        assert fake.calls[0]["params"]["fields"] == "id,username"
        assert fake.calls[0]["headers"]["Authorization"] == f"Bearer {EAA_TOKEN}"

    def test_retries_id_only_when_username_field_deprecated(self, monkeypatch):
        deprecated = _FakeResp(
            {"error": {"message": "(#12) cannot_access_user_username_field is deprecated for versions v2.0 and higher", "code": 12}},
            status_code=400,
        )
        fake = _SeqGet(deprecated, _FakeResp({"id": "17841465466693292"}))
        monkeypatch.setattr(sa.httpx, "get", fake)
        result = sa.test_connection(self._acc())
        assert result["ok"] is True
        assert result["user_id"] == "17841465466693292"
        assert len(fake.calls) == 2
        assert fake.calls[1]["params"]["fields"] == "id"

    def test_meta_error_is_reported_without_token(self, monkeypatch):
        meta_err = _FakeResp(
            {"error": {"message": "Invalid OAuth access token - Cannot parse access token", "code": 190}},
            status_code=401,
        )
        fake = _SeqGet(meta_err)
        monkeypatch.setattr(sa.httpx, "get", fake)
        result = sa.test_connection(self._acc())
        assert result["ok"] is False
        assert "Cannot parse access token" in result["error"]
        assert EAA_TOKEN not in result["error"]  # never echo the token

    def test_network_error_is_reported(self, monkeypatch):
        fake = _SeqGet(sa.httpx.ConnectError("connection refused"))
        monkeypatch.setattr(sa.httpx, "get", fake)
        result = sa.test_connection(self._acc())
        assert result["ok"] is False
        assert "Could not reach" in result["error"]

    def test_non_instagram_account_rejected(self):
        result = sa.test_connection({"id": "yt_x", "platform": "youtube", "token": "x"})
        assert result["ok"] is False
        assert "Instagram" in result["error"]

    def test_ig_host_matches_token_type_even_without_api_flag(self):
        """Guardrail: a stored EAA token with no explicit api flag must still hit graph.facebook.com."""
        assert sa._ig_host({"api": None, "token": EAA_TOKEN}) == sa.FB
        assert sa._ig_host({"api": "facebook", "token": IG_LOGIN_TOKEN}) == sa.FB
        assert sa._ig_host({"api": None, "token": IG_LOGIN_TOKEN}) == sa.IG


# ------------------------------------------------------------------ route wiring


class TestTestConnectionRoute:
    def test_route_404_for_unknown_account(self, monkeypatch):
        from fastapi import HTTPException

        from backend.app.api.routes.publish import api_test_account

        monkeypatch.setattr(sa, "get", lambda _aid: None)
        with pytest.raises(HTTPException) as exc_info:
            api_test_account("ig_missing")
        assert exc_info.value.status_code == 404

    def test_route_delegates_to_service(self, monkeypatch):
        from backend.app.api.routes.publish import api_test_account

        monkeypatch.setattr(sa, "get", lambda aid: {"id": aid, "platform": "instagram", "token": ""})
        result = api_test_account("ig_env_1")
        assert result["ok"] is False  # empty token -> fail fast, no HTTP