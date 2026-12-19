"""Publish Reels through the Instagram Login Graph API."""
from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from ..core.config import ig_graph_host, ig_token_kind, ig_token_problem, resolve_ig_credentials, settings

logger = logging.getLogger(__name__)

GRAPH_API_VERSION = "v21.0"
PROCESSING_TIMEOUT_S = 180
POLL_INTERVAL_S = 5


def _credentials(channel_id: str) -> tuple[str, str]:
    token, user_id = resolve_ig_credentials(channel_id)
    if not token or not user_id:
        raise RuntimeError(f"Instagram credentials are not configured for channel '{channel_id}'.")
    problem = ig_token_problem(token)
    if problem:
        raise RuntimeError(
            f"Instagram access token for channel '{channel_id}' is malformed ({problem}). "
            "Fix the token in .env (no quotes, spaces or 'Bearer ' prefix) and retry."
        )
    return token, user_id


def _public_base_url() -> str:
    base_url = str(settings.public_base_url or os.environ.get("PUBLIC_BASE_URL", "")).strip().rstrip("/")
    parsed = urlparse(base_url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise RuntimeError("PUBLIC_BASE_URL must be a publicly reachable HTTPS URL.")
    return base_url


def check_public_tunnel() -> str:
    base_url = _public_base_url()
    try:
        response = httpx.get(
            f"{base_url}/api/health",
            headers={"ngrok-skip-browser-warning": "true"},
            timeout=httpx.Timeout(10.0, connect=5.0),
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("Instagram public tunnel health check failed: %s", exc)
        raise RuntimeError("ngrok tunnel is offline") from exc
    return base_url


def _request_json(method: str, url: str, *, token: str, **kwargs: Any) -> dict[str, Any]:
    """Call the Graph API with Bearer-header auth.

    The access token is deliberately kept OUT of URLs, query params and form
    data: httpx exception strings include the full URL, and those strings get
    persisted to the SQLite queue and shown in the UI (secret leak path).
    """
    headers = {"Authorization": f"Bearer {token}", **(kwargs.pop("headers", None) or {})}
    try:
        response = httpx.request(method, url, timeout=30, headers=headers, **kwargs)
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Instagram API request failed: {exc}") from exc

    try:
        data = response.json()
    except ValueError:
        data = {}
    if response.is_error or (isinstance(data, dict) and data.get("error")):
        error = data.get("error") if isinstance(data, dict) else None
        message = error.get("message") if isinstance(error, dict) else None
        message = message or response.text or f"HTTP {response.status_code}"
        if "access token" in str(message).lower():
            kind = ig_token_kind(token)
            message = (
                f"{message} — sent to {urlparse(url).netloc} as a "
                f"{'Facebook Login (EAA)' if kind == 'facebook' else 'Instagram Login'} token. "
                "Verify the token type matches the host, has not expired, and includes publishing permissions."
            )
        raise RuntimeError(f"Instagram API error: {message}")
    if not isinstance(data, dict):
        raise RuntimeError("Instagram API returned an invalid response.")
    return data


def publish_reel(
    *,
    video_path: Path,
    media_token: str,
    caption: str,
    channel_id: str,
) -> str:
    """Create, process, and publish one Reel; return its Instagram media ID."""
    access_token, user_id = _credentials(channel_id)
    base_url = check_public_tunnel()
    video_url = f"{base_url}/api/ig-media/{media_token}"
    clean_caption = str(caption or "").strip()[:2200]
    # Host must match the token type: EAA (Facebook Login) tokens are only valid
    # on graph.facebook.com; Instagram Login tokens on graph.instagram.com.
    graph_api = f"{ig_graph_host(access_token)}/{GRAPH_API_VERSION}"

    container = _request_json(
        "POST",
        f"{graph_api}/{user_id}/media",
        token=access_token,
        data={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": clean_caption,
            "share_to_feed": "true",
        },
    )
    container_id = str(container.get("id") or "")
    if not container_id:
        raise RuntimeError("Instagram API did not return a media container ID.")

    deadline = time.monotonic() + PROCESSING_TIMEOUT_S
    while True:
        status_data = _request_json(
            "GET",
            f"{graph_api}/{container_id}",
            token=access_token,
            params={
                "fields": "status_code,status",
            },
        )
        status_code = str(status_data.get("status_code") or "").upper()
        if status_code == "FINISHED":
            break
        if status_code in ("ERROR", "EXPIRED"):
            message = str(status_data.get("status") or status_code)
            raise RuntimeError(f"Instagram media processing {status_code.lower()}: {message}")
        if time.monotonic() >= deadline:
            raise RuntimeError("Instagram media processing timed out after 3 minutes.")
        time.sleep(POLL_INTERVAL_S)

    published = _request_json(
        "POST",
        f"{graph_api}/{user_id}/media_publish",
        token=access_token,
        data={"creation_id": container_id},
    )
    media_id = str(published.get("id") or "")
    if not media_id:
        raise RuntimeError("Instagram API did not return a published media ID.")
    return media_id
