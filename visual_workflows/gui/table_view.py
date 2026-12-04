"""A results table (core/tables.py) in a window: sortable by any column
(numbers as numbers), Ctrl+C copying the selection as tab-separated text
(a spreadsheet pastes it into cells), and Save CSV… writing it whole."""

from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt
from PySide6.QtGui import QFontDatabase, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QFileDialog, QHBoxLayout, QLabel,
                               QPushButton, QTableView, QVBoxLayout, QWidget)

from ..core.tables import Table, tsv
from .asyncqt import show_error
from .theme import colour

SORT_ROLE = Qt.UserRole + 1


class TableModel(QAbstractTableModel):
    def __init__(self, table: Table, parent=None):
        super().__init__(parent)
        self.table = table
        self.widget = parent

    def set_table(self, table: Table):
        self.beginResetModel()
        self.table = table
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.table.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.table.columns)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        value = self.table.rows[index.row()][index.column()]
        if role == Qt.DisplayRole:
            return self.table.text(index.row(), index.column())
        if role == SORT_ROLE:
            # numbers before texts, empty cells last
            if value is None:
                return (2, 0.0, "")
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                return (0, float(value), "")
            return (1, 0.0, str(value).casefold())
        if role == Qt.TextAlignmentRole:
            numeric = isinstance(value, (int, float)) and not isinstance(value, bool)
            return int((Qt.AlignRight if numeric else Qt.AlignLeft) | Qt.AlignVCenter)
        if role == Qt.ForegroundRole and self.table.columns[index.column()].toned:
            tones = self.table.tones
            tone = tones[index.row()] if index.row() < len(tones) else None
            return colour(tone, self.widget) if tone else None
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal:
            column = self.table.columns[section]
            if role == Qt.DisplayRole:
                return column.title
            if role == Qt.ToolTipRole and column.tip:
                return column.tip
        elif role == Qt.DisplayRole:
            return str(section + 1)
        return None


class _Sorter(QSortFilterProxyModel):
    def lessThan(self, left, right):
        return left.data(SORT_ROLE) < right.data(SORT_ROLE)


class TablePage(QWidget):
    """A table with its note above, and Copy and Save CSV… below."""

    def __init__(self, table: Table, parent=None):
        super().__init__(parent)
        self.table = table
        layout = QVBoxLayout(self)
        if table.note:
            layout.addWidget(QLabel(table.note, wordWrap=True))
        self.model = TableModel(table, self)
        self.sorter = _Sorter(self)
        self.sorter.setSourceModel(self.model)
        self.view = QTableView()
        self.view.setModel(self.sorter)
        self.view.setSortingEnabled(True)
        self.view.sortByColumn(-1, Qt.AscendingOrder)          # the rows as built, until a header is clicked
        self.view.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.view.setAlternatingRowColors(True)
        self.view.verticalHeader().setVisible(False)
        self.view.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.view.verticalHeader().setDefaultSectionSize(self.view.fontMetrics().height() + 6)
        self.view.resizeColumnsToContents()
        self.view.installEventFilter(self)
        layout.addWidget(self.view, 1)
        row = QHBoxLayout()
        self.count = QLabel()
        row.addWidget(self.count, 1)
        self._count()
        copy = QPushButton("Copy")
        copy.setToolTip("The selected cells (or the whole table), with the titles, for a spreadsheet")
        copy.clicked.connect(self.copy)
        row.addWidget(copy)
        save = QPushButton("Save CSV…")
        save.setToolTip("The whole table as a CSV file, the numbers in full")
        save.clicked.connect(lambda: self.save_csv())
        row.addWidget(save)
        layout.addLayout(row)

    def _count(self):
        n = len(self.table.rows)
        self.count.setText(f"{n} row{'' if n == 1 else 's'} · click a header to sort · Ctrl+C copies the "
                           "selection (all of it when nothing is selected)")

    def set_table(self, table: Table):
        """Another table of the same kind in its place (refreshed): the sorting
        and the columns' widths kept; widths fitted again when the columns change."""
        fit = [c.title for c in table.columns] != [c.title for c in self.table.columns] or not self.table.rows
        self.table = table
        self.model.set_table(table)
        if fit:
            self.view.resizeColumnsToContents()
        self._count()

    def eventFilter(self, obj, event):
        if obj is self.view and event.type() == event.Type.KeyPress and event.matches(QKeySequence.Copy):
            self.copy()
            return True
        return super().eventFilter(obj, event)

    def copied(self) -> str:
        """The selection as the view shows it (sorted), else the whole table."""
        chosen = self.view.selectionModel().selectedIndexes()
        if chosen:
            view_rows = sorted({i.row() for i in chosen})
            cols = sorted({i.column() for i in chosen})
        else:
            view_rows = list(range(self.sorter.rowCount()))
            cols = list(range(len(self.table.columns)))
        rows = [self.sorter.mapToSource(self.sorter.index(r, 0)).row() for r in view_rows]
        return tsv(self.table, rows, cols)

    def copy(self):
        QApplication.clipboard().setText(self.copied())

    def save_csv(self, path: str | None = None) -> str | None:
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, f"Save {self.table.name}",
                                                  self.table.name.lower().replace(" ", "-") + ".csv",
                                                  "CSV (*.csv)")
        if not path:
            return None
        try:
            self.table.write_csv(path)
        except OSError as e:
            show_error(self, "Save CSV", f"Could not write {path}: {e}")
            return None
        return path
