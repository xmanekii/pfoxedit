"""Optional end-to-end Qt repaint checks with a user-supplied game ROM.

QT_QPA_PLATFORM=offscreen PSYCHO_FOX_ROM=/path/to/game.sms python -m pytest
"""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtWidgets as W

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from qt_app import MainWindow
from qt_theme import use_theme

ROM=Path(os.environ.get('PSYCHO_FOX_ROM','/nonexistent/PsychoFox.sms'))


@pytest.mark.skipif(not ROM.is_file(), reason='Requires PSYCHO_FOX_ROM')
def test_screen_paint_keeps_scene_items_gallery_objects_and_renderer():
    app=W.QApplication.instance() or W.QApplication([])
    use_theme(app)
    win=MainWindow(ROM)
    win.show()
    app.processEvents()
    try:
        level=win.level_panel
        before_artwork=level._screen_scene_items[(0,0)]
        other_artwork=level._screen_scene_items[(0,1)]
        before_gallery_item=level.screen_gallery.item(0)
        renderer=win.renderer()
        before_id=win.document.view(0).section(win.document.view(0).descriptors[0],0)[0]
        new_id=(before_id+1)%win.index().capacity(5,'Screen')
        assert win.perform_edit('paint_screen',0,0,0,new_id)
        app.processEvents()
        assert win.renderer() is renderer
        assert level._screen_scene_items[(0,0)] is before_artwork
        assert level._screen_scene_items[(0,1)] is other_artwork
        assert level.screen_gallery.item(0) is before_gallery_item
        assert win.document.view(0).section(win.document.view(0).descriptors[0],0)[0]==new_id
    finally:
        win.document.undo()
        win.close()


@pytest.mark.skipif(not ROM.is_file(), reason='Requires PSYCHO_FOX_ROM')
def test_structure_edit_defers_inactive_level_redraw_until_tab_shown():
    app=W.QApplication.instance() or W.QApplication([])
    use_theme(app)
    win=MainWindow(ROM)
    win.show()
    app.processEvents()
    try:
        panel=win.level_panel
        first=panel._screen_scene_items[(0,0)]
        win.tabs.setCurrentWidget(win.structures_panel)
        app.processEvents()
        index=win.index()
        old=index.children(5,'Screen',0)[0]
        alternate=(old+1)%index.capacity(5,'Halfscreen')
        assert win.perform_edit('paint_structure',5,'Screen',0,0,alternate)
        app.processEvents()
        assert panel._needs_render
        assert panel._screen_scene_items[(0,0)] is first
        win.tabs.setCurrentWidget(panel)
        app.processEvents()
        assert not panel._needs_render
        assert panel._screen_scene_items[(0,0)] is not first
    finally:
        win.document.undo()
        win.close()
