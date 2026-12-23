"""Wake-word detection pipeline and state machine transitions."""

from __future__ import annotations

import numpy as np

from nova.audio.vad import EnergyVAD, VadEvent
from nova.voiceprint.backends import NumpySpeakerBackend
from nova.voiceprint.enrollment import EnrollmentSession
from nova.voiceprint.verifier import SpeakerVerifier
from nova.wake.detector import CompositeWakeDetector, TranscriptWakeBackend, WakeBackend, WakeResult
from nova.wake.phonetic import phrase_in_transcript
from nova.wake.pipeline import WakePipeline
from nova.wake.state_machine import AssistantState, AssistantStateMachine


class ScriptedWakeBackend(WakeBackend):
    name = "scripted"

    def __init__(self, detected: bool = True, transcript: str = "hey nova") -> None:
        self._detected = detected
        self.transcript = transcript

    def detect(self, audio: np.ndarray, sample_rate: int, phrase: str) -> WakeResult:
        return WakeResult(self._detected, 1.0 if self._detected else 0.1, self.name, self.transcript, phrase)


def test_phonetic_wake_phrase_matching() -> None:
    assert phrase_in_transcript("Hey Nova", "hey nova")[0] is True
    assert phrase_in_transcript("hay novah please", "hey nova")[0] is True
    assert phrase_in_transcript("open chrome", "hey nova")[0] is False
    detector = CompositeWakeDetector(
        phrase="hey nova",
        backends=[TranscriptWakeBackend(lambda audio, sr: "Hey Nova")],
    )
    result = detector.detect(np.zeros(1600, dtype=np.float32))
    assert result.detected is True


def test_configurable_wake_phrase() -> None:
    matched, score = phrase_in_transcript("computer wake up", "computer wake up")
    assert matched is True
    assert score == 1.0
    missed, _ = phrase_in_transcript("hey nova", "computer wake up")
    assert missed is False


def test_state_machine_happy_path() -> None:
    machine = AssistantStateMachine()
    assert machine.state == AssistantState.IDLE
    machine.transition(AssistantState.LISTENING)
    machine.transition(AssistantState.VERIFYING)
    machine.transition(AssistantState.CAPTURING)
    machine.transition(AssistantState.THINKING)
    machine.transition(AssistantState.SPEAKING)
    machine.transition(AssistantState.IDLE)
    assert machine.history[-1] == AssistantState.IDLE


def test_illegal_transition_raises() -> None:
    machine = AssistantStateMachine()
    try:
        machine.transition(AssistantState.SPEAKING)
        raised = False
    except ValueError:
        raised = True
    assert raised is True


def test_pause_and_resume() -> None:
    machine = AssistantStateMachine(state=AssistantState.LISTENING)
    machine.pause()
    assert machine.state == AssistantState.PAUSED
    machine.resume()
    assert machine.state == AssistantState.LISTENING


def test_pipeline_wake_verify_and_reject(owner_voice, impostor_voice, isolated_data_dir) -> None:
    storage = isolated_data_dir / "voiceprint"
    session = EnrollmentSession(backend=NumpySpeakerBackend(), storage_dir=storage, required_samples=4)
    for i in range(4):
        session.add_sample(owner_voice(seed=i))
    profile = session.finalize(threshold=0.90)
    verifier = SpeakerVerifier(profile=profile, backend=NumpySpeakerBackend(), threshold=0.90, storage_dir=storage)
    detector = CompositeWakeDetector(phrase="hey nova", backends=[ScriptedWakeBackend(True)])
    pipeline = WakePipeline(detector=detector, verifier=verifier, owner_lock=True)
    owner_event = pipeline.process_utterance(owner_voice(seed=2))
    assert owner_event.kind == "verified"
    assert pipeline.machine.state == AssistantState.CAPTURING

    pipeline.reset_listen()
    stranger = pipeline.process_utterance(impostor_voice())
    assert stranger.kind == "rejected"
    assert pipeline.machine.state == AssistantState.LISTENING


def test_pipeline_ignores_non_wake() -> None:
    detector = CompositeWakeDetector(phrase="hey nova", backends=[ScriptedWakeBackend(False, "hello")])
    pipeline = WakePipeline(detector=detector, owner_lock=False)
    event = pipeline.process_utterance(np.ones(16000, dtype=np.float32) * 0.1)
    assert event.kind == "no_wake"
    assert pipeline.machine.state == AssistantState.LISTENING


def test_hotkey_force_wake_without_lock() -> None:
    detector = CompositeWakeDetector(phrase="hey nova", backends=[ScriptedWakeBackend(False)])
    pipeline = WakePipeline(detector=detector, owner_lock=False)
    event = pipeline.force_wake()
    assert event.kind == "wake"
    assert pipeline.machine.state == AssistantState.CAPTURING


def test_vad_detects_speech_burst() -> None:
    vad = EnergyVAD()
    silence = np.zeros(vad.frame_samples, dtype=np.float32)
    speech = np.ones(vad.frame_samples, dtype=np.float32) * 0.2
    events = [vad.process_frame(silence) for _ in range(4)]
    assert all(event == VadEvent.SILENCE for event in events)
    started = False
    for _ in range(6):
        if vad.process_frame(speech) == VadEvent.SPEECH_START:
            started = True
    assert started is True
    ended = False
    for _ in range(20):
        if vad.process_frame(silence) == VadEvent.SPEECH_END:
            ended = True
    assert ended is True


def test_paused_pipeline_ignores_audio(owner_voice) -> None:
    detector = CompositeWakeDetector(phrase="hey nova", backends=[ScriptedWakeBackend(True)])
    pipeline = WakePipeline(detector=detector, owner_lock=False)
    pipeline.pause()
    event = pipeline.process_utterance(owner_voice())
    assert event.kind == "ignored"
    assert pipeline.machine.state == AssistantState.PAUSED
