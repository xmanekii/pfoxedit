"""Offscreen tests for bank-wide tilesheet selection and child-artwork updates."""
import os

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtWidgets as W

from devtools.synthetic_rom import synthetic_rom
from pfox.gui.qt_app import MainWindow
from pfox.rom.structure_library import BANK_WORLDS


def test_tilesheet_selection_follows_bank_not_structure_type(tmp_path):
    app = W.QApplication.instance() or W.QApplication([])
    rom = tmp_path / 'fixture.sms'
    rom.write_bytes(synthetic_rom())
    window = MainWindow(rom)
    window.show()
    app.processEvents()
    try:
        panel = window.structures_panel
        window.tabs.setCurrentWidget(panel)
        app.processEvents()
        bank5, bank6, bank7 = panel.bank_panels
        screen5, half5 = bank5.panes[:2]
        assert all(pane.world_box.currentData() == '1' for pane in bank5.panes)
        assert all(pane.world_box.currentData() == '3' for pane in bank6.panes)
        before = screen5.brush_gallery.item(0).icon().pixmap(56, 58).toImage()
        screen5.world_box.setCurrentIndex(screen5.world_box.findData('2'))
        app.processEvents()
        assert panel.tilesheet_worlds[5] == '2'
        assert all(pane.world_box.currentData() == '2' for pane in bank5.panes)
        assert screen5._brush_thumb_cache_key[2] == '2'
        after = screen5.brush_gallery.item(0).icon().pixmap(56, 58).toImage()
        assert before != after, 'The child gallery must be rerendered with the new tilesheet'

        bank5.tabs.setCurrentWidget(half5)
        app.processEvents()
        assert half5.world_box.currentData() == '2'
        assert half5._brush_thumb_cache_key[2] == '2'

        panel.select_bank(6)
        app.processEvents()
        assert panel.tilesheet_worlds[6] == '3'
        bank6.panes[0].world_box.setCurrentIndex(bank6.panes[0].world_box.findData('4'))
        app.processEvents()
        assert all(pane.world_box.currentData() == '4' for pane in bank6.panes)
        assert all(pane.world_box.currentData() == '2' for pane in bank5.panes)
        assert all(pane.world_box.currentData() == BANK_WORLDS[7][0] for pane in bank7.panes)

        panel.select_bank(5)
        app.processEvents()
        assert panel.tilesheet_worlds[5] == '2'
        assert half5.world_box.currentData() == '2'
    finally:
        window.close()
