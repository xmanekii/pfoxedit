"""Optional offscreen UI regression tests for structure navigation and dark mode."""
from pathlib import Path
import os
import sys
import pytest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtWidgets as W, QtCore as C, QtGui as G, QtTest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from qt_app import MainWindow
from ui_widgets import ArtworkPreview
from ui_levels import LevelPanel
from ui_structures import StructuresPanel
from qt_theme import use_theme


def test_default_level_zoom_and_clickable_artwork_without_rom():
    app=W.QApplication.instance() or W.QApplication([])
    use_theme(app)
    class NoRomHost:
        document=None
    level=LevelPanel(NoRomHost())
    assert level.zoom_index==2
    assert level.zoom_box.currentText()=='100%'
    level.close()
    preview=ArtworkPreview()
    preview.resize(170,170)
    preview.show()
    fired=[]
    preview.activated.connect(lambda:fired.append(True))
    QtTest.QTest.mouseClick(preview,C.Qt.MouseButton.LeftButton)
    assert not fired
    px=G.QPixmap(16,16)
    px.fill(G.QColor('#0055cc'))
    preview.set_artwork(px)
    QtTest.QTest.mouseClick(preview,C.Qt.MouseButton.LeftButton)
    assert fired==[True]
    preview.set_artwork(None)
    QtTest.QTest.mouseClick(preview,C.Qt.MouseButton.LeftButton)
    assert fired==[True]
    preview.close()


def test_theme_is_always_dark():
    app=W.QApplication.instance() or W.QApplication([])
    use_theme(app)
    p=app.palette()
    assert p.color(G.QPalette.ColorRole.Window).name().lower()=='#242424'
    assert p.color(G.QPalette.ColorRole.Base).name().lower()=='#191919'


def test_inline_bank_selector_and_history_button_alignment_without_rom():
    app=W.QApplication.instance() or W.QApplication([])
    use_theme(app)
    class NoRomHost:
        document=None
    panel=StructuresPanel(NoRomHost())
    panel.resize(1450,850)
    panel.show()
    app.processEvents()
    try:
        assert isinstance(panel.tabs,W.QStackedWidget)
        assert panel.tabs.count()==3
        for index,bank_id in enumerate((5,6,7)):
            bank=panel.bank_panels[index]
            selector=bank.bank_selector
            assert bank.tabs.cornerWidget(C.Qt.Corner.TopLeftCorner) is selector
            assert selector.count()==3
            # The dropdown on every page reflects the active bank, even when
            # its owning page is hidden. All must agree, not each show its own.
            assert selector.currentData()==5
            assert selector.itemText(2)=='Bank 7 (worlds 5, 7, warp)'
        bank=panel.bank_panels[0]
        assert panel.back_shortcut.key().toString()=='Alt+Left'
        assert panel.forward_shortcut.key().toString()=='Alt+Right'
        assert panel.back_shortcut.context()==C.Qt.ShortcutContext.WidgetWithChildrenShortcut
        bank.tabs.setCurrentIndex(0)
        app.processEvents()
        x_screen=bank.panes[0].history_back.mapToGlobal(C.QPoint(0,0)).x()
        bank.tabs.setCurrentIndex(1)
        app.processEvents()
        x_half=bank.panes[1].history_back.mapToGlobal(C.QPoint(0,0)).x()
        assert x_screen==x_half  # Name lengths cannot shift fixed history buttons.
        bank.bank_selector.setCurrentIndex(2)
        app.processEvents()
        assert panel.tabs.currentWidget() is panel.bank_panels[2]
        assert panel.current_location()==(7,'Screen',0)
        for page in panel.bank_panels:
            assert page.bank_selector.currentData()==7
            assert page.bank_selector.currentText().startswith('Bank 7 (')

        # Regression: previously returning to Bank 5 revealed its hidden combo
        # still set to Bank 7, so choosing Bank 7 again emitted no change.
        panel.bank_panels[2].bank_selector.setCurrentIndex(0)
        app.processEvents()
        assert panel.current_location()==(5,'Screen',0)
        for page in panel.bank_panels:
            assert page.bank_selector.currentData()==5
            assert page.bank_selector.currentText().startswith('Bank 5 (')
        panel.bank_panels[0].bank_selector.setCurrentIndex(2)
        app.processEvents()
        assert panel.current_location()==(7,'Screen',0)

        # A switch made through the history/programmatic navigation path must
        # update the visible selector as well, not just the stacked page.
        panel.select_bank(6)
        app.processEvents()
        assert panel.current_location()==(6,'Screen',0)
        assert all(p.bank_selector.currentData()==6 for p in panel.bank_panels)
        panel.tabs.setCurrentWidget(panel.bank_panels[0])
        app.processEvents()
        assert panel.current_location()==(5,'Screen',0)
        assert all(p.bank_selector.currentData()==5 for p in panel.bank_panels)
    finally:
        panel.close()


ROM=Path(os.environ.get('PSYCHO_FOX_ROM','/mnt/data/Psycho Fox.sms'))

@pytest.mark.skipif(not ROM.exists(),reason='Requires a user-supplied Psycho Fox ROM')
def test_ui_history_previews_bank_navigation_and_no_appearance_menu():
    app=W.QApplication.instance() or W.QApplication([])
    use_theme(app)
    w=MainWindow(ROM)
    w.show()
    app.processEvents()
    try:
        assert not any(a.text().replace('&','')=='Appearance' for a in w.menuBar().actions())
        assert w.level_panel.zoom_box.currentText()=='100%'
        panel=w.structures_panel
        assert panel.history.length==1
        # Selected screen brush: clicking its artwork opens the screen.
        w.level_panel.select_screen_brush(0x02)
        QtTest.QTest.mouseClick(w.level_panel.selected_screen_preview,C.Qt.MouseButton.LeftButton)
        app.processEvents()
        assert panel.current_location()==(5,'Screen',2)
        assert panel.history.can_back
        screen_pane=panel.bank_panels[0].panes[0]
        # Follow the currently selected child through its artwork.
        screen_pane.choose_brush(1)
        assert screen_pane.selected_child_preview.source is not None
        QtTest.QTest.mouseClick(screen_pane.selected_child_preview,C.Qt.MouseButton.LeftButton)
        app.processEvents()
        assert panel.current_location()==(5,'Halfscreen',1)
        half_pane=panel.bank_panels[0].panes[1]
        assert half_pane.history_back.isEnabled()
        half_pane.history_back.click()
        assert panel.current_location()==(5,'Screen',2)
        assert screen_pane.history_forward.isEnabled()
        screen_pane.history_forward.click()
        assert panel.current_location()==(5,'Halfscreen',1)
        # Browser-like keyboard shortcuts act on the active Structures panel.
        half_pane.id_spin.setFocus()
        QtTest.QTest.keyClick(half_pane.id_spin,C.Qt.Key.Key_Left,
                              C.Qt.KeyboardModifier.AltModifier)
        app.processEvents()
        assert panel.current_location()==(5,'Screen',2)
        screen_pane.id_spin.setFocus()
        QtTest.QTest.keyClick(screen_pane.id_spin,C.Qt.Key.Key_Right,
                              C.Qt.KeyboardModifier.AltModifier)
        app.processEvents()
        assert panel.current_location()==(5,'Halfscreen',1)
        # Inline bank selection follows the same history as former bank tabs.
        panel.bank_panels[0].bank_selector.setCurrentIndex(1)
        app.processEvents()
        assert panel.current_location()[0]==6
        panel.go_back()
        assert panel.current_location()==(5,'Halfscreen',1)
        # A fresh ID choice truncates the forward branch.
        half_pane.history_back.click()
        screen_pane.id_spin.setValue(3)
        assert panel.current_location()==(5,'Screen',3)
        assert not panel.history.can_forward
        # Different bank and layer use the same history.
        panel.open_definition(7,'Strip',4)
        assert panel.current_location()==(7,'Strip',4)
        assert all(p.bank_selector.currentData()==7 for p in panel.bank_panels)
        panel.go_back()
        assert panel.current_location()==(5,'Screen',3)
        assert all(p.bank_selector.currentData()==5 for p in panel.bank_panels)
        panel.go_forward()
        assert panel.current_location()==(7,'Strip',4)
        assert all(p.bank_selector.currentData()==7 for p in panel.bank_panels)
        # Returning through history must still permit selecting that bank
        # again directly via the visible dropdown.
        panel.go_back()
        panel.bank_panels[0].bank_selector.setCurrentIndex(2)
        app.processEvents()
        assert panel.current_location()[0]==7
        # Changed ROM resets history without retaining old pages.
        panel.reset_history()
        assert panel.history.length==1
        assert not panel.history.can_back
    finally:
        w.close()
