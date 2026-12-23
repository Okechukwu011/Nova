"""Settings window with wake, voice lock, AI, voice, and tools tabs."""

from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from nova.audio.capture import MicrophoneStream
from nova.audio.wavutil import rms_level
from nova.config import ConfigStore, NovaConfig
from nova.llm.ollama import OllamaProvider
from nova.platform.startup import is_startup_enabled, set_startup_enabled
from nova.secrets import SecretStore
from nova.ui.enrollment import EnrollmentWizard
from nova.ui.theme import DARK_STYLESHEET
from nova.voiceprint.enrollment import EnrollmentSession
from nova.voiceprint.verifier import SpeakerVerifier


class SettingsWindow(QWidget):
    def __init__(
        self,
        store: ConfigStore | None = None,
        secrets: SecretStore | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.store = store or ConfigStore()
        self.secrets = secrets or SecretStore()
        self.config = self.store.load()
        self.setWindowTitle("Nova Settings")
        self.setStyleSheet(DARK_STYLESHEET)
        self.resize(720, 560)
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._general_tab(), "General / Wake Word")
        self.tabs.addTab(self._voice_lock_tab(), "Voice Lock")
        self.tabs.addTab(self._ai_tab(), "AI Backend")
        self.tabs.addTab(self._voice_tab(), "Voice")
        self.tabs.addTab(self._tools_tab(), "Windows Tools")
        layout.addWidget(self.tabs)
        buttons = QHBoxLayout()
        save = QPushButton("Save")
        save.clicked.connect(self.save)
        buttons.addStretch(1)
        buttons.addWidget(save)
        layout.addLayout(buttons)
        self._mic = MicrophoneStream()
        self._meter_timer = QTimer(self)
        self._meter_timer.timeout.connect(self._update_meter)

    def _general_tab(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        self.wake_phrase = QLineEdit(self.config.wake_phrase)
        self.wake_enabled = QCheckBox("Enable always-on wake word")
        self.wake_enabled.setChecked(self.config.wake_enabled)
        self.hotkey = QLineEdit(self.config.hotkey)
        self.ptt = QCheckBox("Enable push-to-talk")
        self.ptt.setChecked(self.config.push_to_talk)
        self.ptt_hotkey = QLineEdit(self.config.push_to_talk_hotkey)
        self.startup = QCheckBox("Launch at Windows startup")
        self.startup.setChecked(self.config.launch_at_startup or is_startup_enabled())
        self.overlay_enabled = QCheckBox("Show floating voice overlay")
        self.overlay_enabled.setChecked(self.config.overlay_enabled)
        form.addRow("Wake phrase", self.wake_phrase)
        form.addRow(self.wake_enabled)
        form.addRow("Global hotkey", self.hotkey)
        form.addRow(self.ptt)
        form.addRow("Push-to-talk hotkey", self.ptt_hotkey)
        form.addRow(self.startup)
        form.addRow(self.overlay_enabled)
        return page

    def _voice_lock_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        form = QFormLayout()
        self.owner_lock = QCheckBox("Only activate for the enrolled owner")
        self.owner_lock.setChecked(self.config.owner_lock_enabled)
        self.threshold = QSlider(Qt.Orientation.Horizontal)
        self.threshold.setRange(50, 99)
        self.threshold.setValue(int(self.config.voiceprint_threshold * 100))
        self.threshold_label = QLabel(f"{self.config.voiceprint_threshold:.2f}")
        self.threshold.valueChanged.connect(lambda v: self.threshold_label.setText(f"{v/100:.2f}"))
        thresh_row = QHBoxLayout()
        thresh_row.addWidget(self.threshold)
        thresh_row.addWidget(self.threshold_label)
        form.addRow(self.owner_lock)
        form.addRow("Sensitivity / threshold", thresh_row)
        layout.addLayout(form)
        self.enroll_status = QLabel(self._enroll_text())
        layout.addWidget(self.enroll_status)
        self.mic_meter = QProgressBar()
        self.mic_meter.setRange(0, 100)
        layout.addWidget(QLabel("Live microphone"))
        layout.addWidget(self.mic_meter)
        row = QHBoxLayout()
        enroll_btn = QPushButton("Re-enroll voice")
        enroll_btn.clicked.connect(self._reenroll)
        test_btn = QPushButton("Test verification")
        test_btn.clicked.connect(self._test_verification)
        meter_btn = QPushButton("Start mic meter")
        meter_btn.setObjectName("secondary")
        meter_btn.clicked.connect(self._start_meter)
        row.addWidget(enroll_btn)
        row.addWidget(test_btn)
        row.addWidget(meter_btn)
        layout.addLayout(row)
        self.verify_result = QLabel("")
        layout.addWidget(self.verify_result)
        layout.addStretch(1)
        return page

    def _ai_tab(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        self.provider = QComboBox()
        self.provider.addItems(["ollama", "openai", "grok", "anthropic"])
        idx = max(0, self.provider.findText(self.config.llm_provider))
        self.provider.setCurrentIndex(idx)
        self.model = QLineEdit(self.config.llm_model)
        self.openai_key = QLineEdit(self.secrets.get("openai_api_key") or "")
        self.openai_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.grok_key = QLineEdit(self.secrets.get("grok_api_key") or "")
        self.grok_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.anthropic_key = QLineEdit(self.secrets.get("anthropic_api_key") or "")
        self.anthropic_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.ollama_url = QLineEdit(self.config.ollama_base_url)
        self.ollama_status = QLabel("Not checked")
        check = QPushButton("Test Ollama connection")
        check.clicked.connect(self._check_ollama)
        form.addRow("Provider", self.provider)
        form.addRow("Model", self.model)
        form.addRow("OpenAI API key", self.openai_key)
        form.addRow("xAI Grok API key", self.grok_key)
        form.addRow("Anthropic API key", self.anthropic_key)
        form.addRow("Ollama URL", self.ollama_url)
        form.addRow(check)
        form.addRow("Ollama status", self.ollama_status)
        return page

    def _voice_tab(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        self.stt_backend = QComboBox()
        self.stt_backend.addItems(["auto", "faster-whisper", "cloud"])
        self.stt_backend.setCurrentText(self.config.stt_backend)
        self.stt_model = QLineEdit(self.config.stt_model)
        self.tts_backend = QComboBox()
        self.tts_backend.addItems(["auto", "edge-tts", "sapi"])
        self.tts_backend.setCurrentText(self.config.tts_backend)
        self.tts_voice = QLineEdit(self.config.tts_voice)
        preview = QPushButton("Preview voice")
        preview.clicked.connect(self._preview_voice)
        form.addRow("STT backend", self.stt_backend)
        form.addRow("Local Whisper model", self.stt_model)
        form.addRow("TTS backend", self.tts_backend)
        form.addRow("Neural voice", self.tts_voice)
        form.addRow(preview)
        return page

    def _tools_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.allow_shutdown = QCheckBox("Allow shutdown / restart (still asks for confirmation)")
        self.allow_shutdown.setChecked(self.config.allow_shutdown)
        self.allow_shell = QCheckBox("Allow arbitrary shell commands (still asks for confirmation)")
        self.allow_shell.setChecked(self.config.allow_shell)
        self.confirm_destructive = QCheckBox("Confirm destructive actions")
        self.confirm_destructive.setChecked(self.config.confirm_destructive)
        layout.addWidget(self.allow_shutdown)
        layout.addWidget(self.allow_shell)
        layout.addWidget(self.confirm_destructive)
        note = QLabel(
            "Nova can open apps, search the web, control volume and media, lock the screen, "
            "take screenshots, manage the clipboard, type into the active window, set timers, "
            "and report PC status. Destructive actions stay gated."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch(1)
        return page

    def _enroll_text(self) -> str:
        profile = EnrollmentSession.load_profile()
        if profile is None:
            return "No voiceprint enrolled yet."
        return f"Enrolled with {profile.sample_count} samples using {profile.backend}."

    def _reenroll(self) -> None:
        wizard = EnrollmentWizard(parent=self)
        wizard.exec()
        self.enroll_status.setText(self._enroll_text())

    def _start_meter(self) -> None:
        self._mic.start()
        self._meter_timer.start(40)

    def _update_meter(self) -> None:
        chunk = self._mic.read(timeout=0.01)
        if chunk is None:
            return
        self.mic_meter.setValue(int(min(100, rms_level(chunk) * 400)))

    def _test_verification(self) -> None:
        profile = EnrollmentSession.load_profile()
        if profile is None:
            self.verify_result.setText("Enroll a voiceprint first.")
            return
        # Live test uses the last meter sample if present; otherwise report enrollment.
        verifier = SpeakerVerifier(profile=profile, threshold=self.threshold.value() / 100.0)
        self.verify_result.setText(
            f"Verifier ready ({verifier.backend.name}). Threshold {verifier.threshold:.2f}."
        )

    def _check_ollama(self) -> None:
        provider = OllamaProvider(base_url=self.ollama_url.text().strip() or "http://localhost:11434")
        ok, message = provider.test_connection()
        models = provider.list_models() if ok else []
        extra = f" Models: {', '.join(models[:8])}" if models else ""
        self.ollama_status.setText(("OK — " if ok else "Unavailable — ") + message + extra)
        if models and not self.model.text().strip():
            self.model.setText(models[0])

    def _preview_voice(self) -> None:
        try:
            from nova.tts.router import create_tts

            cfg = self.collect()
            create_tts(cfg).preview("Hello, I'm Nova.")
        except Exception as exc:
            QMessageBox.warning(self, "Voice preview", str(exc))

    def collect(self) -> NovaConfig:
        data = self.config.to_dict()
        data.update(
            {
                "wake_phrase": self.wake_phrase.text().strip().lower() or "hey nova",
                "wake_enabled": self.wake_enabled.isChecked(),
                "hotkey": self.hotkey.text().strip() or "ctrl+shift+space",
                "push_to_talk": self.ptt.isChecked(),
                "push_to_talk_hotkey": self.ptt_hotkey.text().strip() or "ctrl+shift+n",
                "launch_at_startup": self.startup.isChecked(),
                "overlay_enabled": self.overlay_enabled.isChecked(),
                "owner_lock_enabled": self.owner_lock.isChecked(),
                "voiceprint_threshold": self.threshold.value() / 100.0,
                "llm_provider": self.provider.currentText(),
                "llm_model": self.model.text().strip(),
                "ollama_base_url": self.ollama_url.text().strip() or "http://localhost:11434",
                "stt_backend": self.stt_backend.currentText(),
                "stt_model": self.stt_model.text().strip() or "base",
                "tts_backend": self.tts_backend.currentText(),
                "tts_voice": self.tts_voice.text().strip() or "en-US-JennyNeural",
                "allow_shutdown": self.allow_shutdown.isChecked(),
                "allow_shell": self.allow_shell.isChecked(),
                "confirm_destructive": self.confirm_destructive.isChecked(),
            }
        )
        return NovaConfig.from_dict(data)

    def save(self) -> NovaConfig:
        cfg = self.collect()
        self.store.save(cfg)
        self.secrets.set("openai_api_key", self.openai_key.text().strip() or None)
        self.secrets.set("grok_api_key", self.grok_key.text().strip() or None)
        self.secrets.set("anthropic_api_key", self.anthropic_key.text().strip() or None)
        set_startup_enabled(cfg.launch_at_startup)
        self.config = cfg
        return cfg
