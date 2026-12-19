"""Offscreen GUI smoke tests using a valid game ROM."""
from pathlib import Path
import sys,os
import pytest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
qt=pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtWidgets
from pfox.gui.qt_theme import use_theme
from pfox.gui.qt_app import MainWindow
ROM=Path(os.environ.get('PSYCHO_FOX_ROM',
    str(ROOT/'Psycho Fox.sms' if (ROOT/'Psycho Fox.sms').exists() else '/mnt/data/Psycho Fox.sms')))
if not ROM.exists():pytest.skip('Set PSYCHO_FOX_ROM',allow_module_level=True)


def test_editor_window_and_structure_navigation():
    app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    use_theme(app)
    w=MainWindow(ROM)
    assert w.tabs.count()==4
    assert w.tabs.tabText(0)=='Levels'
    assert w.tabs.tabText(1)=='Structures'
    assert w.tabs.tabText(2)=='Patches'
    assert w.tabs.tabText(3)=='Data allocation'
    w.tabs.setCurrentIndex(1)
    bank=w.structures_panel.bank_panels[0]
    bank.navigate('Screen',0)
    assert bank.tabs.currentIndex()==1
    w.tabs.setCurrentIndex(0)
    w.level_panel.level_box.setCurrentIndex(1)
    assert w.level_panel.level==1
    w.document.paint_screen(0,0,2,1)
    w.changed()
    assert w.document.dirty
    w.document.undo()
    w.close()


def test_new_palette_cursor_and_navigation_when_qt_is_installed():
    app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    use_theme(app)
    w=MainWindow(ROM)
    panel=w.level_panel
    assert panel.enemy_grid_layout.count()==8
    assert panel.egg_grid_layout.count()==9   # Empty + contents $00-$07
    assert panel.event_grid_layout.count()==12
    assert panel.selected_screen_preview.source is None
    panel.select_screen_brush(2)
    assert panel.selected_screen_preview.source is not None
    panel.set_tool('Enemy')
    panel.move_ghost(544,608)
    assert panel.ghost is not None
    panel.hide_ghost()
    assert panel.ghost is None
    # Double clicking a normal level screen opens its bank-local definition.
    panel.open_screen_on_double_click(513,500,None)
    assert w.tabs.currentWidget()==w.structures_panel
    assert w.structures_panel.tabs.currentIndex()==0
    pane=w.structures_panel.bank_panels[0].panes[0]
    assert pane.id_spin.value()==w.document.view(0).section(
        w.document.view(0).descriptors[0],2)[2]
    # Brush gallery lists every child; selecting a brush does not enable paint.
    idx=w.index()
    assert pane.brush_gallery.count()==idx.capacity(pane.bank,'Halfscreen')
    pane.choose_brush(0x19)
    assert pane.brush==0x19
    pane._control_key_changed(True)
    assert 'Ctrl held' in pane.preview_help.text()
    pane._control_key_changed(False)
    assert 'Ctrl+click' in pane.preview_help.text()
    # Filter options are optional and default to exposing every ID.
    pane.brush_filter.setText('1')
    assert pane.brush_gallery.count()==16
    pane.brush_filter.clear()
    assert pane.brush_gallery.count()==idx.capacity(pane.bank,'Halfscreen')
    pane.only_here.setChecked(True)
    assert pane.brush_gallery.count()==len(set(idx.children(pane.bank,'Screen',pane.id)))
    pane.only_here.setChecked(False)
    # A wider viewport adds columns, not padding between icons.
    from pfox.support.gallery_zoom import thumbnail_cell_size
    pane.brush_gallery.resize(410,300)
    app.processEvents()
    assert pane.brush_gallery.gridSize().width() == thumbnail_cell_size(
        pane.brush_gallery.iconSize().width(),pane.brush_gallery.iconSize().height())[0]
    w.close()


def test_game_data_and_screen_gallery_smoke():
    app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    use_theme(app)
    w=MainWindow(ROM)
    panel=w.level_panel
    assert panel.screen_gallery.count()==w.index().capacity(5,'Screen')
    panel.screen_only_present.setChecked(True)
    assert panel.screen_gallery.count() < w.index().capacity(5,'Screen')
    panel.screen_only_present.setChecked(False)
    assert panel.screen_gallery.count()==w.index().capacity(5,'Screen')
    w.tabs.setCurrentIndex(1)
    pane=w.structures_panel.bank_panels[0].panes[0]
    assert not pane.only_unused.isChecked()
    pane.only_unused.setChecked(True)
    assert len(pane._visible_ids())<pane.id_spin.maximum()+1
    pane.only_unused.setChecked(False)
    pane.preview_image_size=(256,224)
    pane.preview_preferred=2
    pane.preview.resize(400,220)
    app.processEvents()
    pane._fit_structure_preview()
    assert 0<pane.preview.scale_factor<=2
    w.tabs.setCurrentIndex(2)
    assert w.game_data_panel.offset.value()==0x15
    assert tuple(b.value() for b in w.game_data_panel.threshold_boxes)==(1,2,4,5,8,11,16)
    assert 'Warp 1 ($15)' in w.game_data_panel.preview.text()
    w.game_data_panel.offset.setValue(0x16)
    assert w.game_data_panel.write_button.isEnabled()
    w.close()


def test_allocations_and_void_palette_smoke():
    app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    use_theme(app)
    w=MainWindow(ROM)
    assert not hasattr(w.level_panel,'void_box')
    w.tabs.setCurrentWidget(w.allocation_panel)
    table=w.allocation_panel.list_table
    assert table.rowCount()==21
    w.allocation_panel.kind_filter.setCurrentIndex(3)
    assert table.rowCount()==63
    assert not w.allocation_panel.repack_button.isEnabled()
    w.allocation_panel.kind_filter.setCurrentIndex(0)
    assert not w.allocation_panel.repack_button.isEnabled()  # pristine original needs no repack
    pane=w.structures_panel.bank_panels[0].panes[4]
    pane.id_spin.setValue(0x19)
    # Void outlines are drawn into the terrain pixmap, not as scene rectangles.
    pixmap_items=[item for item in pane.preview.scene().items()
                  if isinstance(item,QtWidgets.QGraphicsPixmapItem)]
    assert pixmap_items
    assert any(item.pixmap().toImage().pixelColor(0,0).name().lower()=='#b76bfa'
               for item in pixmap_items)
    w.close()


def test_patch_controls_follow_document_and_undo():
    app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    w=MainWindow(ROM)
    panel=w.patches_panel
    w.tabs.setCurrentWidget(panel)
    box=panel.controls['infinite_lives']
    original=box.isChecked()
    box.setChecked(not original)
    assert w.document.patch_value('infinite_lives') == (not original)
    w.undo()
    assert box.isChecked() == original
    w.redo()
    assert box.isChecked() != original
    w.undo()
    w.close()


def test_embedded_void_rules_and_warp_start():
    app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    w=MainWindow(ROM)
    panel=w.patches_panel
    w.tabs.setCurrentWidget(panel)
    assert panel.isAncestorOf(w.game_data_panel)
    assert w.game_data_panel.preview.parentWidget().title()=='Void rules'
    box=panel.controls['start_level']
    assert box.count()==29
    assert box.itemText(0x15)=='[$15] Warp 1'
    assert box.itemText(0x1c)=='[$1C] Warp 8'
    w.game_data_panel.offset.setValue(0x16)
    box.setCurrentIndex(0x1c)
    assert w.document.patch_value('start_level')==0x1c
    assert w.game_data_panel.offset.value()==0x16
    w.undo()
    w.close()
