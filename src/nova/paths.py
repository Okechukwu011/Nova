"""Filesystem locations for Nova user data, logs, and models."""

from __future__ import annotations

import os
import sys
from pathlib import Path


APP_DIR_NAME = "Nova"


def is_windows() -> bool:
    return sys.platform == "win32"


def user_data_dir() -> Path:
    """Return the per-user Nova data directory, creating it if needed."""
    override = os.environ.get("NOVA_DATA_DIR")
    if override:
        path = Path(override)
    elif is_windows():
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        path = Path(base) / APP_DIR_NAME
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME")
        path = Path(xdg) / "nova" if xdg else Path.home() / ".config" / "nova"
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_path() -> Path:
    return user_data_dir() / "config.json"


def secrets_fallback_path() -> Path:
    return user_data_dir() / "secrets.json"


def voiceprint_dir() -> Path:
    path = user_data_dir() / "voiceprint"
    path.mkdir(parents=True, exist_ok=True)
    return path


def notes_dir() -> Path:
    path = user_data_dir() / "notes"
    path.mkdir(parents=True, exist_ok=True)
    return path


def screenshots_dir() -> Path:
    path = user_data_dir() / "screenshots"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    path = user_data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def models_dir() -> Path:
    path = user_data_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def cache_dir() -> Path:
    path = user_data_dir() / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return path
