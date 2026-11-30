"""The absorption spectra of several BSE steps on one plot (core/spectra.py):
to see a spectrum change with the k-grid, the scissor, a cutoff.

Ticked steps are drawn, each in its own colour while it stays ticked (a
step ticked later takes the first free one: the others keep theirs). One
axis: yambo's Im ε when every ticked spectrum could be fitted to its ε₂
file, else each relative to its highest point. A table below gives each
one's lowest bright exciton, its binding and its two strongest peaks."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPalette, QPixmap
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
                               QHBoxLayout, QHeaderView, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from ..core.results import BROADENING_EV
from ..core.spectra import Spectrum, SpectrumError, bse_steps, energy_grid, step_spectrum, summary, write_csv
from .bands_view import _style, save_scene
from .theme import SERIES, colour

ABSOLUTE, RELATIVE = "absolute", "relative"


def _swatch(c: QColor) -> QIcon:
    pixmap = QPixmap(14, 14)
    pixmap.fill(c)
    return QIcon(pixmap)


class SpectraDialog(QDialog):
    def __init__(self, project, chosen: list[str] | None = None, parent=None):
        super().__init__(parent, windowTitle=f"Spectra · {project.name}")
        self.resize(1100, 720)
        self.project = project
        self.spectra: dict[str, Spectrum] = {}
        errors = []
        for step in bse_steps(project):
            try:
                self.spectra[step.id] = step_spectrum(project, step)
            except (SpectrumError, OSError) as e:
                errors.append(str(e))
        self.slots: dict[str, int] = {}              # step → its colour, while ticked

        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Broadening"))
        self.broadening = QDoubleSpinBox(suffix=" eV", decimals=3, minimum=0.005, maximum=1.0,
                                         singleStep=0.01, value=BROADENING_EV)
        self.broadening.setToolTip("Each exciton's half-width (yambo's BDmRange: 0.1 eV by default)")
        self.broadening.valueChanged.connect(lambda _: self.redraw())
        top.addWidget(self.broadening)
        top.addSpacing(16)
        top.addWidget(QLabel("Scale"))
        self.scale = QComboBox()
        self.scale.addItem("yambo's Im ε", ABSOLUTE)
        self.scale.addItem("each to its highest point", RELATIVE)
        self.scale.setToolTip("Im ε compares heights between grids; relative compares shapes")
        self.scale.currentIndexChanged.connect(lambda _: self.redraw())
        top.addWidget(self.scale)
        top.addStretch(1)
        layout.addLayout(top)

        split = QSplitter(Qt.Horizontal)
        self.list = QListWidget()
        self.list.setToolTip("The BSE steps with downloaded results: tick those to draw (up to "
                             f"{SERIES})")
        split.addWidget(self.list)
        right = QWidget()
        r = QVBoxLayout(right)
        r.setContentsMargins(0, 0, 0, 0)
        self.plots = pg.GraphicsLayoutWidget()
        self.plot = self.plots.addPlot()
        self.plot.setLabel("bottom", "energy (eV)")
        self.plot.showGrid(x=True, y=True, alpha=0.15)
        self.legend = self.plot.addLegend(offset=(-10, 10),
                                          labelTextColor=self.palette().color(QPalette.Text))
        self.cursor = pg.InfiniteLine(angle=90, movable=False,
                                      pen=pg.mkPen(self.palette().color(QPalette.Mid), width=1))
        self.plot.addItem(self.cursor, ignoreBounds=True)
        self.cursor.hide()
        self.plots.scene().sigMouseMoved.connect(self._hovered)
        _style(self.plots, [self.plot])
        r.addWidget(self.plots, 1)
        self.hover = QLabel(" ", textFormat=Qt.RichText)
        r.addWidget(self.hover)
        self.note = QLabel(wordWrap=True)
        r.addWidget(self.note)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        split.setSizes([300, 800])
        layout.addWidget(split, 1)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Spectrum", "Excitons", "Lowest bright", "Below the lowest "
                                              "direct transition", "Strongest peaks", "Scale"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setMaximumHeight(170)
        layout.addWidget(self.table)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        self.save_button = QPushButton("Save image…")
        self.save_button.clicked.connect(lambda: self.save_image())
        self.csv_button = QPushButton("Save data…")
        self.csv_button.setToolTip("The spectra drawn, on one energy grid, as CSV")
        self.csv_button.clicked.connect(lambda: self.save_csv())
        buttons.addButton(self.save_button, QDialogButtonBox.ActionRole)
        buttons.addButton(self.csv_button, QDialogButtonBox.ActionRole)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        studied = {sid for s in self._studies() for sid in s.steps}
        ticked = [sid for sid in (chosen or []) if sid in self.spectra]
        if not ticked:                               # not the study copies: they have their own window
            ticked = [sid for sid in self.spectra if sid not in studied]
        ticked = ticked[:SERIES]
        for sid, s in self.spectra.items():
            item = QListWidgetItem(s.label)
            item.setData(Qt.UserRole, sid)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if sid in ticked else Qt.Unchecked)
            if s.notes:
                item.setToolTip("; ".join(s.notes))
            self.list.addItem(item)
        for sid in ticked:
            self.slots[sid] = len(self.slots)
        self.list.itemChanged.connect(self._ticked)
        self.errors = errors
        self.redraw()

    def _studies(self):
        from ..core.studies import studies
        return studies(self.project)

    # -- choosing --------------------------------------------------------------------------

    def ticked(self) -> list[str]:
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.Checked]

    def set_ticked(self, sid: str, on: bool = True):
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.UserRole) == sid:
                self.list.item(i).setCheckState(Qt.Checked if on else Qt.Unchecked)

    def _ticked(self, item: QListWidgetItem):
        sid = item.data(Qt.UserRole)
        if item.checkState() == Qt.Checked and sid not in self.slots:
            free = [n for n in range(SERIES) if n not in self.slots.values()]
            if not free:
                self.list.blockSignals(True)
                item.setCheckState(Qt.Unchecked)
                self.list.blockSignals(False)
                self.note.setText(f"At most {SERIES} spectra at once: untick one first.")
                return
            self.slots[sid] = free[0]
        elif item.checkState() != Qt.Checked:
            self.slots.pop(sid, None)
        self.redraw()

    def colour_of(self, sid: str) -> QColor:
        return colour(f"series{self.slots[sid] + 1}", self)

    # -- drawing ---------------------------------------------------------------------------

    def mode(self) -> str:
        """Yambo's units only when every ticked spectrum has them."""
        ticked = [self.spectra[sid] for sid in self.ticked()]
        if self.scale.currentData() == ABSOLUTE and all(s.absolute for s in ticked):
            return ABSOLUTE
        return RELATIVE

    def curves(self) -> tuple[np.ndarray, dict]:
        eta = self.broadening.value()
        ticked = [self.spectra[sid] for sid in self.ticked()]
        w = energy_grid(ticked, eta)
        out = {}
        for s in ticked:
            c = s.curve(w, eta)
            if self.mode() == RELATIVE and c.max() > 0:
                c = c / c.max()
            out[s.step] = c
        return w, out

    def redraw(self):
        for item in list(self.plot.listDataItems()):
            self.plot.removeItem(item)
        self.legend.clear()
        w, curves = self.curves()
        self.w, self.drawn = w, curves
        for sid, c in curves.items():
            self.plot.plot(w, c, pen=pg.mkPen(self.colour_of(sid), width=2), name=self.spectra[sid].label)
        self.plot.setXRange(*self.view_range(), padding=0)
        mode = self.mode()
        self.plot.setLabel("left", "Im ε (yambo's)" if mode == ABSOLUTE else "absorption (each to its highest)")
        notes = []
        if self.scale.currentData() == ABSOLUTE and mode == RELATIVE:
            lacking = [sid for sid in curves if not self.spectra[sid].absolute]
            notes.append(f"Relative: yambo's ε₂ is missing or not fitted for {', '.join(lacking)} "
                         "(Get results for its o-…eps file).")
        if not self.spectra:
            notes.append("No BSE downloaded yet: Get results once a BSE step has run.")
        notes += self.errors
        self.note.setText(" ".join(notes))
        self.note.setVisible(bool(notes))
        self._fill_table()

    def view_range(self) -> tuple[float, float]:
        """Where the absorption is: from the grid's start to 0.5 eV past
        the last energy where a curve reaches 2 % of its highest (the
        excitons above, from the window's highest bands, barely absorb)."""
        if not self.drawn:
            return 0.0, 10.0
        last = max(float(self.w[np.nonzero(c >= 0.02 * c.max())[0][-1]]) if c.max() > 0 else float(self.w[-1])
                   for c in self.drawn.values())
        return float(self.w[0]), min(float(self.w[-1]), last + 0.5)

    def _fill_table(self):
        eta = self.broadening.value()
        self.table.setRowCount(0)
        for sid in self.ticked():
            s = self.spectra[sid]
            m = summary(s, eta)
            row = self.table.rowCount()
            self.table.insertRow(row)
            cells = [s.label, str(m.excitons),
                     f"{m.lowest_bright:.3f} eV" if m.lowest_bright is not None else "",
                     f"{m.below_direct:.3f} eV" if m.below_direct is not None else "",
                     ", ".join(f"{p.energy:.2f} eV" for p in m.peaks),
                     "Im ε, fitted" if s.absolute else "relative"]
            for col, text in enumerate(cells):
                cell = QTableWidgetItem(text)
                if col == 0:
                    cell.setIcon(_swatch(self.colour_of(sid)))
                self.table.setItem(row, col, cell)

    def _hovered(self, pos):
        if not self.drawn or not self.plot.sceneBoundingRect().contains(pos):
            self.cursor.hide()
            return
        x = self.plot.vb.mapSceneToView(pos).x()
        if not self.w[0] <= x <= self.w[-1]:
            self.cursor.hide()
            return
        self.cursor.setValue(x)
        self.cursor.show()
        i = int(np.abs(self.w - x).argmin())
        text = self.palette().color(QPalette.Text).name()
        parts = [f"<span style='color:{text}'>{x:.3f} eV</span>"]
        for sid, c in self.drawn.items():
            parts.append(f"<span style='color:{self.colour_of(sid).name()}'>■</span> "
                         f"<span style='color:{text}'>{sid} {c[i]:.3g}</span>")
        self.hover.setText(" &nbsp; ".join(parts))

    # -- saving ----------------------------------------------------------------------------

    def save_image(self, path: str | None = None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, "Save image", "spectra.png", "Images (*.png *.svg)")
            if not path:
                return
        save_scene(self.plots, path, self.windowTitle())

    def save_csv(self, path: str | None = None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, "Save data", "spectra.csv", "CSV (*.csv)")
            if not path:
                return
        ticked = [self.spectra[sid] for sid in self.ticked()]
        write_csv(path, ticked, self.broadening.value())
