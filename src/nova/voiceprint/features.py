"""Acoustic features for the NumPy/SciPy voiceprint fallback.

Implements MFCC + delta + delta-delta plus pitch and spectral statistics
without requiring librosa, PyTorch, or a C++ toolchain.
"""

from __future__ import annotations

import numpy as np
from scipy.fftpack import dct

from nova.audio.wavutil import pcm_to_float, resample

SAMPLE_RATE = 16000
N_MFCC = 13
N_MELS = 26
FRAME_LEN = 0.025
FRAME_HOP = 0.010
PREEMPH = 0.97
FMIN = 50.0
FMAX = 7600.0


def _hz_to_mel(hz: np.ndarray | float) -> np.ndarray | float:
    return 2595.0 * np.log10(1.0 + np.asarray(hz) / 700.0)


def _mel_to_hz(mel: np.ndarray | float) -> np.ndarray | float:
    return 700.0 * (10.0 ** (np.asarray(mel) / 2595.0) - 1.0)


def mel_filterbank(n_fft: int, sample_rate: int, n_mels: int = N_MELS) -> np.ndarray:
    mels = np.linspace(_hz_to_mel(FMIN), _hz_to_mel(min(FMAX, sample_rate / 2)), n_mels + 2)
    hz = _mel_to_hz(mels)
    bins = np.floor((n_fft + 1) * hz / sample_rate).astype(int)
    filters = np.zeros((n_mels, n_fft // 2 + 1), dtype=np.float32)
    for i in range(1, n_mels + 1):
        left, center, right = bins[i - 1], bins[i], bins[i + 1]
        if center == left:
            center += 1
        if right == center:
            right += 1
        for j in range(left, center):
            if 0 <= j < filters.shape[1] and center != left:
                filters[i - 1, j] = (j - left) / (center - left)
        for j in range(center, right):
            if 0 <= j < filters.shape[1] and right != center:
                filters[i - 1, j] = (right - j) / (right - center)
    return filters


def _frames(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    frame_length = int(round(FRAME_LEN * sample_rate))
    hop = int(round(FRAME_HOP * sample_rate))
    if audio.size < frame_length:
        audio = np.pad(audio, (0, frame_length - audio.size))
    n_frames = 1 + max(0, (audio.size - frame_length) // hop)
    shape = (n_frames, frame_length)
    strides = (audio.strides[0] * hop, audio.strides[0])
    frames = np.lib.stride_tricks.as_strided(audio, shape=shape, strides=strides).copy()
    window = np.hamming(frame_length).astype(np.float32)
    return frames * window


def _delta(feat: np.ndarray, width: int = 2) -> np.ndarray:
    if feat.shape[0] == 0:
        return feat
    padded = np.pad(feat, ((width, width), (0, 0)), mode="edge")
    denom = 2 * sum(i * i for i in range(1, width + 1))
    out = np.zeros_like(feat)
    for t in range(feat.shape[0]):
        acc = np.zeros(feat.shape[1], dtype=np.float32)
        for i in range(1, width + 1):
            acc += i * (padded[t + width + i] - padded[t + width - i])
        out[t] = acc / denom
    return out


def estimate_pitch(frame: np.ndarray, sample_rate: int) -> float:
    if frame.size < 32:
        return 0.0
    centered = frame - np.mean(frame)
    corr = np.correlate(centered, centered, mode="full")[centered.size - 1 :]
    min_lag = int(sample_rate / 400)
    max_lag = int(sample_rate / 70)
    max_lag = min(max_lag, corr.size - 1)
    if max_lag <= min_lag:
        return 0.0
    segment = corr[min_lag:max_lag]
    if segment.size == 0 or np.max(segment) <= 0:
        return 0.0
    lag = int(np.argmax(segment) + min_lag)
    if lag <= 0:
        return 0.0
    return float(sample_rate / lag)


def extract_frame_features(audio: np.ndarray, sample_rate: int = SAMPLE_RATE) -> dict[str, np.ndarray]:
    data = pcm_to_float(audio)
    if sample_rate != SAMPLE_RATE:
        data = resample(data, sample_rate, SAMPLE_RATE)
        sample_rate = SAMPLE_RATE
    if data.size == 0:
        empty = np.zeros((0, N_MFCC), dtype=np.float32)
        return {
            "mfcc": empty,
            "delta": empty,
            "delta2": empty,
            "pitch": np.zeros(0, dtype=np.float32),
            "centroid": np.zeros(0, dtype=np.float32),
            "rolloff": np.zeros(0, dtype=np.float32),
            "zcr": np.zeros(0, dtype=np.float32),
            "rms": np.zeros(0, dtype=np.float32),
        }
    emphasized = np.append(data[0], data[1:] - PREEMPH * data[:-1]).astype(np.float32)
    frames = _frames(emphasized, sample_rate)
    n_fft = 1
    while n_fft < frames.shape[1]:
        n_fft *= 2
    spec = np.abs(np.fft.rfft(frames, n=n_fft)) ** 2
    filters = mel_filterbank(n_fft, sample_rate)
    mel = np.maximum(spec @ filters.T, 1e-10)
    log_mel = np.log(mel)
    mfcc = dct(log_mel, type=2, axis=1, norm="ortho")[:, :N_MFCC].astype(np.float32)
    delta = _delta(mfcc)
    delta2 = _delta(delta)
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sample_rate)
    mag = np.sqrt(spec) + 1e-10
    mag_sum = mag.sum(axis=1)
    centroid = (mag * freqs).sum(axis=1) / mag_sum
    cumsum = np.cumsum(mag, axis=1)
    thresh = 0.85 * cumsum[:, -1:]
    rolloff_idx = np.argmax(cumsum >= thresh, axis=1)
    rolloff = freqs[np.clip(rolloff_idx, 0, len(freqs) - 1)]
    zcr = np.mean(np.abs(np.diff(np.signbit(frames), axis=1)), axis=1).astype(np.float32)
    rms = np.sqrt(np.mean(np.square(frames), axis=1)).astype(np.float32)
    pitch = np.array([estimate_pitch(frame, sample_rate) for frame in frames], dtype=np.float32)
    return {
        "mfcc": mfcc,
        "delta": delta,
        "delta2": delta2,
        "pitch": pitch,
        "centroid": centroid.astype(np.float32),
        "rolloff": rolloff.astype(np.float32),
        "zcr": zcr,
        "rms": rms,
    }


def _voiced_mask(feats: dict[str, np.ndarray]) -> np.ndarray:
    rms = feats["rms"]
    if rms.size == 0:
        return np.zeros(0, dtype=bool)
    floor = max(float(np.median(rms)) * 0.6, 1e-4)
    pitch = feats["pitch"]
    return (rms >= floor) & (pitch >= 70.0) & (pitch <= 400.0)


def lpc_formants(frame: np.ndarray, sample_rate: int, order: int = 12) -> np.ndarray:
    """Estimate the first three formants from a short LPC analysis."""
    if frame.size < order + 2:
        return np.zeros(3, dtype=np.float32)
    centered = frame.astype(np.float64) - np.mean(frame)
    windowed = centered * np.hamming(centered.size)
    corr = np.correlate(windowed, windowed, mode="full")[windowed.size - 1 :]
    if corr[0] <= 1e-12:
        return np.zeros(3, dtype=np.float32)
    # Levinson-Durbin
    acc = np.zeros(order + 1, dtype=np.float64)
    acc[0] = 1.0
    err = corr[0]
    for i in range(1, order + 1):
        acc_sum = corr[i] + np.dot(acc[1:i], corr[i - 1 : 0 : -1])
        k = -acc_sum / err
        acc[1 : i + 1] = acc[1 : i + 1] + k * acc[i - 1 :: -1][:i]
        acc[i] = k
        err *= 1.0 - k * k
        if err <= 1e-12:
            break
    roots = np.roots(acc)
    roots = roots[np.imag(roots) >= 0.01]
    angles = np.arctan2(np.imag(roots), np.real(roots))
    freqs = angles * (sample_rate / (2.0 * np.pi))
    freqs = np.sort(freqs[(freqs > 90.0) & (freqs < sample_rate / 2.0 - 100.0)])
    out = np.zeros(3, dtype=np.float32)
    out[: min(3, freqs.size)] = freqs[:3]
    return out


def embedding_from_audio(audio: np.ndarray, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
    """Compact speaker vector: MFCC means/stds, pitch, formants, spectral shape.

    c0 is dropped so channel energy does not dominate. The vector is L2-normalised
    so verification can use cosine similarity.
    """
    feats = extract_frame_features(audio, sample_rate)
    mfcc = feats["mfcc"]
    if mfcc.shape[0] == 0:
        return np.zeros(32, dtype=np.float32)
    mask = _voiced_mask(feats)
    if mask.sum() < 4:
        mask = feats["rms"] >= max(float(np.median(feats["rms"])) * 0.5, 1e-4)
    if mask.sum() == 0:
        mask = np.ones(mfcc.shape[0], dtype=bool)
    voiced_mfcc = mfcc[mask][:, 1:]
    mean_mfcc = voiced_mfcc.mean(axis=0)
    std_mfcc = voiced_mfcc.std(axis=0)
    delta = feats["delta"][mask][:, 1:]
    mean_delta = delta.mean(axis=0) if delta.size else np.zeros(N_MFCC - 1, dtype=np.float32)
    pitch_vals = feats["pitch"][mask]
    pitch_vals = pitch_vals[pitch_vals > 0]
    pitch_med = float(np.median(pitch_vals)) if pitch_vals.size else 0.0
    pitch_std = float(np.std(pitch_vals)) if pitch_vals.size else 0.0
    centroid = float(np.mean(feats["centroid"][mask]))
    rolloff = float(np.mean(feats["rolloff"][mask]))
    zcr = float(np.mean(feats["zcr"][mask]))
    # Formants from the highest-energy voiced frame.
    frame_len = int(round(FRAME_LEN * SAMPLE_RATE))
    data = pcm_to_float(audio)
    if sample_rate != SAMPLE_RATE:
        data = resample(data, sample_rate, SAMPLE_RATE)
    formants = np.zeros(3, dtype=np.float32)
    if data.size >= frame_len:
        hop = int(round(FRAME_HOP * SAMPLE_RATE))
        energies = feats["rms"]
        idx = int(np.argmax(energies)) if energies.size else 0
        start = min(max(0, idx * hop), max(0, data.size - frame_len))
        formants = lpc_formants(data[start : start + frame_len], SAMPLE_RATE)
    vector = np.concatenate(
        [
            mean_mfcc,
            std_mfcc * 0.65,
            mean_delta * 0.35,
            np.array(
                [
                    pitch_med / 28.0,
                    pitch_std / 25.0,
                    centroid / 700.0,
                    rolloff / 700.0,
                    zcr * 10.0,
                    formants[0] / 180.0,
                    formants[1] / 350.0,
                    formants[2] / 500.0,
                ],
                dtype=np.float32,
            ),
        ]
    ).astype(np.float32)
    norm = float(np.linalg.norm(vector) + 1e-8)
    return vector / norm


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    va = np.asarray(a, dtype=np.float32).ravel()
    vb = np.asarray(b, dtype=np.float32).ravel()
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb) + 1e-8)
    return float(np.dot(va, vb) / denom)


def mfcc_sequence(audio: np.ndarray, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
    return extract_frame_features(audio, sample_rate)["mfcc"]


def median_pitch(audio: np.ndarray, sample_rate: int = SAMPLE_RATE) -> float:
    feats = extract_frame_features(audio, sample_rate)
    mask = _voiced_mask(feats)
    vals = feats["pitch"][mask] if mask.size else feats["pitch"]
    vals = vals[vals > 0]
    if vals.size == 0:
        return 0.0
    return float(np.median(vals))
