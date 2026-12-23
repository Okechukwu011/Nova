"""Neural TTS via edge-tts."""

from __future__ import annotations

import asyncio
import logging
import tempfile
import threading
from pathlib import Path

from nova.tts.base import TTSBackend
from nova.tts.player import AudioPlayer

logger = logging.getLogger("nova.tts")


class EdgeTTSBackend(TTSBackend):
    name = "edge-tts"

    def __init__(self, voice: str = "en-US-JennyNeural", player: AudioPlayer | None = None) -> None:
        self.voice = voice
        self.player = player or AudioPlayer()
        self._available = False
        try:
            import edge_tts  # noqa: F401

            self._available = True
        except Exception as exc:
            logger.info("edge-tts unavailable: %s", exc)

    @property
    def available(self) -> bool:
        return self._available

    def speak(self, text: str, voice: str | None = None) -> None:
        if not text.strip():
            return
        import edge_tts

        chosen = voice or self.voice
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as handle:
            path = Path(handle.name)

        async def _save() -> None:
            communicate = edge_tts.Communicate(text, chosen)
            await communicate.save(str(path))

        try:
            asyncio.run(_save())
            self.player.play_file(path)
        finally:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

    def stop(self) -> None:
        self.player.stop()
