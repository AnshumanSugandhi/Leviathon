"""Leviathon configuration — shares data/auth/accounts storage with studio.config cleanly."""
from studio import config as _base

APP_NAME = "Leviathon"
HOST = _base.env("LEVIATHON_HOST", _base.HOST)
PORT = int(_base.env("LEVIATHON_PORT", str(_base.PORT)))
PUBLIC_URL = _base.env("LEVIATHON_PUBLIC_URL", _base.PUBLIC_URL)
DATA_DIR = _base.DATA_DIR
DEFAULT_DURATION = _base.VIDEO_DEFAULT_DURATION
DEFAULT_SCENES = _base.VIDEO_SCENE_MAX
