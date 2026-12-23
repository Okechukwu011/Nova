"""TTS interface and playback control."""

from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from pathlib import Path


class TTSBackend(ABC):
    name: str = "base"

    @abstractmethod
    def speak(self, text: str, voice: str | None = None) -> None:
        raise NotImplementedError

    def stop(self) -> None:
        return None

    @property
    def available(self) -> bool:
        return True


class ScriptedTTS(TTSBackend):
    name = "scripted"

    def __init__(self) -> None:
        self.spoken: list[str] = []
        self.stopped = False
        self._lock = threading.Lock()

    def speak(self, text: str, voice: str | None = None) -> None:
        with self._lock:
            self.stopped = False
            self.spoken.append(text)

    def stop(self) -> None:
        with self._lock:
            self.stopped = True


class SilentTTS(TTSBackend):
    name = "silent"

    def speak(self, text: str, voice: str | None = None) -> None:
        return None
