"""Local faster-whisper backend."""

from __future__ import annotations

import logging
import threading

import numpy as np

from nova.audio.wavutil import pcm_to_float, resample
from nova.paths import models_dir
from nova.stt.base import STTBackend

logger = logging.getLogger("nova.stt")


class FasterWhisperSTT(STTBackend):
    name = "faster-whisper"

    def __init__(self, model_size: str = "base", device: str = "cpu", compute_type: str = "int8") -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self._model = None
        self._error = ""
        self._lock = threading.Lock()
        self._import_ok = False
        try:
            import faster_whisper  # noqa: F401  # type: ignore

            self._import_ok = True
        except Exception as exc:
            self._error = str(exc)
            logger.info("faster-whisper unavailable: %s", exc)

    @property
    def available(self) -> bool:
        return self._import_ok

    def ensure_loaded(self) -> bool:
        if self._model is not None:
            return True
        if not self._import_ok:
            return False
        with self._lock:
            if self._model is not None:
                return True
            try:
                from faster_whisper import WhisperModel  # type: ignore

                self._model = WhisperModel(
                    self.model_size,
                    device=self.device,
                    compute_type=self.compute_type,
                    download_root=str(models_dir()),
                )
                self._error = ""
                return True
            except Exception as exc:
                self._error = str(exc)
                logger.info("faster-whisper model failed to load: %s", exc)
                return False

    def transcribe(self, audio: np.ndarray, sample_rate: int = 16000, language: str = "en") -> str:
        if not self.ensure_loaded() or self._model is None:
            raise RuntimeError(self._error or "faster-whisper is not installed")
        data = pcm_to_float(audio)
        if sample_rate != 16000:
            data = resample(data, sample_rate, 16000)
        segments, _info = self._model.transcribe(data, language=language or None, beam_size=1)
        return " ".join(segment.text.strip() for segment in segments).strip()
