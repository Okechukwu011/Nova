"""Microphone capture with a fake source for tests."""

from __future__ import annotations

import logging
import queue
import threading
from typing import Callable

import numpy as np

from nova.audio.wavutil import pcm_to_float, rms_level

logger = logging.getLogger("nova.audio")

AudioCallback = Callable[[np.ndarray, float], None]


class MicrophoneStream:
    """Background microphone listener. Safe to construct without a device."""

    def __init__(
        self,
        sample_rate: int = 16000,
        block_ms: int = 30,
        device: int | None = None,
    ) -> None:
        self.sample_rate = sample_rate
        self.block_ms = block_ms
        self.device = device
        self._queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=64)
        self._stream = None
        self._running = False
        self._thread: threading.Thread | None = None
        self.last_level = 0.0
        self._callbacks: list[AudioCallback] = []

    @property
    def block_samples(self) -> int:
        return int(self.sample_rate * self.block_ms / 1000)

    def add_callback(self, callback: AudioCallback) -> None:
        self._callbacks.append(callback)

    def start(self) -> bool:
        if self._running:
            return True
        try:
            import sounddevice as sd
        except Exception as exc:
            logger.warning("sounddevice unavailable: %s", exc)
            return False
        try:
            self._stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="float32",
                blocksize=self.block_samples,
                device=self.device,
                callback=self._sd_callback,
            )
            self._stream.start()
            self._running = True
            return True
        except Exception as exc:
            logger.error("Could not open microphone: %s", exc)
            self._stream = None
            return False

    def stop(self) -> None:
        self._running = False
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None

    def read(self, timeout: float = 0.2) -> np.ndarray | None:
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def _sd_callback(self, indata, frames, time_info, status) -> None:  # noqa: ANN001
        if status:
            logger.debug("Audio status: %s", status)
        chunk = pcm_to_float(np.asarray(indata[:, 0]))
        self.last_level = rms_level(chunk)
        try:
            self._queue.put_nowait(chunk)
        except queue.Full:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self._queue.put_nowait(chunk)
            except queue.Full:
                pass
        for callback in list(self._callbacks):
            try:
                callback(chunk, self.last_level)
            except Exception:
                logger.exception("Audio callback failed")


class FakeMicrophone:
    """Push synthetic frames for tests and enrollment dry-runs."""

    def __init__(self, sample_rate: int = 16000) -> None:
        self.sample_rate = sample_rate
        self.last_level = 0.0
        self._chunks: list[np.ndarray] = []

    def feed(self, audio: np.ndarray) -> None:
        chunk = pcm_to_float(audio)
        self._chunks.append(chunk)
        self.last_level = rms_level(chunk)

    def read(self, timeout: float = 0.2) -> np.ndarray | None:
        if not self._chunks:
            return None
        return self._chunks.pop(0)

    def start(self) -> bool:
        return True

    def stop(self) -> None:
        self._chunks.clear()
