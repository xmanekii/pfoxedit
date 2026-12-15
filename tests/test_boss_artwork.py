"""Boss marker snapping and artwork anchors in Levels coordinates."""

import pytest

from pfox.support.boss_artwork import boss_art_origin, snap_boss_marker
from pfox.support.object_drag import drag_position


@pytest.mark.parametrize('type_id, expected', (
    (0x08, (672, 352)),
    (0x11, (512, 248)),
    (0x0C, (752, 248)),
    (0x16, (672, 240)),
))
def test_boss_paint_and_drag_share_marker_snapping(type_id, expected):
    assert snap_boss_marker(679, 364, type_id) == expected
    assert drag_position(683, 369, (4, 5), 1024, boss_type=type_id) == expected
    assert drag_position(1027, 369, (0, 5), 1024, boss_type=type_id) is None


@pytest.mark.parametrize('type_id, y, helper, expected', (
    (0x08, 240, False, (432, 240)),
    (0x11, 248, False, (352, 360)),
    (0x11, 248, True, (432, 360)),
    (0x0C, 248, False, (320, 360)),
    (0x0C, 248, True, (472, 296)),
    (0x16, 240, False, (400, 240)),
    (0x16, 240, True, (432, 360)),
))
def test_boss_and_helper_artwork_uses_band_relative_anchors(type_id, y, helper, expected):
    assert boss_art_origin(512, y, type_id, 32, 40, helper=helper) == expected


def test_levels_boss_overlays_and_controls(tmp_path, monkeypatch):
    import os
    from pathlib import Path

    rom = Path(os.environ.get('PSYCHO_FOX_ROM', '/mnt/data/Psycho Fox.sms'))
    if not rom.is_file():
        pytest.skip('Specify PSYCHO_FOX_ROM')
    monkeypatch.setenv('QT_QPA_PLATFORM', 'offscreen')
    pytest.importorskip('PyQt6.QtWidgets')
    from PyQt6 import QtCore as C, QtGui as G, QtTest as T, QtWidgets as W

    from pfox.gui.qt_app import MainWindow

    def assert_boss_artwork(items, sprite_count, lock_x):
        sprites = [it for it in items if isinstance(it, W.QGraphicsPixmapItem)]
        guides = [it for it in items if isinstance(it, W.QGraphicsLineItem)]
        assert len(sprites) == sprite_count
        assert len(guides) == sprite_count + 1
        for guide in guides:
            assert guide.pen().style() == C.Qt.PenStyle.DotLine
            assert guide.acceptedMouseButtons() == C.Qt.MouseButton.NoButton
        segments = [C.QLineF(it.mapToScene(it.line().p1()), it.mapToScene(it.line().p2()))
                    for it in guides]
        assert C.QLineF(lock_x, 0, lock_x, 672) in segments
        for sprite in sprites:
            border, = sprite.childItems()
            assert isinstance(border, W.QGraphicsRectItem)
            assert border.rect() == sprite.boundingRect()
            assert border.pen().style() == C.Qt.PenStyle.SolidLine
            bounds = sprite.sceneBoundingRect()
            y = bounds.center().y()
            assert C.QLineF(bounds.right(), y, lock_x, y) in segments

    settings = C.QSettings
    monkeypatch.setattr(C, 'QSettings', lambda *_: settings(
        str(tmp_path / 'preferences.ini'), settings.Format.IniFormat))
    monkeypatch.setattr(W.QMessageBox, 'question', lambda *_: W.QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(W.QMessageBox, 'warning', lambda *_: pytest.fail('Unexpected editor warning'))
    app = W.QApplication.instance() or W.QApplication([])
    window = MainWindow(rom.resolve())
    window.boss_warning_shown = True
    try:
        window.show()
        panel = window.level_panel
        panel.canvas.setFocus()
        app.processEvents()
        assert panel.level_box.itemText(0) == '[$00] 1-1'
        assert panel.level_box.itemText(21) == '[$15] Warp 1'
        assert panel.level_box.itemText(28) == '[$1C] Warp 8'
        ctrl = C.Qt.KeyboardModifier.ControlModifier
        T.QTest.keyClick(panel.canvas, C.Qt.Key.Key_Plus, ctrl)
        assert panel.canvas.scale_factor == 2
        T.QTest.keyClick(panel.canvas, C.Qt.Key.Key_Minus, ctrl)
        assert panel.canvas.scale_factor == 1
        wheel = G.QWheelEvent(C.QPointF(5, 5), C.QPointF(5, 5), C.QPoint(),
                              C.QPoint(0, 120), C.Qt.MouseButton.NoButton,
                              ctrl, C.Qt.ScrollPhase.NoScrollPhase, False)
        panel.canvas.wheelEvent(wheel)
        assert panel.canvas.scale_factor == 1

        for level, ident, sprite_count in ((2, 0x11, 2), (5, 0x0C, 2),
                                           (8, 0x08, 1), (20, 0x16, 2)):
            panel.level_box.setCurrentIndex(level)
            rec = next(r for r in panel.records if r.category == 'Enemy' and r.type_id == ident)
            tag = ('record', 'Enemy', rec.ordinal)
            assert_boss_artwork(
                [it for it in panel.canvas.scene().items() if tag in (it.data(0), it.data(1))],
                sprite_count, rec.x + 16)

            target = snap_boss_marker(1601, 303, ident)
            panel._start_object_drag(rec.x + 8, rec.y + 8, tag)
            panel._move_object_drag(1609, 311, tag)
            assert panel._object_drag['position'] == target
            assert_boss_artwork(
                [it for it, _, _ in panel._object_drag['preview']] + [panel._object_drag['guide']],
                sprite_count, target[0] + 16)
            panel._finish_object_drag(1609, 311, tag)
            assert any((r.x, r.y) == target for r in panel.records
                       if r.category == 'Enemy' and r.type_id == ident)

            panel.select_object_brush('Boss', ident)
            target = snap_boss_marker(2372, 544, ident)
            panel.move_ghost(2372, 544)
            assert (panel.ghost.x(), panel.ghost.y()) == target
            assert_boss_artwork(panel.ghost.childItems(), sprite_count, target[0] + 16)
            panel.click_canvas(2372, 544, None)
            assert any((r.x, r.y) == target for r in panel.records
                       if r.category == 'Enemy' and r.type_id == ident)
    finally:
        window.hide()
        window.deleteLater()
        app.processEvents()
