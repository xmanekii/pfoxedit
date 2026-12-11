"""Additional optional offscreen widget regression checks (requires PyQt6)."""
from pathlib import Path
import os
import sys
import pytest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtWidgets as W

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ui_levels import LevelPanel


def test_level_palette_order_without_rom():
    app=W.QApplication.instance() or W.QApplication([])
    class NoRomHost:
        document=None
    pane=LevelPanel(NoRomHost())
    groups=[child.title() for child in pane.palettes_content.findChildren(W.QGroupBox)]
    assert groups.index('Enemies')<groups.index('Eggs')
    assert groups.index('Eggs')<groups.index('Event objects')
    assert groups.index('Event objects')<groups.index('Bosses · experimental')
    pane.close()
