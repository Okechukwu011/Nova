"""DTW acoustic template matcher for enrolled wake-word samples."""

from __future__ import annotations

import numpy as np

from nova.voiceprint.features import SAMPLE_RATE, mfcc_sequence
from nova.audio.wavutil import pcm_to_float, resample


def dtw_distance(a: np.ndarray, b: np.ndarray) -> float:
    if a.size == 0 or b.size == 0:
        return 1e9
    n, m = a.shape[0], b.shape[0]
    # Band-limited DTW keeps this cheap for wake windows.
    band = max(8, abs(n - m) + 8)
    inf = 1e12
    prev = np.full(m + 1, inf, dtype=np.float64)
    prev[0] = 0.0
    for i in range(1, n + 1):
        curr = np.full(m + 1, inf, dtype=np.float64)
        j_start = max(1, i - band)
        j_end = min(m, i + band)
        for j in range(j_start, j_end + 1):
            cost = float(np.linalg.norm(a[i - 1] - b[j - 1]))
            curr[j] = cost + min(prev[j], curr[j - 1], prev[j - 1])
        prev = curr
    return float(prev[m] / (n + m))


class AcousticTemplateMatcher:
    def __init__(self, templates: list[np.ndarray] | None = None, sample_rate: int = SAMPLE_RATE) -> None:
        self.sample_rate = sample_rate
        self._mfcc_templates: list[np.ndarray] = []
        if templates:
            for template in templates:
                self.add_template(template, sample_rate)

    def add_template(self, audio: np.ndarray, sample_rate: int = SAMPLE_RATE) -> None:
        data = pcm_to_float(audio)
        if sample_rate != self.sample_rate:
            data = resample(data, sample_rate, self.sample_rate)
        seq = mfcc_sequence(data, self.sample_rate)
        if seq.shape[0] >= 4:
            self._mfcc_templates.append(seq)

    @property
    def ready(self) -> bool:
        return bool(self._mfcc_templates)

    def score(self, audio: np.ndarray, sample_rate: int = SAMPLE_RATE) -> float:
        if not self._mfcc_templates:
            return 0.0
        data = pcm_to_float(audio)
        if sample_rate != self.sample_rate:
            data = resample(data, sample_rate, self.sample_rate)
        seq = mfcc_sequence(data, self.sample_rate)
        if seq.shape[0] < 4:
            return 0.0
        distances = [dtw_distance(seq, tmpl) for tmpl in self._mfcc_templates]
        best = min(distances)
        # Map DTW cost to 0..1. Empirical costs for similar MFCCs land near 2-8.
        return float(np.clip(1.0 - (best / 18.0), 0.0, 1.0))

    def matches(self, audio: np.ndarray, sample_rate: int = SAMPLE_RATE, threshold: float = 0.55) -> tuple[bool, float]:
        value = self.score(audio, sample_rate)
        return value >= threshold, value
