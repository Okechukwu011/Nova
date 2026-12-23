"""Lightweight energy-based voice activity detector with hangover."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import numpy as np

from nova.audio.wavutil import pcm_to_float, rms_level


class VadEvent(str, Enum):
    SILENCE = "silence"
    SPEECH_START = "speech_start"
    SPEECH = "speech"
    SPEECH_END = "speech_end"


@dataclass
class VadConfig:
    sample_rate: int = 16000
    frame_ms: int = 30
    start_threshold: float = 0.015
    stop_threshold: float = 0.010
    start_frames: int = 3
    hangover_frames: int = 12
    aggressiveness: int = 2

    def apply_aggressiveness(self) -> None:
        # Higher aggressiveness => easier to treat audio as silence.
        scale = {0: 0.7, 1: 0.85, 2: 1.0, 3: 1.25}.get(int(self.aggressiveness), 1.0)
        self.start_threshold = 0.015 * scale
        self.stop_threshold = 0.010 * scale


class EnergyVAD:
    def __init__(self, config: VadConfig | None = None) -> None:
        self.config = config or VadConfig()
        self.config.apply_aggressiveness()
        self.reset()

    def reset(self) -> None:
        self.in_speech = False
        self._voiced_run = 0
        self._silence_run = 0
        self.last_rms = 0.0

    @property
    def frame_samples(self) -> int:
        return int(self.config.sample_rate * self.config.frame_ms / 1000)

    def process_frame(self, frame: np.ndarray) -> VadEvent:
        rms = rms_level(frame)
        self.last_rms = rms
        if not self.in_speech:
            if rms >= self.config.start_threshold:
                self._voiced_run += 1
            else:
                self._voiced_run = 0
            if self._voiced_run >= self.config.start_frames:
                self.in_speech = True
                self._silence_run = 0
                return VadEvent.SPEECH_START
            return VadEvent.SILENCE
        if rms < self.config.stop_threshold:
            self._silence_run += 1
            if self._silence_run >= self.config.hangover_frames:
                self.in_speech = False
                self._voiced_run = 0
                return VadEvent.SPEECH_END
            return VadEvent.SPEECH
        self._silence_run = 0
        return VadEvent.SPEECH

    def split_frames(self, audio: np.ndarray) -> list[np.ndarray]:
        data = pcm_to_float(audio)
        size = self.frame_samples
        if size <= 0:
            return [data]
        frames = []
        for start in range(0, len(data), size):
            chunk = data[start : start + size]
            if len(chunk) < size:
                chunk = np.pad(chunk, (0, size - len(chunk)))
            frames.append(chunk)
        return frames

    def contains_speech(self, audio: np.ndarray) -> bool:
        probe = EnergyVAD(self.config)
        for frame in probe.split_frames(audio):
            event = probe.process_frame(frame)
            if event in {VadEvent.SPEECH_START, VadEvent.SPEECH}:
                return True
        return probe.in_speech

    def trim_silence(self, audio: np.ndarray) -> np.ndarray:
        data = pcm_to_float(audio)
        frames = self.split_frames(data)
        flags = [rms_level(frame) >= self.config.stop_threshold for frame in frames]
        if not any(flags):
            return data[:0]
        first = flags.index(True)
        last = len(flags) - 1 - flags[::-1].index(True)
        start = first * self.frame_samples
        end = min(len(data), (last + 1) * self.frame_samples)
        return data[start:end]
