"""Optional offscreen GUI checks for the compact Structures detail pane."""
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtWidgets as W

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from qt_app import MainWindow
from qt_theme import use_theme
from structure import LEVELS
from devtools.synthetic_rom import synthetic_rom


def test_compact_details_preview_and_unique_level_list(tmp_path):
    rom=tmp_path/'synthetic.sms'
    rom.write_bytes(synthetic_rom())
    app=W.QApplication.instance() or W.QApplication([])
    use_theme(app)
    window=MainWindow(rom)
    window.show()
    app.processEvents()
    try:
        window.tabs.setCurrentWidget(window.structures_panel)
        pane=window.structures_panel.bank_panels[0].panes[0]
        pane.draw_current()
        app.processEvents()
        labels=[label.text() for label in pane.findChildren(W.QLabel)]
        assert 'Selected substructure to draw' in labels
        assert 'Where used' not in labels
        assert not hasattr(pane,'usage')
        assert not hasattr(pane,'location_page')
        assert not hasattr(pane,'brush_status')
        assert pane.selected_child_preview.maximumHeight()>210
        assert pane.selected_child_preview.sizePolicy().verticalPolicy()==W.QSizePolicy.Policy.Expanding
        # The brush identifier belongs in the heading row, not on a separate
        # line separated by tall empty gaps. The artwork fills the rest.
        heading=next(label for label in pane.selected_area.findChildren(W.QLabel)
                     if label.text()=='Selected substructure to draw')
        name=pane.selected_child_name
        artwork=pane.selected_child_preview
        app.processEvents()
        assert heading.height()<=heading.sizeHint().height()+2
        assert name.height()<=name.sizeHint().height()+2
        assert abs(name.y()-heading.y())<=3
        assert 0<=artwork.y()-(heading.y()+heading.height())<=8
        raw=pane.raw_info.toPlainText()
        assert 'Levels containing this definition:' in raw
        assert 'Editing this definition deliberately' not in raw
        levels=window.index().usages(pane.bank,pane.kind,pane.id)
        level_lines=raw.split('Levels containing this definition:\n',1)[1].rstrip('\n').splitlines()
        assert level_lines==([f'  {LEVELS[level][0]}' for level in sorted(levels)]
                             if levels else ['  None'])
        assert 'Section' not in level_lines[0]
        assert 'X ' not in level_lines[0]
        with patch.object(W.QMessageBox,'information') as show:
            window.show_help()
            help_text=show.call_args.args[2]
        assert 'Eggs edit only their contents.\nTo make a void entrance' in help_text
    finally:
        window.close()
