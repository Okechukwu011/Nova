"""Global hotkey and push-to-talk support."""

from __future__ import annotations

import logging
from typing import Callable

logger = logging.getLogger("nova.hotkeys")


def parse_hotkey(spec: str) -> str:
    value = (spec or "ctrl+shift+space").lower().replace(" ", "")
    value = value.replace("control", "ctrl").replace("win", "cmd")
    return value


class HotkeyManager:
    def __init__(self) -> None:
        self._listener = None
        self._hotkeys = None

    def start(self, mapping: dict[str, Callable[[], None]]) -> bool:
        try:
            from pynput import keyboard
        except Exception as exc:
            logger.warning("Global hotkeys unavailable: %s", exc)
            return False
        converted = {}
        for spec, callback in mapping.items():
            converted[self._to_pynput(spec)] = callback
        try:
            self._hotkeys = keyboard.GlobalHotKeys(converted)
            self._hotkeys.start()
            return True
        except Exception as exc:
            logger.warning("Could not register global hotkeys: %s", exc)
            return False

    def stop(self) -> None:
        if self._hotkeys is not None:
            try:
                self._hotkeys.stop()
            except Exception:
                pass
            self._hotkeys = None

    def _to_pynput(self, spec: str) -> str:
        parts = parse_hotkey(spec).split("+")
        mapped = []
        for part in parts:
            if part in {"ctrl", "shift", "alt", "cmd"}:
                mapped.append(f"<{part}>")
            elif part == "space":
                mapped.append("<space>")
            elif part == "esc":
                mapped.append("<esc>")
            else:
                mapped.append(part)
        return "+".join(mapped)
