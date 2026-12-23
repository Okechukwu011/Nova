"""Nova desktop application bootstrap."""

from __future__ import annotations

import logging
import sys
import threading

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication, QMessageBox

from nova.audio.capture import MicrophoneStream
from nova.audio.wavutil import rms_level
from nova.config import ConfigStore
from nova.hotkeys import HotkeyManager
from nova.llm.router import create_router
from nova.logging_setup import setup_logging
from nova.platform.startup import set_startup_enabled
from nova.platform.system import get_system_controller
from nova.runtime import AssistantRuntime
from nova.secrets import SecretStore
from nova.stt.router import create_stt
from nova.tools.registry import build_tool_registry
from nova.tools.safety import SafetyPolicy
from nova.tts.router import create_tts
from nova.ui.enrollment import EnrollmentWizard
from nova.ui.overlay import VoiceOverlay
from nova.ui.settings import SettingsWindow
from nova.ui.theme import DARK_STYLESHEET
from nova.ui.tray import NovaTray
from nova.voiceprint.enrollment import EnrollmentSession
from nova.voiceprint.verifier import SpeakerVerifier
from nova.wake.detector import CompositeWakeDetector, TranscriptWakeBackend
from nova.wake.state_machine import AssistantState

logger = logging.getLogger("nova.app")


class Bridge(QObject):
    status = pyqtSignal(str, str)
    level = pyqtSignal(float)


class NovaApplication:
    def __init__(self, argv: list[str] | None = None) -> None:
        setup_logging()
        self.qt = QApplication(argv or sys.argv)
        self.qt.setQuitOnLastWindowClosed(False)
        self.qt.setStyleSheet(DARK_STYLESHEET)
        self.store = ConfigStore()
        self.secrets = SecretStore()
        self.config = self.store.load()
        self.controller = get_system_controller()
        self.bridge = Bridge()
        self.overlay = VoiceOverlay()
        self.tray = NovaTray()
        self.qt._nova_tray = self.tray  # type: ignore[attr-defined]
        self.settings: SettingsWindow | None = None
        self.mic = MicrophoneStream(sample_rate=self.config.sample_rate, device=self.config.microphone_device)
        self.hotkeys = HotkeyManager()
        self.runtime = self._build_runtime()
        self._paused = False
        self._wake_busy = False
        self._wire_ui()

    def _build_runtime(self) -> AssistantRuntime:
        profile = EnrollmentSession.load_profile()
        detector = CompositeWakeDetector(phrase=self.config.wake_phrase)
        if profile and profile.wake_templates:
            detector.set_templates(profile.wake_templates, self.config.sample_rate)
        stt = create_stt(self.config, self.secrets)
        # Phonetic fallback: reuse command STT for wake transcripts when available.
        detector.backends.insert(
            1,
            TranscriptWakeBackend(lambda audio, sr: stt.transcribe(audio, sr, self.config.stt_language)),
        )
        tts = create_tts(self.config)
        policy = SafetyPolicy(
            allow_shutdown=self.config.allow_shutdown,
            allow_shell=self.config.allow_shell,
            confirm_destructive=self.config.confirm_destructive,
            confirm=self._confirm,
        )
        tools = build_tool_registry(self.controller, policy)
        router = create_router(
            self.config,
            self.secrets,
            tools=tools.specs(),
            executor=tools.execute,
        )
        verifier = SpeakerVerifier(
            profile=profile,
            threshold=self.config.voiceprint_threshold,
            enabled=self.config.owner_lock_enabled,
        )
        runtime = AssistantRuntime(
            config=self.config,
            detector=detector,
            stt=stt,
            tts=tts,
            router=router,
            verifier=verifier,
            on_status=lambda state, detail: self.bridge.status.emit(state, detail),
        )
        return runtime

    def _confirm(self, summary: str) -> bool:
        result = QMessageBox.question(None, "Nova confirmation", summary)
        return result == QMessageBox.StandardButton.Yes

    def _wire_ui(self) -> None:
        self.bridge.status.connect(self._on_status)
        self.bridge.level.connect(self.overlay.set_level)
        self.tray.pause_action.triggered.connect(self.toggle_pause)
        self.tray.settings_action.triggered.connect(self.open_settings)
        self.tray.enroll_action.triggered.connect(self.open_enrollment)
        self.tray.quit_action.triggered.connect(self.quit)
        self.tray.activated.connect(self._tray_activated)
        self.tray.show()
        self.timer = QTimer()
        self.timer.timeout.connect(self._pump_audio)
        self.timer.start(30)

    def _tray_activated(self, reason) -> None:  # noqa: ANN001
        from PyQt6.QtWidgets import QSystemTrayIcon

        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.open_settings()

    def _on_status(self, state: str, detail: str) -> None:
        self.tray.set_status(state)
        if self.config.overlay_enabled:
            self.overlay.show_state(
                state,
                transcript=self.runtime.live_transcript,
                reply=detail if state == "speaking" else self.runtime.live_reply,
            )

    def toggle_pause(self) -> None:
        self._paused = not self._paused
        if self._paused:
            self.runtime.pause()
        else:
            self.runtime.resume()

    def open_settings(self) -> None:
        self.settings = SettingsWindow(self.store, self.secrets)
        self.settings.show()
        self.settings.raise_()

    def open_enrollment(self) -> None:
        wizard = EnrollmentWizard()
        wizard.exec()
        self.config.voiceprint_enrolled = EnrollmentSession.load_profile() is not None
        self.config.enrollment_complete = self.config.voiceprint_enrolled
        self.config.first_run = False
        self.store.save(self.config)
        self.runtime = self._build_runtime()

    def _pump_audio(self) -> None:
        chunk = self.mic.read(timeout=0.001)
        if chunk is None:
            return
        level = rms_level(chunk)
        self.bridge.level.emit(level)
        if self._paused or not self.config.wake_enabled:
            return
        state = self.runtime.pipeline.machine.state
        if state == AssistantState.LISTENING:
            utterance = self.runtime.pipeline.collect_utterance(chunk)
            if utterance is not None and not self._wake_busy:
                self._wake_busy = True
                threading.Thread(target=self._handle_wake_audio, args=(utterance,), daemon=True).start()
        elif state == AssistantState.CAPTURING:
            finished = self.runtime.capture.feed(chunk)
            if finished is not None:
                threading.Thread(target=self.runtime.process_command_audio, args=(finished,), daemon=True).start()

    def _handle_wake_audio(self, audio) -> None:  # noqa: ANN001
        try:
            result = self.runtime.process_wake_audio(audio)
            if result.rejected:
                self.bridge.status.emit("listening", "Voice not recognized")
            elif result.wake:
                self.runtime.capture.reset()
                self.bridge.status.emit("capturing", "Listening")
        finally:
            self._wake_busy = False

    def _preload_speech_models(self) -> None:
        stt = getattr(self.runtime, "stt", None)
        backends = getattr(stt, "backends", None)
        if backends:
            for backend in backends:
                loader = getattr(backend, "ensure_loaded", None)
                if callable(loader):
                    loader()
        detector = getattr(self.runtime, "detector", None)
        for backend in getattr(detector, "backends", []) or []:
            loader = getattr(backend, "ensure_loaded", None)
            if callable(loader):
                loader()

    def _hotkey_wake(self) -> None:
        threading.Thread(target=self.runtime.handle_hotkey, daemon=True).start()

    def _barge_in(self) -> None:
        self.runtime.barge_in()

    def start(self) -> int:
        if self.config.first_run or (
            self.config.owner_lock_enabled and EnrollmentSession.load_profile() is None
        ):
            self.open_enrollment()
        if self.config.launch_at_startup:
            set_startup_enabled(True)
        self.mic.start()
        mapping = {self.config.hotkey: self._hotkey_wake, "esc": self._barge_in}
        if self.config.push_to_talk:
            mapping[self.config.push_to_talk_hotkey] = self._hotkey_wake
        self.hotkeys.start(mapping)
        self.tray.showMessage("Nova", "Listening for Hey Nova", self.tray.MessageIcon.Information, 2500)
        self.runtime.pipeline.reset_listen()
        threading.Thread(target=self._preload_speech_models, daemon=True).start()
        return self.qt.exec()

    def quit(self) -> None:
        self.timer.stop()
        self.mic.stop()
        self.hotkeys.stop()
        self.runtime.tts.stop()
        self.qt.quit()


def run(argv: list[str] | None = None) -> int:
    app = NovaApplication(argv)
    return app.start()
