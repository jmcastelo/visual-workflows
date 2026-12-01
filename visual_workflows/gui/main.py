"""Starting the GUI: Qt's event loop runs asyncio too (qasync)."""

from __future__ import annotations

import asyncio
import sys

from PySide6.QtWidgets import QApplication

from ..identity import APP_NAME, ORG_NAME, SETTINGS_NAME


def _warm_imports():
    import importlib
    try:
        importlib.import_module("yambopy.bz.brillouin")
    except Exception:                       # noqa: BLE001 - imported when needed, then
        pass


def main() -> int:
    import qasync

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(SETTINGS_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationDisplayName(APP_NAME)
    loop = qasync.QEventLoop(app)
    asyncio.set_event_loop(loop)
    from .main_window import MainWindow
    # The program ends when its window closes, not when Qt quits by itself:
    # quitting stops Qt's loop, and asyncio's inside it, at once, before what
    # waits on that loop can run (a race: "Event loop stopped before Future
    # completed"). So the window says when it has closed, and the connections
    # are closed while the loop still runs.
    app.setQuitOnLastWindowClosed(False)
    window = MainWindow()
    window.show()
    # YamboPy takes seconds to import, the first time a window names k-points
    # (Results, Bands): imported meanwhile, off the window's thread
    import threading
    threading.Thread(target=_warm_imports, name="imports", daemon=True).start()
    from .freezes import start_from_environment
    recorder = start_from_environment()          # VWF_FREEZES=FILE: where the window froze
    closed = asyncio.Event()
    window.closed.connect(closed.set)
    app.aboutToQuit.connect(closed.set)      # other ways out (the desktop session ending)
    with loop:
        loop.run_until_complete(closed.wait())
        loop.run_until_complete(window.close_sessions())
    if recorder is not None:
        recorder.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
