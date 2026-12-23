"""STT/TTS fallbacks and VAD command capture."""

from __future__ import annotations

import numpy as np

from nova.audio.endpoint import CommandCapture
from nova.stt.base import NullSTT, ScriptedSTT
from nova.stt.router import SpeechToText
from nova.tts.base import ScriptedTTS
from nova.tts.router import TextToSpeech


def test_stt_fallback_chain() -> None:
    class Boom(ScriptedSTT):
        name = "boom"
        available = True

        def transcribe(self, audio, sample_rate=16000, language="en"):  # noqa: ANN001
            raise RuntimeError("fail")

    stt = SpeechToText([Boom(), ScriptedSTT(["hello nova"])])
    assert stt.transcribe(np.zeros(1600, dtype=np.float32)) == "hello nova"
    empty = SpeechToText([NullSTT()])
    assert empty.transcribe(np.zeros(10, dtype=np.float32)) == ""


def test_tts_scripted_and_stop() -> None:
    backend = ScriptedTTS()
    tts = TextToSpeech([backend])
    tts.speak("Hello")
    tts.stop()
    assert backend.spoken == ["Hello"]
    assert backend.stopped is True


def test_command_capture_ends_on_silence() -> None:
    capture = CommandCapture(sample_rate=16000, silence_timeout_ms=180, max_seconds=3)
    frame = capture.vad.frame_samples
    speech = np.ones(frame, dtype=np.float32) * 0.2
    silence = np.zeros(frame, dtype=np.float32)
    finished = None
    for _ in range(8):
        finished = capture.feed(speech)
    for _ in range(20):
        finished = capture.feed(silence)
        if finished is not None:
            break
    assert finished is not None
    assert finished.size > 0
