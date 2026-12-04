"""Resources…: job resources set on several steps at once, and the cluster's
presets (named sets of them) applied, saved and removed (core/resources.py)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QVBoxLayout,
                               QWidget)

from ..core.resources import (FIELDS, INTEGERS, LABELS, ResourcesError, checked, current, describe,
                              presets, remove_preset, save_preset)
from .node_list import NodeListEdit

NO_PRESET = "(none)"


def _shown(key, value) -> str:
    if key == "nodelist":
        return " ".join(value) or "any"
    if value == "" and key in ("qos", "account"):
        return "the profile's"
    if value == "" and key == "time":
        return "the partition's"
    return str(value) if value != "" else "none"


class PresetBox(QWidget):
    """A preset chosen from the cluster's, for a form to fill in (`chosen`
    called with its values)."""

    def __init__(self, profile, chosen, parent=None):
        super().__init__(parent)
        self.profile, self.chosen = profile, chosen
        self.box = QComboBox()
        self.box.setToolTip("Fill in the resources a preset of this cluster sets; the others stay")
        self.box.activated.connect(self._activated)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.box)
        row.addStretch()
        self.fill()

    def fill(self, select: str | None = None):
        self.box.clear()
        self.box.addItem(NO_PRESET)
        for name, values in presets(self.profile).items():
            self.box.addItem(name)
            self.box.setItemData(self.box.count() - 1, describe(values), Qt.ToolTipRole)
        self.box.setCurrentText(select or NO_PRESET)
        self.setEnabled(self.box.count() > 1 or select is not None)

    def _activated(self, i: int):
        name = self.box.itemText(i)
        if name != NO_PRESET:
            self.chosen(presets(self.profile)[name])


class ResourcesDialog(QDialog):
    """The resources of the steps given: each field as they have it (or
    their values, when they differ), applied only when ticked; ticked by
    changing it, or by a preset."""

    def __init__(self, profile, steps, parent=None):
        super().__init__(parent)
        self.profile, self.steps = profile, list(steps)
        ids = [s.id for s in self.steps]
        self.setWindowTitle(f"Resources · {ids[0]}" if len(ids) == 1 else f"Resources · {len(ids)} steps")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            ("Of " + ", ".join(ids[:6]) + (f" and {len(ids) - 6} more" if len(ids) > 6 else "")
             + ". Only the ticked resources change; the others stay as each step has them."),
            wordWrap=True))
        form = QFormLayout()
        self.preset = PresetBox(profile, self.apply_preset)
        form.addRow("Preset", self.preset)
        now = current(self.steps)
        self.ticks, self.fields, self.nows = {}, {}, {}
        self.partition = QComboBox(editable=True)
        self.partition.addItems(list(profile.partitions))
        self.nodes = QSpinBox(minimum=1, maximum=100000)
        widgets = {"partition": self.partition, "nodes": self.nodes,
                   "tasks_per_node": QSpinBox(minimum=1, maximum=100000),
                   "cpus_per_task": QSpinBox(minimum=1, maximum=1024),
                   "memory": QLineEdit(placeholderText="per node, e.g. 32G"),
                   "time": QLineEdit(placeholderText="e.g. 12:00:00, 2-00:00:00, UNLIMITED"),
                   "nodelist": NodeListEdit(profile, self.partition.currentText, self.nodes),
                   "qos": QLineEdit(placeholderText="empty: the profile's"),
                   "account": QLineEdit(placeholderText="empty: the profile's")}
        for key in FIELDS:
            w = widgets[key]
            values = now[key]
            if values:
                self._set(w, key, values[0])
            tick = QCheckBox()
            tick.setToolTip(f"Change {LABELS[key].lower()} on every step")
            note = QLabel(("now " + ", ".join(_shown(key, v) for v in values)) if values else "",
                          wordWrap=True)
            note.setToolTip("What the steps have now" + (": they differ" if len(values) > 1 else ""))
            if len(values) > 1:
                font = note.font()
                font.setBold(True)
                note.setFont(font)
            row = QHBoxLayout()
            row.addWidget(tick)
            row.addWidget(w, 1)
            row.addWidget(note)
            form.addRow(LABELS[key], row)
            self.ticks[key], self.fields[key], self.nows[key] = tick, w, note
            self._watch(key, w)
        layout.addLayout(form)
        save = QHBoxLayout()
        self.preset_name = QLineEdit(placeholderText="a name, e.g. BSE on novas03")
        self.save_button = QPushButton("Save as preset")
        self.save_button.setToolTip("The ticked resources, as a preset of this cluster (its profile)")
        self.save_button.clicked.connect(self.save_preset)
        self.remove_button = QPushButton("Remove preset")
        self.remove_button.setToolTip("Remove the preset chosen above from this cluster")
        self.remove_button.clicked.connect(self.remove_preset)
        save.addWidget(self.preset_name, 1)
        save.addWidget(self.save_button)
        save.addWidget(self.remove_button)
        layout.addLayout(save)
        self.message = QLabel(wordWrap=True)
        layout.addWidget(self.message)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._loading = False

    # -- the fields ----------------------------------------------------------------------

    def _set(self, w, key, value):
        self._loading = True
        if key in INTEGERS:
            w.setValue(int(value))
        elif key == "partition":
            w.setCurrentText(value)
        elif key == "nodelist":
            w.text.setText(" ".join(value))
        else:
            w.setText(value)
        self._loading = False

    def _watch(self, key, w):
        tick = lambda *_: None if getattr(self, "_loading", True) else self.ticks[key].setChecked(True)  # noqa: E731
        if key in INTEGERS:
            w.valueChanged.connect(tick)
        elif key == "partition":
            w.currentTextChanged.connect(tick)
        elif key == "nodelist":
            w.changed.connect(tick)
        else:
            w.textEdited.connect(tick)

    def _value(self, key):
        w = self.fields[key]
        if key in INTEGERS:
            return w.value()
        if key == "partition":
            return w.currentText().strip()
        if key == "nodelist":
            return w.nodelist()
        return w.text().strip()

    def values(self) -> dict:
        """The ticked resources, checked (ResourcesError if one cannot be)."""
        return checked({k: self._value(k) for k in FIELDS if self.ticks[k].isChecked()})

    def apply_preset(self, values: dict):
        for key, value in values.items():
            self._set(self.fields[key], key, value)
            self.ticks[key].setChecked(True)
        self.message.setText(f"Preset: {describe(values)}. Untick what should stay as it is.")

    # -- presets -------------------------------------------------------------------------

    def save_preset(self) -> bool:
        name = self.preset_name.text().strip()
        try:
            values = self.values()
            save_preset(self.profile, name, values)
            self.profile.save()
        except (ResourcesError, OSError, ValueError) as e:
            self.message.setText(f"Not saved: {e}")
            return False
        self.preset.fill(name)
        self.message.setText(f"Saved the preset {name!r} for {self.profile.name}: {describe(values)}.")
        return True

    def remove_preset(self) -> bool:
        name = self.preset.box.currentText()
        if name == NO_PRESET:
            self.message.setText("Choose the preset to remove above.")
            return False
        try:
            remove_preset(self.profile, name)
            self.profile.save()
        except (ResourcesError, OSError, ValueError) as e:
            self.message.setText(f"Not removed: {e}")
            return False
        self.preset.fill()
        self.message.setText(f"Removed the preset {name!r}.")
        return True

    def _accept(self):
        try:
            values = self.values()
        except ResourcesError as e:
            self.message.setText(str(e))
            return
        if not values:
            self.message.setText("Nothing ticked: nothing changes.")
            return
        self.accept()
