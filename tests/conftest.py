"""Shared fixtures: isolated data dir, mock Windows APIs, offscreen Qt."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NOVA_DATA_DIR", "")
os.environ.setdefault("NOVA_DISABLE_KEYRING", "1")


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data = tmp_path / "nova-data"
    data.mkdir()
    monkeypatch.setenv("NOVA_DATA_DIR", str(data))
    from nova.platform.startup import reset_mock_startup
    from nova.platform.system import reset_system_controller

    reset_mock_startup()
    reset_system_controller()
    return data


@pytest.fixture
def sample_rate() -> int:
    return 16000


def synth_voice(
    f0: float,
    formants: tuple[float, float, float],
    duration: float = 1.1,
    sr: int = 16000,
    seed: int = 0,
    noise: float = 0.02,
    rate: float = 3.2,
) -> np.ndarray:
    rng = np.random.default_rng(seed)
    t = np.arange(int(duration * sr)) / sr
    sig = np.zeros_like(t)
    n = len(t)
    for harmonic in range(1, 22):
        sig += (1.0 / harmonic) * np.sin(
            2 * np.pi * (f0 * (1 + 0.02 * np.sin(2 * np.pi * 2 * t))) * harmonic * t
        )
    frame = 400
    hop = 160
    out = np.zeros(n)
    window = np.hanning(frame)
    for start in range(0, n - frame, hop):
        chunk = sig[start : start + frame] * window
        spec = np.fft.rfft(chunk)
        freqs = np.fft.rfftfreq(frame, 1 / sr)
        shape = np.zeros_like(freqs)
        for index, formant in enumerate(formants):
            ff = formant * (1 + 0.08 * np.sin(2 * np.pi * (rate + index) * t[start]))
            shape += np.exp(-0.5 * ((freqs - ff) / (0.10 * ff + 30)) ** 2)
        filtered = np.fft.irfft(spec * (0.08 + shape), n=frame)
        out[start : start + frame] += filtered
    audio = out + noise * rng.normal(size=n)
    peak = np.max(np.abs(audio)) + 1e-8
    return (audio / peak * 0.55).astype(np.float32)


@pytest.fixture
def owner_voice():
    def _make(seed: int = 0, **overrides):
        params = dict(f0=118.0, formants=(650.0, 1200.0, 2500.0), seed=seed)
        params.update(overrides)
        return synth_voice(**params)

    return _make


@pytest.fixture
def impostor_voice():
    def _make(seed: int = 21):
        return synth_voice(f0=210.0, formants=(400.0, 1800.0, 3200.0), seed=seed, rate=4.1)

    return _make
