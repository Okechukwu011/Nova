"""Real-time owner speaker verification."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from nova.voiceprint.backends import SpeakerBackend, create_speaker_backend
from nova.voiceprint.enrollment import EnrollmentSession, VoiceprintProfile
from nova.voiceprint.features import SAMPLE_RATE, cosine_similarity, median_pitch


@dataclass
class VerificationResult:
    accepted: bool
    score: float
    threshold: float
    reason: str
    backend: str

    def as_dict(self) -> dict[str, float | bool | str]:
        return {
            "accepted": self.accepted,
            "score": self.score,
            "threshold": self.threshold,
            "reason": self.reason,
            "backend": self.backend,
        }


class SpeakerVerifier:
    def __init__(
        self,
        profile: VoiceprintProfile | None = None,
        backend: SpeakerBackend | None = None,
        storage_dir: Path | None = None,
        threshold: float | None = None,
        enabled: bool = True,
    ) -> None:
        self.storage_dir = storage_dir
        self.backend = backend or create_speaker_backend()
        self.profile = profile if profile is not None else EnrollmentSession.load_profile(storage_dir)
        self.threshold = (
            float(threshold)
            if threshold is not None
            else (self.profile.threshold if self.profile else 0.90)
        )
        self.enabled = enabled

    @property
    def enrolled(self) -> bool:
        return self.profile is not None

    def reload(self) -> None:
        self.profile = EnrollmentSession.load_profile(self.storage_dir)

    def set_threshold(self, threshold: float) -> None:
        self.threshold = float(min(0.99, max(0.3, threshold)))

    def verify(self, audio: np.ndarray, sample_rate: int = SAMPLE_RATE) -> VerificationResult:
        if not self.enabled:
            return VerificationResult(True, 1.0, self.threshold, "owner lock disabled", self.backend.name)
        if self.profile is None:
            return VerificationResult(False, 0.0, self.threshold, "no enrolled voiceprint", self.backend.name)
        data = np.asarray(audio, dtype=np.float32).ravel()
        if data.size < int(0.2 * sample_rate):
            return VerificationResult(False, 0.0, self.threshold, "utterance too short", self.backend.name)
        probe = self.backend.embed(data, sample_rate)
        score = cosine_similarity(probe, self.profile.embedding)
        template_scores = []
        for template in self.profile.wake_templates[:5]:
            try:
                template_scores.append(
                    cosine_similarity(probe, self.backend.embed(template, SAMPLE_RATE))
                )
            except Exception:
                continue
        if template_scores:
            # Blend the centroid with the closest enrolled utterance so a
            # matching wake phrase is not penalised by phrase averaging.
            score = 0.65 * score + 0.35 * float(np.max(template_scores))
        score *= self._pitch_consistency(data, sample_rate)
        accepted = score >= self.threshold
        reason = "owner verified" if accepted else "voice did not match owner"
        return VerificationResult(accepted, float(score), self.threshold, reason, self.backend.name)

    def _pitch_consistency(self, audio: np.ndarray, sample_rate: int) -> float:
        if self.profile is None or self.profile.median_pitch_hz <= 0:
            return 1.0
        probe = median_pitch(audio, sample_rate)
        if probe <= 0:
            return 1.0
        ratio = max(probe, self.profile.median_pitch_hz) / min(probe, self.profile.median_pitch_hz)
        if ratio <= 1.18:
            return 1.0
        return float(np.clip(1.18 / ratio, 0.55, 1.0))
