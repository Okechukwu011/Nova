"""TTS backend selection with neural then offline fallback."""

from __future__ import annotations

import logging
import threading

from nova.config import NovaConfig
from nova.tts.base import SilentTTS, TTSBackend
from nova.tts.edge_backend import EdgeTTSBackend
from nova.tts.sapi_backend import SapiTTSBackend

logger = logging.getLogger("nova.tts")


class TextToSpeech:
    def __init__(self, backends: list[TTSBackend], voice: str | None = None) -> None:
        self.backends = backends
        self.voice = voice
        self._thread: threading.Thread | None = None
        self.speaking = False
        self.last_text = ""

    def speak(self, text: str, block: bool = True) -> None:
        self.last_text = text
        if block:
            self._speak_now(text)
            return
        self.stop()
        self._thread = threading.Thread(target=self._speak_now, args=(text,), daemon=True)
        self._thread.start()

    def _speak_now(self, text: str) -> None:
        self.speaking = True
        try:
            for backend in self.backends:
                if not backend.available:
                    continue
                try:
                    backend.speak(text, self.voice)
                    return
                except Exception as exc:
                    logger.warning("TTS backend %s failed: %s", backend.name, exc)
        finally:
            self.speaking = False

    def stop(self) -> None:
        for backend in self.backends:
            try:
                backend.stop()
            except Exception:
                pass
        self.speaking = False

    def preview(self, text: str = "Hello, I'm Nova.") -> None:
        self.speak(text, block=True)

    @property
    def active_name(self) -> str:
        for backend in self.backends:
            if backend.available:
                return backend.name
        return "none"


def create_tts(config: NovaConfig) -> TextToSpeech:
    edge = EdgeTTSBackend(voice=config.tts_voice)
    sapi = SapiTTSBackend(rate=config.tts_rate, volume=config.tts_volume)
    choice = (config.tts_backend or "auto").lower()
    if choice in {"sapi", "offline", "pyttsx3"}:
        order: list[TTSBackend] = [sapi, edge]
    elif choice in {"edge", "edge-tts", "neural"}:
        order = [edge, sapi]
    else:
        order = [edge, sapi]
    available = [b for b in order if b.available]
    return TextToSpeech(available or [SilentTTS()], voice=config.tts_voice)
