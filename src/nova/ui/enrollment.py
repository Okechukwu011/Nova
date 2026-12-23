"""First-run voice enrollment wizard with a live mic meter."""

from __future__ import annotations

import numpy as np
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWizard,
    QWizardPage,
)

from nova.audio.capture import MicrophoneStream
from nova.audio.wavutil import rms_level
from nova.ui.theme import DARK_STYLESHEET
from nova.voiceprint.enrollment import CALIBRATION_PHRASES, EnrollmentSession


class EnrollmentWizard(QWizard):
    def __init__(self, session: EnrollmentSession | None = None, parent=None) -> None:  # noqa: ANN001
        super().__init__(parent)
        self.setWindowTitle("Nova Voice Enrollment")
        self.setStyleSheet(DARK_STYLESHEET)
        self.session = session or EnrollmentSession()
        self.resize(560, 380)
        self.intro = IntroPage()
        self.record = RecordPage(self.session)
        self.done = DonePage()
        self.addPage(self.intro)
        self.addPage(self.record)
        self.addPage(self.done)
        self.setWizardStyle(QWizard.WizardStyle.ModernStyle)

    def profile_ready(self) -> bool:
        return self.record.completed


class IntroPage(QWizardPage):
    def __init__(self) -> None:
        super().__init__()
        self.setTitle("Teach Nova your voice")
        layout = QVBoxLayout(self)
        label = QLabel(
            "Nova starts at the owner's voice. Speak “Hey Nova” and a few short "
            "calibration phrases 3–5 times. Audio stays on this PC."
        )
        label.setWordWrap(True)
        layout.addWidget(label)
        layout.addStretch(1)


class RecordPage(QWizardPage):
    def __init__(self, session: EnrollmentSession) -> None:
        super().__init__()
        self.session = session
        self.completed = False
        self.setTitle("Record your voiceprint")
        layout = QVBoxLayout(self)
        self.prompt = QLabel()
        self.prompt.setWordWrap(True)
        self.prompt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status = QLabel("Click Record, then speak the phrase.")
        self.meter = QProgressBar()
        self.meter.setRange(0, 100)
        self.record_btn = QPushButton("Record")
        self.record_btn.clicked.connect(self._toggle_record)
        layout.addWidget(self.prompt)
        layout.addWidget(self.meter)
        layout.addWidget(self.status)
        layout.addWidget(self.record_btn)
        layout.addStretch(1)
        self.mic = MicrophoneStream()
        self._chunks: list[np.ndarray] = []
        self._recording = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._refresh_prompt()

    def initializePage(self) -> None:  # noqa: N802
        self._refresh_prompt()

    def isComplete(self) -> bool:  # noqa: N802
        return self.completed

    def _refresh_prompt(self) -> None:
        remaining = self.session.remaining
        self.prompt.setText(
            f"Say: “{self.session.prompt}”\n"
            f"Sample {len(self.session.samples) + 1} of {self.session.required_samples} "
            f"({remaining} remaining)"
        )

    def _toggle_record(self) -> None:
        if self._recording:
            self._finish_sample()
            return
        self._chunks = []
        self._recording = True
        self.record_btn.setText("Stop")
        self.status.setText("Listening… speak now.")
        self.mic.start()
        self._timer.start(30)

    def _poll(self) -> None:
        chunk = self.mic.read(timeout=0.01)
        if chunk is None:
            return
        self._chunks.append(chunk)
        self.meter.setValue(int(min(100, rms_level(chunk) * 400)))

    def _finish_sample(self) -> None:
        self._timer.stop()
        self.mic.stop()
        self._recording = False
        self.record_btn.setText("Record")
        if not self._chunks:
            self.status.setText("No audio captured. Check your microphone.")
            return
        audio = np.concatenate(self._chunks)
        try:
            info = self.session.add_sample(audio, phrase=self.session.prompt)
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        if info["complete"]:
            self.session.finalize()
            self.completed = True
            self.status.setText("Voiceprint saved.")
            self.completeChanged.emit()
        else:
            consistency = info.get("consistency")
            extra = f" Consistency {consistency:.2f}." if consistency is not None else ""
            self.status.setText(f"Saved sample {info['index']}.{extra}")
            self._refresh_prompt()

    def feed_test_audio(self, audio: np.ndarray) -> dict:
        """Headless helper used by UI smoke tests."""
        return self.session.add_sample(audio, phrase=self.session.prompt)


class DonePage(QWizardPage):
    def __init__(self) -> None:
        super().__init__()
        self.setTitle("You're enrolled")
        layout = QVBoxLayout(self)
        label = QLabel("Nova will now wake only for your voice when Owner Lock is on.")
        label.setWordWrap(True)
        layout.addWidget(label)
        phrases = QLabel("Calibration phrases:\n- " + "\n- ".join(CALIBRATION_PHRASES[:4]))
        layout.addWidget(phrases)
        layout.addStretch(1)
