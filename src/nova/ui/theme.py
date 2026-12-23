"""Dark Windows-native visual theme."""

DARK_STYLESHEET = """
QWidget {
    background-color: #101218;
    color: #e8eaef;
    font-family: "Segoe UI", "Noto Sans", sans-serif;
    font-size: 13px;
}
QMainWindow, QDialog {
    background-color: #101218;
}
QTabWidget::pane {
    border: 1px solid #2a2f3a;
    border-radius: 8px;
    background: #161922;
}
QTabBar::tab {
    background: #1b1f2a;
    color: #b7bdca;
    padding: 8px 14px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
}
QTabBar::tab:selected {
    background: #2a3142;
    color: #ffffff;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit, QPlainTextEdit {
    background: #0c0e13;
    border: 1px solid #323848;
    border-radius: 6px;
    padding: 6px 8px;
    selection-background-color: #3d7eff;
}
QPushButton {
    background: #2f6fed;
    color: white;
    border: none;
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton:hover { background: #3d7eff; }
QPushButton:disabled { background: #2a2f3a; color: #8b91a0; }
QPushButton#secondary {
    background: #242a38;
    color: #e8eaef;
}
QCheckBox, QLabel { background: transparent; }
QSlider::groove:horizontal {
    height: 6px;
    background: #2a3142;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    width: 16px;
    margin: -6px 0;
    background: #6ea8ff;
    border-radius: 8px;
}
QProgressBar {
    background: #0c0e13;
    border: 1px solid #323848;
    border-radius: 6px;
    text-align: center;
}
QProgressBar::chunk {
    background: #3d7eff;
    border-radius: 6px;
}
QGroupBox {
    border: 1px solid #2a2f3a;
    border-radius: 8px;
    margin-top: 12px;
    padding: 10px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
    color: #9db7ff;
}
QScrollArea { border: none; }
"""

OVERLAY_STYLESHEET = """
QWidget#overlayRoot {
    background: transparent;
}
QFrame#pill {
    background-color: rgba(16, 18, 24, 220);
    border: 1px solid rgba(110, 168, 255, 90);
    border-radius: 28px;
}
QLabel#stateLabel {
    color: #9db7ff;
    font-size: 12px;
    font-weight: 600;
    background: transparent;
}
QLabel#transcriptLabel, QLabel#replyLabel {
    color: #f2f4f8;
    font-size: 14px;
    background: transparent;
}
"""
