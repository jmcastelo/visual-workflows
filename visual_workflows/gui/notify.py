"""A desktop notification: a job ended. Through notify-send where there is
one (Linux desktops: the freedesktop notifications, no tray icon needed),
osascript on macOS (Qt's tray messages there go through the notification
centre, which takes them only from an app bundle: a program run from Python
is not one), else a tray message (Windows); the window's taskbar entry (the
Dock's icon) asks for attention too."""

from __future__ import annotations

import shutil
import sys

from PySide6.QtCore import QProcess
from PySide6.QtWidgets import QApplication, QStyle, QSystemTrayIcon, QWidget

from ..identity import APP_NAME

_tray: QSystemTrayIcon | None = None


def command(title: str, text: str, platform: str | None = None) -> list[str] | None:
    """The command showing it on this system, if it has one: notify-send, or
    macOS's osascript (title and text passed as arguments, never inside the
    script: no quoting to get wrong)."""
    platform = platform or sys.platform
    if platform == "darwin":
        osascript = shutil.which("osascript")
        if osascript:
            return [osascript, "-e", "on run argv",
                    "-e", "display notification (item 2 of argv) with title (item 1 of argv)",
                    "-e", "end run", title, text]
        return None
    sender = shutil.which("notify-send")
    if sender:
        return [sender, "--app-name", APP_NAME, "--icon", "dialog-information", title, text]
    return None


def notify(window: QWidget | None, title: str, text: str) -> str:
    """Show it; returns how ("notify-send", "osascript", "tray", or "" when
    none is there: the taskbar's alert only)."""
    if window is not None:
        QApplication.alert(window)
    how = ""
    cmd = command(title, text)
    if cmd and QProcess.startDetached(cmd[0], cmd[1:])[0]:
        how = "osascript" if sys.platform == "darwin" else "notify-send"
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
