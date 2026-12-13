"""Structure-type zoom and splitter-preference tests."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pfox.support.structure_view_preferences import StructureViewPreferences, DEFAULT_VERTICAL_SPLIT_SIZES


def test_zoom_preferences_are_shared_by_kind_not_bank():
    # Presentation preferences are scoped to a structure type, not a bank.
    per_kind={'Screen':StructureViewPreferences.for_kind('Screen'),
              'Halfscreen':StructureViewPreferences.for_kind('Halfscreen')}
    bank_5_screen=per_kind['Screen']
    bank_7_screen=per_kind['Screen']
    bank_5_screen.definition_zoom=130
    bank_5_screen.child_zoom=70
    bank_5_screen.preview_zoom=4.0
    assert (bank_7_screen.definition_zoom,bank_7_screen.child_zoom,
            bank_7_screen.preview_zoom)==(130,70,4.0)
    assert per_kind['Halfscreen'].definition_zoom==140
    assert per_kind['Halfscreen'].child_zoom==140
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


def test_default_gallery_zooms_match_the_content_of_each_gallery():
    expected={
        'Screen':(140,140),
        'Halfscreen':(140,140),
        'Quarterscreen':(140,140),
        'Strip':(140,100),  # Bottom gallery displays Metatiles.
        'Metatile':(100,100),  # Bottom gallery displays VDP tiles.
        'VDP tile':(100,100),
    }
    for kind, zooms in expected.items():
        prefs=StructureViewPreferences.for_kind(kind)
        assert (prefs.definition_zoom,prefs.child_zoom)==zooms
        assert prefs.horizontal is None and prefs.vertical is None
    # Ordinary mutable preferences can still be instantiated independently.
    assert StructureViewPreferences().definition_zoom==100
    upper, lower = DEFAULT_VERTICAL_SPLIT_SIZES
    assert lower > upper
    assert 0.54 < lower / (upper + lower) < 0.58
