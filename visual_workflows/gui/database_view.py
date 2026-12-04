"""From a database…: structures searched in online databases (OPTIMADE,
core/databases.py), all the ticked ones at once; the one chosen saved as a
CIF in the step's folder (its first lines saying where it came from), then
imported as a file would be."""

from __future__ import annotations

import asyncio
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QSplitter,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..core.databases import (DATABASES, DatabaseError, Entry, Found, database, file_name, save, search,
                              search_filter, source_lines)
from .asyncqt import launch, settings, show_error

COLUMNS = ["Database", "ID", "Formula", "Atoms", "Space group", "Layer", "Gap (eV)", "Above hull (eV/atom)",
           "Note"]
TIPS = {"Atoms": "In the cell as the database gives it (Primitive cell, after importing, can reduce it)",
        "Space group": "Found here from the structure (spglib)",
        "Layer": "Two-dimensional: from a database of layers, or with vacuum along one axis",
        "Gap (eV)": "The database's own band gap, with its functional (DFT gaps are too small; GW opens them)",
        "Above hull (eV/atom)": "How far above the most stable phases of these elements: 0 is stable, "
                                "more than about 0.1 eV/atom unlikely to exist"}
DEFAULT = ["mc2d", "twodmatpedia", "jarvis", "mc3d", "mp"]


class _Number(QTableWidgetItem):
    """A cell sorted by its number (empty last)."""

    def __init__(self, value, decimals=None):
        text = "" if value is None else (f"{value:.{decimals}f}" if decimals is not None else str(value))
        super().__init__(text)
        self.value = value
        self.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)

    def __lt__(self, other):
        a, b = self.value, getattr(other, "value", None)
        return (a is None, a if a is not None else 0) < (b is None, b if b is not None else 0)


class DatabaseDialog(QDialog):
    """`folder`: where the structure chosen is saved (the step's)."""

    def __init__(self, parent, folder: Path, text: str = "", fetch=None):
        super().__init__(parent)
        self.setWindowTitle("Structure from a database")
        self.resize(1100, 640)
        self.folder = Path(folder)
        self.fetch = fetch                        # tests: answers recorded
        self.found: list[Found] = []
        self.entries: list[Entry] = []
        self.saved: Path | None = None
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "Searched through OPTIMADE, the interface these databases share: only what you type is sent. "
            "Computed structures were relaxed with each database's functional: their lattice constants can "
            "differ by about 1 % from what ours gives.", wordWrap=True))
        row = QHBoxLayout()
        self.query = QLineEdit(text, placeholderText="a formula (MoS2, BN) or elements apart (Mo S)")
        self.query.setToolTip("A formula finds that compound (MoS2, S2Mo and Mo2S4 alike); elements apart "
                              "find every compound of those elements and only those")
        self.query.returnPressed.connect(lambda: launch(self, self.search(), "Search"))
        self.search_button = QPushButton("Search")
        self.search_button.clicked.connect(lambda: launch(self, self.search(), "Search"))
        row.addWidget(self.query, 1)
        row.addWidget(self.search_button)
        layout.addLayout(row)

        split = QSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(QLabel("Databases"))
        self.databases = QListWidget()
        chosen = settings().value("databases/chosen", DEFAULT)
        chosen = [chosen] if isinstance(chosen, str) else list(chosen or [])
        for db in DATABASES:
            item = QListWidgetItem(db.name)
            item.setData(Qt.UserRole, db.key)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if db.key in chosen else Qt.Unchecked)
            item.setToolTip(f"{db.about}. {db.page}" + (f"; cite {db.cite}" if db.cite else ""))
            self.databases.addItem(item)
        ll.addWidget(self.databases, 1)
        self.other = QLineEdit(placeholderText="another OPTIMADE database: its URL")
        self.other.setToolTip("Any database with an OPTIMADE interface, by its base URL "
                              "(the list: providers.optimade.org)")
        ll.addWidget(self.other)
        split.addWidget(left)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.status = QLabel(wordWrap=True)
        rl.addWidget(self.status)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        for c, name in enumerate(COLUMNS):
            if name in TIPS:
                self.table.horizontalHeaderItem(c).setToolTip(TIPS[name])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(self.table.fontMetrics().height() + 8)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._selected)
        self.table.doubleClicked.connect(lambda *_: self.import_chosen())
        rl.addWidget(self.table, 1)
        self.details = QLabel(wordWrap=True, textInteractionFlags=Qt.TextSelectableByMouse)
        rl.addWidget(self.details)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        split.setSizes([240, 860])
        layout.addWidget(split, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.import_button = buttons.addButton("Import", QDialogButtonBox.AcceptRole)
        self.import_button.setToolTip("Save it in the step's folder as a CIF (saying where it came from), "
                                      "and import it")
        self.import_button.setEnabled(False)
        buttons.accepted.connect(self.import_chosen)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def chosen_databases(self):
        dbs = [database(self.databases.item(i).data(Qt.UserRole)) for i in range(self.databases.count())
               if self.databases.item(i).checkState() == Qt.Checked]
        if self.other.text().strip():
            dbs.append(database(self.other.text().strip()))
        return dbs

    async def search(self):
        text = self.query.text()
        try:
            search_filter(text)
            dbs = self.chosen_databases()
        except DatabaseError as e:
            self.status.setText(str(e))
            return
        if not dbs:
            self.status.setText("Tick a database to search.")
            return
        settings().setValue("databases/chosen", [d.key for d in dbs if not d.key.startswith("http")])
        self.status.setText(f"Searching {', '.join(d.name for d in dbs)}…")
        self.search_button.setEnabled(False)
        try:
            kw = {"fetch": self.fetch} if self.fetch else {}
            self.found = list(await asyncio.gather(*(asyncio.to_thread(search, d, text, **kw) for d in dbs)))
        finally:
            self.search_button.setEnabled(True)
        self.show_found()

    def show_found(self):
        self.entries = [e for f in self.found for e in f.entries]
        self.table.setSortingEnabled(False)
        self.table.horizontalHeader().setSortIndicator(-1, Qt.AscendingOrder)   # the databases' order
        self.table.setRowCount(0)
        for i, e in enumerate(self.entries):
            r = self.table.rowCount()
            self.table.insertRow(r)
            cells = [QTableWidgetItem(e.database.name), QTableWidgetItem(e.id), QTableWidgetItem(e.formula),
                     _Number(e.nsites), QTableWidgetItem(e.space_group),
                     QTableWidgetItem("yes" if e.layer else ""), _Number(e.gap, 2), _Number(e.hull, 3),
                     QTableWidgetItem(e.note)]
            for c, cell in enumerate(cells):
                cell.setData(Qt.UserRole, i)
                self.table.setItem(r, c, cell)
        self.table.setSortingEnabled(True)
        parts = []
        for f in self.found:
            if f.error:
                parts.append(f"{f.database.name}: {f.error}")
                continue
            text = f"{f.database.name}: {len(f.entries)}"
            if f.more:
                text += f" (and {f.more} more: be more specific)"
            elif f.more == 0:
                text += " (and more: be more specific)"
            if f.skipped:
                text += f", {len(f.skipped)} left out (disorder, no cell)"
            parts.append(text)
        self.status.setText(" · ".join(parts) or "Nothing found.")
        self.details.setText("")
        self.import_button.setEnabled(False)

    def chosen(self) -> Entry | None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        return self.entries[self.table.item(rows[0].row(), 0).data(Qt.UserRole)]

    def _selected(self):
        e = self.chosen()
        self.import_button.setEnabled(e is not None)
        if e is None:
            self.details.setText("")
            return
        self.details.setText("\n".join(source_lines(e)) + f"\nSaved as {self.folder / file_name(e)}")

    def import_chosen(self) -> Path | None:
        e = self.chosen()
        if e is None:
            return None
        try:
            self.saved = save(e, self.folder / file_name(e))
        except OSError as ex:
            show_error(self, "Structure from a database", f"Could not save it: {ex}")
            return None
        self.accept()
        return self.saved
