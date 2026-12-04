"""Long plain tooltips shown over several lines (gui/tooltips.py): on a
widget, a tab, a table's cells and its headers; short and rich ones as
they are."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QHelpEvent  # noqa: E402
from PySide6.QtWidgets import (QApplication, QPushButton, QTableWidget, QTableWidgetItem,  # noqa: E402
                               QTabWidget, QToolTip, QWidget)

from visual_workflows.gui.tooltips import install, line_width, tooltip_at, wrapped  # noqa: E402

LONG = "A folder on the compute node's own disk, at that path on the node the job runs on (one-node jobs only)"


@pytest.fixture
def app():
    app = QApplication.instance() or QApplication([])
    install(app)
    install(app)                                          # once only
    yield app
    QToolTip.hideText()


def shown(widget, pos=QPoint(5, 5)) -> str:
    QToolTip.hideText()
    QApplication.sendEvent(widget, QHelpEvent(QHelpEvent.ToolTip, pos, widget.mapToGlobal(pos)))
    return QToolTip.text()


def test_wrapped():
    assert wrapped("short") is None and wrapped(None) is None
    assert wrapped("<b>bold</b> " + "x" * 90) is None                     # rich: Qt wraps it already
    assert wrapped("x < y & z, " * 10).startswith("<qt>x &lt; y &amp; z")
    assert wrapped("line one\n" + "y" * 90).count("<br>") == 1
    assert '<table width="490"' in wrapped("z" * 90, 490)


def test_shown_wrapped(app):
    button = QPushButton("Go")
    button.setToolTip(LONG)
    button.show()
    assert shown(button) == wrapped(LONG, line_width())
    button.setToolTip("Short")
    assert shown(button) == "Short"                                       # Qt's own
    tabs = QTabWidget()
    tabs.addTab(QWidget(), "Report")
    tabs.setTabToolTip(0, LONG)
    tabs.show()
    bar = tabs.tabBar()
    assert tooltip_at(bar, bar.tabRect(0).center()) == LONG
    assert shown(bar, bar.tabRect(0).center()) == wrapped(LONG, line_width())
    table = QTableWidget(1, 1)
    item = QTableWidgetItem("cell")
    item.setToolTip(LONG)
    table.setItem(0, 0, item)
    header = QTableWidgetItem("Column")
    header.setToolTip(LONG + " (the header's)")
    table.setHorizontalHeaderItem(0, header)
    table.show()
    cell = table.visualItemRect(item).center()
    assert shown(table.viewport(), cell) == wrapped(LONG, line_width())
    top = table.horizontalHeader()
    assert shown(top.viewport(), QPoint(top.sectionPosition(0) + 5, 5)) == wrapped(LONG + " (the header's)", line_width())
