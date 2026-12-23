"""Voice enrollment wizard session and persisted owner profile."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from nova.audio.wavutil import load_wav, save_wav
from nova.paths import voiceprint_dir
from nova.voiceprint.backends import SpeakerBackend, create_speaker_backend
from nova.voiceprint.features import SAMPLE_RATE, cosine_similarity, median_pitch

CALIBRATION_PHRASES = (
    "Hey Nova",
    "Nova, are you there?",
    "This is my voice.",
    "Hey Nova, listen to me.",
    "Confirm my voiceprint.",
)


@dataclass
class VoiceprintProfile:
    embedding: np.ndarray
    backend: str
    sample_count: int
    wake_templates: list[np.ndarray] = field(default_factory=list)
    phrases: list[str] = field(default_factory=list)
    threshold: float = 0.90
    median_pitch_hz: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "embedding": self.embedding.astype(float).tolist(),
            "backend": self.backend,
            "sample_count": self.sample_count,
            "wake_templates": [t.astype(float).tolist() for t in self.wake_templates],
            "phrases": self.phrases,
            "threshold": self.threshold,
            "median_pitch_hz": self.median_pitch_hz,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VoiceprintProfile":
        templates = [np.asarray(t, dtype=np.float32) for t in data.get("wake_templates", [])]
        return cls(
            embedding=np.asarray(data["embedding"], dtype=np.float32),
            backend=str(data.get("backend", "numpy-mfcc")),
            sample_count=int(data.get("sample_count", 0)),
            wake_templates=templates,
            phrases=list(data.get("phrases", [])),
            threshold=float(data.get("threshold", 0.90)),
            median_pitch_hz=float(data.get("median_pitch_hz", 0.0)),
        )


class EnrollmentSession:
    """Collect 3–5 owner utterances and build a voiceprint profile."""

    def __init__(
        self,
        backend: SpeakerBackend | None = None,
        storage_dir: Path | None = None,
        required_samples: int = 4,
    ) -> None:
        self.backend = backend or create_speaker_backend()
        self.storage_dir = Path(storage_dir) if storage_dir else voiceprint_dir()
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.required_samples = max(3, min(5, required_samples))
        self.samples: list[np.ndarray] = []
        self.embeddings: list[np.ndarray] = []
        self.phrases: list[str] = []
        self.pitches: list[float] = []
        self.sample_rate = SAMPLE_RATE

    @property
    def remaining(self) -> int:
        return max(0, self.required_samples - len(self.samples))

    @property
    def prompt(self) -> str:
        idx = min(len(self.samples), len(CALIBRATION_PHRASES) - 1)
        return CALIBRATION_PHRASES[idx]

    def add_sample(
        self,
        audio: np.ndarray,
        sample_rate: int = SAMPLE_RATE,
        phrase: str | None = None,
    ) -> dict[str, Any]:
        data = np.asarray(audio, dtype=np.float32).ravel()
        if data.size < int(0.25 * sample_rate):
            raise ValueError("Sample is too short. Please speak the full phrase.")
        embedding = self.backend.embed(data, sample_rate)
        self.samples.append(data)
        self.embeddings.append(embedding)
        self.phrases.append(phrase or self.prompt)
        self.pitches.append(median_pitch(data, sample_rate))
        index = len(self.samples)
        save_wav(self.storage_dir / f"enroll_{index:02d}.wav", data, sample_rate)
        consistency = None
        if len(self.embeddings) >= 2:
            consistency = float(
                np.mean(
                    [
                        cosine_similarity(self.embeddings[-1], prev)
                        for prev in self.embeddings[:-1]
                    ]
                )
            )
        return {
            "index": index,
            "remaining": self.remaining,
            "consistency": consistency,
            "complete": len(self.samples) >= self.required_samples,
        }

    def finalize(self, threshold: float = 0.90) -> VoiceprintProfile:
        if len(self.embeddings) < 3:
            raise ValueError("Need at least 3 enrollment samples.")
        stacked = np.stack(self.embeddings, axis=0)
        mean = stacked.mean(axis=0)
        mean = mean / (np.linalg.norm(mean) + 1e-8)
        profile = VoiceprintProfile(
            embedding=mean.astype(np.float32),
            backend=self.backend.name,
            sample_count=len(self.embeddings),
            wake_templates=[s.copy() for s in self.samples],
            phrases=list(self.phrases),
            threshold=threshold,
            median_pitch_hz=float(np.median([p for p in self.pitches if p > 0]) if any(p > 0 for p in self.pitches) else 0.0),
        )
        self.save_profile(profile)
        return profile

    def save_profile(self, profile: VoiceprintProfile) -> Path:
        path = self.storage_dir / "profile.json"
        path.write_text(json.dumps(profile.to_dict()), encoding="utf-8")
        np.save(self.storage_dir / "embedding.npy", profile.embedding)
        return path

    @classmethod
    def load_profile(cls, storage_dir: Path | None = None) -> VoiceprintProfile | None:
        directory = Path(storage_dir) if storage_dir else voiceprint_dir()
        path = directory / "profile.json"
        if not path.exists():
            return None
        try:
            return VoiceprintProfile.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError, KeyError, ValueError):
            return None

    @classmethod
    def clear_profile(cls, storage_dir: Path | None = None) -> None:
        directory = Path(storage_dir) if storage_dir else voiceprint_dir()
        if not directory.exists():
            return
        for child in directory.glob("*"):
            if child.is_file():
                child.unlink()

    def load_saved_samples(self) -> list[tuple[np.ndarray, int]]:
        loaded = []
        for wav in sorted(self.storage_dir.glob("enroll_*.wav")):
            audio, sr = load_wav(wav)
            loaded.append((audio, sr))
        return loaded
