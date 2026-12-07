"""Leviathon Studio v2.1 configuration (decoupled from PeakCut)."""
from __future__ import annotations

import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Leviathon Studio"
    app_version: str = "2.1.0"
    host: str = "127.0.0.1"
    port: int = 8765
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://127.0.0.1:8765"

    # Storage directories
    data_dir: Path = REPO_ROOT / "data"
    repo_skills_dir: Path = REPO_ROOT / "skills"
    remotion_dir: Path = REPO_ROOT / "engines" / "remotion-3d"

    # AI Provider keys (5-Layer Smart Model Router)
    groq_api_key: str = ""
    gemini_api_key: str = ""
    openrouter_api_key: str = ""
    elevenlabs_api_key: str = ""

    # Default models per layer
    default_story_provider: str = "groq"
    default_story_model: str = "openai/gpt-oss-120b"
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
    default_narrator_voice: str = "evQzTzga6HvqLviqWOo6"

    @property
    def jobs_dir(self) -> Path:
        p = self.data_dir / "jobs"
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
    def voices_dir(self) -> Path:
        """Cloned voice reference clips (22.05 kHz mono WAV), mirrored to the GPU worker."""
        p = self.data_dir / "voices"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def watermark_dir(self) -> Path:
        p = self.data_dir / "watermark"
        p.mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()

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


def worker_slots() -> dict[str, str]:
    """Both provider slots, for the GPU Worker tab (so Kaggle + Colab are both visible)."""
    return {"kaggle": get_kaggle_url(), "colab": get_colab_url(), "active": active_worker_kind()}
