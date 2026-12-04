"""Convergence studies in a window: making one from a GW or BSE step, and a
study's results against its values (a table and a plot)."""

from __future__ import annotations

import math

import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from ..core.studies import (BAND_BLOCKS, ORDER, QUANTITIES, RESOURCES, SUGGESTED, TOLERANCE_EV, StudyError,
                            add_study, change_study, kind_of, next_in_order, remove_study, speed_lines,
                            studies, study_for, study_results, tolerance_of)
from ..core.timing import duration


class StudyPlot(pg.PlotWidget):
    """A study's results against its values: the points joined in order, a
    tick at each value (labelled as typed: 20, 1:8, 4x4), the y axis named
    with its unit, the tolerance shaded around the last result. A click on
    a point says which (pointClicked, its row in the table); highlight()
    marks one."""

    pointClicked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(400, 240)
        self.rows: list[int] = []                # each point's row in the table
        self.xy: list[tuple[float, float]] = []
        self.chosen: int | None = None
        self.message = pg.TextItem("No results yet", anchor=(0.5, 0.5))
        self.band = pg.LinearRegionItem(orientation="horizontal", movable=False, pen=pg.mkPen(None))
        self.line = pg.PlotDataItem()
        self.dots = pg.ScatterPlotItem(size=9, hoverable=True)
        self.dots.sigClicked.connect(self._clicked)
        for item in (self.band, self.line, self.dots):
            self.addItem(item)
        self.addItem(self.message, ignoreBounds=True)
        self.showGrid(x=True, y=True, alpha=0.15)
        self.setMouseEnabled(x=False, y=False)
        self.hideButtons()
        self._style()

    def _style(self):
        pal = self.palette()
        self.setBackground(pal.color(QPalette.Base))
        text = pal.color(QPalette.Text)
        for name in ("left", "bottom"):
            axis = self.getAxis(name)
            axis.setPen(pg.mkPen(text))
            axis.setTextPen(pg.mkPen(text))
        band = QColor(pal.color(QPalette.Highlight))
        band.setAlpha(55)               # faint over a light or a dark background alike
        self.band.setBrush(band)
        self.line.setPen(pg.mkPen(text, width=1.5))
        self.message.setColor(text)

    def set_points(self, points, tolerance: float, x_label: str, y_label: str = "", ticks=(), band=None):
        """`points`: [(x, y, row)]; `ticks`: [(x, label)] for each value;
        `band`: the region shaded (default: ± tolerance around the last y)."""
        points = [(x, y, r) for x, y, r in points if not math.isnan(x)]
        self.xy = [(x, y) for x, y, _ in points]
        self.rows = [r for _, _, r in points]
        self.chosen = None
        self.setLabel("bottom", x_label)
        self.setLabel("left", y_label)
        self.getAxis("bottom").setTicks([[(x, label) for x, label in ticks if not math.isnan(x)], []])
        self.message.setVisible(not points)
        if not points:
            self.line.setData([], [])
            self.dots.setData([])
            self.band.setVisible(False)
            self.message.setPos(0.5, 0.5)
            self.setRange(xRange=(0, 1), yRange=(0, 1))
            return
        xs, ys = [x for x, _ in self.xy], [y for _, y in self.xy]
        self.line.setData(xs, ys)
        last = ys[-1]
        region = band if band is not None else ((last - tolerance, last + tolerance) if tolerance > 0 else None)
        self.band.setVisible(region is not None)
        if region is not None:
            self.band.setRegion(region)
        self._draw_dots()
        tick_xs = [x for x, _ in ticks if not math.isnan(x)] or xs
        lo, hi = min(ys + (list(region) if region else [])), max(ys + (list(region) if region else []))
        pad = (hi - lo) * 0.1 or 0.1
        span = (max(tick_xs) - min(tick_xs)) or 1.0
        self.setRange(xRange=(min(tick_xs) - 0.05 * span, max(tick_xs) + 0.05 * span),
                      yRange=(lo - pad, hi + pad), padding=0)

    def _draw_dots(self):
        pal = self.palette()
        text, mark = pal.color(QPalette.Text), pal.color(QPalette.Highlight)
        self.dots.setData([{"pos": (x, y), "data": i, "size": 13 if i == self.chosen else 9,
                            "brush": pg.mkBrush(mark if i == self.chosen else text),
                            "pen": pg.mkPen(mark if i == self.chosen else text)}
                           for i, (x, y) in enumerate(self.xy)])

    def highlight(self, row: int | None):
        """Mark the point of this table row (None: none)."""
        self.chosen = self.rows.index(row) if row in self.rows else None
        self._draw_dots()

    def _clicked(self, _item, spots, *_):
        if spots:
            i = spots[0].data()
            self.chosen = i
            self._draw_dots()
            self.pointClicked.emit(self.rows[i])


class NewStudyDialog(QDialog):
    """A study's base step, variable, values and unit."""

    def __init__(self, project, base: str | None = None, parent=None):
        super().__init__(parent, windowTitle="New convergence study")
        form = QFormLayout(self)
        self.base = QComboBox()
        for step in project.steps:
            if step.job:                             # any for threads and tasks; yambo's for its variables
                self.base.addItem(step.id)
        self.project = project
        if base and self.base.findText(base) >= 0:
            self.base.setCurrentText(base)
        form.addRow("Step copied", self.base)
        self.variable = QComboBox(editable=True)
        form.addRow("Variable", self.variable)
        self.order = QLabel(wordWrap=True)
        self.order.setTextFormat(Qt.RichText)
        form.addRow(self.order)
        self.values = QLineEdit(placeholderText="e.g. 2 3 4 5, or for bands 20 30 40 (or 1:30)")
        form.addRow("Values", self.values)
        self.name = QLineEdit()
        self.name.setToolTip("Its copies' folders are named after it (with the value). Empty: the "
                             "default shown. A study's name joins the new values to it.")
        form.addRow("Name", self.name)
        self.existing = QLabel(wordWrap=True)
        form.addRow(self.existing)
        self.unit = QLineEdit(placeholderText="the input's, else Ry for cutoffs")
        form.addRow("Unit (if the input has none)", self.unit)
        form.addRow(QLabel("A step per value, a copy of the step with this one variable changed. "
                           "Converge the variables in the order above, each with those before it "
                           "converged.", wordWrap=True))
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.base.currentTextChanged.connect(self.base_changed)
        self.variable.currentTextChanged.connect(self.show_existing)
        self.name.textChanged.connect(self.show_existing)
        self.base_changed()
        self.show_existing()

    def show_existing(self, *_):
        """A study of this step and variable takes the new values: say so."""
        from ..yambopy_ext.io.yambo_variables import canonical_name
        base, variable = self.base.currentText(), self.variable.currentText().strip()
        spelled = (variable.lower() if variable.lower() in RESOURCES else canonical_name(variable)) \
            if variable else None
        if not base or spelled is None:
            self.existing.setVisible(False)
            return
        default, _ = study_for(self.project, base, spelled)
        self.name.setPlaceholderText(default)
        typed = self.name.text().strip() or None
        try:
            name, s = study_for(self.project, base, spelled, typed)
        except StudyError as e:
            self.existing.setText(str(e))
            self.existing.setVisible(True)
            return
        earlier = [x for x in studies(self.project) if x.base == base and x.variable == spelled]
        if s is not None and (s.base != base or s.variable != spelled):
            text = (f"A study {s.name} exists already, of {s.variable} on {s.base}: "
                    "choose another name.")
        elif typed and s is None:
            text = f"A new study, {name}." if name != typed else ""
        elif s is not None:
            text = (f"The study {s.name} has {', '.join(s.values)}{f' {s.unit}' if s.unit else ''}: "
                    "these values join it, in one table and plot.")
        elif earlier:
            text = (f"{base} has been edited since the study {earlier[-1].name}: these values make "
                    f"a new study, {name}, as its copies would differ in more than {spelled}.")
        else:
            text = ""
        self.existing.setText(text)
        self.existing.setVisible(bool(text))

    def base_changed(self, *_):
        """The variables in the recommended order for the step's kind, the next
        one to study chosen."""
        base = self.base.currentText()
        step = next((st for st in self.project.steps if st.id == base), None)
        kind = kind_of(step) if step is not None else None
        ordered = [v for v, _ in ORDER[kind] if v != "k-grid"] if kind else []
        self.variable.clear()
        yambo = step is not None and step.job is not None and any(
            r.program == "yambo" and r.executable == "yambo" and r.input for r in step.job.runs)
        self.variable.addItems((ordered + [v for v in SUGGESTED if v not in ordered] if yambo else [])
                               + list(RESOURCES))
        after = next_in_order(self.project, base) if kind else None
        if after:
            self.variable.setCurrentText(after[0])
        if kind:
            items = "".join(f"<li><b>{v}</b>: {why}</li>" for v, why in ORDER[kind])
            self.order.setText(f"The order for a {kind.upper()} step (Yambo's tutorials):<ol>{items}</ol>"
                               + (f"Next here: <b>{after[0]}</b>." if after else "Every variable studied."))
        else:
            self.order.setText("")


class StudiesDialog(QDialog):
    def __init__(self, project, selected: str | None = None, changed=None, parent=None):
        super().__init__(parent, windowTitle=f"Convergence studies · {project.name}")
        self.project, self.selected, self.changed = project, selected, changed
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self.study = QComboBox()
        self.study.currentIndexChanged.connect(lambda _: self.refresh())
        row.addWidget(QLabel("Study"))
        row.addWidget(self.study, 1)
        self.change_button = QPushButton("Change values…")
        self.change_button.setToolTip("The study's values, while none of its copies has run: its copies "
                                      "are made again")
        self.change_button.clicked.connect(lambda: self.change_values())
        row.addWidget(self.change_button)
        self.remove_button = QPushButton("Remove study…")
        self.remove_button.setToolTip("The study and its copies out of the project (not while a copy is "
                                      "queued or running)")
        self.remove_button.clicked.connect(lambda: self.remove())
        row.addWidget(self.remove_button)
        self.new_button = QPushButton("New study…")
        self.new_button.clicked.connect(self.new_study)
        row.addWidget(self.new_button)
        layout.addLayout(row)
        row = QHBoxLayout()
        self.quantity = QComboBox()
        self.quantity.addItem("(default)", None)
        for key, (text, _) in QUANTITIES.items():
            self.quantity.addItem(text, key)
        self.quantity.currentIndexChanged.connect(self.quantity_changed)
        row.addWidget(QLabel("Read back"))
        row.addWidget(self.quantity, 1)
        self.tolerance = QDoubleSpinBox(suffix=" eV", decimals=3, singleStep=0.01, minimum=0.001,
                                        value=TOLERANCE_EV)
        self.tolerance.valueChanged.connect(lambda _: self.refresh())
        self._time_mode = False                  # the tolerance a share of the fastest time, in %
        row.addWidget(QLabel("Tolerance"))
        row.addWidget(self.tolerance)
        layout.addLayout(row)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Value", "Step", "State", "Result (eV)", "Change (eV)"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        layout.addWidget(self.table)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.plot = StudyPlot()
        layout.addWidget(self.plot, 1)
        # a row and its point, chosen in either
        self.table.itemSelectionChanged.connect(self._row_chosen)
        self.plot.pointClicked.connect(self.table.selectRow)
        self.verdict = QLabel(wordWrap=True)
        layout.addWidget(self.verdict)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(800, 700)
        self.reload()

    def _row_chosen(self):
        rows = self.table.selectionModel().selectedRows()
        self.plot.highlight(rows[0].row() if rows else None)

    def quantity_changed(self, *_):
        """The tolerance set to the quantity's (0.05 eV, 0.1 eV for a peak;
        for run times 10 % of the fastest)."""
        key = self.quantity.currentData()
        s = self.current()
        quantity = key or ("time" if s is not None and s.variable in RESOURCES else None)
        self._tolerance_mode(quantity == "time", tolerance_of(quantity) if quantity else TOLERANCE_EV)
        self.refresh()

    def _tolerance_mode(self, time: bool, value: float):
        """The tolerance box in eV, or for run times in % of the fastest."""
        t = self.tolerance
        t.blockSignals(True)
        if time:
            t.setDecimals(0), t.setRange(1, 100), t.setSingleStep(5), t.setSuffix(" %")
            t.setValue(100 * value)
            t.setToolTip("Times within this share of the fastest count as as fast: more cores gain little there")
        else:
            t.setDecimals(3), t.setRange(0.001, 99.99), t.setSingleStep(0.01), t.setSuffix(" eV")
            t.setValue(value)
            t.setToolTip("Results within this of the last one count as converged")
        t.blockSignals(False)
        self._time_mode = time

    def reload(self, choose: str | None = None):
        self.study.blockSignals(True)
        self.study.clear()
        for s in studies(self.project):
            self.study.addItem(s.name)
        if choose:
            self.study.setCurrentText(choose)
        self.study.blockSignals(False)
        self.refresh()

    def current(self):
        name = self.study.currentText()
        return next((x for x in studies(self.project) if x.name == name), None) if name else None

    def _ran(self, s) -> list[str]:
        return [st.id for st in self.project.steps if st.id in s.steps and st.jobs]

    def change_values(self, values: str | None = None):
        """New values for the chosen study (asked for when not given)."""
        s = self.current()
        if s is None:
            return
        if values is None:
            values, ok = QInputDialog.getText(
                self, "Change values", f"{s.variable}" + (f" ({s.unit})" if s.unit else "")
                + f", values for {s.name}:", text=" ".join(s.values))
            if not ok:
                return
        try:
            changed = change_study(self.project, s.name, values.replace(",", " ").split())
        except StudyError as e:
            self.verdict.setText(f"Not changed: {e}")
            return
        if self.changed:
            self.changed()
        self.reload(changed.name)

    def remove(self, ask_first: bool = True):
        """The chosen study and its copies out of the project."""
        s = self.current()
        if s is None:
            return
        ran = self._ran(s)
        if ask_first:
            text = f"Remove the study {s.name} and its {len(s.steps)} copies of {s.base} (their folders here)?"
            if ran:
                text += (f"\n\n{len(ran)} of them have run: their results here go too; their folders on "
                         "the cluster stay.")
            if QMessageBox.question(self, "Remove study", text) != QMessageBox.Yes:
                return
        try:
            remove_study(self.project, s.name)
        except StudyError as e:
            self.verdict.setText(f"Not removed: {e}")
            return
        if self.changed:
            self.changed()
        self.reload()

    def new_study(self, *, dialog: NewStudyDialog | None = None):
        d = dialog or NewStudyDialog(self.project, self.selected, self)
        if dialog is None and d.exec() != QDialog.Accepted:
            return
        try:
            s = add_study(self.project, d.base.currentText(), d.variable.currentText().strip(),
                          d.values.text().replace(",", " ").split(), unit=d.unit.text().strip() or None,
                          name=d.name.text().strip() or None)
        except StudyError as e:
            self.verdict.setText(f"Not made: {e}")
            return
        if self.changed:
            self.changed()
        self.reload(s.name)

    def refresh(self):
        name = self.study.currentText()
        current = self.current()
        ran = self._ran(current) if current else []
        self.remove_button.setEnabled(current is not None)
        self.change_button.setEnabled(current is not None and not ran)
        self.change_button.setToolTip(
            f"Not once copies have run ({', '.join(ran)}): add values with New study…, or remove the study"
            if ran else "The study's values, while none of its copies has run: its copies are made again")
        if not name:
            self.table.setRowCount(0)
            self.plot.set_points([], 0, "")
            self.verdict.setText("No study yet: New study… makes one from a GW or BSE step.")
            return
        s = next(x for x in studies(self.project) if x.name == name)
        key = self.quantity.currentData()
        quantity = key or ("time" if s.variable in RESOURCES else None)
        if (quantity == "time") != self._time_mode:      # another kind of study: its own tolerance
            self._tolerance_mode(quantity == "time", tolerance_of(quantity) if quantity else TOLERANCE_EV)
        tolerance = self.tolerance.value() / 100 if self._time_mode else self.tolerance.value()
        try:
            sr = study_results(self.project, s, key, tolerance)
        except StudyError as e:
            self.verdict.setText(str(e))
            return
        self.table.setRowCount(0)
        for p in sr.points:
            r = self.table.rowCount()
            self.table.insertRow(r)
            if sr.quantity == "time":
                cells = [p.value, p.step, p.state, "" if p.result is None else duration(p.result),
                         "" if p.change is None else f"{p.change:+.0f} s"]
            else:
                cells = [p.value, p.step, p.state, "" if p.result is None else f"{p.result:.3f}",
                         "" if p.change is None else f"{p.change:+.3f}"]
            for c, text in enumerate(cells):
                self.table.setItem(r, c, QTableWidgetItem(text))
        x_unit = (s.unit or {"threads": "per MPI task", "tasks": "per node", "layout": "MPI tasks × threads"}.get(
            s.variable, "the last band" if s.variable.lower() in BAND_BLOCKS else ""))
        times = [p.result for p in sr.points if p.result is not None]
        band = ((min(times), min(times) * (1 + sr.tolerance)) if sr.quantity == "time" and times else None)
        self.plot.set_points([(p.x, p.result, row) for row, p in enumerate(sr.points) if p.result is not None],
                             sr.tolerance, s.variable + (f" ({x_unit})" if x_unit else ""),
                             QUANTITIES[sr.quantity][0], [(p.x, p.value) for p in sr.points], band)
        unit = "s" if sr.quantity == "time" else "eV"
        self.table.setHorizontalHeaderLabels(["Value", "Step", "State", f"Result ({unit})", f"Change ({unit})"])
        have = sum(p.result is not None for p in sr.points)
        if sr.quantity == "time":
            text = (" ".join(line.strip() for line in speed_lines(sr)) if have >= 2 else
                    "Not enough run times yet: submit the study's steps, and let them complete.")
            self.verdict.setText(f"Read back: {QUANTITIES[sr.quantity][0]}, from each job's record; shaded, "
                                 f"within {100 * sr.tolerance:.0f} % of the fastest. " + text)
            return
        if have < 2:
            text = "Not enough results yet: submit the study's steps, then Get results… for Visual Excitons."
        elif sr.converged_at is not None:
            text = (f"Within {sr.tolerance:g} eV of the last result from {s.variable} = "
                    f"{sr.converged_at} on: converged there.")
        else:
            text = (f"Only the last result is within {sr.tolerance:g} eV of itself: not converged "
                    "over these values (try larger ones).")
        what = QUANTITIES[sr.quantity][0]
        self.verdict.setText(f"Read back: {what}; shaded, the tolerance around the last result. " + text
                             + (" Not read: " + "; ".join(sr.errors) if sr.errors else ""))
