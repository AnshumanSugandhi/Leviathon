"""Social OAuth apps, connected accounts, multi-channel bindings, and 1-hour signed media links.

Ported from PeakCut's studio/accounts.py for YouTube (Google OAuth) and Instagram (Instagram Login / Graph API),
adapted for Leviathon Studio v3.0 multi-channel binding (`chupchaap`, `deadlock`, `clipper`).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
from dotenv import load_dotenv

from .config import (
    ALLOWED_CHANNELS,
    REPO_ROOT,
    ig_env_lookup,
    ig_token_problem,
    normalize_ig_channel_key,
    sanitize_ig_token,
    settings,
)

log = logging.getLogger(__name__)

for _env_file in (REPO_ROOT / ".env", REPO_ROOT / "backend" / ".env"):
    if _env_file.is_file():
        load_dotenv(str(_env_file), override=False)

_lock = threading.RLock()
_states: dict[str, tuple[float, str, str]] = {}  # state -> (created_at, platform, channel_id)

YT_SCOPES = (
    "https://www.googleapis.com/auth/youtube.upload "
    "https://www.googleapis.com/auth/youtube.readonly "
    "https://www.googleapis.com/auth/yt-analytics.readonly"
)
IG = "https://graph.instagram.com"
FB = "https://graph.facebook.com/v21.0"
IG_UPLOAD = "https://rupload.facebook.com/ig-api-upload/v21.0"
IG_SCOPES = "instagram_business_basic,instagram_business_content_publish,instagram_manage_insights"

PLATFORM_NAMES = {"youtube": "YouTube", "instagram": "Instagram"}

# app_key -> (id_label, secret_label, env_id_candidates, env_secret_candidates)
APPS: dict[str, tuple[str, str, tuple[str, ...], tuple[str, ...]]] = {
    "google": (
        "Google Client ID",
        "Google Client Secret",
        ("GOOGLE_CLIENT_ID",),
        ("GOOGLE_CLIENT_SECRET",),
    ),
    "instagram": (
        "Instagram App ID",
        "Instagram App Secret",
        ("INSTAGRAM_APP_ID", "PEAKCUT_IG_APP_ID"),
        ("INSTAGRAM_APP_SECRET", "PEAKCUT_IG_APP_SECRET"),
    ),
}
APP_FOR = {"youtube": "google", "instagram": "instagram"}
_apps_seen: dict[str, Any] = {"at": None, "data": {}}


def _apps_file() -> Path:
    return settings.social_dir / "apps.json"


def _accounts_file() -> Path:
    return settings.social_dir / "accounts.json"


def _link_key_file() -> Path:
    return settings.social_dir / "link.key"


def _apps_saved() -> dict[str, Any]:
    f = _apps_file()
    try:
        at = f.stat().st_mtime_ns
    except OSError:
        at = 0
    if _apps_seen["at"] != at:
        try:
            data = json.loads(f.read_text(encoding="utf-8")) if at else {}
        except (OSError, ValueError):
            data = {}
        _apps_seen.update(at=at, data=data if isinstance(data, dict) else {})
    return _apps_seen["data"]


def _save_apps_dict(data: dict[str, Any]) -> None:
    tmp = _apps_file().with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    tmp.replace(_apps_file())
    _apps_seen["at"] = None


def _env_first(*names: str) -> str:
    for n in names:
        val = (os.environ.get(n) or "").strip()
        if val:
            return val
    return ""


def get_public_base_url(request_origin: str = "") -> str:
    """Base URL used for OAuth callbacks & Instagram signed MP4 links.

    Priority: data/social/apps.json override → PUBLIC_BASE_URL env → request origin →
    backend localhost default (the backend serves /api/publish/callback/*, so the
    clean default must point at the backend port, not the Vite dev server).
    """
    saved = str(_apps_saved().get("public_base_url") or "").strip().rstrip("/")
    if saved:
        return saved
    env_url = (
        settings.public_base_url
        or _env_first("PUBLIC_BASE_URL", "PUBLIC_URL")
    ).strip().rstrip("/")
    if env_url:
        return env_url
    if request_origin:
        return request_origin.strip().rstrip("/")
    return f"http://localhost:{settings.port}"


def is_public_https(base_url: str) -> bool:
    u = base_url.strip().lower()
    if not u.startswith("https://"):
        return False
    return not any(h in u for h in ("localhost", "127.0.0.1", "[::1]", ".local", ".test"))


def app_keys(name: str) -> tuple[str, str]:
    """(client_id, client_secret) from data/social/apps.json or .env."""
    saved = _apps_saved().get(name) or {}
    if saved.get("id") and saved.get("secret"):
        return str(saved["id"]).strip(), str(saved["secret"]).strip()
    if name == "google":
        cid = settings.google_client_id.strip() or _env_first("GOOGLE_CLIENT_ID")
        sec = settings.google_client_secret.strip() or _env_first("GOOGLE_CLIENT_SECRET")
        return cid, sec
    _l1, _l2, id_envs, sec_envs = APPS[name]
    cid = settings.instagram_app_id.strip() or _env_first(*id_envs)
    sec = settings.instagram_app_secret.strip() or _env_first(*sec_envs)
    return cid, sec


def ig_config() -> str:
    """Optional Facebook Login configuration ID for Instagram."""
    saved = str((_apps_saved().get("instagram") or {}).get("config") or "").strip()
    if saved:
        return saved
    return (
        settings.instagram_config_id.strip()
        or _env_first("INSTAGRAM_CONFIG_ID", "PEAKCUT_IG_CONFIG_ID")
    )


def can_connect(platform: str) -> bool:
    if platform not in APP_FOR:
        return False
    return all(app_keys(APP_FOR[platform]))


def redirect_for(platform: str, request_origin: str = "") -> str:
    return f"{get_public_base_url(request_origin)}/api/publish/callback/{platform}"


def apps_public(request_origin: str = "") -> dict[str, Any]:
    """Public platform configuration status (never exposes secrets)."""
    base = get_public_base_url(request_origin)
    platforms: dict[str, Any] = {}
    for platform, name in APP_FOR.items():
        cid, secret = app_keys(name)
        platforms[platform] = {
            "ready": bool(cid and secret),
            "id_label": APPS[name][0],
            "secret_label": APPS[name][1],
            "id_hint": cid[:6] + "…" if len(cid) > 10 else cid,
            "redirect": redirect_for(platform, request_origin),
            "https": is_public_https(base),
            "from_dashboard": bool((_apps_saved().get(name) or {}).get("id")),
        }
    platforms["instagram"].update(
        config_label="Login configuration ID (optional Facebook login)",
        facebook=bool(ig_config()),
        config_hint=ig_config()[:6] + "…" if len(ig_config()) > 10 else ig_config(),
    )
    return {
        "public_base_url": str(_apps_saved().get("public_base_url") or settings.public_base_url or ""),
        "effective_base_url": base,
        "https": is_public_https(base),
        "platforms": platforms,
    }


def save_app(
    platform: str,
    client_id: str | None = None,
    client_secret: str | None = None,
    config_id: str | None = None,
    public_base_url: str | None = None,
    request_origin: str = "",
) -> dict[str, Any]:
    """Save platform OAuth app credentials and/or public_base_url to data/social/apps.json."""
    if platform not in APP_FOR:
        raise ValueError(f"Unknown platform '{platform}'.")
    name = APP_FOR[platform]
    with _lock:
        data = dict(_apps_saved())
        if public_base_url is not None:
            cleaned_url = str(public_base_url).strip().rstrip("/")
            if cleaned_url and not cleaned_url.startswith(("http://", "https://")):
                raise ValueError("Public base URL must start with http:// or https://")
            data["public_base_url"] = cleaned_url

        cid = str(client_id or "").strip()[:200]
        sec = str(client_secret or "").strip()[:300]
        old = data.get(name) if isinstance(data.get(name), dict) else {}

        if cid or sec:
            cid = cid or str(old.get("id") or "")
            if not re.fullmatch(r"[\w.\-]{4,200}", cid):
                raise ValueError(f"Paste the {APPS[name][0]} exactly as the platform shows it.")
            sec = sec or (str(old.get("secret") or "") if old.get("id") == cid else "")
            if not sec:
                raise ValueError(f"Paste the {APPS[name][1]} too.")
            cfg = str(config_id if config_id is not None else old.get("config", "")).strip()[:60]
            if cfg and not re.fullmatch(r"\d{5,30}", cfg):
                raise ValueError("The login configuration ID must be digits only.")
            entry: dict[str, Any] = {"id": cid, "secret": sec}
            if cfg and platform == "instagram":
                entry["config"] = cfg
            data[name] = entry
        elif config_id is not None and platform == "instagram" and old.get("id"):
            cfg = str(config_id).strip()[:60]
            if cfg and not re.fullmatch(r"\d{5,30}", cfg):
                raise ValueError("The login configuration ID must be digits only.")
            updated = dict(old)
            if cfg:
                updated["config"] = cfg
            else:
                updated.pop("config", None)
            data[name] = updated

        _save_apps_dict(data)
    return apps_public(request_origin)


# ------------------------------------------------------------------ OAuth start & callback


def _new_state(platform: str, channel_id: str = "") -> str:
    state = secrets.token_urlsafe(16)
    now = time.time()
    for k in [k for k, v in list(_states.items()) if now - v[0] > 900]:
        _states.pop(k, None)
    _states[state] = (now, platform, channel_id)
    return state


def _take_state(state: str, platform: str) -> str:
    got = _states.pop(state or "", None)
    if not got or got[1] != platform or time.time() - got[0] > 900:
        raise ValueError("This sign-in session expired. Click Connect again.")
    return got[2]


def connect_url(platform: str, channel_id: str = "", request_origin: str = "") -> str:
    """Return the platform OAuth authorization URL."""
    if platform not in APP_FOR:
        raise ValueError(f"Unknown platform '{platform}'.")
    if not can_connect(platform):
        raise ValueError(f"{PLATFORM_NAMES[platform]} OAuth is not configured yet. Add Client ID and Secret first.")
    cid, _ = app_keys(APP_FOR[platform])
    ch = channel_id.strip().lower() if channel_id and channel_id.strip().lower() in ALLOWED_CHANNELS else ""
    state = _new_state(platform, ch)
    redirect = redirect_for(platform, request_origin)
    # Log the exact callback URL so it can be verified against the Google Cloud Console
    # (or Meta app dashboard) authorized redirect URIs in seconds.
    log.info("[social] %s OAuth start (channel=%s) redirect_uri=%s", platform, ch or "none", redirect)

    if platform == "youtube":
        return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
            "client_id": cid,
            "redirect_uri": redirect,
            "response_type": "code",
            "scope": YT_SCOPES,
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        })
    if platform == "instagram" and ig_config():
        return "https://www.facebook.com/dialog/oauth?" + urlencode({
            "client_id": cid,
            "config_id": ig_config(),
            "display": "popup",
            "override_default_response_type": "true",
            "redirect_uri": redirect,
            "response_type": "code",
            "state": state,
            "prompt": "login",
        })
    return "https://www.instagram.com/oauth/authorize?" + urlencode({
        "client_id": cid,
        "redirect_uri": redirect,
        "response_type": "code",
        "scope": IG_SCOPES,
        "state": state,
    })


def connect_finish(platform: str, code: str, state: str, request_origin: str = "") -> dict[str, Any]:
    if platform not in APP_FOR:
        raise ValueError(f"Unknown platform '{platform}'.")
    channel_id = _take_state(state, platform)
    clean_code = (code or "").split("#")[0].strip()
    if not clean_code:
        raise ValueError("The platform did not return an authorization code. Try again.")
    if platform == "youtube":
        acc = _youtube_finish(clean_code, request_origin)
    else:
        acc = _instagram_finish(clean_code, request_origin)
    if channel_id and channel_id in ALLOWED_CHANNELS:
        bind_account(acc["id"], channel_id, bind=True)
        acc = get(acc["id"]) or acc
    return acc


# ------------------------------------------------------------------ 1-hour signed media links


def _link_key() -> bytes:
    f = _link_key_file()
    if not f.exists():
        with _lock:
            if not f.exists():
                f.write_bytes(secrets.token_bytes(32))
                try:
                    f.chmod(0o600)
                except OSError:
                    pass
    return f.read_bytes()


def clip_link(job_id: str, file_name: str = "final.mp4", seconds: int = 3600, request_origin: str = "") -> str:
    """Create a 1-hour HMAC-signed URL so Instagram Reels can fetch the rendered MP4."""
    body = json.dumps([job_id, file_name, int(time.time() + seconds)], separators=(",", ":")).encode()
    b = base64.urlsafe_b64encode(body).decode().rstrip("=")
    sig = base64.urlsafe_b64encode(hmac.new(_link_key(), b.encode(), hashlib.sha256).digest()[:18]).decode().rstrip("=")
    base = get_public_base_url(request_origin)
    return f"{base}/api/publish/pub/{b}.{sig}"


def read_clip_link(token: str) -> tuple[str, str] | None:
    """Return `(job_id, file_name)` for a valid, unexpired signed token, else None."""
    try:
        clean = token[:-4] if token.endswith(".mp4") else token
        b, sig = clean.split(".", 1)
        want = base64.urlsafe_b64encode(hmac.new(_link_key(), b.encode(), hashlib.sha256).digest()[:18]).decode().rstrip("=")
        if not hmac.compare_digest(sig, want):
            return None
        job_id, name, until = json.loads(base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)))
        if time.time() > float(until) or not re.fullmatch(r"[\w\-]+\.mp4", str(name)):
            return None
        return str(job_id), str(name)
    except (ValueError, TypeError):
        return None


# ------------------------------------------------------------------ Account store & channel bindings


def _all_raw() -> list[dict[str, Any]]:
    f = _accounts_file()
    if not f.exists():
        return []
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        return [a for a in data if isinstance(a, dict) and a.get("platform") in PLATFORM_NAMES]
    except (OSError, ValueError):
        return []


def _write_accounts(items: list[dict[str, Any]]) -> None:
    with _lock:
        f = _accounts_file()
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, indent=2), encoding="utf-8")
        try:
            tmp.chmod(0o600)
        except OSError:
            pass
        tmp.replace(f)


def get(account_id: str) -> dict[str, Any] | None:
    acc = next((a for a in _all_raw() if a.get("id") == account_id), None)
    if acc is not None:
        return acc
    aid = str(account_id or "")
    if aid.startswith("ig_env_"):
        uid = aid[len("ig_env_"):]
        for cid in ALLOWED_CHANNELS:
            env_acc = _ig_account_from_env(cid)
            if env_acc and str(env_acc.get("user_id") or "") == uid:
                return env_acc
    return None


def _put(acc: dict[str, Any]) -> None:
    with _lock:
        items = _all_raw()
        existing = next((a for a in items if a.get("id") == acc["id"]), None)
        if existing and "channels" not in acc:
            acc["channels"] = list(existing.get("channels") or [])
        rest = [a for a in items if a.get("id") != acc["id"]]
        _write_accounts(rest + [acc])


def remove(account_id: str) -> bool:
    with _lock:
        items = _all_raw()
        kept = [a for a in items if a.get("id") != account_id]
        if len(kept) == len(items):
            return False
        _write_accounts(kept)
        return True


def bind_account(account_id: str, channel_id: str, bind: bool = True) -> dict[str, Any]:
    cid = str(channel_id or "").strip().lower()
    if cid not in ALLOWED_CHANNELS:
        raise ValueError(f"Unknown channel '{channel_id}'.")
    with _lock:
        items = _all_raw()
        target = next((a for a in items if a.get("id") == account_id), None)
        if not target:
            raise ValueError("Account not found.")
        platform = target["platform"]
        if bind:
            # One active account per (platform, channel_id): clear this channel from sibling accounts of same platform.
            for a in items:
                chs = [c for c in (a.get("channels") or []) if c in ALLOWED_CHANNELS]
                if a.get("platform") == platform and a.get("id") != account_id and cid in chs:
                    a["channels"] = [c for c in chs if c != cid]
            target_chs = [c for c in (target.get("channels") or []) if c in ALLOWED_CHANNELS]
            if cid not in target_chs:
                target_chs.append(cid)
            target["channels"] = target_chs
        else:
            target["channels"] = [c for c in (target.get("channels") or []) if c != cid and c in ALLOWED_CHANNELS]
        _write_accounts(items)
        return _public_account(target)


def channel_bindings() -> dict[str, dict[str, str | None]]:
    items = _all_raw()
    bindings: dict[str, dict[str, str | None]] = {
        cid: {"youtube": None, "instagram": None} for cid in ALLOWED_CHANNELS
    }
    for acc in items:
        plat = acc.get("platform")
        if plat not in PLATFORM_NAMES:
            continue
        for cid in acc.get("channels") or []:
            if cid in bindings:
                bindings[cid][plat] = acc["id"]
    for cid in ALLOWED_CHANNELS:
        env_acc = _ig_account_from_env(cid)
        if env_acc and not bindings[cid]["instagram"]:
            bindings[cid]["instagram"] = env_acc["id"]
    return bindings


def _ig_env_credentials(channel_id: str) -> tuple[str | None, str | None]:
    """(user_id, access_token) from per-channel env vars, then global IG env vars.

    The token is sanitized (quotes/whitespace/'Bearer ' prefix stripped) so a
    dirty .env value never reaches the Graph API.
    """
    upper = normalize_ig_channel_key(channel_id).upper()
    token = sanitize_ig_token(
        ig_env_lookup(f"IG_ACCESS_TOKEN_{upper}")
        or ig_env_lookup(f"IG_TOKEN_{upper}")
        or ig_env_lookup("IG_ACCESS_TOKEN")
        or ig_env_lookup("IG_TOKEN")
    )
    uid = ig_env_lookup(f"IG_USER_ID_{upper}") or ig_env_lookup("IG_USER_ID") or None
    if not uid or not token:
        return None, None
    return uid, token


def _ig_account_from_env(channel_id: str) -> dict[str, Any] | None:
    """Synthesize an Instagram account from .env credentials for a channel."""
    uid, token = _ig_env_credentials(channel_id)
    if not uid or not token:
        return None
    token_s = str(token or "")
    return {
        "id": f"ig_env_{uid}",
        "platform": "instagram",
        "api": "facebook" if token_s.startswith("EAA") else None,
        "name": f"@{uid}",
        "user_id": uid,
        "token": token_s,
        "token_time": time.time(),
    }


def account_for_channel(channel_id: str, platform: str) -> dict[str, Any] | None:
    cid = str(channel_id or "").strip().lower()
    if platform == "instagram":
        env_acc = _ig_account_from_env(cid)
        if env_acc:
            return env_acc
    for acc in _all_raw():
        if acc.get("platform") == platform and cid in (acc.get("channels") or []):
            return acc
    return None


def account_status(a: dict[str, Any]) -> tuple[str, str]:
    """(status, note) health of a stored account, for UI badges.

    status ∈ connected | token_expired | missing_upload_scope | reconnect_required
    """
    if a.get("platform") == "youtube":
        if a.get("refresh_error"):
            return "token_expired", f"Last refresh failed: {str(a.get('refresh_error'))[:120]}"
        if not a.get("refresh_token"):
            return "reconnect_required", "No refresh token stored — reconnect."
        scopes = a.get("scopes") or []
        if scopes and not any("youtube.upload" in str(s) for s in scopes):
            return "missing_upload_scope", "Granted scopes lack youtube.upload — reconnect and allow uploading."
        return "connected", ""
    if a.get("token"):
        return "connected", ""
    return "reconnect_required", "No access token stored — reconnect."


def _public_account(a: dict[str, Any]) -> dict[str, Any]:
    status, note = account_status(a)
    return {
        "id": a["id"],
        "platform": a["platform"],
        "label": PLATFORM_NAMES[a["platform"]],
        "name": a.get("name") or a["id"],
        "added": a.get("added"),
        "detail": a.get("detail") or "",
        "channels": [c for c in (a.get("channels") or []) if c in ALLOWED_CHANNELS],
        "status": status,
        "status_note": note,
    }


def list_accounts() -> dict[str, Any]:
    stored = [_public_account(a) for a in _all_raw()]
    seen = {a["id"] for a in stored}
    env_accounts = []
    for cid in ALLOWED_CHANNELS:
        env_acc = _ig_account_from_env(cid)
        if env_acc and env_acc["id"] not in seen:
            seen.add(env_acc["id"])
            env_accounts.append(_public_account(env_acc))
    return {
        "accounts": stored + env_accounts,
        "bindings": channel_bindings(),
    }


def _check(r: httpx.Response, what: str) -> httpx.Response:
    if r.status_code >= 400:
        raise RuntimeError(f"{what} failed ({r.status_code}): {r.text[:300]}")
    return r


# ------------------------------------------------------------------ YouTube OAuth & Upload


def _youtube_finish(code: str, request_origin: str = "") -> dict[str, Any]:
    cid, secret = app_keys("google")
    tok = _check(
        httpx.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": cid,
                "client_secret": secret,
                "redirect_uri": redirect_for("youtube", request_origin),
                "grant_type": "authorization_code",
            },
            timeout=30,
        ),
        "Google sign-in",
    ).json()
    if "refresh_token" not in tok:
        raise ValueError(
            "Google did not return a refresh_token. Revoke Leviathon's access in your Google account security settings and connect again."
        )
    ch = _check(
        httpx.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"part": "snippet", "mine": "true"},
            headers={"Authorization": f"Bearer {tok['access_token']}"},
            timeout=30,
        ),
        "Reading YouTube channel",
    ).json()
    if not ch.get("items"):
        raise ValueError("That Google account has no YouTube channel. Create one on YouTube first.")
    item = ch["items"][0]
    granted = [s for s in str(tok.get("scope") or "").split() if s] or list(YT_SCOPES.split())
    acc = {
        "id": f"yt_{item['id']}",
        "platform": "youtube",
        "name": item["snippet"]["title"],
        "added": time.time(),
        "refresh_token": tok["refresh_token"],
        "access_token": tok["access_token"],
        "expires": time.time() + int(tok.get("expires_in", 3600)) - 60,
        "scopes": granted,
    }
    if "youtube.upload" not in " ".join(granted):
        log.warning("[social] YouTube connection granted without youtube.upload scope: %s", granted)
    _put(acc)
    return acc


def _yt_token(acc: dict[str, Any]) -> str:
    """Return a valid YouTube access token, refreshing (and persisting) it when expired.

    On refresh failure (expired/revoked refresh token) the error is persisted on the
    account so the UI can badge it, and a re-auth action is raised.
    """
    if float(acc.get("expires") or 0) > time.time():
        return str(acc["access_token"])
    refresh_token = str(acc.get("refresh_token") or "")
    if not refresh_token:
        raise RuntimeError(
            "YouTube sign-in has no refresh token stored. Reconnect this account in Settings → Connected Accounts."
        )
    cid, secret = app_keys("google")
    if not cid or not secret:
        raise RuntimeError(
            "Google OAuth app is not configured (GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET missing). "
            "Add them in Settings → Connected Accounts, then reconnect YouTube."
        )
    try:
        tok = _check(
            httpx.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": cid,
                    "client_secret": secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
                timeout=30,
            ),
            "Refreshing YouTube sign-in",
        ).json()
    except Exception as e:
        acc["refresh_error"] = str(e)[:300]
        acc["refresh_error_at"] = time.time()
        _put(acc)
        log.warning("[social] YouTube token refresh failed for %s: %s", acc.get("id"), str(e)[:200])
        raise RuntimeError(
            "YouTube sign-in expired or was revoked — reconnect this account in Settings → Connected Accounts."
        ) from e
    acc.update(access_token=tok["access_token"], expires=time.time() + int(tok.get("expires_in", 3600)) - 60)
    if tok.get("refresh_token"):
        acc["refresh_token"] = str(tok["refresh_token"])  # Google may rotate refresh tokens
    acc.pop("refresh_error", None)
    acc.pop("refresh_error_at", None)
    _put(acc)
    return str(acc["access_token"])


def youtube_upload(
    acc: dict[str, Any],
    path: Path,
    title: str,
    description: str,
    tags: list[str],
    privacy: str = "unlisted",
    is_short: bool = True,
    publish_at_iso: str | None = None,
) -> tuple[str, str]:
    token = _yt_token(acc)
    clean_publish_at = str(publish_at_iso or "").strip()
    priv = "private" if clean_publish_at else (privacy if privacy in ("public", "unlisted", "private") else "unlisted")
    status_meta: dict[str, Any] = {
        "privacyStatus": priv,
        "selfDeclaredMadeForKids": False,
        "embeddable": True,
        "publicStatsViewable": True,
        "license": "youtube",
        "containsSyntheticMedia": False,
    }
    if clean_publish_at:
        status_meta["publishAt"] = clean_publish_at
    meta = {
        "snippet": {
            "title": re.sub(r"[<>]", "", title)[:100] or "Leviathon Short",
            "description": re.sub(r"[<>]", "", description)[:4900],
            "tags": [str(t).strip() for t in (tags or []) if str(t).strip()][:15],
            "categoryId": "22",
        },
        "status": status_meta,
    }
    size = path.stat().st_size
    start = _check(
        httpx.post(
            "https://www.googleapis.com/upload/youtube/v3/videos",
            params={"uploadType": "resumable", "part": "snippet,status"},
            json=meta,
            headers={
                "Authorization": f"Bearer {token}",
                "X-Upload-Content-Type": "video/mp4",
                "X-Upload-Content-Length": str(size),
            },
            timeout=60,
        ),
        "Starting YouTube upload",
    )
    with path.open("rb") as f:
        done = _check(
            httpx.put(
                start.headers["Location"],
                content=f.read(),
                headers={"Authorization": f"Bearer {token}", "Content-Type": "video/mp4"},
                timeout=900,
            ),
            "Uploading to YouTube",
        ).json()
    vid = str(done["id"])
    url = f"https://www.youtube.com/shorts/{vid}" if is_short else f"https://www.youtube.com/watch?v={vid}"
    return vid, url


def youtube_set_thumbnail(acc: dict[str, Any], video_id: str, thumb_path: Path) -> tuple[bool, str]:
    p = Path(thumb_path)
    if not video_id or not p.is_file():
        return False, "Missing thumbnail file"
    try:
        token = _yt_token(acc)
        mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
        r = httpx.post(
            "https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
            params={"videoId": video_id, "uploadType": "media"},
            content=p.read_bytes(),
            headers={"Authorization": f"Bearer {token}", "Content-Type": mime},
            timeout=60,
        )
        if r.status_code == 200:
            return True, ""
        return False, f"HTTP {r.status_code}"
    except Exception as e:
        return False, str(e)[:120]


def youtube_publish_now(acc: dict[str, Any], video_id: str, privacy: str = "public") -> tuple[bool, str]:
    """Attempt to transition a scheduled private YouTube video to public/unlisted immediately."""
    if not video_id:
        return False, "Missing video ID"
    priv = privacy if privacy in ("public", "unlisted") else "public"
    try:
        token = _yt_token(acc)
        r = httpx.put(
            "https://www.googleapis.com/upload/youtube/v3/videos",
            params={"part": "status"},
            json={"id": video_id, "status": {"privacyStatus": priv, "selfDeclaredMadeForKids": False}},
            headers={"Authorization": f"Bearer {token}"},
            timeout=60,
        )
        if r.status_code in (200, 204):
            return True, ""
        return False, f"HTTP {r.status_code}: {r.text[:160]}"
    except Exception as e:
        return False, str(e)[:160]


# ------------------------------------------------------------------ Instagram OAuth & Reels Upload


def _fb_long(token: str, cid: str = "", secret: str = "") -> str:
    if not cid:
        cid, secret = app_keys("instagram")
    r = _check(
        httpx.get(
            f"{FB}/oauth/access_token",
            params={
                "grant_type": "fb_exchange_token",
                "client_id": cid,
                "client_secret": secret,
                "fb_exchange_token": token,
            },
            timeout=30,
        ),
        "Extending Instagram token",
    ).json()
    return str(r.get("access_token") or token)


def _instagram_save(token: str) -> dict[str, Any]:
    me = _check(
        httpx.get(
            f"{IG}/me",
            params={"fields": "user_id,username,account_type"},
            headers={"Authorization": f"Bearer {token}"},
            timeout=30,
        ),
        "Reading Instagram account",
    ).json()
    kind = str(me.get("account_type") or "")
    acc = {
        "id": f"ig_{me['user_id']}",
        "platform": "instagram",
        "name": "@" + str(me.get("username") or me["user_id"]),
        "added": time.time(),
        "user_id": str(me["user_id"]),
        "token": token,
        "token_time": time.time(),
        "detail": {"BUSINESS": "Business account", "MEDIA_CREATOR": "Creator account"}.get(kind.upper(), ""),
    }
    _put(acc)
    return acc


def _instagram_save_fb(token: str, ig_id: str, fb_user: str = "") -> dict[str, Any]:
    me = _check(
        httpx.get(f"{FB}/{ig_id}", params={"fields": "id,username", "access_token": token}, timeout=30),
        "Reading Instagram account",
    ).json()
    acc = {
        "id": f"ig_{me.get('id') or ig_id}",
        "platform": "instagram",
        "api": "facebook",
        "name": "@" + str(me.get("username") or ig_id),
        "added": time.time(),
        "user_id": str(me.get("id") or ig_id),
        "token": token,
        "token_time": time.time(),
        "fb_user": fb_user,
        "detail": "Facebook-linked IG",
    }
    _put(acc)
    return acc


def _instagram_finish_fb(code: str, request_origin: str = "") -> dict[str, Any]:
    cid, secret = app_keys("instagram")
    tok = _check(
        httpx.get(
            f"{FB}/oauth/access_token",
            params={
                "client_id": cid,
                "client_secret": secret,
                "redirect_uri": redirect_for("instagram", request_origin),
                "code": code,
            },
            timeout=30,
        ),
        "Instagram sign-in",
    ).json()
    try:
        token = _fb_long(tok["access_token"], cid, secret)
    except Exception:
        token = tok["access_token"]

    ids: list[str] = []
    fb_user = ""
    try:
        info = (
            _check(
                httpx.get(
                    f"{FB}/debug_token",
                    params={"input_token": token, "access_token": f"{cid}|{secret}"},
                    timeout=30,
                ),
                "Reading shared permissions",
            )
            .json()
            .get("data", {})
        )
        fb_user = str(info.get("user_id") or "")
        for g in info.get("granular_scopes") or []:
            if str(g.get("scope", "")).startswith("instagram"):
                ids += [str(i) for i in g.get("target_ids") or []]
    except Exception:
        pass

    fields = "instagram_business_account{id},connected_instagram_account{id}"
    try:
        pages = (
            _check(
                httpx.get(f"{FB}/me/accounts", params={"fields": f"id,{fields}", "limit": 100, "access_token": token}, timeout=30),
                "Reading Facebook Pages",
            )
            .json()
            .get("data", [])
            or []
        )
        for p in pages:
            for k in ("instagram_business_account", "connected_instagram_account"):
                if (p.get(k) or {}).get("id"):
                    ids.append(str(p[k]["id"]))
    except Exception:
        pass

    ids = list(dict.fromkeys(ids))
    if not ids:
        raise ValueError(
            "No Instagram Business/Creator account was found on the shared Facebook Page. Link your Instagram account to a Page and try again."
        )
    first = None
    for ig_id in ids[:5]:
        acc = _instagram_save_fb(token, ig_id, fb_user)
        first = first or acc
    assert first is not None
    return first


def _instagram_finish(code: str, request_origin: str = "") -> dict[str, Any]:
    if ig_config():
        return _instagram_finish_fb(code, request_origin)
    cid, secret = app_keys("instagram")
    short = _check(
        httpx.post(
            "https://api.instagram.com/oauth/access_token",
            data={
                "client_id": cid,
                "client_secret": secret,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_for("instagram", request_origin),
                "code": code,
            },
            timeout=30,
        ),
        "Instagram sign-in",
    ).json()
    if isinstance(short.get("data"), list) and short["data"]:
        short = short["data"][0]
    if "instagram_business_content_publish" not in str(short.get("permissions", "instagram_business_content_publish")):
        raise ValueError("Instagram needs content publish permission. Connect again and allow all permissions.")
    long = _check(
        httpx.get(
            f"{IG}/access_token",
            params={"grant_type": "ig_exchange_token", "client_secret": secret, "access_token": short["access_token"]},
            timeout=30,
        ),
        "Exchanging Instagram token",
    ).json()
    return _instagram_save(long["access_token"])


def _ig_host(acc: dict[str, Any]) -> str:
    """Graph host for an account. The token type wins: EAA (Facebook Login) tokens
    are only valid on graph.facebook.com, Instagram Login tokens on graph.instagram.com.
    An explicit api='facebook' flag also forces the Facebook host."""
    if acc.get("api") == "facebook" or str(acc.get("token") or "").startswith("EAA"):
        return FB
    return IG


def _ig_token(acc: dict[str, Any]) -> str:
    """Return a usable Instagram/Facebook access token for an account.

    Sanitizes the stored token and fails fast (actionable error) when it is
    structurally unusable, so callers never send garbage to Meta. Expired-token
    refresh stays best-effort: a refresh failure keeps the old token working
    (if still valid) but is now logged instead of silently swallowed.
    """
    token = sanitize_ig_token(acc.get("token"))
    problem = ig_token_problem(token)
    if problem:
        raise RuntimeError(
            f"Instagram account '{acc.get('name') or acc.get('id')}' has an unusable access token ({problem}). "
            "Fix it in .env or reconnect the account in Settings → Connected Accounts."
        )
    if time.time() - float(acc.get("token_time") or 0) > 7 * 86400:
        try:
            if acc.get("api") == "facebook":
                acc.update(token=_fb_long(token), token_time=time.time())
            else:
                r = _check(
                    httpx.get(
                        f"{IG}/refresh_access_token",
                        params={"grant_type": "ig_refresh_token"},
                        headers={"Authorization": f"Bearer {token}"},
                        timeout=30,
                    ),
                    "Refreshing Instagram token",
                ).json()
                acc.update(token=r["access_token"], token_time=time.time())
            _put(acc)
        except Exception as e:
            log.warning("[social] Instagram token refresh failed for %s: %s", acc.get("id"), str(e)[:160])
    # After a successful refresh acc["token"] holds the fresh token; otherwise fall
    # back to the sanitized stored token.
    return sanitize_ig_token(acc.get("token") or token)


def test_connection(acc: dict[str, Any]) -> dict[str, Any]:
    """Fail-fast validation of an Instagram account's token via Meta's /me endpoint.

    Calls GET {host}/me?fields=id,username with the sanitized token in the
    Authorization header. Facebook *user* tokens reject the deprecated `username`
    field (error #12), so one id-only retry follows. The token is never logged
    or returned.
    """
    if acc.get("platform") != "instagram":
        return {"ok": False, "error": "Test Connection is only available for Instagram accounts."}
    token = sanitize_ig_token(acc.get("token"))
    problem = ig_token_problem(token)
    if problem:
        return {
            "ok": False,
            "error": f"Stored access token is unusable ({problem}). Fix it in .env or reconnect this account.",
        }
    host = _ig_host(acc)
    headers = {"Authorization": f"Bearer {token}"}
    try:
        r = httpx.get(f"{host}/me", params={"fields": "id,username"}, headers=headers, timeout=20)
    except httpx.HTTPError as e:
        log.warning("[social] Instagram connection test unreachable for %s: %s", acc.get("id"), type(e).__name__)
        return {"ok": False, "error": f"Could not reach {host} ({type(e).__name__})."}
    try:
        body = r.json()
    except ValueError:
        body = {}
    err = body.get("error") if isinstance(body, dict) else None
    err = err if isinstance(err, dict) else {}
    if r.status_code >= 400 or err:
        msg = str(err.get("message") or "")[:200] or f"HTTP {r.status_code}"
        if err.get("code") == 12 or ("username" in msg.lower() and "deprecated" in msg.lower()):
            # Facebook user tokens: `username` is deprecated -> verify identity with id only.
            try:
                r2 = httpx.get(f"{host}/me", params={"fields": "id"}, headers=headers, timeout=20)
                body2 = r2.json()
            except (httpx.HTTPError, ValueError):
                body2 = {}
            if r2.status_code < 400 and isinstance(body2, dict) and body2.get("id"):
                log.info("[social] Instagram connection test OK for %s (id-only)", acc.get("id"))
                return {
                    "ok": True,
                    "user_id": str(body2.get("id") or ""),
                    "username": "",
                    "host": host,
                    "note": "Token valid — 'username' is deprecated for this token type; identity verified by id.",
                }
        log.info("[social] Instagram connection test FAILED for %s: %s", acc.get("id"), msg[:120])
        return {"ok": False, "error": msg}
    log.info("[social] Instagram connection test OK for %s", acc.get("id"))
    return {
        "ok": True,
        "user_id": str(body.get("id") or ""),
        "username": str(body.get("username") or ""),
        "host": host,
    }


def instagram_upload(
    acc: dict[str, Any],
    path: Path,
    caption: str,
    job_id: str = "",
    request_origin: str = "",
) -> tuple[str, str]:
    """Publish an Instagram Reel via signed HTTPS URL (when public_base_url is HTTPS) or resumable upload."""
    token = _ig_token(acc)
    auth = {"Authorization": f"Bearer {token}"}
    uid, host = str(acc["user_id"]), _ig_host(acc)
    base = get_public_base_url(request_origin)
    if is_public_https(base) and job_id:
        media_url = clip_link(job_id, path.name, request_origin=request_origin)
        box = _check(
            httpx.post(
                f"{host}/{uid}/media",
                data={
                    "media_type": "REELS",
                    "video_url": media_url,
                    "caption": caption[:2200],
                    "share_to_feed": "true",
                },
                headers=auth,
                timeout=60,
            ),
            "Creating Instagram Reels container",
        ).json()
    else:
        box = _check(
            httpx.post(
                f"{host}/{uid}/media",
                data={
                    "media_type": "REELS",
                    "upload_type": "resumable",
                    "caption": caption[:2200],
                    "share_to_feed": "true",
                },
                headers=auth,
                timeout=60,
            ),
            "Starting Instagram resumable upload",
        ).json()
        with path.open("rb") as f:
            _check(
                httpx.post(
                    f"{IG_UPLOAD}/{box['id']}",
                    content=f.read(),
                    headers={
                        "Authorization": f"OAuth {token}",
                        "offset": "0",
                        "file_size": str(path.stat().st_size),
                    },
                    timeout=900,
                ),
                "Uploading video to Instagram (set a public HTTPS Public Base URL in Settings if your app requires video_url)",
            )

    for _ in range(90):
        st = _check(
            httpx.get(
                f"{host}/{box['id']}",
                params={"fields": "status_code,status"},
                headers=auth,
                timeout=30,
            ),
            "Checking Instagram container status",
        ).json()
        code = st.get("status_code")
        if code in ("FINISHED", "PUBLISHED"):
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram rejected the video: {st.get('status', code)}")
        time.sleep(6)
    else:
        raise RuntimeError("Instagram took too long to process the video.")

    pub = _check(
        httpx.post(
            f"{host}/{uid}/media_publish",
            data={"creation_id": box["id"]},
            headers=auth,
            timeout=60,
        ),
        "Publishing Instagram Reel",
    ).json()
    link = ""
    try:
        link = (
            httpx.get(f"{host}/{pub['id']}", params={"fields": "permalink"}, headers=auth, timeout=30)
            .json()
            .get("permalink", "")
        )
    except Exception:
        pass
    return str(pub["id"]), str(link)
