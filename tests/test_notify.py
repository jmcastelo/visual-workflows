"""The desktop notification's command on each system (gui/notify.py); on
macOS osascript must run as built, so it is run here when there is one."""

import shutil
import subprocess

import pytest

pytest.importorskip("PySide6")

from visual_workflows.gui.notify import command  # noqa: E402

TITLE, TEXT = 'k6-04-gw: "completed"', "ran 4 min \\ 11 s\nSi"


def test_linux(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}" if name == "notify-send" else None)
    assert command(TITLE, TEXT, "linux") == ["/usr/bin/notify-send", "--app-name", "Visual Workflows",
                                            "--icon", "dialog-information", TITLE, TEXT]
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert command(TITLE, TEXT, "linux") is None                   # the tray then
    assert command(TITLE, TEXT, "win32") is None


def test_macos(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}" if name == "osascript" else None)
    cmd = command(TITLE, TEXT, "darwin")
    assert cmd[0] == "/usr/bin/osascript" and cmd[-2:] == [TITLE, TEXT]   # arguments, not in the script
    assert not any(TITLE in part for part in cmd[1:-2])


@pytest.mark.skipif(shutil.which("osascript") is None, reason="macOS only")
def test_macos_script_runs():
    cmd = command(TITLE, TEXT, "darwin")
    assert subprocess.run(cmd, capture_output=True, timeout=30).returncode == 0
