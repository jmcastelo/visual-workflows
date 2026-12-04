"""Starting the GUI: Qt's event loop runs asyncio too (qasync)."""

from __future__ import annotations

import asyncio
import sys

from PySide6.QtWidgets import QApplication

from ..identity import APP_NAME, ORG_NAME, SETTINGS_NAME


CLOSE_SECONDS = 15.0


def _shutdown_report() -> str:
    """Where a stuck shutdown is written: the program's cache folder."""
    from PySide6.QtCore import QStandardPaths
    folder = QStandardPaths.writableLocation(QStandardPaths.CacheLocation) or "~/.cache/visual-workflows"
    return f"{folder}/shutdown.txt"


def _record_crashes():
    """Python's traceback at a crash (a segmentation fault in Qt or PySide),
    appended to crashes.txt in the program's cache folder: the core dump
    alone does not say which Python line was running. The file stays open."""
    import faulthandler
    import time
    from pathlib import Path

    from PySide6.QtCore import QStandardPaths
    folder = Path(QStandardPaths.writableLocation(QStandardPaths.CacheLocation)
                  or Path.home() / ".cache" / "visual-workflows")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "crashes.txt"
        big = path.exists() and path.stat().st_size > 1_000_000         # a line per start: kept small
        f = open(path, "w" if big else "a", encoding="utf-8")            # noqa: SIM115 - kept open
        f.write(f"\n--- started {time.strftime('%Y-%m-%d %H:%M:%S')} (pid {__import__('os').getpid()})\n")
        f.flush()
        faulthandler.enable(f, all_threads=True)
        return f
    except OSError:
        return None


async def _cancel_pending(seconds: float = 3.0):
    """The tasks launched from the window (asyncqt.launch), cancelled."""
    from .asyncqt import _tasks
    pending = [t for t in list(_tasks) if not t.done()]
    for task in pending:
        task.cancel()
    if pending:
        await asyncio.wait(pending, timeout=seconds)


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
    crashes = _record_crashes()                   # noqa: F841 - its file kept open
    from .tooltips import install
    install(app)                                  # long tooltips over several lines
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
        # The window is closed: the program must end. Whatever still runs
        # (a refresh, a log followed, a download) is cancelled, the
        # connections closed (each given seconds, then dropped), and should
        # anything still hold the program, a watchdog ends it and writes where
        from .freezes import watch_shutdown
        watch_shutdown(_shutdown_report(), loop=loop)
        loop.run_until_complete(_cancel_pending())
        try:
            loop.run_until_complete(asyncio.wait_for(window.close_sessions(), CLOSE_SECONDS))
        except asyncio.TimeoutError:
            print("The connections did not close in time: left to end with the program.", file=sys.stderr)
    if recorder is not None:
        recorder.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
