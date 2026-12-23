"""Launch-at-startup via the Windows Run registry key."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from nova.platform.detect import is_windows

logger = logging.getLogger("nova.startup")

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "NovaAssistant"

# In-memory stand-in used by automated tests on non-Windows hosts.
_MOCK_RUN_VALUES: dict[str, str] = {}


def _executable_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    python = sys.executable
    return f'"{python}" -m nova'


def is_startup_enabled() -> bool:
    if not is_windows():
        return VALUE_NAME in _MOCK_RUN_VALUES
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            value, _ = winreg.QueryValueEx(key, VALUE_NAME)
            return bool(value)
    except OSError:
        return False


def set_startup_enabled(enabled: bool, command: str | None = None) -> bool:
    cmd = command or _executable_command()
    if not is_windows():
        if enabled:
            _MOCK_RUN_VALUES[VALUE_NAME] = cmd
        else:
            _MOCK_RUN_VALUES.pop(VALUE_NAME, None)
        return True
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError as exc:
        logger.error("Failed to update startup registry value: %s", exc)
        return False


def startup_command() -> str | None:
    if not is_windows():
        return _MOCK_RUN_VALUES.get(VALUE_NAME)
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            value, _ = winreg.QueryValueEx(key, VALUE_NAME)
            return str(value)
    except OSError:
        return None


def reset_mock_startup() -> None:
    _MOCK_RUN_VALUES.clear()


def mock_run_values() -> dict[str, str]:
    return dict(_MOCK_RUN_VALUES)


def quoted_path(path: Path) -> str:
    return f'"{path}"'
