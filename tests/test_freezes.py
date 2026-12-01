"""The freeze recorder: a blocked event loop is written down, with its stack."""

import time

from PySide6.QtWidgets import QApplication

from visual_workflows.gui.freezes import FreezeRecorder


def busy_for(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        pass


def test_a_freeze_is_recorded_with_where_it_was(tmp_path):
    app = QApplication.instance() or QApplication([])
    log = tmp_path / "freezes.txt"
    r = FreezeRecorder(log, threshold=0.3)
    try:
        end = time.monotonic() + 0.4
        while time.monotonic() < end:            # a responsive loop: no freeze
            app.processEvents()
            time.sleep(0.02)
        assert r.freezes == 0
        busy_for(0.8)                             # the loop blocked here
        end = time.monotonic() + 0.4
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.02)
    finally:
        r.stop()
    text = log.read_text()
    assert r.freezes == 1 and "## Freeze 1" in text and "busy_for" in text and "It lasted" in text
