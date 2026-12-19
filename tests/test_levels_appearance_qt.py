"""Offscreen tests for Levels split, zoom, navigation and Preferences."""
import os
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
import pytest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtWidgets as W, QtCore as C
from devtools.synthetic_rom import synthetic_rom
from pfox.gui import qt_app
from pfox.gui.qt_theme import use_theme
from pfox.rom.structure_library import bank_for_level


@pytest.fixture
def qt_window(tmp_path,monkeypatch):
    app=W.QApplication.instance() or W.QApplication([])
    use_theme(app)
    # Avoid modifying any user's real pfoxedit preferences during tests.
    original=C.QSettings
    prefs_path=tmp_path/'prefs.ini'
    monkeypatch.setattr(C,'QSettings',lambda *_args:original(str(prefs_path),original.Format.IniFormat))
    rom=tmp_path/'synthetic.sms'
    rom.write_bytes(synthetic_rom())
    window=qt_app.MainWindow(rom)
    window.show()
    app.processEvents()
    yield app,window,prefs_path
    window.close()


def test_zoom_split_persist_and_gallery_double_click(qt_window):
    app,w,settings_path=qt_window
    p=w.level_panel
    assert not hasattr(p,'show_grid')
    assert p.sidebar_split.orientation()==C.Qt.Orientation.Vertical
    assert p.screen_gallery.verticalScrollBarPolicy()!=C.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert p.screen_zoom_label.text()=='160%'
    assert p.screen_gallery.iconSize()==C.QSize(90,93)
    p.adjust_screen_zoom(1)
    assert p.screen_zoom_label.text()=='170%'
    assert p.screen_gallery.iconSize()==C.QSize(95,99)
    assert p.screen_gallery.item(0).icon().isNull() is False
    p.level_box.setCurrentIndex(1)
    assert p.screen_zoom==170
    item=p.screen_gallery.item(2)
    expected=item.data(C.Qt.ItemDataRole.UserRole)
    p.screen_gallery.itemDoubleClicked.emit(item)
    assert w.structures_panel.current_location()==(bank_for_level(p.level),'Screen',expected)
    p.sidebar_split.setSizes([390,260])
    p._remember_screen_split(0,1)
    saved_fraction=p._screens_height_percent
    assert w.settings.value('levels/screens_zoom',type=int)==170
    assert w.settings.value('levels/screens_height_percent',type=int)==saved_fraction
    w.settings.sync()
    new=qt_app.MainWindow(w.document.source_path)
    try:
        assert new.level_panel.screen_zoom==170
        assert new.level_panel._screens_height_percent==saved_fraction
    finally:
        new.close()


def test_switching_worlds_in_the_same_bank_refreshes_existing_screen_icons(qt_window):
    _,window,_=qt_window
    panel=window.level_panel
    assert bank_for_level(0)==bank_for_level(3)
    colours={'1':(90,40,10),'2':(10,80,120)}

    def render(_bank,_kind,_ident,world):
        return Image.new('RGB',(256,224),colours[world])

    with patch.object(window.renderer(),'render',side_effect=render):
        panel.adjust_screen_zoom(1)
        item=panel.screen_gallery.item(0)
        for level,world in ((0,'1'),(3,'2'),(0,'1')):
            panel.level_box.setCurrentIndex(level)
            assert panel.screen_gallery.item(0) is item
            image=item.icon().pixmap(panel.screen_gallery.iconSize()).toImage()
            assert image.pixelColor(image.width()//2,image.height()//2).getRgb()[:3]==colours[world]


def test_preferences_immediate_toggles_and_restore_defaults(qt_window,monkeypatch):
    app,w,_=qt_window
    assert [a.text().replace('&','') for a in w.menuBar().actions()][-2:] == ['Preferences','Help']
    p=w.level_panel
    assert w.appearance['screen_grid']
    assert w.appearance['event_sprites']
    assert w.appearance['aligned_egg_lines_only']
    assert not w.appearance['event_trigger_lines']
    assert p.show_objects.isChecked()
    dialog=w.create_appearance_dialog()
    try:
        checks={c.text():c for c in dialog.findChildren(W.QCheckBox)}
        assert len(checks)==5
        assert checks['Show void destination text in PNG export'].isChecked()
        checks['Show void destination text in PNG export'].setChecked(False)
        checks['Show screen grid'].setChecked(False)
        checks['Draw event object sprites'].setChecked(False)
        checks['Only show egg-content lines for aligned eggs & unassigned contents'].setChecked(False)
        checks['Draw object trigger lines'].setChecked(True)
        assert w.appearance == {
            'screen_grid':False, 'event_sprites':False,
            'aligned_egg_lines_only':False, 'event_trigger_lines':True,
            'void_destination_text':False,
        }
        assert p.show_objects.isChecked()
        reset=next(b for b in dialog.findChildren(W.QPushButton) if b.text()=='Restore defaults')
        reset.click()
        assert w.appearance == {
            'screen_grid':True, 'event_sprites':True,
            'aligned_egg_lines_only':True, 'event_trigger_lines':False,
            'void_destination_text':True,
        }
    finally:
        dialog.close()


def test_single_egg_guides_can_hide_without_hiding_egg_sprite(qt_window,monkeypatch):
    app,w,_=qt_window
    p=w.level_panel
    rec=SimpleNamespace(category='Egg',ordinal=5,x=320,y=None,type_id=2)
    with patch.object(p,'_draw_egg_guide') as draw:
        p._terrain_eggs={320:[(320,256)]}
        w.appearance['aligned_egg_lines_only']=True
        p._draw_overlays(p.canvas.scene(),[rec],p.current_model)
        assert draw.call_count==1
        assert draw.call_args.kwargs['draw_line'] is False
        p._terrain_eggs={320:[(320,256),(320,480)]}
        draw.reset_mock()
        p._draw_overlays(p.canvas.scene(),[rec],p.current_model)
        assert [call.kwargs['draw_line'] for call in draw.call_args_list] == [True,False]

        p._terrain_eggs={}
        draw.reset_mock()
        p._draw_overlays(p.canvas.scene(),[rec],p.current_model)
        assert draw.call_count==1
        assert draw.call_args.args[2] is None
        assert draw.call_args.kwargs['draw_line'] is True
