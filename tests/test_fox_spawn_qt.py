"""Offscreen UI regression checks for editable native Fox starting-height bands."""
from pathlib import Path
import os

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtWidgets as W, QtCore as C

from devtools.synthetic_rom import synthetic_rom
from pfox.gui import qt_app
from pfox.support.fox_spawn import atlas_spawn_y


@pytest.fixture
def spawn_window(tmp_path,monkeypatch):
    app=W.QApplication.instance() or W.QApplication([])
    original=C.QSettings
    monkeypatch.setattr(C,'QSettings',lambda *_:original(
        str(tmp_path/'preferences.ini'),original.Format.IniFormat))
    data=bytearray(synthetic_rom())
    data[0x4405:0x4405+29]=bytes([3]*21+[1]*8)
    path=tmp_path/'synthetic.sms'
    path.write_bytes(data)
    w=qt_app.MainWindow(path)
    w.show()
    app.processEvents()
    yield w
    w.close()


def test_fox_band_field_is_named_and_other_coordinates_stay_read_only(spawn_window):
    p=spawn_window.level_panel
    rec=next(r for r in p.records if r.category=='Fox spawn')
    assert rec.y==592
    p.select_record(rec)
    assert p.type_label.text()=='Spawn Y band'
    assert p.edit_type.minimum()==1 and p.edit_type.maximum()==3
    assert p.edit_type.isEnabled()
    assert not p.edit_x.isEnabled()
    assert not p.edit_y.isEnabled()
    assert not p.delete_button.isEnabled()
    p.edit_type.setValue(1)
    p.apply_record()
    assert spawn_window.document.build_rom()[0x4405]==1
    assert next(r for r in p.records if r.category=='Fox spawn').y==144
    other=next((r for r in p.records if r.category=='Warp exit'),None)
    p.select_record(other)
    assert p.edit_type.minimum()==0 and p.edit_type.maximum()==255
    assert p.type_label.text() in ('Type / contents','Destination level')


def test_fox_drag_snaps_vertically_and_never_changes_x(spawn_window):
    p=spawn_window.level_panel
    rec=next(r for r in p.records if r.category=='Fox spawn')
    assert rec.y==592
    meta=('record','Fox spawn',0)
    assert p._may_drag_record(meta,rec.x+8,rec.y+8)
    p._start_object_drag(rec.x+8,rec.y+8,meta)
    assert p._object_drag is not None
    p._move_object_drag(rec.x+300,atlas_spawn_y(0,2)+8,meta)
    assert p._object_drag['position']==(rec.x,368)
    p._finish_object_drag(rec.x+300,atlas_spawn_y(0,2)+8,meta)
    assert p._object_drag is None
    assert spawn_window.document.build_rom()[0x4405]==2
    new_rec=next(r for r in p.records if r.category=='Fox spawn')
    assert (new_rec.x,new_rec.y)==(112,368)
    assert spawn_window.document.undo()
    assert spawn_window.document.build_rom()[0x4405]==3


def test_warp_drag_keeps_warp_specific_offset(spawn_window):
    p=spawn_window.level_panel
    p.level_box.setCurrentIndex(21)
    rec=next(r for r in p.records if r.category=='Fox spawn')
    assert rec.y==16
    meta=('record','Fox spawn',0)
    p._start_object_drag(rec.x+3,rec.y+4,meta)
    p._finish_object_drag(rec.x+3,atlas_spawn_y(21,3)+4,meta)
    assert spawn_window.document.build_rom()[0x4405+21]==3
    assert next(r for r in p.records if r.category=='Fox spawn').y==464


def test_fox_spawn_uses_artwork_outline_not_triangle_or_letter(spawn_window):
    from PyQt6 import QtGui as G
    from pfox.gui.ui_levels import FOX_BORDER_COLOUR, FOX_SELECTED_COLOUR

    p=spawn_window.level_panel
    rec=next(r for r in p.records if r.category=='Fox spawn')
    meta=('record','Fox spawn',0)
    fox_items=[it for it in p.canvas.scene().items() if it.data(0)==meta]
    assert not any(isinstance(it,W.QGraphicsPolygonItem) for it in fox_items)
    assert not any(isinstance(it,W.QGraphicsTextItem) for it in fox_items)
    sprite=next(it for it in fox_items if isinstance(it,W.QGraphicsPixmapItem))
    border=next(it for it in fox_items if isinstance(it,W.QGraphicsRectItem))
    assert border.rect().width()==sprite.pixmap().width()
    assert border.rect().height()==sprite.pixmap().height()
    assert border.rect().topLeft()==sprite.pos()
    assert border.pen().color()==G.QColor(FOX_BORDER_COLOUR)
    assert p._may_drag_record(meta,rec.x+8,rec.y+24)

    p.select_record(rec)
    assert border.pen().color()==G.QColor(FOX_SELECTED_COLOUR)
    assert border.pen().widthF()>2
    p.select_record(None)
    assert border.pen().color()==G.QColor(FOX_BORDER_COLOUR)
    assert border.pen().widthF()==2


def test_fox_drag_preview_outline_follows_full_sprite(spawn_window):
    from pfox.gui.ui_levels import FOX_SELECTED_COLOUR
    from PyQt6 import QtGui as G

    p=spawn_window.level_panel
    rec=next(r for r in p.records if r.category=='Fox spawn')
    meta=('record','Fox spawn',0)
    p._start_object_drag(rec.x+8,rec.y+8,meta)
    try:
        preview=p._object_drag['preview']
        pix=next(it.pixmap() for it,_,_ in preview
                 if isinstance(it,W.QGraphicsPixmapItem))
        border=next(it for it,_,_ in preview
                    if isinstance(it,W.QGraphicsRectItem))
        assert border.rect().size().width()==pix.width()
        assert border.rect().size().height()==pix.height()
        assert border.pen().color()==G.QColor(FOX_SELECTED_COLOUR)
    finally:
        p._cancel_object_drag()
