"""Offscreen checks for the void and interaction UI changes."""
import os
from pathlib import Path
from unittest.mock import patch

import pytest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtCore as C, QtGui as G, QtWidgets as W

from devtools.synthetic_rom import synthetic_rom
from pfox.gui.qt_app import MainWindow
from pfox.gui.qt_theme import use_theme


def window(tmp_path):
    app=W.QApplication.instance() or W.QApplication([])
    use_theme(app)
    path=tmp_path/'fixture.sms'
    path.write_bytes(synthetic_rom())
    w=MainWindow(path)
    w.show()
    app.processEvents()
    return app,w


def test_help_guard_egg_palette_escape_and_scroll_cursor(tmp_path):
    app,w=window(tmp_path)
    try:
        help_actions=w.menuBar().actions()[-1].menu().actions()
        assert [a.text() for a in help_actions]==['About']
        assert help_actions[0].shortcut().toString()=='F1'
        with patch.object(w,'create_about_dialog') as dialog:
            help_actions[0].trigger()
            dialog.return_value.exec.assert_called_once()
        assert w.tabs.tabText(2)=='Void rules'
        p=w.level_panel
        assert 'Egg content' in [group.title() for group in p.findChildren(W.QGroupBox)]
        desc=p.current_model.descriptors[p.level]
        assert p.canvas.scene().sceneRect().width()==desc.guard_start*256
        assert p.canvas.horizontalScrollBar().cursor().shape()==C.Qt.CursorShape.ArrowCursor
        p.select_screen_brush(0)
        assert p.tool=='Screen'
        p.escape_shortcut.activated.emit()
        assert p.tool=='Select'
        assert not p.screen_brush_selected
        assert not p.screen_gallery.selectedItems()
        count=len(p.canvas.scene().items())
        p._draw_egg_guide(p.canvas.scene(),32,100,None,None,G.QColor('red'),b'')
        assert len(p.canvas.scene().items())==count
    finally:
        w.close()


def test_return_inside_record_spinbox_applies_edit(tmp_path):
    app,w=window(tmp_path)
    try:
        pane=w.level_panel
        editor=pane.edit_x.findChild(W.QLineEdit)
        assert editor is not None
        with patch.object(pane,'apply_record') as apply:
            event=G.QKeyEvent(C.QEvent.Type.KeyPress,C.Qt.Key.Key_Return,
                              C.Qt.KeyboardModifier.NoModifier)
            W.QApplication.sendEvent(editor,event)
            apply.assert_called_once()
    finally:
        w.close()


def test_undefined_void_rules_confirmation(tmp_path):
    app,w=window(tmp_path)
    try:
        panel=w.game_data_panel
        thresholds=(1,2,4,5,8,11,16)
        with patch.object(w.document,'warp_settings',return_value=(thresholds,0x15)):
            panel.reload()
            panel.offset.setValue(0x16)
            assert panel.write_button.isEnabled()
            assert panel.write_button.text()=='Apply void rules'
            assert 'Undefined level' in panel.preview.text()
            with (patch.object(W.QMessageBox,'question',return_value=W.QMessageBox.StandardButton.No) as prompt,
                  patch.object(w,'perform_edit') as edit):
                panel.write()
                edit.assert_not_called()
                assert prompt.call_args.args[2]==(
                    'These void rules will cause some voids to point to undefined level data, '
                    'resulting in unpredictable and glitchy behaviour. Continue anyway?')
            with (patch.object(W.QMessageBox,'question',return_value=W.QMessageBox.StandardButton.Yes),
                  patch.object(w,'perform_edit',return_value=False) as edit):
                panel.write()
                edit.assert_called_once_with('update_warp_logic',thresholds,0x16)
    finally:
        w.close()
