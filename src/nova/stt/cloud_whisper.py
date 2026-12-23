"""OpenAI-compatible Whisper API backend."""

from __future__ import annotations

import logging

import numpy as np
import requests

from nova.audio.wavutil import wav_bytes
from nova.stt.base import STTBackend

logger = logging.getLogger("nova.stt")


class CloudWhisperSTT(STTBackend):
    name = "cloud-whisper"

    def __init__(
        self,
        api_key: str | None,
        base_url: str = "https://api.openai.com/v1",
        model: str = "whisper-1",
        timeout: float = 30.0,
    ) -> None:
        self.api_key = api_key or ""
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def transcribe(self, audio: np.ndarray, sample_rate: int = 16000, language: str = "en") -> str:
        if not self.api_key:
            raise RuntimeError("Cloud STT API key is missing")
        files = {"file": ("speech.wav", wav_bytes(audio, sample_rate), "audio/wav")}
        data = {"model": self.model, "language": language or "en"}
        headers = {"Authorization": f"Bearer {self.api_key}"}
        response = requests.post(
            f"{self.base_url}/audio/transcriptions",
            headers=headers,
            data=data,
            files=files,
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        return str(payload.get("text") or "").strip()
