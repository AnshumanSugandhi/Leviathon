"""Leviathon Studio v3.0 configuration (decoupled from PeakCut)."""
from __future__ import annotations

import contextvars
import copy
import json
import os
import re
from pathlib import Path
from typing import Any
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]

DEFAULT_CHANNEL = "chupchaap"
ALLOWED_CHANNELS = ("chupchaap", "deadlock", "chitraverse", "clipper")
ACTIVE_CHANNEL_CTX: contextvars.ContextVar[str] = contextvars.ContextVar(
    "leviathon_active_channel", default=DEFAULT_CHANNEL
)

CHANNEL_KEY_LABELS: dict[str, str] = {
    "groq": "Groq (Story / Director / SEO)",
    "gemini": "Google Gemini (LLM)",
    "openrouter": "OpenRouter (LLM)",
    "elevenlabs": "ElevenLabs (Voice)",
    "sarvam": "Sarvam (Voice)",
    "google_ai_studio": "Google AI Studio (Gemini TTS)",
}

CHANNEL_PRESETS: dict[str, dict[str, Any]] = {
    "chupchaap": {
        "label": "ChupChaap",
        "engine": "roundfolk",
        "default_set": "office_interior",
        "default_font": "Poppins ExtraBold",
        "default_script_style": "witty",
        "default_cta_template": "Law {next_num} ke liye follow karo... chupchaap!",
        # ChupChaap default TTS provider: Google AI Studio (Gemini TTS).
        "default_provider": "google_ai_studio",
        "default_voices": {
            "narrator/rahul/kabir/viraj": "Fenrir",
            "bunty": "Puck",
            "boss": "Orus",
            "coworker/rohan": "Charon",
            "female": "Zephyr",
        },
    },
    "deadlock": {
        "label": "Deadlock.2D",
        "engine": "deadlock_2d",
        "default_set": "deserted_classroom",
        "default_font": "Anton",
        "default_script_style": "dark_thriller",
        "default_cta_template": "Part {next_num} ke liye follow karo!",
    },
    "chitraverse": {
        "label": "Chitraverse",
        "engine": "deadlock_2d",
        "default_set": "deserted_classroom",
        "default_font": "Anton",
        "default_script_style": "dark_thriller",
        "default_cta_template": "Part {next_num} ke liye follow karo!",
    },
    "clipper": {
        "label": "Viral Clips #3",
        "engine": "clipper",
        "default_layout": "facecam_top",
        "default_font": "Poppins Black",
        "default_script_style": "witty",
        "default_cta_template": "Part {next_num} ke liye follow karo!",
    },
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Leviathon Studio"
    app_version: str = "3.0.0"
    host: str = "127.0.0.1"
    port: int = 8765
    frontend_url: str = ""
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://127.0.0.1:8765"

    # Storage directories
    data_dir: Path = REPO_ROOT / "data"
    repo_skills_dir: Path = REPO_ROOT / "skills"
    remotion_dir: Path = REPO_ROOT / "engines" / "remotion-3d"
    chupchaap_dir: Path = REPO_ROOT / "engines" / "chupchaap-2d"

    # AI Provider keys (5-Layer Smart Model Router)
    groq_api_key: str = ""
    gemini_api_key: str = ""
    google_api_key: str = ""
    google_api_keys: str = ""
    gemini_api_keys: str = ""
    google_ai_api_key: str = ""
    google_ai_studio_api_key: str = ""
    openrouter_api_key: str = ""
    elevenlabs_api_key: str = ""
    sarvam_api_key: str = ""

    # Remote Render Worker compute mode: "cpu" (swangle, --concurrency=2) or "gpu" (angle-egl).
    remote_worker_compute_mode: str = "cpu"
    remote_worker_concurrency: int = 2

    # Social OAuth apps (YouTube Google OAuth & Instagram Login / Graph API)
    google_client_id: str = ""
    google_client_secret: str = ""
    instagram_app_id: str = ""
    instagram_app_secret: str = ""
    instagram_config_id: str = ""
    public_base_url: str = ""
    ig_access_token: str = ""
    ig_user_id: str = ""
    ig_access_token_chupchaap: str = ""
    ig_user_id_chupchaap: str = ""
    ig_access_token_deadlock: str = ""
    ig_user_id_deadlock: str = ""

    # Default models per layer
    default_story_provider: str = "gemini"
    default_story_model: str = "gemini-3.5-flash-lite"
    default_director_provider: str = "groq"
    default_director_model: str = "openai/gpt-oss-120b"
    default_seo_provider: str = "groq"
    default_seo_model: str = "openai/gpt-oss-20b"

    # Layer 3 Remote GPU Worker (Kaggle T4x2 / Google Colab T4 tunnel URL)
    colab_worker_url: str = ""
    kaggle_worker_url: str = ""
    colab_render_timeout: int = 3600

    # Layer 3 quality presets: draft renders at 0.5x for staging review.
    draft_scale: float = 0.5
    hd_scale: float = 1.0

    # Preferred ElevenLabs Voice IDs
    default_narrator_voice: str = "P1bg08DkjqiVEzOn76yG"

    @property
    def jobs_dir(self) -> Path:
        p = self.data_dir / "jobs"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def outputs_dir(self) -> Path:
        p = self.data_dir / "outputs"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def custom_skills_dir(self) -> Path:
        p = self.data_dir / "skills"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def voice_uploads_dir(self) -> Path:
        p = self.data_dir / "voice_uploads"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def watermark_dir(self) -> Path:
        p = self.data_dir / "watermark"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def social_dir(self) -> Path:
        p = self.data_dir / "social"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def previews_dir(self) -> Path:
        p = self.data_dir / "previews"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def stills_dir(self) -> Path:
        p = self.data_dir / "stills"
        p.mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()

# ------------------------------------------------------------------ Instagram credential env aliases
# .env may name per-channel credentials either way:
#   IG_ACCESS_TOKEN_<CHANNEL> / IG_USER_ID_<CHANNEL> (canonical)
#   IG_TOKEN_<CHANNEL> / IG_USER_ID_<CHANNEL>            (alias)
# Channel matching is case-insensitive and tolerates engine-suffixed ids
# (e.g. "deadlock_2d" resolves to the "deadlock" channel).

IG_TOKEN_ENV_PREFIXES = ("IG_ACCESS_TOKEN", "IG_TOKEN")
IG_USER_ID_ENV_PREFIXES = ("IG_USER_ID",)


def _is_engine_suffix(part: str) -> bool:
    return len(part) >= 2 and part[-1] == "d" and part[:-1].isdigit()


def normalize_ig_channel_key(channel_id: str | None) -> str:
    """Normalize a channel id for env-var lookup (lowercase, engine suffixes dropped)."""
    key = str(channel_id or "").strip().lower()
    parts = key.split("_") if key else []
    while len(parts) > 1 and _is_engine_suffix(parts[-1]):
        parts.pop()
    return "_".join(parts)


def ig_env_lookup(name: str) -> str | None:
    """Exact env lookup with a case-insensitive fallback (env names are usually uppercase)."""
    if name in os.environ:
        return os.environ[name]
    upper = name.upper()
    for key, value in os.environ.items():
        if key.upper() == upper:
            return value
    return None


def ig_env_var_names(channel_id: str | None) -> tuple[list[str], list[str]]:
    """Candidate env var names for a channel: (token_names, user_id_names)."""
    key = normalize_ig_channel_key(channel_id).upper()
    token_names = [f"{prefix}_{key}" for prefix in IG_TOKEN_ENV_PREFIXES]
    user_id_names = [f"{prefix}_{key}" for prefix in IG_USER_ID_ENV_PREFIXES]
    return token_names, user_id_names


def _settings_value(attr: str) -> str:
    return str(getattr(settings, attr, "") or "").strip()


# ------------------------------------------------------------------ Instagram/Facebook token hygiene
# Meta access tokens are opaque [A-Za-z0-9_-] strings. Tokens pasted into .env or
# shell environments often carry surrounding quotes, stray whitespace/newlines or
# an accidental "Bearer " prefix; Meta then rejects them with
# "Invalid OAuth access token". These helpers normalize and validate tokens so
# publishing fails fast with an actionable message instead of a late 401.

_IG_BEARER_PREFIX_RE = re.compile(r"^\s*bearer\s+", re.IGNORECASE)
_IG_TOKEN_CHARSET_RE = re.compile(r"[A-Za-z0-9_\-]+")
IG_GRAPH_HOSTS = {"facebook": "https://graph.facebook.com", "instagram": "https://graph.instagram.com"}


def sanitize_ig_token(raw: str | None) -> str:
    """Normalize a raw Meta access token.

    Strips surrounding whitespace/newlines, one accidental "Bearer " prefix,
    one layer of matching surrounding quotes, and any inner whitespace
    (tokens pasted across line wraps). Never raises; returns "" for empty input.
    """
    t = str(raw or "").strip()
    t = _IG_BEARER_PREFIX_RE.sub("", t, count=1).strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in ("'", '"'):
        t = t[1:-1].strip()
    return re.sub(r"\s+", "", t)


def ig_token_problem(raw: str | None) -> str:
    """Return a human-readable reason the token looks unusable ('' when it looks fine).

    Cheap structural checks only — real validity is proven by Test Connection.
    """
    t = sanitize_ig_token(raw)
    if not t:
        return "empty"
    if len(t) < 10:
        return "too short to be a Meta access token"
    if not _IG_TOKEN_CHARSET_RE.fullmatch(t):
        return "contains characters Meta access tokens never contain (quotes, spaces, % or dots)"
    return ""


def ig_token_kind(token: str | None) -> str:
    """'facebook' for Facebook Login tokens (EAA...), 'instagram' for Instagram Login tokens.

    The two Meta hosts are not interchangeable: graph.facebook.com expects EAA
    tokens, graph.instagram.com expects Instagram Login tokens. Sending an EAA
    token to graph.instagram.com fails with "Invalid OAuth access token".
    """
    return "facebook" if sanitize_ig_token(token).startswith("EAA") else "instagram"


def ig_graph_host(token: str | None) -> str:
    """Graph API host that matches the token type (no version suffix)."""
    return IG_GRAPH_HOSTS[ig_token_kind(token)]


def resolve_ig_credentials(channel_id: str | None = None) -> tuple[str, str]:
    """Resolve (access_token, user_id) for a channel.

    Priority:
    1. Settings fields for the channel: ig_access_token_<channel> / ig_user_id_<channel>.
    2. Env aliases: IG_ACCESS_TOKEN_<CHANNEL> or IG_TOKEN_<CHANNEL> (token),
       IG_USER_ID_<CHANNEL> (user id). Channel matching is case-insensitive.
    3. Global fallbacks: settings.ig_access_token / ig_user_id, then env
       IG_ACCESS_TOKEN / IG_USER_ID.
    """
    key = normalize_ig_channel_key(channel_id)
    token = _settings_value(f"ig_access_token_{key}")
    user_id = _settings_value(f"ig_user_id_{key}")
    if not token:
        for name in (f"IG_ACCESS_TOKEN_{key.upper()}", f"IG_TOKEN_{key.upper()}"):
            value = ig_env_lookup(name)
            if value and value.strip():
                token = value.strip()
                break
    if not user_id:
        value = ig_env_lookup(f"IG_USER_ID_{key.upper()}")
        if value and value.strip():
            user_id = value.strip()
    if not token:
        global_token = _settings_value("ig_access_token")
        if not global_token:
            for name in ("IG_ACCESS_TOKEN", "IG_TOKEN"):
                env_token = ig_env_lookup(name)
                if env_token and env_token.strip():
                    global_token = env_token.strip()
                    break
        token = global_token
    if not user_id:
        global_user_id = _settings_value("ig_user_id")
        if not global_user_id:
            env_user_id = ig_env_lookup("IG_USER_ID")
            if env_user_id and env_user_id.strip():
                global_user_id = env_user_id.strip()
        user_id = global_user_id
    # Sanitize once at the exit so quotes/whitespace/'Bearer ' prefixes from .env,
    # settings fields or shell-injected env never reach the Graph API.
    return sanitize_ig_token(token), user_id


def ig_missing_env_vars(channel_id: str | None = None) -> list[str]:
    """Env var names that are not resolvable for the channel (never returns secret values)."""
    token, user_id = resolve_ig_credentials(channel_id)
    token_names, user_id_names = ig_env_var_names(channel_id)
    missing: list[str] = []
    if not token:
        missing.extend(name for name in token_names if not (ig_env_lookup(name) or "").strip())
    if not user_id:
        missing.extend(name for name in user_id_names if not (ig_env_lookup(name) or "").strip())
    return missing


def ig_credential_env_keys(channel_id: str | None = None) -> tuple[str | None, str | None]:
    """Names of the env vars (or settings attrs) that supplied the token / user id."""
    key = normalize_ig_channel_key(channel_id)
    upper = key.upper()
    token_key: str | None = None
    if _settings_value(f"ig_access_token_{key}"):
        token_key = f"ig_access_token_{key}"
    else:
        for name in (f"IG_ACCESS_TOKEN_{upper}", f"IG_TOKEN_{upper}"):
            if (ig_env_lookup(name) or "").strip():
                token_key = name
                break
        if not token_key:
            if _settings_value("ig_access_token"):
                token_key = "ig_access_token"
            else:
                for name in ("IG_ACCESS_TOKEN", "IG_TOKEN"):
                    if (ig_env_lookup(name) or "").strip():
                        token_key = name
                        break
    user_id_key: str | None = None
    if _settings_value(f"ig_user_id_{key}"):
        user_id_key = f"ig_user_id_{key}"
    else:
        name = f"IG_USER_ID_{upper}"
        if (ig_env_lookup(name) or "").strip():
            user_id_key = name
        elif not user_id_key and _settings_value("ig_user_id"):
            user_id_key = "ig_user_id"
        elif not user_id_key and (ig_env_lookup("IG_USER_ID") or "").strip():
            user_id_key = "IG_USER_ID"
    return token_key, user_id_key


# Tunnel URLs rotate every session, so they live in the (gitignored) data directory instead of
# .env. A backend restart then never silently loses the worker.
COLAB_URL_FILE = settings.data_dir / "colab_worker_url.txt"
KAGGLE_URL_FILE = settings.data_dir / "kaggle_worker_url.txt"
# Which provider the user most recently connected. Lets Kaggle and Colab coexist without the
# stale one silently winning after a restart.
ACTIVE_WORKER_FILE = settings.data_dir / "worker_active.txt"

WORKER_KINDS = ("kaggle", "colab")


def _read_text(path: Path) -> str:
    try:
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    except Exception:
        pass
    return ""


def _write_text(path: Path, value: str) -> None:
    try:
        if value:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value, encoding="utf-8")
        elif path.is_file():
            path.unlink()
    except Exception:
        pass


# Allow runtime override of the worker URLs without restarting the server.
_RUNTIME_COLAB_URL: str = _read_text(COLAB_URL_FILE) or settings.colab_worker_url
_RUNTIME_KAGGLE_URL: str = _read_text(KAGGLE_URL_FILE) or settings.kaggle_worker_url
_RUNTIME_ACTIVE: str = _read_text(ACTIVE_WORKER_FILE)


def get_colab_url() -> str:
    return (_RUNTIME_COLAB_URL or os.environ.get("COLAB_WORKER_URL") or "").strip().rstrip("/")


def set_colab_url(url: str) -> str:
    global _RUNTIME_COLAB_URL
    _RUNTIME_COLAB_URL = str(url or "").strip().rstrip("/")
    _write_text(COLAB_URL_FILE, _RUNTIME_COLAB_URL)
    return _RUNTIME_COLAB_URL


def get_kaggle_url() -> str:
    return (_RUNTIME_KAGGLE_URL or os.environ.get("KAGGLE_WORKER_URL") or "").strip().rstrip("/")


def set_kaggle_url(url: str) -> str:
    global _RUNTIME_KAGGLE_URL
    _RUNTIME_KAGGLE_URL = str(url or "").strip().rstrip("/")
    _write_text(KAGGLE_URL_FILE, _RUNTIME_KAGGLE_URL)
    return _RUNTIME_KAGGLE_URL


def active_worker_kind() -> str:
    """`kaggle` | `colab` | '' — the provider whose URL the pipeline should use."""
    kind = (_RUNTIME_ACTIVE or "").strip().lower()
    if kind in WORKER_KINDS and worker_url_for(kind):
        return kind
    for candidate in WORKER_KINDS:
        if worker_url_for(candidate):
            return candidate
    return ""


def worker_url_for(kind: str) -> str:
    return get_kaggle_url() if kind == "kaggle" else get_colab_url()


def get_worker_url() -> str:
    """The one URL the pipeline talks to: the most recently connected provider wins."""
    kind = active_worker_kind()
    return worker_url_for(kind) if kind else ""


def set_worker_url(url: str, kind: str = "kaggle") -> str:
    """Persist a tunnel URL for a provider and make that provider active."""
    global _RUNTIME_ACTIVE
    kind = kind if kind in WORKER_KINDS else "kaggle"
    saved = set_kaggle_url(url) if kind == "kaggle" else set_colab_url(url)
    if saved:
        _RUNTIME_ACTIVE = kind
        _write_text(ACTIVE_WORKER_FILE, kind)
    else:
        # Clearing a provider: fall back to whichever one still has a URL.
        _RUNTIME_ACTIVE = ""
        _write_text(ACTIVE_WORKER_FILE, "")
    return saved


def set_worker_compute_mode(mode: str, concurrency: int | None = None) -> tuple[str, int]:
    """Persist the remote worker compute mode ("cpu"|"gpu") and optional concurrency."""
    global settings
    mode = mode if mode in ("cpu", "gpu") else "cpu"
    settings.remote_worker_compute_mode = mode
    if concurrency is not None:
        settings.remote_worker_concurrency = max(1, int(concurrency))
    return mode, int(getattr(settings, "remote_worker_concurrency", 2))


def worker_slots() -> dict[str, str]:
    """Both provider slots, for the GPU Worker tab (so Kaggle + Colab are both visible)."""
    return {"kaggle": get_kaggle_url(), "colab": get_colab_url(), "active": active_worker_kind()}


CHANNEL_OVERRIDES_FILE = settings.data_dir / "channels.json"
CHANNEL_SECRETS_FILE = settings.data_dir / "channel_secrets.json"


def _read_json_dict(path: Path) -> dict[str, Any]:
    try:
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _write_json_dict(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def get_channel_api_key(channel_id: str | None, provider: str) -> str:
    """Return channel-specific API key override if set, otherwise the global .env key."""
    prov = str(provider or "").strip().lower()
    cid = str(channel_id or ACTIVE_CHANNEL_CTX.get() or DEFAULT_CHANNEL).strip().lower()
    secrets = _read_json_dict(CHANNEL_SECRETS_FILE)
    ch_secrets = secrets.get(cid)
    if isinstance(ch_secrets, dict):
        override = str(ch_secrets.get(prov) or "").strip()
        if override:
            return override
    return str(getattr(settings, f"{prov}_api_key", "") or "").strip()


def get_channel_presets() -> dict[str, dict[str, Any]]:
    """Return merged channel presets with masked per-channel API key status (never raw secrets)."""
    overrides = _read_json_dict(CHANNEL_OVERRIDES_FILE)
    secrets = _read_json_dict(CHANNEL_SECRETS_FILE)
    out: dict[str, dict[str, Any]] = {}
    for cid in ALLOWED_CHANNELS:
        base = copy.deepcopy(CHANNEL_PRESETS[cid])
        ov = overrides.get(cid)
        if isinstance(ov, dict):
            for key in ("label", "default_set", "default_layout", "default_font", "default_script_style", "default_cta_template"):
                if ov.get(key):
                    base[key] = str(ov[key])
            if isinstance(ov.get("default_voices"), dict):
                merged_voices = dict(base.get("default_voices") or {})
                for role, vid in ov["default_voices"].items():
                    if str(vid or "").strip():
                        merged_voices[str(role)] = str(vid).strip()
                base["default_voices"] = merged_voices
        ch_secrets = secrets.get(cid) if isinstance(secrets.get(cid), dict) else {}
        base["api_keys"] = {
            prov: {
                "provider": prov,
                "label": lbl,
                "configured": bool(str(ch_secrets.get(prov) or "").strip()),
                "length": len(str(ch_secrets.get(prov) or "").strip()),
            }
            for prov, lbl in CHANNEL_KEY_LABELS.items()
        }
        out[cid] = base
    return out


def get_channel_voices(channel_id: str | None) -> dict[str, str]:
    """Expand `default_voices` into role -> voice_id mapping for Layer 2."""
    cid = str(channel_id or ACTIVE_CHANNEL_CTX.get() or DEFAULT_CHANNEL).strip().lower()
    preset = get_channel_presets().get(cid, {})
    raw = preset.get("default_voices") or {}
    voices: dict[str, str] = {}
    for role, vid in raw.items():
        val = str(vid or "").strip()
        if not val:
            continue
        for part in str(role).split("/"):
            key = part.strip().lower()
            if key:
                voices[key] = val
    if "narrator" in voices:
        voices.setdefault("rahul", voices["narrator"])
        voices.setdefault("viraj", voices["narrator"])
    return voices


def update_channel_config(channel_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    """Persist non-secret preset overrides and optional per-channel API key overrides."""
    cid = str(channel_id or "").strip().lower()
    if cid not in ALLOWED_CHANNELS:
        raise ValueError(f"Unknown channel '{channel_id}'.")

    overrides = _read_json_dict(CHANNEL_OVERRIDES_FILE)
    ch_ov = dict(overrides.get(cid) or {}) if isinstance(overrides.get(cid), dict) else {}
    for field in ("label", "default_set", "default_layout", "default_font", "default_script_style", "default_cta_template"):
        if field in patch and patch[field] is not None:
            val = str(patch[field]).strip()
            if val:
                ch_ov[field] = val
    if isinstance(patch.get("default_voices"), dict):
        dv = dict(ch_ov.get("default_voices") or CHANNEL_PRESETS[cid].get("default_voices") or {})
        for role, vid in patch["default_voices"].items():
            r_clean = str(role or "").strip()
            v_clean = str(vid or "").strip()
            if r_clean and v_clean:
                dv[r_clean] = v_clean
        ch_ov["default_voices"] = dv
    overrides[cid] = ch_ov
    _write_json_dict(CHANNEL_OVERRIDES_FILE, overrides)

    if isinstance(patch.get("api_keys"), dict):
        secrets = _read_json_dict(CHANNEL_SECRETS_FILE)
        ch_sec = dict(secrets.get(cid) or {}) if isinstance(secrets.get(cid), dict) else {}
        for prov, val in patch["api_keys"].items():
            p = str(prov or "").strip().lower()
            if p not in CHANNEL_KEY_LABELS:
                continue
            if val is None:
                continue
            cleaned = str(val).strip()
            if cleaned:
                ch_sec[p] = cleaned
            else:
                ch_sec.pop(p, None)
        secrets[cid] = ch_sec
        _write_json_dict(CHANNEL_SECRETS_FILE, secrets)

    return get_channel_presets()[cid]
