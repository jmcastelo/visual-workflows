"""The program ends when its window closes: a connection that will not
close is dropped, tasks still running are cancelled, and a watchdog ends a
process that is still held, writing where it was."""

import asyncio
import subprocess
import sys
import textwrap
import time

from visual_workflows.core import ssh
from visual_workflows.core.ssh import ConnectionSettings, SSHTransport


class NeverClosing:
    """A connection whose server never confirms the close."""

    def __init__(self):
        self.aborted = False

    def close(self):
        pass

    async def wait_closed(self):
        await asyncio.sleep(3600)

    def abort(self):
        self.aborted = True


def test_a_connection_that_will_not_close_is_dropped(monkeypatch):
    monkeypatch.setattr(ssh, "CLOSE_TIMEOUT", 0.2)
    t = SSHTransport(ConnectionSettings(host="lynx"))
    conn = NeverClosing()
    t._conn = conn
    start = time.monotonic()
    asyncio.run(t.close())
    assert conn.aborted and time.monotonic() - start < 2 and t._conn is None


def test_tasks_still_running_are_cancelled():
    from visual_workflows.gui import asyncqt
    from visual_workflows.gui.main import _cancel_pending

    async def scenario():
        task = asyncqt.launch(None, asyncio.sleep(3600), "a refresh")
        await asyncio.sleep(0)
        await _cancel_pending(1.0)
        return task
    task = asyncio.run(scenario())
    assert task.cancelled() or task.done()


def test_the_watchdog_ends_a_stuck_process_and_says_where(tmp_path):
    report = tmp_path / "shutdown.txt"
    script = textwrap.dedent(f"""
        import time
        from visual_workflows.gui.freezes import watch_shutdown
        watch_shutdown({str(report)!r}, seconds=0.5)
        def stuck_here():
            time.sleep(30)
        stuck_here()
    """)
    start = time.monotonic()
    r = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=20)
    assert time.monotonic() - start < 10 and r.returncode == 0
    text = report.read_text()
    assert "still running 0.5 s after its window closed" in text and "stuck_here" in text
    assert "did not end" in r.stderr
