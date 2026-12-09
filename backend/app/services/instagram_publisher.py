"""Publish Reels through the Instagram Login Graph API."""
from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from ..core.config import settings

logger = logging.getLogger(__name__)

GRAPH_API = "https://graph.instagram.com/v21.0"
PROCESSING_TIMEOUT_S = 180
POLL_INTERVAL_S = 5


def _credentials(channel_id: str) -> tuple[str, str]:
    channel = str(channel_id or "").strip().lower()
    channel_token = str(getattr(settings, f"ig_access_token_{channel}", "") or "").strip()
    channel_user_id = str(getattr(settings, f"ig_user_id_{channel}", "") or "").strip()
    if channel_token and channel_user_id:
        return channel_token, channel_user_id
    token = str(settings.ig_access_token or os.environ.get("IG_ACCESS_TOKEN", "")).strip()
    user_id = str(settings.ig_user_id or os.environ.get("IG_USER_ID", "")).strip()
    if not token or not user_id:
        raise RuntimeError(f"Instagram credentials are not configured for channel '{channel}'.")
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


def _request_json(method: str, url: str, **kwargs: Any) -> dict[str, Any]:
    try:
        response = httpx.request(method, url, timeout=30, **kwargs)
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

    container = _request_json(
        "POST",
        f"{GRAPH_API}/{user_id}/media",
        data={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": clean_caption,
            "share_to_feed": "true",
            "access_token": access_token,
        },
    )
    container_id = str(container.get("id") or "")
    if not container_id:
        raise RuntimeError("Instagram API did not return a media container ID.")

    deadline = time.monotonic() + PROCESSING_TIMEOUT_S
    while True:
        status_data = _request_json(
            "GET",
            f"{GRAPH_API}/{container_id}",
            params={
                "fields": "status_code,status",
                "access_token": access_token,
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
        f"{GRAPH_API}/{user_id}/media_publish",
        data={"creation_id": container_id, "access_token": access_token},
    )
    media_id = str(published.get("id") or "")
    if not media_id:
        raise RuntimeError("Instagram API did not return a published media ID.")
    return media_id
