"""Leviathon Studio v2 configuration (decoupled from PeakCut)."""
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

    # Layer 3 Remote GPU Worker (Google Colab T4 tunnel URL)
    colab_worker_url: str = ""
    colab_render_timeout: int = 3600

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


settings = Settings()

# The Colab quick-tunnel URL changes every session, so it is saved to the (gitignored) data
# directory instead of .env. That way a backend restart does not silently lose the worker.
COLAB_URL_FILE = settings.data_dir / "colab_worker_url.txt"


def _read_saved_colab_url() -> str:
    try:
        if COLAB_URL_FILE.is_file():
            return COLAB_URL_FILE.read_text(encoding="utf-8").strip()
    except Exception:
        pass
    return ""


# Allow runtime override of Colab worker URL without restarting server
_RUNTIME_COLAB_URL: str = _read_saved_colab_url() or settings.colab_worker_url


def get_colab_url() -> str:
    return (_RUNTIME_COLAB_URL or os.environ.get("COLAB_WORKER_URL") or "").strip().rstrip("/")


def set_colab_url(url: str) -> str:
    global _RUNTIME_COLAB_URL
    _RUNTIME_COLAB_URL = str(url or "").strip().rstrip("/")
    try:
        if _RUNTIME_COLAB_URL:
            COLAB_URL_FILE.parent.mkdir(parents=True, exist_ok=True)
            COLAB_URL_FILE.write_text(_RUNTIME_COLAB_URL, encoding="utf-8")
        elif COLAB_URL_FILE.is_file():
            COLAB_URL_FILE.unlink()
    except Exception:
        pass
    return _RUNTIME_COLAB_URL
