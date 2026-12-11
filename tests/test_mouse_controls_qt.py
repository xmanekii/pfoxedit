"""Offscreen regression: Ctrl+double-click never opens a screen definition."""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtCore as C, QtGui as G, QtWidgets as W

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ui_widgets import PixelView


def test_only_unmodified_double_click_navigates():
    app=W.QApplication.instance() or W.QApplication([])
    view=PixelView()
    hits=[]
    view.double_clicked.connect(lambda x,y,meta:hits.append((x,y,meta)))

    def double_click(modifiers):
        event=G.QMouseEvent(
            C.QEvent.Type.MouseButtonDblClick,C.QPointF(20,30),
            C.Qt.MouseButton.LeftButton,C.Qt.MouseButton.LeftButton,modifiers)
        view.mouseDoubleClickEvent(event)
        assert event.isAccepted()

    double_click(C.Qt.KeyboardModifier.ControlModifier)
    assert hits==[]
    double_click(C.Qt.KeyboardModifier.NoModifier)
    assert len(hits)==1
    view.close()
