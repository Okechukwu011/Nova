"""STT backend selection with local-then-cloud fallback."""

from __future__ import annotations

import logging

import numpy as np

from nova.config import NovaConfig
from nova.secrets import SecretStore
from nova.stt.base import NullSTT, STTBackend
from nova.stt.cloud_whisper import CloudWhisperSTT
from nova.stt.faster_whisper_backend import FasterWhisperSTT

logger = logging.getLogger("nova.stt")


class SpeechToText:
    def __init__(self, backends: list[STTBackend]) -> None:
        self.backends = backends

    def transcribe(self, audio: np.ndarray, sample_rate: int = 16000, language: str = "en") -> str:
        errors: list[str] = []
        for backend in self.backends:
            if not backend.available:
                continue
            try:
                text = backend.transcribe(audio, sample_rate, language)
                if text:
                    return text
            except Exception as exc:
                errors.append(f"{backend.name}: {exc}")
                logger.warning("STT backend %s failed: %s", backend.name, exc)
        if errors:
            logger.error("All STT backends failed: %s", "; ".join(errors))
        return ""

    @property
    def active_name(self) -> str:
        for backend in self.backends:
            if backend.available:
                return backend.name
        return "none"


def create_stt(config: NovaConfig, secrets: SecretStore | None = None) -> SpeechToText:
    secrets = secrets or SecretStore()
    local = FasterWhisperSTT(model_size=config.stt_model or "base")
    cloud = CloudWhisperSTT(
        api_key=secrets.get("cloud_stt_api_key") or secrets.get("openai_api_key"),
        base_url=config.cloud_stt_base_url,
        model=config.cloud_stt_model,
    )
    choice = (config.stt_backend or "auto").lower()
    if choice == "faster-whisper":
        order = [local, cloud]
    elif choice in {"cloud", "whisper-api", "openai"}:
        order = [cloud, local]
    else:
        order = [local, cloud]
    available = [b for b in order if b.available]
    return SpeechToText(available or [NullSTT()])
