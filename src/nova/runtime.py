"""Headless assistant runtime coordinating wake, STT, LLM, TTS, and tools."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from nova.audio.endpoint import CommandCapture
from nova.audio.wavutil import pcm_to_float
from nova.config import NovaConfig
from nova.llm.router import LLMRouter
from nova.stt.base import STTBackend
from nova.tts.base import TTSBackend
from nova.voiceprint.verifier import SpeakerVerifier
from nova.wake.detector import CompositeWakeDetector
from nova.wake.pipeline import PipelineEvent, WakePipeline
from nova.wake.state_machine import AssistantState

logger = logging.getLogger("nova.runtime")

StatusCallback = Callable[[str, str], None]


@dataclass
class TurnResult:
    wake: bool = False
    verified: bool = False
    rejected: bool = False
    transcript: str = ""
    reply: str = ""
    state: str = AssistantState.IDLE.value
    events: list[str] = field(default_factory=list)


class AssistantRuntime:
    def __init__(
        self,
        config: NovaConfig,
        detector: CompositeWakeDetector,
        stt: STTBackend,
        tts: TTSBackend,
        router: LLMRouter,
        verifier: SpeakerVerifier | None = None,
        on_status: StatusCallback | None = None,
    ) -> None:
        self.config = config
        self.detector = detector
        self.stt = stt
        self.tts = tts
        self.router = router
        self.verifier = verifier
        self.on_status = on_status
        self.pipeline = WakePipeline(
            detector=detector,
            verifier=verifier,
            owner_lock=config.owner_lock_enabled,
            sample_rate=config.sample_rate,
        )
        self.capture = CommandCapture(
            sample_rate=config.sample_rate,
            silence_timeout_ms=config.silence_timeout_ms,
            max_seconds=config.max_command_seconds,
        )
        self.last_level = 0.0
        self.live_transcript = ""
        self.live_reply = ""

    def _status(self, state: str, detail: str = "") -> None:
        if self.on_status:
            self.on_status(state, detail)

    def pause(self) -> None:
        self.pipeline.pause()
        self.tts.stop()
        self._status("paused", "Paused")

    def resume(self) -> None:
        self.pipeline.resume()
        self._status("listening", "Listening")

    def barge_in(self) -> None:
        self.tts.stop()
        if self.pipeline.machine.state == AssistantState.SPEAKING:
            self.pipeline.machine.transition(AssistantState.CAPTURING)
            self.capture.reset()
            self._status("capturing", "Listening")

    def handle_hotkey(self, wake_audio: np.ndarray | None = None) -> TurnResult:
        event = self.pipeline.force_wake(wake_audio)
        return self._after_pipeline(event)

    def process_wake_audio(self, audio: np.ndarray) -> TurnResult:
        event = self.pipeline.process_utterance(audio)
        return self._after_pipeline(event)

    def process_command_audio(self, audio: np.ndarray) -> TurnResult:
        return self._run_command(pcm_to_float(audio))

    def feed_command_chunk(self, chunk: np.ndarray) -> TurnResult | None:
        if self.pipeline.machine.state != AssistantState.CAPTURING:
            return None
        finished = self.capture.feed(chunk)
        if finished is None:
            return None
        return self._run_command(finished)

    def _after_pipeline(self, event: PipelineEvent) -> TurnResult:
        result = TurnResult(state=self.pipeline.machine.state.value, events=[event.kind])
        if event.kind == "rejected":
            result.rejected = True
            result.wake = True
            self._status("listening", "Voice not recognized")
            return result
        if event.kind in {"wake", "verified"}:
            result.wake = True
            result.verified = event.kind == "verified" or not self.config.owner_lock_enabled
            self.capture.reset()
            self._status("capturing", "Listening")
            return result
        return result

    def _run_command(self, audio: np.ndarray) -> TurnResult:
        result = TurnResult(wake=True, verified=True, events=["command"])
        if self.pipeline.machine.state == AssistantState.LISTENING:
            self.pipeline.machine.transition(AssistantState.CAPTURING)
        if self.pipeline.machine.state == AssistantState.CAPTURING:
            self.pipeline.machine.transition(AssistantState.THINKING)
        self._status("thinking", "Thinking")
        transcript = ""
        try:
            transcript = self.stt.transcribe(audio, self.config.sample_rate, self.config.stt_language)
        except Exception as exc:
            logger.warning("STT failed: %s", exc)
        self.live_transcript = transcript
        result.transcript = transcript
        if not transcript:
            reply = "I didn't catch that."
        else:
            try:
                reply = self.router.ask(transcript)
            except Exception as exc:
                logger.exception("LLM failed")
                reply = f"I couldn't reach the AI backend: {exc}"
        self.live_reply = reply
        result.reply = reply
        if self.pipeline.machine.state == AssistantState.THINKING:
            self.pipeline.machine.transition(AssistantState.SPEAKING)
        self._status("speaking", reply)
        try:
            self.tts.speak(reply)
        except Exception as exc:
            logger.warning("TTS failed: %s", exc)
        if self.pipeline.machine.state == AssistantState.SPEAKING:
            self.pipeline.machine.transition(AssistantState.IDLE)
            self.pipeline.machine.transition(AssistantState.LISTENING)
        result.state = self.pipeline.machine.state.value
        self._status("listening", "Listening")
        return result
