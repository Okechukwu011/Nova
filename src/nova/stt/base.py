"""STT interface."""

from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np


class STTBackend(ABC):
    name: str = "base"

    @abstractmethod
    def transcribe(self, audio: np.ndarray, sample_rate: int = 16000, language: str = "en") -> str:
        raise NotImplementedError

    @property
    def available(self) -> bool:
        return True


class NullSTT(STTBackend):
    name = "null"

    def transcribe(self, audio: np.ndarray, sample_rate: int = 16000, language: str = "en") -> str:
        return ""


class ScriptedSTT(STTBackend):
    """Deterministic STT for tests."""

    name = "scripted"

    def __init__(self, responses: list[str] | None = None, default: str = "") -> None:
        self.responses = list(responses or [])
        self.default = default
        self.calls = 0

    def transcribe(self, audio: np.ndarray, sample_rate: int = 16000, language: str = "en") -> str:
        self.calls += 1
        if self.responses:
            return self.responses.pop(0)
        return self.default
