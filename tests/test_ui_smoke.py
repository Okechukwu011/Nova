"""Headless UI smoke tests (Qt offscreen)."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PyQt6")

from PyQt6.QtWidgets import QApplication

from nova.config import ConfigStore
from nova.secrets import SecretStore
from nova.ui.enrollment import EnrollmentWizard
from nova.ui.overlay import VoiceOverlay
from nova.ui.settings import SettingsWindow
from nova.ui.tray import NovaTray, make_icon
from nova.voiceprint.enrollment import EnrollmentSession
from nova.voiceprint.backends import NumpySpeakerBackend


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication(["nova-tests"])
    yield app


def test_settings_window_tabs_and_save(qapp, isolated_data_dir) -> None:
    store = ConfigStore(isolated_data_dir / "config.json")
    secrets = SecretStore(fallback_path=isolated_data_dir / "secrets.json")
    secrets._keyring = None
    window = SettingsWindow(store=store, secrets=secrets)
    assert window.tabs.count() == 5
    window.wake_phrase.setText("hey computer")
    window.owner_lock.setChecked(False)
    window.provider.setCurrentText("openai")
    window.openai_key.setText("sk-ui")
    saved = window.save()
    assert saved.wake_phrase == "hey computer"
    assert saved.owner_lock_enabled is False
    assert store.load().llm_provider == "openai"
    assert secrets.get("openai_api_key") == "sk-ui"
    window.close()


def test_overlay_states(qapp) -> None:
    overlay = VoiceOverlay()
    overlay.show_state("listening", transcript="", reply="")
    overlay.set_level(0.2)
    overlay.show_state("thinking", transcript="open chrome", reply="")
    overlay.show_state("speaking", transcript="open chrome", reply="Opening Chrome.")
    assert overlay.state_label.text() == "Speaking"
    overlay.fade_out()
    overlay.close()


def test_tray_status_and_icon(qapp) -> None:
    tray = NovaTray()
    tray.set_status("verifying")
    assert "Verifying" in tray.status_action.text()
    tray.set_status("paused")
    assert tray.pause_action.text().startswith("Resume")
    icon = make_icon()
    assert icon.isNull() is False
    tray.hide()


def test_enrollment_wizard_constructs(qapp, isolated_data_dir, owner_voice) -> None:
    session = EnrollmentSession(
        backend=NumpySpeakerBackend(),
        storage_dir=isolated_data_dir / "voiceprint",
        required_samples=3,
    )
    wizard = EnrollmentWizard(session=session)
    assert wizard.pageIds()
    page = wizard.record
    for i in range(3):
        page.feed_test_audio(owner_voice(seed=i))
    session.finalize()
    assert EnrollmentSession.load_profile(isolated_data_dir / "voiceprint") is not None
    wizard.close()
