"""Local faster-whisper backend."""

from __future__ import annotations

import logging

import numpy as np

from nova.audio.wavutil import pcm_to_float, resample
from nova.stt.base import STTBackend

logger = logging.getLogger("nova.stt")


class FasterWhisperSTT(STTBackend):
    name = "faster-whisper"

    def __init__(self, model_size: str = "base", device: str = "cpu", compute_type: str = "int8") -> None:
        self.model_size = model_size
        self._model = None
        self._error = ""
        try:
            from faster_whisper import WhisperModel  # type: ignore

            self._model = WhisperModel(model_size, device=device, compute_type=compute_type)
        except Exception as exc:
            self._error = str(exc)
            logger.info("faster-whisper unavailable: %s", exc)

    @property
    def available(self) -> bool:
        return self._model is not None

    def transcribe(self, audio: np.ndarray, sample_rate: int = 16000, language: str = "en") -> str:
        if self._model is None:
            raise RuntimeError(self._error or "faster-whisper is not installed")
        data = pcm_to_float(audio)
        if sample_rate != 16000:
            data = resample(data, sample_rate, 16000)
        segments, _info = self._model.transcribe(data, language=language or None, beam_size=1)
        return " ".join(segment.text.strip() for segment in segments).strip()
