"""End-of-speech capture after wake."""

from __future__ import annotations

import numpy as np

from nova.audio.vad import EnergyVAD, VadConfig, VadEvent
from nova.audio.wavutil import pcm_to_float


class CommandCapture:
    def __init__(
        self,
        sample_rate: int = 16000,
        silence_timeout_ms: int = 900,
        max_seconds: float = 12.0,
        vad: EnergyVAD | None = None,
    ) -> None:
        hangover = max(4, int(silence_timeout_ms / 30))
        self.vad = vad or EnergyVAD(VadConfig(sample_rate=sample_rate, hangover_frames=hangover))
        self.sample_rate = sample_rate
        self.max_samples = int(max_seconds * sample_rate)
        self.reset()

    def reset(self) -> None:
        self.vad.reset()
        self._chunks: list[np.ndarray] = []
        self._samples = 0
        self.finished = False
        self.heard_speech = False

    def feed(self, chunk: np.ndarray) -> np.ndarray | None:
        if self.finished:
            return self.audio()
        frame = pcm_to_float(chunk)
        event = self.vad.process_frame(frame)
        if event in {VadEvent.SPEECH_START, VadEvent.SPEECH, VadEvent.SPEECH_END}:
            self._chunks.append(frame)
            self._samples += frame.size
            if event != VadEvent.SPEECH_END:
                self.heard_speech = True
        if event == VadEvent.SPEECH_END and self.heard_speech:
            self.finished = True
            return self.audio()
        if self._samples >= self.max_samples:
            self.finished = True
            return self.audio()
        return None

    def audio(self) -> np.ndarray:
        if not self._chunks:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(self._chunks)
