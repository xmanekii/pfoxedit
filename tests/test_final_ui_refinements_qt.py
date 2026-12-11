"""Optional offscreen checks for the final UI and painting interaction tweaks."""
import os
import sys
from collections import Counter
from pathlib import Path

import pytest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtCore as C, QtGui as G, QtWidgets as W, QtTest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ui_levels import LevelPanel
from ui_structures import StructuresPanel
from ui_widgets import ArtworkPreview
from ui_data import GameDataPanel
from qt_theme import use_theme


def app_instance():
    app=W.QApplication.instance() or W.QApplication([])
    use_theme(app)
    return app


class NoRomHost:
    document=None


def test_structure_child_single_click_does_not_navigate_but_double_click_does():
    app_instance()
    panel=StructuresPanel(NoRomHost())
    pane=panel.bank_panels[0].panes[0]
    visited=[]
    pane.owner.navigate=lambda kind,ident:visited.append((kind,ident))
    try:
        data=('child',0,0x18)
        pane._ctrl_in_preview=False
        pane.preview_clicked(10,10,data)
        assert visited==[]
        pane.preview_double_clicked(10,10,data)
        assert visited==[('Screen',0x18)]
        # Ctrl+double-click itself is filtered by PixelView (tested in
        # test_mouse_controls_qt); stale focus state cannot block browsing.
        pane._ctrl_in_preview=True
        pane.preview_double_clicked(10,10,data)
        assert visited==[('Screen',0x18),('Screen',0x18)]
        assert 'Double-click' in pane.preview_help.text()
    finally:
        panel.close()


def test_warp_panel_is_compact_and_write_disabled_when_mapping_invalid():
    app_instance()
    panel=GameDataPanel(NoRomHost())
    try:
        assert panel.findChildren(W.QGroupBox)[0].title()=='Warp thresholds'
        for box,value in zip(panel.threshold_boxes,(1,2,4,5,8,11,16)):
            box.setValue(value)
        assert panel.preview.text().count('\n')==7
        assert panel.preview.sizePolicy().verticalPolicy()==W.QSizePolicy.Policy.Fixed
        assert panel.reset_button.height()==panel.write_button.height()
        assert not panel.write_button.isEnabled()  # no ROM open
        panel.offset.setValue(0x16)
        assert 'Undefined level' in panel.preview.text()
        assert not panel.write_button.isEnabled()
        assert '$2CA6C' not in panel.findChildren(W.QGroupBox)[0].title()
    finally:
        panel.close()


def test_integer_scale_and_noninteractive_selected_object_preview():
    app_instance()
    preview=ArtworkPreview(integer_scale=True)
    preview.resize(170,170)
    src=G.QPixmap(20,20)
    src.fill(G.QColor('#FF00CC'))
    visited=[]
    preview.activated.connect(lambda:visited.append(True))
    preview.set_artwork(src)
    preview.set_interactive(False)
    preview.show()
    W.QApplication.processEvents()
    try:
        assert preview.pixmap().width()==140  # 7x whole-pixel enlargement
        QtTest.QTest.mouseClick(preview,C.Qt.MouseButton.LeftButton)
        assert visited==[]
        preview.set_interactive(True)
        QtTest.QTest.mouseClick(preview,C.Qt.MouseButton.LeftButton)
        assert visited==[True]
    finally:
        preview.close()


def test_only_modified_gallery_counts_and_tooltips_updated():
    app_instance()
    class FakeIndex:
        def capacity(self,*args):return 10
        def count(self,bank,kind,ident):return {1:7,2:4,3:6}.get(ident,0)
    class FakeHost:
        document=object()
        def index(self):return FakeIndex()
    panel=LevelPanel(FakeHost())
    try:
        panel._gallery_counts=Counter({1:3,2:2,3:5})
        panel._gallery_counts_key=(0,5)
        for ident in (1,2,3):
            item=W.QListWidgetItem(f'${ident:02X}')
            item.setData(C.Qt.ItemDataRole.UserRole,ident)
            item.setToolTip('Before')
            panel.screen_gallery.addItem(item)
        unchanged=panel.screen_gallery.item(2)
        class FakeModel:bank=5
        panel.update_screen_gallery_counts(1,2,FakeModel())
        assert panel._gallery_counts=={1:2,2:3,3:5}
        assert '2 in this level' in panel.screen_gallery.item(0).toolTip()
        assert '3 in this level' in panel.screen_gallery.item(1).toolTip()
        assert panel.screen_gallery.item(2) is unchanged
        assert unchanged.toolTip()=='Before'
        assert '3 unique screens' in panel.screen_gallery_hint.text()
    finally:
        panel.close()
