"""Offscreen editor switching, gallery zoom, and object-drag tests."""
import os
import sys
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

import pytest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtCore as C, QtGui as G, QtWidgets as W

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pfox.gui.qt_app import MainWindow
from pfox.gui.qt_theme import use_theme
from pfox.rom.editor_core import BOSS_IDS
from devtools.synthetic_rom import synthetic_rom


def window(tmp_path):
    app=W.QApplication.instance() or W.QApplication([])
    use_theme(app)
    path=tmp_path/'non_playable.sms'
    path.write_bytes(synthetic_rom())
    w=MainWindow(path)
    w.show()
    app.processEvents()
    return app,w


def test_shortcuts_and_per_layer_independent_gallery_zoom(tmp_path):
    app,w=window(tmp_path)
    try:
        panes=w.structures_panel.bank_panels[0].panes
        a,b=panes[0],panes[1]
        assert a.gallery.iconSize()==C.QSize(76,68)
        assert a.brush_gallery.iconSize()==C.QSize(56,58)
        a.adjust_gallery_zoom('definition',1)
        a.adjust_gallery_zoom('child',-1)
        app.processEvents()
        assert a.definition_zoom_label.text()=='110%'
        assert a.child_zoom_label.text()=='90%'
        assert a.gallery.iconSize().height()==75
        assert a.brush_gallery.iconSize()==C.QSize(50,52)
        assert b.definition_gallery_zoom==100
        # Same structure type, another bank: share zoom preferences.
        assert w.structures_panel.bank_panels[1].panes[0].definition_gallery_zoom==110
        assert w.structures_panel.bank_panels[1].panes[0].child_gallery_zoom==90
        w.tabs.setCurrentWidget(w.level_panel)
        w.structures_shortcut.activated.emit()
        assert w.tabs.currentWidget() is w.structures_panel
        w.level_shortcut.activated.emit()
        assert w.tabs.currentWidget() is w.level_panel
        # The selected brush appears below raw references and takes about 40%
        # of the available right-hand inspector height.
        w.tabs.setCurrentWidget(w.structures_panel)
        app.processEvents()
        assert a.selected_area.mapTo(a.details,C.QPoint(0,0)).y() > a.raw_info.mapTo(a.details,C.QPoint(0,0)).y()
        share=a.selected_area.height()/max(1,a.details.height())
        assert 0.30 <= share <= 0.50
        assert not hasattr(a,'brush_hint')
    finally:
        w.close()


def test_drag_filters_no_egg_boss_screen_or_event_trigger_line(tmp_path):
    app,w=window(tmp_path)
    try:
        pane=w.level_panel
        enemy=SimpleNamespace(category='Enemy',ordinal=101,x=560,y=608,type_id=1)
        event=SimpleNamespace(category='Event',ordinal=102,x=600,y=608,
                              type_id=0x31,trigger_x=480)
        boss=SimpleNamespace(category='Enemy',ordinal=103,x=640,y=608,
                             type_id=next(iter(BOSS_IDS)))
        pane.records=[enemy,event,boss]
        # A record marker is enough to exercise real drag-preview lifecycle;
        # no need to create or relocate a ROM record in this UI-only test.
        for rec in pane.records:
            rect=pane.canvas.scene().addRect(rec.x,rec.y,16,16)
            rect.setData(0,('record',rec.category,rec.ordinal))
            pane._overlay_items.append(rect)
        assert pane._may_drag_record(('record','Enemy',enemy.ordinal),enemy.x,enemy.y)
        assert pane._may_drag_record(('record','Event',event.ordinal),event.x,event.y)
        assert not pane._may_drag_record(('record','Enemy',boss.ordinal),boss.x,boss.y)
        assert not pane._may_drag_record(('record','Event',event.ordinal),event.trigger_x,event.y+8) or event.trigger_x==event.x
        assert not pane._may_drag_record(('record','Egg',0),560,608)
        assert not pane._may_drag_record(None,560,608)
        meta=('record','Enemy',enemy.ordinal)
        pane._start_object_drag(enemy.x,enemy.y,meta)
        assert pane._object_drag is not None
        pane._move_object_drag(enemy.x+32,enemy.y+16,meta)
        with patch.object(w,'perform_edit',return_value=True) as edit:
            pane._finish_object_drag(enemy.x+32,enemy.y+16,meta)
        edit.assert_called_once_with('move_object','enemy',0,enemy.ordinal,enemy.x+32,enemy.y+16)
        assert pane._object_drag is None
        event_meta=('record','Event',event.ordinal)
        pane._start_object_drag(event.x,event.y,event_meta)
        with patch.object(w,'perform_edit',return_value=True) as edit:
            pane._finish_object_drag(event.x+32,event.y+16,event_meta)
        edit.assert_called_once_with('move_object','event',0,event.ordinal,
                                     event.x+32,event.y+16,trigger_x=event.trigger_x+32)
        pane._start_object_drag(enemy.x,enemy.y,meta)
        with patch.object(w,'perform_edit') as edit:
            pane._finish_object_drag(-200,enemy.y,meta)
        edit.assert_not_called()
    finally:
        w.close()


def test_pixel_view_drag_requires_threshold_and_is_opt_in():
    """A plain click remains selection; only a real mouse move starts a drag."""
    from pfox.gui.ui_widgets import PixelView
    app=W.QApplication.instance() or W.QApplication([])
    view=PixelView()
    view.resize(420,350)
    rect=view.scene().addRect(15,15,50,50)
    rect.setData(0,('record','Enemy',12))
    view.scene().setSceneRect(0,0,200,180)
    view.show()
    app.processEvents()
    hits=[]
    view.drag_started.connect(lambda *args:hits.append(('start',args)))
    view.drag_moved.connect(lambda *args:hits.append(('move',args)))
    view.drag_finished.connect(lambda *args:hits.append(('finish',args)))
    view.drag_predicate=lambda meta,x,y:meta==('record','Enemy',12)
    try:
        p=view.mapFromScene(C.QPointF(30,30))
        def make_event(kind,pt,button,buttons):
            return G.QMouseEvent(kind,C.QPointF(pt),button,buttons,
                                 C.Qt.KeyboardModifier.NoModifier)
        press=make_event(C.QEvent.Type.MouseButtonPress,p,
                         C.Qt.MouseButton.LeftButton,C.Qt.MouseButton.LeftButton)
        view.mousePressEvent(press)
        assert hits==[]
        tiny=p+C.QPoint(2,2)
        view.mouseMoveEvent(make_event(C.QEvent.Type.MouseMove,tiny,
                     C.Qt.MouseButton.NoButton,C.Qt.MouseButton.LeftButton))
        assert hits==[]
        far=p+C.QPoint(50,20)
        view.mouseMoveEvent(make_event(C.QEvent.Type.MouseMove,far,
                     C.Qt.MouseButton.NoButton,C.Qt.MouseButton.LeftButton))
        assert [name for name,_ in hits]==['start','move']
        view.mouseReleaseEvent(make_event(C.QEvent.Type.MouseButtonRelease,far,
                     C.Qt.MouseButton.LeftButton,C.Qt.MouseButton.NoButton))
        assert [name for name,_ in hits]==['start','move','finish']
        assert view._drag_candidate is None
    finally:
        view.close()
