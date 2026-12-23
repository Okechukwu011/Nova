"""System tray icon and menu."""

from __future__ import annotations

from PyQt6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon, QWidget

from nova.platform.startup import is_startup_enabled, set_startup_enabled


def make_icon(color: str = "#3d7eff") -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(color))
    painter.setPen(QColor("#dbe7ff"))
    painter.drawEllipse(6, 6, 52, 52)
    painter.end()
    return QIcon(pix)


STATUS_COLORS = {
    "listening": "#3d7eff",
    "verifying": "#c084fc",
    "capturing": "#38bdf8",
    "thinking": "#fbbf24",
    "speaking": "#34d399",
    "paused": "#94a3b8",
    "rejected": "#f87171",
}


class NovaTray(QSystemTrayIcon):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(make_icon(), parent)
        self.setToolTip("Nova — Listening")
        menu = QMenu(parent)
        self.status_action = QAction("Status: Listening", menu)
        self.status_action.setEnabled(False)
        self.pause_action = QAction("Pause listening", menu)
        self.settings_action = QAction("Settings", menu)
        self.enroll_action = QAction("Voice enrollment", menu)
        self.startup_action = QAction("Launch at Windows startup", menu)
        self.startup_action.setCheckable(True)
        self.startup_action.setChecked(is_startup_enabled())
        self.quit_action = QAction("Quit Nova", menu)
        menu.addAction(self.status_action)
        menu.addSeparator()
        menu.addAction(self.pause_action)
        menu.addAction(self.settings_action)
        menu.addAction(self.enroll_action)
        menu.addAction(self.startup_action)
        menu.addSeparator()
        menu.addAction(self.quit_action)
        self.setContextMenu(menu)
        self.startup_action.toggled.connect(set_startup_enabled)

    def set_status(self, state: str) -> None:
        label = state.replace("_", " ").title()
        self.status_action.setText(f"Status: {label}")
        self.setToolTip(f"Nova — {label}")
        self.setIcon(make_icon(STATUS_COLORS.get(state, "#3d7eff")))
        if state == "paused":
            self.pause_action.setText("Resume listening")
        else:
            self.pause_action.setText("Pause listening")
