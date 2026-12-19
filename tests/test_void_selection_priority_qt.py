"""Void hit targets must not mask overlapping gameplay objects."""
import os
from types import SimpleNamespace as Record
import pytest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
W=pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtCore as C
from pfox.gui.ui_levels import LevelPanel


@pytest.mark.parametrize('category',('Enemy','Event'))
@pytest.mark.parametrize('void_first',(True,False))
@pytest.mark.parametrize('void_type',(0x19,0x87))
def test_void_overlap_selection(category,void_first,void_type,monkeypatch):
    app=W.QApplication.instance() or W.QApplication([])
    host=Record(document=Record(build_rom=lambda:bytes(0x40000)))
    panel=LevelPanel(host)
    panel._terrain_eggs={}
    monkeypatch.setattr(panel,'_sprite',lambda *args,**kwargs:None)
    def record(kind,ident):
        return Record(category=kind,ordinal=0,type_id=ident,x=64,y=96,
                      name=kind,details='',trigger_x=None,raw=bytes(8))
    void=record('Void entrance',void_type)
    obj=record(category,0x03)
    scene=panel.canvas.scene()
    try:
        panel._draw_overlays(scene,[void,obj] if void_first else [obj,void],None)
        assert panel.canvas._click_data(C.QPointF(72,104))==('record',category,0)
        assert panel.canvas._click_data(C.QPointF(88,104))==('record','Void entrance',0)
        from PyQt6 import QtGui as G
        from pfox.support.void_geometry import VOID_PURPLE, VOID_SELECTED
        box=next(it for it in scene.items() if isinstance(it,W.QGraphicsRectItem)
                 and it.data(0)==('record','Void entrance',0))
        panel.select_record(void)
        assert box.pen().color()==G.QColor(VOID_SELECTED)
        panel.select_record(None)
        if void_type==0x87:
            assert box.pen().color()==G.QColor(*VOID_PURPLE)
        else:
            assert box.pen().style()==C.Qt.PenStyle.NoPen
    finally:
        panel.close()
