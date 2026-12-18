import os
from types import SimpleNamespace as NS

import pytest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
W=pytest.importorskip('PyQt6.QtWidgets')
from pfox.gui.ui_levels import LevelPanel, WARP_BORDER_COLOUR, WARP_SELECTED_COLOUR


def test_warp_pipe_and_line_share_selection_and_reset():
    app=W.QApplication.instance() or W.QApplication([])
    panel=LevelPanel(NS(document=NS(build_rom=lambda:bytes(0x40000))))
    panel._terrain_eggs={}
    panel.level=0x15
    rows=[[0]*16 for _ in range(14)]
    rows[2][3:5]=[0x98,0x99]
    model=NS(current_level=0x15,descriptors={0x15:NS(guard_start=1)},
             get_screen=lambda d,s,b:NS(meta=rows if b==0 else [[0]*16 for _ in range(14)]))
    def record(i,x):
        return NS(category='Warp exit',ordinal=i,x=x,y=None,type_id=0,
                  name='Exit → 1-1',details='',raw=b'\x00\x00',trigger_x=None)
    a,b=record(0,48),record(1,64)
    scene=panel.canvas.scene()
    panel._draw_overlays(scene,[a,b],model)
    def items(i):
        return [it for it in scene.items() if isinstance(it,(W.QGraphicsRectItem,W.QGraphicsLineItem))
                and it.data(0)==('record','Warp exit',i)]
    assert len(items(0))==2 and len(items(1))==1
    box=next(it for it in items(0) if isinstance(it,W.QGraphicsRectItem))
    assert (box.rect().x(),box.rect().y(),box.rect().width(),box.rect().height())==(48,32,32,16)
    panel.select_record(a)
    assert all(it.pen().color().name()==WARP_SELECTED_COLOUR.lower() for it in items(0))
    panel.select_record(b)
    assert all(it.pen().color().name()==WARP_BORDER_COLOUR.lower() for it in items(0))
    panel.select_record(None)
    assert all(it.pen().color().name()==WARP_BORDER_COLOUR.lower() for it in items(1))
