"""Runtime turn handling with scripted STT/TTS/LLM."""

from __future__ import annotations

from nova.config import NovaConfig
from nova.llm.router import LLMRouter
from nova.llm.types import LLMResponse
from nova.runtime import AssistantRuntime
from nova.stt.base import ScriptedSTT
from nova.tts.base import ScriptedTTS
from nova.wake.detector import CompositeWakeDetector, WakeBackend, WakeResult
import numpy as np


class AlwaysWake(WakeBackend):
    name = "always"

    def detect(self, audio, sample_rate, phrase):  # noqa: ANN001
        return WakeResult(True, 1.0, self.name, "hey nova", phrase)


class EchoLLM:
    name = "echo-test"

    def chat(self, messages, tools=None):  # noqa: ANN001
        user = [m for m in messages if m.get("role") == "user"][-1]["content"]
        return LLMResponse(text=f"Ack: {user}", provider=self.name)

    def test_connection(self):
        return True, "ok"


def test_runtime_wake_and_command(owner_voice) -> None:
    config = NovaConfig.from_dict({"owner_lock_enabled": False, "wake_phrase": "hey nova"})
    runtime = AssistantRuntime(
        config=config,
        detector=CompositeWakeDetector(backends=[AlwaysWake()]),
        stt=ScriptedSTT(["what time is it"]),
        tts=ScriptedTTS(),
        router=LLMRouter(EchoLLM()),
        verifier=None,
    )
    wake = runtime.process_wake_audio(owner_voice())
    assert wake.wake is True
    turn = runtime.process_command_audio(owner_voice(seed=3))
    assert turn.transcript == "what time is it"
    assert turn.reply == "Ack: what time is it"
    assert runtime.tts.spoken == ["Ack: what time is it"]


def test_runtime_hotkey_and_barge_in(owner_voice) -> None:
    config = NovaConfig.from_dict({"owner_lock_enabled": False})
    tts = ScriptedTTS()
    runtime = AssistantRuntime(
        config=config,
        detector=CompositeWakeDetector(backends=[AlwaysWake()]),
        stt=ScriptedSTT(["hello"]),
        tts=tts,
        router=LLMRouter(EchoLLM()),
    )
    result = runtime.handle_hotkey()
    assert result.wake is True
    runtime.barge_in()
    assert tts.stopped is True
