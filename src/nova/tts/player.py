"""Interruptible audio playback for TTS barge-in."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

logger = logging.getLogger("nova.tts")


class AudioPlayer:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.playing = False

    def play_file(self, path: str | Path) -> None:
        self.stop()
        self._stop.clear()
        self.playing = True
        try:
            self._play_sounddevice(Path(path))
        except Exception as exc:
            logger.debug("sounddevice playback failed (%s); trying winsound/simple fallback", exc)
            self._play_fallback(Path(path))
        finally:
            self.playing = False

    def play_file_async(self, path: str | Path) -> None:
        self._thread = threading.Thread(target=self.play_file, args=(path,), daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        try:
            import sounddevice as sd

            sd.stop()
        except Exception:
            pass
        self.playing = False

    def wait(self, timeout: float | None = None) -> None:
        if self._thread is not None:
            self._thread.join(timeout=timeout)

    def _play_sounddevice(self, path: Path) -> None:
        import numpy as np
        import sounddevice as sd

        data, sample_rate = _read_audio(path)
        if data.size == 0:
            return
        sd.play(data, sample_rate)
        duration = data.shape[0] / float(sample_rate)
        step = 0.05
        elapsed = 0.0
        while elapsed < duration and not self._stop.is_set():
            sd.sleep(int(step * 1000))
            elapsed += step
        if self._stop.is_set():
            sd.stop()
        else:
            sd.wait()

    def _play_fallback(self, path: Path) -> None:
        try:
            import winsound

            winsound.PlaySound(str(path), winsound.SND_FILENAME)
            return
        except Exception:
            pass
        # Last resort: block briefly so callers still sequence correctly.
        if not self._stop.wait(0.05):
            return


def _read_audio(path: Path) -> tuple:
    import numpy as np

    suffix = path.suffix.lower()
    if suffix == ".wav":
        from nova.audio.wavutil import load_wav

        audio, sr = load_wav(path)
        return audio, sr
    try:
        import soundfile as sf  # type: ignore

        data, sr = sf.read(str(path), dtype="float32")
        if getattr(data, "ndim", 1) > 1:
            data = data.mean(axis=1)
        return data, sr
    except Exception:
        pass
    # edge-tts writes mp3; try miniaudio or pydub if present, else empty.
    try:
        import miniaudio  # type: ignore

        decoded = miniaudio.decode_file(str(path))
        data = np.frombuffer(decoded.samples, dtype=np.int16).astype(np.float32) / 32768.0
        if decoded.nchannels > 1:
            data = data.reshape(-1, decoded.nchannels).mean(axis=1)
        return data, decoded.sample_rate
    except Exception:
        logger.warning("Could not decode %s for playback", path)
        return np.zeros(0, dtype=np.float32), 16000
