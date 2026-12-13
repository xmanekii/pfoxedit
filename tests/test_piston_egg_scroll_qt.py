"""Offscreen checks for piston twins, selection highlighting and scroll rates."""
import os
from types import SimpleNamespace as S

import pytest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtWidgets as W, QtGui as G

from devtools.synthetic_rom import synthetic_rom
from pfox.gui import qt_app
from pfox.gui.ui_structures import StructureEditor
from pfox.gui.ui_levels import EVENT_BORDER_COLOUR, EVENT_SELECTED_COLOUR


@pytest.fixture
def window(tmp_path, monkeypatch):
    app=W.QApplication.instance() or W.QApplication([])
    from PyQt6 import QtCore as C
    original=C.QSettings
    monkeypatch.setattr(C,'QSettings',
                        lambda *_args:original(str(tmp_path/'prefs.ini'),original.Format.IniFormat))
    rom=tmp_path/'synthetic.sms'
    rom.write_bytes(synthetic_rom())
    w=qt_app.MainWindow(rom)
    w.show()
    app.processEvents()
    yield w
    w.close()


def event_record(kind=0x40):
    return S(category='Event',ordinal=0,x=160,y=200,type_id=kind,
             trigger_x=None,raw=bytes(8),details='',name='Piston')


def test_all_pistons_have_two_selectable_graphics_and_recolour(window,monkeypatch):
    p=window.level_panel
    pix=G.QPixmap(16,16)
    pix.fill(G.QColor('#659ABC'))
    monkeypatch.setattr(p,'_sprite',lambda rom,category,ident,**kw:
                        (pix,{'anchor_x':0,'anchor_y':0}) if category=='event' else None)
    for ident,shift in ((0x40,-64),(0x42,-32),(0x46,48)):
        scene=W.QGraphicsScene()
        p.canvas.setScene(scene)
        rec=event_record(ident)
        p._draw_overlays(scene,[rec],p.current_model)
        drawings=[item for item in scene.items()
                  if isinstance(item,W.QGraphicsPixmapItem)]
        assert sorted(round(item.x()) for item in drawings)==sorted((160,160+shift))
        assert p._may_drag_record(('record','Event',0),160+shift+4,204)
        outlines=[item for item in scene.items()
                  if isinstance(item,W.QGraphicsRectItem)
                  and item.data(1)==('record','Event',0)]
        assert len(outlines)==2
        p.select_record(rec)
        assert all(it.pen().color().name().upper()==EVENT_SELECTED_COLOUR.upper()
                   for it in outlines)
        p.select_record(None)
        assert all(it.pen().color().name().upper()==EVENT_BORDER_COLOUR.upper()
                   for it in outlines)


def test_egg_content_outline_highlights_and_resets(window,monkeypatch):
    p=window.level_panel
    scene=W.QGraphicsScene()
    p.canvas.setScene(scene)
    p._terrain_eggs={320:[(320,100)]}
    monkeypatch.setattr(p,'_sprite',lambda *args,**kwargs:None)
    rec=S(category='Egg',ordinal=4,x=320,y=100,type_id=2,
          trigger_x=None,raw=bytes(8),details='',name='Egg')
    p._draw_overlays(scene,[rec],p.current_model)
    outline=next(item for item in scene.items()
                 if isinstance(item,W.QGraphicsRectItem)
                 and item.data(0)==('record','Egg',4))
    p.select_record(rec)
    assert outline.pen().color().name().upper()==EVENT_SELECTED_COLOUR.upper()
    p.select_record(None)
    assert outline.pen().color().name().lower()=='#ef6d70'


def test_structures_scrolling_is_slower_than_screen_gallery(window):
    assert window.level_panel.screen_gallery.verticalScrollBar().singleStep()==16
    editors=window.structures_panel.findChildren(StructureEditor)
    assert editors
    for editor in editors:
        assert editor.gallery.verticalScrollBar().singleStep()==13
        assert editor.preview.verticalScrollBar().singleStep()==13
        assert editor.raw_info.verticalScrollBar().singleStep()==13
        if editor.brush_gallery is not None:
            assert editor.brush_gallery.verticalScrollBar().singleStep()==13
