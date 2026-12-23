"""WAV and PCM helpers that avoid heavyweight audio stacks."""

from __future__ import annotations

import io
import wave
from pathlib import Path

import numpy as np


def pcm_to_float(audio: np.ndarray) -> np.ndarray:
    data = np.asarray(audio)
    if data.dtype == np.float32 or data.dtype == np.float64:
        return data.astype(np.float32)
    if data.dtype == np.int16:
        return (data.astype(np.float32) / 32768.0).clip(-1.0, 1.0)
    if data.dtype == np.int32:
        return (data.astype(np.float32) / 2147483648.0).clip(-1.0, 1.0)
    return data.astype(np.float32)


def float_to_int16(audio: np.ndarray) -> np.ndarray:
    data = pcm_to_float(audio)
    return np.clip(data * 32767.0, -32768, 32767).astype(np.int16)


def save_wav(path: str | Path, audio: np.ndarray, sample_rate: int = 16000) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    pcm = float_to_int16(audio)
    with wave.open(str(target), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm.tobytes())
    return target


def load_wav(path: str | Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as handle:
        sample_rate = handle.getframerate()
        channels = handle.getnchannels()
        frames = handle.readframes(handle.getnframes())
        width = handle.getsampwidth()
    if width == 2:
        data = np.frombuffer(frames, dtype=np.int16)
    elif width == 1:
        data = (np.frombuffer(frames, dtype=np.uint8).astype(np.int16) - 128) * 256
    else:
        raise ValueError(f"Unsupported WAV sample width: {width}")
    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1).astype(np.int16)
    return pcm_to_float(data), sample_rate


def wav_bytes(audio: np.ndarray, sample_rate: int = 16000) -> bytes:
    buffer = io.BytesIO()
    pcm = float_to_int16(audio)
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm.tobytes())
    return buffer.getvalue()


def resample(audio: np.ndarray, orig_sr: int, target_sr: int) -> np.ndarray:
    data = pcm_to_float(audio)
    if orig_sr == target_sr or data.size == 0:
        return data
    duration = data.size / float(orig_sr)
    target_len = max(1, int(round(duration * target_sr)))
    x_old = np.linspace(0.0, 1.0, num=data.size, endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
    return np.interp(x_new, x_old, data).astype(np.float32)


def rms_level(audio: np.ndarray) -> float:
    data = pcm_to_float(audio)
    if data.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(data))))
