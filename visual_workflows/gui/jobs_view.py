"""The user's Slurm jobs on the selected cluster, and its nodes as they are
now (which are free, partly used, full or out of service; the user's jobs
on them), for choosing where to run next."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout, QHeaderView,
                               QLabel, QPushButton, QSplitter, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from ..core.jobspec import node_names
from ..core.monitor import DEFAULT_INTERVAL
from ..core.nodes import nodes_table, partitions, summary
from .asyncqt import confirm, launch, ongoing
from .table_view import TablePage

ALL = "All partitions"

COLUMNS = ["Job", "Name", "Partition", "State", "Reason", "Nodes", "CPUs", "Started", "Result"]


def when(t) -> str:
    if t is None:
        return ""
    if t.tzinfo is not None:
        t = t.astimezone()
    return t.strftime("%Y-%m-%d %H:%M")


def result_text(exit_code, signal) -> str:
    if exit_code is not None:
        return f"exit {exit_code}"
    return f"signal {signal}" if signal is not None else ""


class JobsView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.session = None
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(lambda: launch(self, self.refresh(), "Jobs"))
        self.cancel_button = QPushButton("Cancel selected")
        self.cancel_button.clicked.connect(lambda: launch(self, self.cancel_selected(), "Cancel"))
        self.auto = QCheckBox(f"Every {DEFAULT_INTERVAL:.0f} s")
        self.auto.toggled.connect(self._auto)
        self.status = QLabel()
        for w in (self.refresh_button, self.cancel_button, self.auto):
            bar.addWidget(w)
        bar.addStretch()
        bar.addWidget(self.status)
        layout.addLayout(bar)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.table)
        nodes = QWidget()
        nl = QVBoxLayout(nodes)
        nl.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.addWidget(QLabel("<b>Nodes</b> of"))
        self.partition = QComboBox()
        self.partition.addItem(ALL)
        self.partition.setToolTip("The nodes of one partition, or all of them")
        self.partition.currentTextChanged.connect(lambda *_: self._show_nodes())
        row.addWidget(self.partition)
        self.nodes_label = QLabel(wordWrap=True)
        self.nodes_label.setToolTip("Free: no job on it; partly used: some CPUs free; out of service: "
                                    "drained, down…, taking no jobs. As Slurm saw them at the last Refresh.")
        row.addWidget(self.nodes_label, 1)
        nl.addLayout(row)
        self.nodes_page = TablePage(nodes_table([]))
        nl.addWidget(self.nodes_page, 1)
        split.addWidget(nodes)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        layout.addWidget(split, 1)
        self.nodes, self.jobs = [], []
        self.timer = QTimer(self, interval=int(DEFAULT_INTERVAL * 1000))
        self.timer.timeout.connect(lambda: launch(self, self.refresh(), "Jobs"))
        self.set_session(None)

    def set_session(self, session):
        if self.session is not None:
            try:
                self.session.stateChanged.disconnect(self._connection_changed)
            except (RuntimeError, TypeError):
                pass
        self.session = session
        self.table.setRowCount(0)
        self.nodes, self.jobs = [], []
        self._show_nodes()
        self.status.setText("" if session else "No cluster selected")
        self.setEnabled(session is not None)
        if session is not None:
            session.stateChanged.connect(self._connection_changed)
            self._connection_changed()

    def _connection_changed(self, *_):
        """Listed as soon as the cluster is connected and the tab is in view
        (never connecting by itself)."""
        if self.isVisible() and self.session is not None and self.session.connected:
            launch(self, self.refresh(), "Jobs")
        elif self.session is not None and not self.session.connected:
            self.status.setText("Not connected: Connect, then the jobs are listed")

    def showEvent(self, event):
        super().showEvent(event)
        self._connection_changed()

    def _auto(self, on: bool):
        if on:
            self.timer.start()
            launch(self, self.refresh(), "Jobs")
        else:
            self.timer.stop()

    async def refresh(self):
        if self.session is None:
            return
        _, slurm = await self.session.ready()
        jobs = await slurm.jobs()
        self.table.setRowCount(0)
        for j in sorted(jobs.values(), key=lambda j: [int(x) for x in j.id.split("_")]):
            r = self.table.rowCount()
            self.table.insertRow(r)
            values = [j.id, j.name, j.partition, j.state.value, j.reason, j.nodes,
                      j.num_cpus if j.num_cpus is not None else "", when(j.start_time),
                      result_text(j.exit_code, j.signal)]
            for c, v in enumerate(values):
                self.table.setItem(r, c, QTableWidgetItem(str(v)))
        self.status.setText(f"{len(jobs)} job{'' if len(jobs) == 1 else 's'} · {datetime.now():%H:%M:%S}")
        self.jobs = list(jobs.values())
        try:
            self.nodes = await slurm.nodes()
        except Exception as e:                       # noqa: BLE001 - the jobs are listed all the same
            self.nodes = []
            self._show_nodes(f"The nodes could not be listed: {e}")
            return
        self._show_nodes()

    def _show_nodes(self, message: str = ""):
        """The nodes of the partition chosen, from the last refresh."""
        names = partitions(self.nodes)
        chosen = self.partition.currentText()
        if [self.partition.itemText(i) for i in range(1, self.partition.count())] != names:
            self.partition.blockSignals(True)
            self.partition.clear()
            self.partition.addItems([ALL] + names)
            self.partition.setCurrentText(chosen if chosen in names else ALL)
            self.partition.blockSignals(False)
        chosen = None if self.partition.currentText() == ALL else self.partition.currentText()
        profile = self.session.profile if self.session is not None else None
        own = (node_names(profile.node_scratch_nodes) if profile is not None and profile.node_scratch
               and profile.node_scratch_nodes else [])
        self.nodes_page.set_table(nodes_table(self.nodes, self.jobs, chosen, own))
        if message or not self.nodes:
            self.nodes_label.setText(message or ("Refresh lists them" if self.session is not None else ""))
            return
        shown = [chosen] if chosen else names
        self.nodes_label.setText("\n".join(summary(self.nodes, p) for p in shown))

    def selected_ids(self) -> list[str]:
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return [self.table.item(r, 0).text() for r in rows]

    async def cancel_selected(self):
        ids = self.selected_ids()
        if not ids:
            raise ValueError("Select the jobs to cancel first.")
        if not await confirm(self, "Cancel jobs", f"Cancel job(s) {', '.join(ids)}?"):
            return
        _, slurm = await self.session.ready()
        with ongoing("finish", f"Cancelling job(s) {', '.join(ids)}"):
            await slurm.cancel(ids)
        await self.refresh()
