"""Additional optional offscreen Qt checks, including the original scroll bug.

Run with: QT_QPA_PLATFORM=offscreen python -m pytest -q
This module skips automatically if PyQt6 is unavailable.
"""
import os
import sys
from pathlib import Path
import pytest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtWidgets as W, QtCore as C
from qt_app import MainWindow
from qt_theme import use_theme
ROM=Path(os.environ.get('PSYCHO_FOX_ROM','/mnt/data/Psycho Fox.sms'))
if not ROM.exists():
    pytest.skip('Set PSYCHO_FOX_ROM to your Psycho Fox SMS ROM',allow_module_level=True)


def make_window():
    app=W.QApplication.instance() or W.QApplication([])
    use_theme(app)
    win=MainWindow(ROM)
    win.show()
    app.processEvents()
    return app,win


def test_screen_select_without_control_and_hover_outline():
    app,w=make_window()
    try:
        level=w.level_panel
        level.set_tool('Screen')
        level._screen_control_held=lambda:False
        original_revision=w.document.revision
        level.click_canvas(200,500,None)
        assert w.document.revision==original_revision
        assert level.selected is None
        old_id=w.document.view(level.level).section(
            w.document.view(level.level).descriptors[level.level],0)[2]
        replacement=(old_id+1)%w.index().capacity(5,'Screen')
        level.screen_id.setValue(replacement)
        level._screen_control_held=lambda:True
        level.click_canvas(200,500,None)
        # The edit must be complete before returning from the click handler;
        # there is no queued timer to wait for or cancel.
        assert w.document.revision==original_revision+1
        assert w.document.view(level.level).section(
            w.document.view(level.level).descriptors[level.level],0)[2]==replacement
        level._screen_control_held=lambda:False
        level.open_screen_on_double_click(200,500,None)
        assert w.tabs.currentWidget() is w.structures_panel

        pane=w.structures_panel.bank_panels[0].panes[3]  # World 1 strips
        pane._ctrl_in_preview=True
        pane.preview_hovered(1,1)
        assert pane._hover_item is not None
        assert pane._hover_item.pen().color().name().lower()=='#ff9c24'
        assert pane._hover_item.brush().style()==C.Qt.BrushStyle.NoBrush
        pane._ctrl_in_preview=False
        pane.preview_hovered(1,1)
        assert pane._hover_item is None
    finally:
        w.document.undo() if w.document.dirty else None
        w.close()


def test_structure_brush_scroll_does_not_jump_after_paint():
    app,w=make_window()
    try:
        w.tabs.setCurrentWidget(w.structures_panel)
        bank=w.structures_panel.bank_panels[0]
        w.structures_panel.tabs.setCurrentWidget(bank)
        bank.tabs.setCurrentIndex(3)
        pane=bank.panes[3]  # Strip library: children are Metatiles
        pane.id_spin.setValue(0x30)
        app.processEvents()
        gallery=pane.brush_gallery
        scroll=gallery.verticalScrollBar()
        assert gallery.count()>100
        assert scroll.maximum()>0
        scroll.setValue(scroll.maximum()//2)
        app.processEvents()
        start=scroll.value()
        first_item=gallery.item(0)
        kids=w.index().children(5,'Strip',0x30)
        substitute=(kids[0]+1) % w.index().capacity(5,'Metatile')
        w.document.paint_structure(5,'Strip',0x30,0,substitute)
        w.changed()
        app.processEvents()
        assert pane.brush_gallery.item(0) is first_item  # no list rebuilding
        assert pane.brush_gallery.verticalScrollBar().value()==start
    finally:
        if w.document.dirty:w.document.undo()
        w.close()


def test_pagers_wrap():
    app,w=make_window()
    try:
        pane=w.structures_panel.bank_panels[0].panes[3]
        pane.page=0
        pane.change_page(-1)
        assert pane.page==7  # Bank 5 has 254 strip IDs, 36/page -> eight pages
        pane.change_page(1)
        assert pane.page==0
        assert not hasattr(pane,'usage')  # exact-placement browser removed
    finally:
        w.close()
