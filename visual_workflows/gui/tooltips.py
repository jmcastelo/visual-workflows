"""Long tooltips over several lines. Qt shows a plain-text tooltip on one
line, however long, but wraps a rich-text one (at about 80 characters): a
filter on the application catches each tooltip about to show and, when its
text is long and plain, shows it as rich text instead. For any widget, a tab,
and the items and headers of tables, trees, lists and drop-downs, wherever
the tooltip was set."""

from __future__ import annotations

import html

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6 import QtGui
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QAbstractItemView, QApplication, QHeaderView, QTabBar, QToolTip, QWidget

# A plain text longer than this is wrapped (shorter ones fit on a line anyway)
LONGEST = 80


# Lines of about this many characters (Qt's own choice is narrower: tall boxes)
WIDTH = 70


def wrapped(text: str | None, width: int | None = None) -> str | None:
    """The text as rich text that Qt wraps, if it is long and plain (lines
    `width` pixels wide when given); else None."""
    if not text or len(text) <= LONGEST or QtGui.Qt.mightBeRichText(text):
        return None
    body = html.escape(text).replace("\n", "<br>")
    if width:
        body = f'<table width="{width}" cellspacing="0" cellpadding="0"><tr><td>{body}</td></tr></table>'
    return "<qt>" + body + "</qt>"


def line_width() -> int:
    """WIDTH characters of the tooltips' font, in pixels."""
    return QFontMetrics(QToolTip.font()).averageCharWidth() * WIDTH


def tooltip_at(obj: QObject, pos) -> str | None:
    """The tooltip Qt would show over `obj` at `pos` (its coordinates)."""
    view = obj.parent() if isinstance(obj.parent(), QAbstractItemView) else None
    if view is not None and obj is view.viewport():
        obj = view
    if isinstance(obj, QHeaderView):
        model = obj.model()
        section = obj.logicalIndexAt(pos)
        return model.headerData(section, obj.orientation(), Qt.ToolTipRole) if model and section >= 0 else None
    if isinstance(obj, QAbstractItemView):
        index = obj.indexAt(pos)
        return index.data(Qt.ToolTipRole) if index.isValid() else None
    if isinstance(obj, QTabBar):
        tab = obj.tabAt(pos)
        return obj.tabToolTip(tab) if tab >= 0 else None
    return obj.toolTip() if isinstance(obj, QWidget) else None


class WrappedToolTips(QObject):
    def eventFilter(self, obj, event):
        if event.type() == QEvent.ToolTip and isinstance(obj, QWidget):
            try:
                text = wrapped(tooltip_at(obj, event.pos()), line_width())
            except (RuntimeError, TypeError):           # a widget going away: Qt's own handling
                return False
            if text:
                QToolTip.showText(event.globalPos(), text, obj)
                return True
        return False


_filter: WrappedToolTips | None = None


def install(app: QApplication | None = None) -> WrappedToolTips:
    """Wrap long tooltips application-wide (once)."""
    global _filter
    app = app or QApplication.instance()
    if _filter is None:
        _filter = WrappedToolTips(app)
        app.installEventFilter(_filter)
    return _filter
