"""Per-kind settings and proportional bank-independent splitter geometry."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from structure_view_preferences import StructureViewPreferences


def test_zoom_preferences_are_shared_by_kind_not_bank():
    # A StructuresPanel creates one instance per kind and shares it with all
    # three banks. The view model has no ROM or bank-specific state.
    per_kind={'Screen':StructureViewPreferences(),
              'Halfscreen':StructureViewPreferences()}
    bank_5_screen=per_kind['Screen']
    bank_7_screen=per_kind['Screen']
    bank_5_screen.definition_zoom=130
    bank_5_screen.child_zoom=70
    bank_5_screen.preview_zoom=4.0
    assert (bank_7_screen.definition_zoom,bank_7_screen.child_zoom,
            bank_7_screen.preview_zoom)==(130,70,4.0)
    assert per_kind['Halfscreen'].definition_zoom==100
    assert per_kind['Halfscreen'].child_zoom==100
    assert per_kind['Halfscreen'].preview_zoom is None


def test_splitter_proportions_rescale_across_banks_and_window_sizes():
    prefs=StructureViewPreferences()
    assert prefs.split_sizes('horizontal',1200) is None
    prefs.remember_split('horizontal',[250,750,250])
    prefs.remember_split('vertical',[300,200])
    assert prefs.split_sizes('horizontal',1250)==[250,750,250]
    assert prefs.split_sizes('horizontal',1000)==[200,600,200]
    assert prefs.split_sizes('vertical',750)==[450,300]
    prefs.remember_split('horizontal',[0,0,0])
    assert prefs.split_sizes('horizontal',1000)==[200,600,200]
    prefs.remember_split('vertical',[0,500])
    assert prefs.split_sizes('vertical',750)==[450,300]
