"""Where the window freezes: with VWF_FREEZES set (a file to write to), a
thread watches a heartbeat the event loop beats every 100 ms. When the loop
has not beaten for FREEZE_SECONDS, the main thread's stack is written to the
file, once per freeze, with how long it lasted when it ends: what kept the
loop busy, for a report.

    VWF_FREEZES=~/freezes.txt visual-workflows
"""

from __future__ import annotations

import os
import sys
import threading
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QTimer

FREEZE_SECONDS = 0.5
BEAT_MS = 100


class FreezeRecorder:
    def __init__(self, path, threshold: float = FREEZE_SECONDS):
        self.path = Path(path).expanduser()
        self.threshold = threshold
        self.beat = time.monotonic()
        self.main = threading.main_thread().ident
        self.freezes = 0
        self._stop = threading.Event()
        self.timer = QTimer(interval=BEAT_MS)
        self.timer.timeout.connect(self._beat)
        self.timer.start()
        self.thread = threading.Thread(target=self._watch, name="freeze-recorder", daemon=True)
        self.thread.start()
        self._write(f"# Visual Workflows freezes over {threshold:g} s, from {time.strftime('%Y-%m-%d %H:%M:%S')}\n")

    def _beat(self):
        self.beat = time.monotonic()

    def _write(self, text: str):
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(text)

    def _watch(self):
        frozen_since = None
        while not self._stop.wait(BEAT_MS / 1000):
            late = time.monotonic() - self.beat
            if late > self.threshold and frozen_since is None:
                frozen_since = self.beat
                frame = sys._current_frames().get(self.main)
                stack = "".join(traceback.format_stack(frame)) if frame is not None else "(no stack)\n"
                self.freezes += 1
                self._write(f"\n## Freeze {self.freezes} at {time.strftime('%H:%M:%S')}, "
                            f"stuck for {late:.1f} s so far, in:\n{stack}")
            elif late <= self.threshold and frozen_since is not None:
                self._write(f"## It lasted {time.monotonic() - frozen_since:.1f} s\n")
                frozen_since = None

    def stop(self):
        self._stop.set()
        self.timer.stop()


def start_from_environment() -> FreezeRecorder | None:
    path = os.environ.get("VWF_FREEZES")
    return FreezeRecorder(path) if path else None


SHUTDOWN_SECONDS = 20


def _all_stacks(loop=None) -> str:
    """Every thread's stack, and the event loop's pending tasks (read from
    another thread: a best effort, for a report)."""
    import asyncio
    names = {t.ident: t.name for t in threading.enumerate()}
    parts = []
    for ident, frame in sys._current_frames().items():
        parts.append(f"## Thread {names.get(ident, ident)}\n" + "".join(traceback.format_stack(frame)))
    try:
        tasks = list(asyncio.all_tasks(loop)) if loop is not None else []
    except Exception:                                  # noqa: BLE001 - changed meanwhile: none listed
        tasks = []
    for task in tasks:
        frames = task.get_stack()
        parts.append(f"## Task {task.get_name()}: {task!r}\n"
                     + "".join(traceback.format_list(traceback.StackSummary.extract(
                         (f, f.f_lineno) for f in frames))))
    return "\n".join(parts)


def watch_shutdown(path, seconds: float = SHUTDOWN_SECONDS, loop=None) -> threading.Thread:
    """Once the window has closed, the program must end: if it has not within
    `seconds` (a connection or a task that will not finish), every thread's
    stack goes to `path`, for a report, and the process ends."""
    def watch():
        time.sleep(seconds)
        try:
            p = Path(path).expanduser()
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8") as f:
                f.write(f"# Visual Workflows still running {seconds:g} s after its window closed, "
                        f"{time.strftime('%Y-%m-%d %H:%M:%S')}: ended. Where it was:\n{_all_stacks(loop)}\n")
            print(f"Visual Workflows did not end {seconds:g} s after its window closed: ended; where it "
                  f"was stuck is in {p}", file=sys.stderr)
        finally:
            os._exit(0)
    thread = threading.Thread(target=watch, name="shutdown-watchdog", daemon=True)
    thread.start()
    return thread
