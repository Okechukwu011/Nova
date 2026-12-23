"""Speaker embedding backends: optional ONNX neural model, NumPy fallback."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path

import numpy as np

from nova.paths import models_dir
from nova.voiceprint.features import SAMPLE_RATE, cosine_similarity, embedding_from_audio

logger = logging.getLogger("nova.voiceprint")


class SpeakerBackend(ABC):
    name: str = "base"

    @abstractmethod
    def embed(self, audio: np.ndarray, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
        raise NotImplementedError

    def similarity(self, a: np.ndarray, b: np.ndarray) -> float:
        return cosine_similarity(a, b)


class NumpySpeakerBackend(SpeakerBackend):
    name = "numpy-mfcc"

    def embed(self, audio: np.ndarray, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
        return embedding_from_audio(audio, sample_rate)


class OnnxSpeakerBackend(SpeakerBackend):
    """Neural speaker embedding via ONNX Runtime when a model file is present."""

    name = "onnx"

    def __init__(self, model_path: Path) -> None:
        import onnxruntime as ort  # type: ignore

        self.model_path = Path(model_path)
        self.session = ort.InferenceSession(str(self.model_path), providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name

    def embed(self, audio: np.ndarray, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
        from nova.audio.wavutil import pcm_to_float, resample

        data = pcm_to_float(audio)
        if sample_rate != SAMPLE_RATE:
            data = resample(data, sample_rate, SAMPLE_RATE)
        # Common speaker models accept [batch, samples] float32 waveforms.
        tensor = data.astype(np.float32)[None, :]
        try:
            outputs = self.session.run(None, {self.input_name: tensor})
        except Exception:
            # Fallback layout: [batch, 1, samples]
            outputs = self.session.run(None, {self.input_name: tensor[:, None, :]})
        vector = np.asarray(outputs[0], dtype=np.float32).reshape(-1)
        norm = float(np.linalg.norm(vector) + 1e-8)
        return vector / norm


def find_onnx_model() -> Path | None:
    candidates = [
        models_dir() / "speaker_embedding.onnx",
        models_dir() / "wespeaker.onnx",
        Path(__file__).resolve().parent.parent / "resources" / "speaker_embedding.onnx",
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


def create_speaker_backend(prefer_onnx: bool = True) -> SpeakerBackend:
    if prefer_onnx:
        model = find_onnx_model()
        if model is not None:
            try:
                backend = OnnxSpeakerBackend(model)
                logger.info("Using ONNX speaker backend: %s", model)
                return backend
            except Exception as exc:
                logger.warning("ONNX speaker backend unavailable (%s); using NumPy fallback", exc)
    return NumpySpeakerBackend()
