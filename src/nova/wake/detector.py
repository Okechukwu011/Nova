"""Pluggable wake-word backends with a composite detector."""

from __future__ import annotations

import logging
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np

from nova.audio.wavutil import pcm_to_float
from nova.wake.acoustic import AcousticTemplateMatcher
from nova.wake.phonetic import phrase_in_transcript

logger = logging.getLogger("nova.wake")


@dataclass
class WakeResult:
    detected: bool
    score: float
    backend: str
    transcript: str = ""
    phrase: str = "hey nova"


class WakeBackend(ABC):
    name: str = "base"

    @abstractmethod
    def detect(self, audio: np.ndarray, sample_rate: int, phrase: str) -> WakeResult:
        raise NotImplementedError

    @property
    def available(self) -> bool:
        return True


class TranscriptWakeBackend(WakeBackend):
    """Match a wake phrase against an already-known transcript (tests / STT fallback)."""

    name = "transcript"

    def __init__(self, transcript_provider=None) -> None:
        self.transcript_provider = transcript_provider

    def detect(self, audio: np.ndarray, sample_rate: int, phrase: str) -> WakeResult:
        transcript = ""
        if callable(self.transcript_provider):
            transcript = str(self.transcript_provider(audio, sample_rate) or "")
        matched, score = phrase_in_transcript(transcript, phrase)
        return WakeResult(matched, score, self.name, transcript=transcript, phrase=phrase)


class PhoneticWakeBackend(WakeBackend):
    name = "phonetic"

    def __init__(self, transcriber=None) -> None:
        self.transcriber = transcriber

    @property
    def available(self) -> bool:
        return self.transcriber is not None

    def detect(self, audio: np.ndarray, sample_rate: int, phrase: str) -> WakeResult:
        transcript = ""
        if self.transcriber is not None:
            try:
                transcript = str(self.transcriber(audio, sample_rate) or "")
            except Exception as exc:
                logger.debug("Phonetic transcriber failed: %s", exc)
        matched, score = phrase_in_transcript(transcript, phrase)
        return WakeResult(matched, score, self.name, transcript=transcript, phrase=phrase)


class AcousticWakeBackend(WakeBackend):
    name = "acoustic-template"

    def __init__(self, matcher: AcousticTemplateMatcher | None = None, threshold: float = 0.55) -> None:
        self.matcher = matcher or AcousticTemplateMatcher()
        self.threshold = threshold

    @property
    def available(self) -> bool:
        return self.matcher.ready

    def detect(self, audio: np.ndarray, sample_rate: int, phrase: str) -> WakeResult:
        matched, score = self.matcher.matches(audio, sample_rate, self.threshold)
        return WakeResult(matched, score, self.name, phrase=phrase)


class OpenWakeWordBackend(WakeBackend):
    name = "openwakeword"

    def __init__(self) -> None:
        self._model = None
        try:
            from openwakeword.model import Model  # type: ignore

            self._model = Model()
        except Exception as exc:
            logger.info("openWakeWord unavailable: %s", exc)

    @property
    def available(self) -> bool:
        return self._model is not None

    def detect(self, audio: np.ndarray, sample_rate: int, phrase: str) -> WakeResult:
        if self._model is None:
            return WakeResult(False, 0.0, self.name, phrase=phrase)
        data = pcm_to_float(audio)
        pcm = np.clip(data * 32767.0, -32768, 32767).astype(np.int16)
        try:
            prediction = self._model.predict(pcm)
        except Exception as exc:
            logger.debug("openWakeWord predict failed: %s", exc)
            return WakeResult(False, 0.0, self.name, phrase=phrase)
        best_name = ""
        best_score = 0.0
        if isinstance(prediction, dict):
            for key, value in prediction.items():
                score = float(value)
                if score > best_score:
                    best_score = score
                    best_name = str(key)
        target = phrase.replace(" ", "_")
        detected = best_score >= 0.5 and (
            "nova" in best_name.lower() or target in best_name.lower() or best_score >= 0.7
        )
        return WakeResult(detected, best_score, self.name, transcript=best_name, phrase=phrase)


class WhisperTinyWakeBackend(WakeBackend):
    name = "whisper-tiny"

    def __init__(self) -> None:
        self._model = None
        self._import_ok = False
        self._lock = threading.Lock()
        try:
            import faster_whisper  # noqa: F401  # type: ignore

            self._import_ok = True
        except Exception as exc:
            logger.info("Whisper-tiny wake fallback unavailable: %s", exc)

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

                from nova.paths import models_dir

                self._model = WhisperModel(
                    "tiny",
                    device="cpu",
                    compute_type="int8",
                    download_root=str(models_dir()),
                )
                return True
            except Exception as exc:
                logger.info("Whisper-tiny model failed to load: %s", exc)
                return False

    def transcribe(self, audio: np.ndarray, sample_rate: int) -> str:
        if not self.ensure_loaded() or self._model is None:
            return ""
        data = pcm_to_float(audio)
        segments, _info = self._model.transcribe(data, language="en", beam_size=1, vad_filter=False)
        return " ".join(seg.text for seg in segments).strip()

    def detect(self, audio: np.ndarray, sample_rate: int, phrase: str) -> WakeResult:
        transcript = self.transcribe(audio, sample_rate)
        matched, score = phrase_in_transcript(transcript, phrase)
        return WakeResult(matched, score, self.name, transcript=transcript, phrase=phrase)


class CompositeWakeDetector:
    """Try local backends in priority order until one fires."""

    def __init__(
        self,
        phrase: str = "hey nova",
        backends: list[WakeBackend] | None = None,
        acoustic: AcousticWakeBackend | None = None,
    ) -> None:
        self.phrase = phrase
        self.acoustic = acoustic or AcousticWakeBackend()
        if backends is None:
            whisper = WhisperTinyWakeBackend()
            backends = [
                OpenWakeWordBackend(),
                self.acoustic,
                PhoneticWakeBackend(whisper.transcribe if whisper.available else None),
                whisper,
            ]
        self.backends = backends

    def set_phrase(self, phrase: str) -> None:
        self.phrase = (phrase or "hey nova").strip().lower()

    def set_templates(self, templates: list[np.ndarray], sample_rate: int = 16000) -> None:
        self.acoustic.matcher = AcousticTemplateMatcher(templates, sample_rate)

    def detect(self, audio: np.ndarray, sample_rate: int = 16000, phrase: str | None = None) -> WakeResult:
        target = (phrase or self.phrase).strip().lower()
        best = WakeResult(False, 0.0, "none", phrase=target)
        for backend in self.backends:
            if not backend.available:
                continue
            result = backend.detect(audio, sample_rate, target)
            if result.score > best.score:
                best = result
            if result.detected:
                return result
        return best

    def detect_transcript(self, transcript: str, phrase: str | None = None) -> WakeResult:
        target = (phrase or self.phrase).strip().lower()
        matched, score = phrase_in_transcript(transcript, target)
        return WakeResult(matched, score, "transcript", transcript=transcript, phrase=target)
