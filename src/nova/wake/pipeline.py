"""Wake-word pipeline: VAD gate, detection, optional owner verification."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from nova.audio.vad import EnergyVAD, VadConfig, VadEvent
from nova.audio.wavutil import pcm_to_float
from nova.voiceprint.verifier import SpeakerVerifier, VerificationResult
from nova.wake.detector import CompositeWakeDetector, WakeResult
from nova.wake.state_machine import AssistantState, AssistantStateMachine


@dataclass
class PipelineEvent:
    kind: str
    state: AssistantState
    wake: WakeResult | None = None
    verification: VerificationResult | None = None
    audio: np.ndarray | None = None
    detail: str = ""


@dataclass
class WakePipeline:
    detector: CompositeWakeDetector
    verifier: SpeakerVerifier | None = None
    owner_lock: bool = True
    sample_rate: int = 16000
    vad: EnergyVAD = field(default_factory=EnergyVAD)
    machine: AssistantStateMachine = field(default_factory=AssistantStateMachine)
    _buffer: list[np.ndarray] = field(default_factory=list)
    last_wake_audio: np.ndarray | None = None

    def __post_init__(self) -> None:
        if self.machine.state == AssistantState.IDLE:
            self.machine.transition(AssistantState.LISTENING)

    def reset_listen(self) -> None:
        self._buffer.clear()
        self.vad.reset()
        if self.machine.state != AssistantState.PAUSED:
            self.machine.reset()
            self.machine.transition(AssistantState.LISTENING)

    def pause(self) -> PipelineEvent:
        self.machine.pause()
        return PipelineEvent("paused", self.machine.state)

    def resume(self) -> PipelineEvent:
        self.machine.resume()
        self.vad.reset()
        self._buffer.clear()
        return PipelineEvent("resumed", self.machine.state)

    def force_wake(self, audio: np.ndarray | None = None) -> PipelineEvent:
        """Hotkey / push-to-talk path skips wake-word matching."""
        if self.machine.state == AssistantState.PAUSED:
            return PipelineEvent("ignored", self.machine.state, detail="paused")
        wake_audio = pcm_to_float(audio) if audio is not None else np.zeros(0, dtype=np.float32)
        self.last_wake_audio = wake_audio
        if self.machine.state not in {AssistantState.LISTENING, AssistantState.IDLE, AssistantState.SPEAKING}:
            self.machine.reset()
            self.machine.transition(AssistantState.LISTENING)
        if self.machine.state == AssistantState.IDLE:
            self.machine.transition(AssistantState.LISTENING)
        if self.machine.state == AssistantState.SPEAKING:
            self.machine.transition(AssistantState.LISTENING)
        return self._after_wake(WakeResult(True, 1.0, "hotkey", phrase=self.detector.phrase), wake_audio)

    def collect_utterance(self, chunk: np.ndarray) -> np.ndarray | None:
        """Buffer listening audio and return a completed utterance, if any."""
        if self.machine.state == AssistantState.PAUSED:
            return None
        if self.machine.state not in {AssistantState.LISTENING, AssistantState.IDLE}:
            return None
        if self.machine.state == AssistantState.IDLE:
            self.machine.transition(AssistantState.LISTENING)
        frame = pcm_to_float(chunk)
        vad_event = self.vad.process_frame(frame)
        if vad_event in {VadEvent.SPEECH_START, VadEvent.SPEECH}:
            self._buffer.append(frame)
        if vad_event == VadEvent.SPEECH_END and self._buffer:
            audio = np.concatenate(self._buffer)
            self._buffer.clear()
            return audio
        return None

    def process_chunk(self, chunk: np.ndarray) -> list[PipelineEvent]:
        audio = self.collect_utterance(chunk)
        if audio is None:
            return []
        return [self._handle_utterance(audio)]

    def process_utterance(self, audio: np.ndarray) -> PipelineEvent:
        """Test helper: treat a full buffer as a completed utterance."""
        if self.machine.state == AssistantState.PAUSED:
            return PipelineEvent("ignored", self.machine.state, detail="paused")
        if self.machine.state == AssistantState.IDLE:
            self.machine.transition(AssistantState.LISTENING)
        return self._handle_utterance(pcm_to_float(audio))

    def _handle_utterance(self, audio: np.ndarray) -> PipelineEvent:
        wake = self.detector.detect(audio, self.sample_rate)
        if not wake.detected:
            return PipelineEvent("no_wake", self.machine.state, wake=wake, audio=audio)
        self.last_wake_audio = audio
        return self._after_wake(wake, audio)

    def _after_wake(self, wake: WakeResult, audio: np.ndarray) -> PipelineEvent:
        if self.owner_lock and self.verifier is not None and self.verifier.enabled:
            if self.machine.state == AssistantState.LISTENING:
                self.machine.transition(AssistantState.VERIFYING)
            elif self.machine.state != AssistantState.VERIFYING:
                self.machine.reset()
                self.machine.transition(AssistantState.LISTENING)
                self.machine.transition(AssistantState.VERIFYING)
            # Hotkey with empty audio cannot verify; allow if lock requires a sample.
            if audio.size < int(0.2 * self.sample_rate) and wake.backend == "hotkey":
                self.machine.transition(AssistantState.CAPTURING)
                return PipelineEvent("wake", self.machine.state, wake=wake, audio=audio, detail="hotkey")
            result = self.verifier.verify(audio, self.sample_rate)
            if not result.accepted:
                self.machine.transition(AssistantState.REJECTED)
                self.machine.transition(AssistantState.LISTENING)
                return PipelineEvent(
                    "rejected",
                    self.machine.state,
                    wake=wake,
                    verification=result,
                    audio=audio,
                    detail=result.reason,
                )
            self.machine.transition(AssistantState.CAPTURING)
            return PipelineEvent("verified", self.machine.state, wake=wake, verification=result, audio=audio)
        if self.machine.state == AssistantState.LISTENING:
            self.machine.transition(AssistantState.CAPTURING)
        elif self.machine.state != AssistantState.CAPTURING:
            self.machine.reset()
            self.machine.transition(AssistantState.LISTENING)
            self.machine.transition(AssistantState.CAPTURING)
        return PipelineEvent("wake", self.machine.state, wake=wake, audio=audio)
