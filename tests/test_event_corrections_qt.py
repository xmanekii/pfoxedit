"""Regression tests for event selection and displaced boss artwork (Qt)."""
from __future__ import annotations

import os
from types import SimpleNamespace as Record

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
W = pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtGui as G

from pfox.gui.ui_levels import LevelPanel


_QT_APP = None


def _panel():
    # Keep QApplication alive for the test widget's whole lifetime.
    global _QT_APP
    _QT_APP = W.QApplication.instance() or W.QApplication([])
    host = Record(document=Record(build_rom=lambda: bytes(0x40000)))
    return LevelPanel(host)


def _record(category, ordinal, type_id, x):
    return Record(category=category, ordinal=ordinal, type_id=type_id,
                  x=x, y=96, name='object', details='object',
                  trigger_x=None, raw=bytes(8))


def _rect(scene, record, *, artwork_border=False):
    item=scene.addRect(record.x,record.y,16,16)
    slot=1 if artwork_border else 0
    item.setData(slot,('record',record.category,record.ordinal))
    return item


def _color(item):
    return item.pen().color().name().lower()


def test_event_art_border_and_marker_reset_after_selecting_another_record():
    panel=_panel()
    scene=panel.canvas.scene()
    event_a=_record('Event',1,0x31,32)
    event_b=_record('Event',2,0x33,64)
    enemy=_record('Enemy',3,0x03,96)
    a_marker=_rect(scene,event_a)
    a_border=_rect(scene,event_a,artwork_border=True)
    b_marker=_rect(scene,event_b)
    b_border=_rect(scene,event_b,artwork_border=True)
    enemy_marker=_rect(scene,enemy)

    panel.select_record(event_a)
    assert _color(a_marker)=='#ffe04d'
    assert _color(a_border)=='#ffe04d'
    assert _color(b_marker)=='#7ad1cf'
    assert _color(b_border)=='#7ad1cf'

    panel.select_record(event_b)
    assert _color(a_marker)=='#7ad1cf'
    assert _color(a_border)=='#7ad1cf'
    assert _color(b_marker)=='#ffe04d'
    assert _color(b_border)=='#ffe04d'

    panel.select_record(enemy)
    assert _color(a_border)=='#7ad1cf'
    assert _color(b_border)=='#7ad1cf'
    assert _color(enemy_marker)=='#ff56cb'

    panel.select_record(None)
    assert _color(a_marker)=='#7ad1cf'
    assert _color(b_marker)=='#7ad1cf'
    assert _color(enemy_marker)=='#a776dd'
    panel.close()


def test_boss_record_has_clickable_marker_but_no_sprite_in_level(monkeypatch):
    panel=_panel()
    import pfox.gui.ui_levels as levels
    monkeypatch.setattr(levels,'egg_tiles_for_level',lambda model: {})
    calls=[]
    def fake_sprite(rom,category,ident,*,palette_icon=False):
        calls.append((category,ident))
        return G.QPixmap(32,64), {'anchor_x':0,'anchor_y':0}
    monkeypatch.setattr(panel,'_sprite',fake_sprite)
    boss=_record('Enemy',4,0x08,64)
    scene=panel.canvas.scene()
    panel._draw_overlays(scene,[boss],None)
    assert not calls
    markers=[it for it in scene.items() if isinstance(it,W.QGraphicsRectItem)
             and it.data(0)==('record','Enemy',4)]
    assert len(markers)==1
    assert markers[0].rect().width()==16
    assert markers[0].rect().height()==16
    panel.close()


def test_redundant_palette_instructions_removed_and_empty_state_is_short():
    panel=_panel()
    labels=[item.text() for item in panel.palettes_content.findChildren(W.QLabel)]
    assert not any('Click a sprite to choose' in text for text in labels)
    assert not any('Click an object to select' in text for text in labels)
    assert not any('Ctrl+click paints screens' in text for text in labels)
    assert panel.selected_screen_name.text()=='None selected'
    panel.select_record(None)
    assert panel.info.toPlainText()=='None selected'
    panel.close()
