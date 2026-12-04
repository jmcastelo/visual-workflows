"""A desktop notification: a job ended. Through notify-send where there is
one (Linux desktops: the freedesktop notifications, no tray icon needed),
else a tray message; the window's taskbar entry asks for attention too."""

from __future__ import annotations

import shutil

from PySide6.QtCore import QProcess
from PySide6.QtWidgets import QApplication, QStyle, QSystemTrayIcon, QWidget

from ..identity import APP_NAME

_tray: QSystemTrayIcon | None = None


def notify(window: QWidget | None, title: str, text: str) -> str:
    """Show it; returns how ("notify-send", "tray", or "" when neither is
    there: the taskbar's alert only)."""
    if window is not None:
        QApplication.alert(window)
    how = ""
    sender = shutil.which("notify-send")
    if sender:
        if QProcess.startDetached(sender, ["--app-name", APP_NAME, "--icon", "dialog-information",
                                           title, text])[0]:
            how = "notify-send"
    if not how and QSystemTrayIcon.isSystemTrayAvailable() and QSystemTrayIcon.supportsMessages():
        global _tray
        if _tray is None:
            icon = window.windowIcon() if window is not None else None
            if icon is None or icon.isNull():
                icon = QApplication.style().standardIcon(QStyle.SP_ComputerIcon)
            _tray = QSystemTrayIcon(icon)
            _tray.setToolTip(APP_NAME)
            if window is not None:
                _tray.activated.connect(lambda *_: (window.showNormal(), window.raise_(),
                                                    window.activateWindow()))
        _tray.show()
        _tray.showMessage(title, text, QSystemTrayIcon.Information, 10_000)
        how = "tray"
    return how
