"""Offscreen checks for application identity and structure preferences."""
import os
import sys
from pathlib import Path
import pytest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtWidgets as W, QtCore as C
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from pfox.gui.qt_app import MainWindow, APP_VERSION
from devtools.synthetic_rom import synthetic_rom


def test_about_window_and_icon(tmp_path):
    app=W.QApplication.instance() or W.QApplication([])
    rom=tmp_path/'fixture.sms'
    rom.write_bytes(synthetic_rom())
    window=MainWindow(rom)
    try:
        assert APP_VERSION=='1.0.1'
        assert window.windowTitle()=='pfoxedit'
        about_actions=[action.text() for action in window.menuBar().actions()[-1].menu().actions()]
        assert 'About' in about_actions
        assert not any('About Psycho Fox' in action for action in about_actions)
        assert not window.windowIcon().isNull()
        dialog=window.create_about_dialog()
        try:
            label_text='\n'.join(x.text() for x in dialog.findChildren(W.QLabel))
            assert '1.0.1' in label_text
            assert 'manekii' in label_text
            assert 'pfoxedit' in label_text
            assert dialog.windowTitle()=='About'
            assert 'PyQt6 (Qt 6)' in label_text
            assert 'https://manekii.net/psychofox' in label_text
            assert 'https://github.com/xmanekii/pfoxedit/' in label_text
        finally:
            dialog.close()
    finally:
        window.close()


def test_structure_layout_preferences_follow_type_across_banks(tmp_path):
    app=W.QApplication.instance() or W.QApplication([])
    rom=tmp_path/'fixture.sms'
    rom.write_bytes(synthetic_rom())
    window=MainWindow(rom)
    window.show()
    app.processEvents()
    try:
        panel=window.structures_panel
        window.tabs.setCurrentWidget(panel)
        app.processEvents()
        first=panel.bank_panels[0].panes[0]
        other=panel.bank_panels[1].panes[0]
        half=panel.bank_panels[1].panes[1]
        first.adjust_gallery_zoom('definition',1)
        first.adjust_gallery_zoom('child',-1)
        first.preview_preferred=4
        assert other.definition_gallery_zoom==110
        assert other.child_gallery_zoom==90
        assert other.preview_preferred==4
        assert half.definition_gallery_zoom==100
        assert half.child_gallery_zoom==100
        first.main_split.setSizes([260,700,260])
        first.editor_split.setSizes([250,400])
        first._remember_split('horizontal')
        first._remember_split('vertical')
        ratios=[x/sum(first.main_split.sizes()) for x in first.main_split.sizes()]
        panel.select_bank(6)
        app.processEvents()
        assert other.definition_zoom_label.text()=='110%'
        assert other.child_zoom_label.text()=='90%'
        other_ratios=[x/sum(other.main_split.sizes()) for x in other.main_split.sizes()]
        assert all(abs(a-b)<0.04 for a,b in zip(ratios,other_ratios))
        panel.bank_panels[1].tabs.setCurrentIndex(1)
        app.processEvents()
        assert half.definition_zoom_label.text()=='100%'
        assert half.child_zoom_label.text()=='100%'
        assert half.selected_area.mapTo(half.details,C.QPoint(0,0)).y() > half.raw_info.mapTo(half.details,C.QPoint(0,0)).y()
    finally:
        window.close()


def test_rom_export_confirmation_is_path_only(tmp_path, monkeypatch):
    app=W.QApplication.instance() or W.QApplication([])
    rom=tmp_path/'fixture.sms'
    rom.write_bytes(synthetic_rom())
    window=MainWindow(rom)
    output=tmp_path/'edited.sms'
    messages=[]
    monkeypatch.setattr(W.QFileDialog,'getSaveFileName',lambda *args,**kwargs:(str(output),'SMS ROM (*.sms)'))
    monkeypatch.setattr(W.QMessageBox,'information',
                        lambda _parent,title,message,*args:messages.append((title,message)))
    try:
        window.export_rom()
        assert output.is_file()
        assert messages==[('ROM exported',f'Exported ROM to: {output}')]
    finally:
        window.close()
