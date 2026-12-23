"""Offline TTS via pyttsx3 (Windows SAPI / local engines)."""

from __future__ import annotations

import logging

from nova.tts.base import TTSBackend

logger = logging.getLogger("nova.tts")


class SapiTTSBackend(TTSBackend):
    name = "sapi"

    def __init__(self, rate: int = 0, volume: float = 1.0) -> None:
        self.rate = rate
        self.volume = volume
        self._engine = None
        try:
            import pyttsx3

            self._engine = pyttsx3.init()
            if rate:
                current = int(self._engine.getProperty("rate") or 200)
                self._engine.setProperty("rate", max(80, current + rate))
            self._engine.setProperty("volume", float(max(0.0, min(1.0, volume))))
        except Exception as exc:
            logger.info("SAPI/pyttsx3 unavailable: %s", exc)
            self._engine = None

    @property
    def available(self) -> bool:
        return self._engine is not None

    def speak(self, text: str, voice: str | None = None) -> None:
        if self._engine is None or not text.strip():
            return
        if voice:
            try:
                for item in self._engine.getProperty("voices") or []:
                    blob = f"{getattr(item, 'id', '')} {getattr(item, 'name', '')}".lower()
                    if voice.lower() in blob:
                        self._engine.setProperty("voice", item.id)
                        break
            except Exception:
                pass
        self._engine.say(text)
        self._engine.runAndWait()

    def stop(self) -> None:
        if self._engine is not None:
            try:
                self._engine.stop()
            except Exception:
                pass
