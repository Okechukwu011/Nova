"""Frameless always-on-top voice overlay with a reactive orb."""

from __future__ import annotations

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer, pyqtProperty
from PyQt6.QtGui import QColor, QPainter, QRadialGradient
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from nova.ui.theme import OVERLAY_STYLESHEET


class OrbWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(56, 56)
        self._level = 0.15
        self._pulse = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)

    def set_level(self, level: float) -> None:
        self._level = max(0.05, min(1.0, float(level) * 8.0))
        self.update()

    def _tick(self) -> None:
        self._pulse = (self._pulse + 0.08) % 6.2832
        self.update()

    def paintEvent(self, event) -> None:  # noqa: ANN001, N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2, self.height() / 2
        radius = 16 + 10 * self._level
        gradient = QRadialGradient(cx, cy, radius + 8)
        gradient.setColorAt(0.0, QColor(180, 220, 255, 240))
        gradient.setColorAt(0.45, QColor(80, 140, 255, 220))
        gradient.setColorAt(1.0, QColor(40, 70, 180, 20))
        painter.setBrush(gradient)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(int(cx - radius), int(cy - radius), int(radius * 2), int(radius * 2))


class VoiceOverlay(QWidget):
    def __init__(self) -> None:
        super().__init__(None)
        self.setObjectName("overlayRoot")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setStyleSheet(OVERLAY_STYLESHEET)
        self._opacity = 0.0

        self.pill = QFrame(self)
        self.pill.setObjectName("pill")
        layout = QHBoxLayout(self.pill)
        layout.setContentsMargins(16, 10, 18, 10)
        self.orb = OrbWidget(self.pill)
        text_col = QVBoxLayout()
        self.state_label = QLabel("Listening")
        self.state_label.setObjectName("stateLabel")
        self.transcript_label = QLabel("")
        self.transcript_label.setObjectName("transcriptLabel")
        self.transcript_label.setWordWrap(True)
        self.reply_label = QLabel("")
        self.reply_label.setObjectName("replyLabel")
        self.reply_label.setWordWrap(True)
        text_col.addWidget(self.state_label)
        text_col.addWidget(self.transcript_label)
        text_col.addWidget(self.reply_label)
        layout.addWidget(self.orb)
        layout.addLayout(text_col, 1)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self.pill)
        self.resize(520, 110)
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(220)
        self._fade.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.fade_out)

    def _get_opacity(self) -> float:
        return self.windowOpacity()

    def _set_opacity(self, value: float) -> None:
        self.setWindowOpacity(value)

    windowOpacityProp = pyqtProperty(float, fget=_get_opacity, fset=_set_opacity)

    def place_bottom_center(self) -> None:
        screen = self.screen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        x = geo.x() + (geo.width() - self.width()) // 2
        y = geo.y() + geo.height() - self.height() - 48
        self.move(x, y)

    def show_state(self, state: str, transcript: str = "", reply: str = "") -> None:
        labels = {
            "listening": "Listening",
            "verifying": "Verifying",
            "capturing": "Listening",
            "thinking": "Thinking",
            "speaking": "Speaking",
            "paused": "Paused",
            "rejected": "Voice not recognized",
        }
        self.state_label.setText(labels.get(state, state.title()))
        self.transcript_label.setText(transcript)
        self.reply_label.setText(reply)
        self.place_bottom_center()
        self.fade_in()
        if state in {"listening", "paused"}:
            self._hide_timer.start(3500)
        else:
            self._hide_timer.stop()

    def set_level(self, level: float) -> None:
        self.orb.set_level(level)

    def fade_in(self) -> None:
        self._fade.stop()
        self.setWindowOpacity(0.0)
        self.show()
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.start()

    def fade_out(self) -> None:
        self._fade.stop()
        self._fade.setStartValue(self.windowOpacity())
        self._fade.setEndValue(0.0)
        self._fade.finished.connect(self._maybe_hide)
        self._fade.start()

    def _maybe_hide(self) -> None:
        try:
            self._fade.finished.disconnect(self._maybe_hide)
        except TypeError:
            pass
        if self.windowOpacity() <= 0.05:
            self.hide()
