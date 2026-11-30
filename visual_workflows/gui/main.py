"""Starting the GUI: Qt's event loop runs asyncio too (qasync)."""

from __future__ import annotations

import asyncio
import sys

from PySide6.QtWidgets import QApplication

from ..identity import APP_NAME, ORG_NAME, SETTINGS_NAME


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
    closed = asyncio.Event()
    window.closed.connect(closed.set)
    app.aboutToQuit.connect(closed.set)      # other ways out (the desktop session ending)
    with loop:
        loop.run_until_complete(closed.wait())
        loop.run_until_complete(window.close_sessions())
    return 0


if __name__ == "__main__":
    sys.exit(main())
