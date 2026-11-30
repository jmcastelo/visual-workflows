"""Colours that read on light and dark desktops alike: each in two shades,
the one for the window's palette taken when drawing (a dark palette has a
dark window colour). Plain text and backgrounds come from the palette
itself; these are the program's own meanings: errors, warnings, a job's
state, the bands' kinds."""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QWidget

# name: (on a light palette, on a dark palette)
COLOURS = {
    "error": ("#c62828", "#ff6b6b"),
    "warning": ("#b26a00", "#ffb74d"),
    # a job's state
    "completed": ("#2e7d32", "#66bb6a"),
    "failed": ("#c62828", "#ef5350"),
    "running": ("#1565c0", "#64b5f6"),
    "waiting": ("#8d6e00", "#ffd54f"),
    # the bands: occupied, empty, a GW's, the gap
    "valence": ("#1f5fbf", "#6ea8ff"),
    "conduction": ("#c0392b", "#ff7a6b"),
    "gw": ("#1e8449", "#4cd18a"),
    "gap": ("#f2c94c", "#f2c94c"),
    # several curves on one plot (spectra): a fixed order, checked for colour
    # blindness on white and on near-black
    "series1": ("#257de0", "#338ced"),
    "series2": ("#f47230", "#e76624"),
    "series3": ("#00b894", "#00a888"),
    "series4": ("#f2a600", "#d28e05"),
    "series5": ("#ee7fac", "#e24d8b"),
    "series6": ("#008a17", "#0aac23"),
    "series7": ("#6a4ce2", "#9887ef"),
    "series8": ("#ec4647", "#eb6263"),
}
SERIES = 8


def is_dark(widget: QWidget | None = None) -> bool:
    """Whether the palette (the widget's, else the application's) is dark."""
    palette = widget.palette() if widget is not None else QApplication.palette()
    return palette.color(QPalette.Window).lightness() < 128


def colour(name: str, widget: QWidget | None = None, alpha: int | None = None) -> QColor:
    """The colour `name` for the widget's palette, with `alpha` if given."""
    light, dark = COLOURS[name]
    c = QColor(dark if is_dark(widget) else light)
    if alpha is not None:
        c.setAlpha(alpha)
    return c
