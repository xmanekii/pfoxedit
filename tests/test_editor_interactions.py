"""Behavioural contracts independent of a graphical Qt runtime."""
from pathlib import Path
import sys
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from pfox.support.editor_interactions import wrap_page,should_paint_screen,subdivision_at
from pfox.rom.structure_library import child_boxes


def test_page_controls_wrap_in_both_directions():
    assert wrap_page(0,-1,8)==7
    assert wrap_page(7,1,8)==0
    assert wrap_page(5,3,8)==0
    assert wrap_page(2,-11,8)==7
    assert wrap_page(0,-1,1)==0
    assert wrap_page(0,1,1)==0
    with pytest.raises(ValueError):wrap_page(0,1,0)


def test_screen_placement_requires_ctrl():
    assert not should_paint_screen('Screen',False)
    assert should_paint_screen('Screen',True)
    for tool in ('Enemy','Boss','Egg','Event','Void','Select'):
        assert not should_paint_screen(tool,True)
        assert not should_paint_screen(tool,False)


def test_subdivision_hit_testing_obeys_cell_boundaries():
    for layer in ('Screen','Halfscreen','Quarterscreen','Strip','Metatile'):
        boxes=child_boxes(layer)
        assert boxes
        for slot,(x,y,w,h) in enumerate(boxes):
            assert subdivision_at(boxes,x+w/2,y+h/2)==slot
            assert subdivision_at(boxes,x,y)==slot
        assert subdivision_at(boxes,-1,-1) is None
        assert subdivision_at(boxes,1_000_000,1_000_000) is None


def test_qt_handlers_are_wired_to_the_stated_contract():
    source=(ROOT/'pfox/gui/ui_levels.py').read_text()+(ROOT/'pfox/gui/ui_structures.py').read_text()
    assert 'self.select_button' not in source
    assert 'self.erase_button' not in source
    assert 'screen_paint=should_paint_screen(self.tool,self._screen_control_held())' in source
    assert 'self.page=wrap_page(self.page,delta,pages)' in source
    assert 'change_location_page' not in source
    assert 'self.usage.itemDoubleClicked' not in source
    assert "G.QColor('#FF9C24')" in source
    assert 'self.preview.hovered.connect(self.preview_hovered)' in source
    assert 'self.preview.pointer_left.connect(self.clear_preview_hover)' in source
    assert "rebuild=old_ids!=ids" in source
    assert 'gallery.setCurrentItem(chosen_item)' not in source


def test_level_painting_is_not_timer_delayed():
    source=(ROOT/'pfox/gui/ui_levels.py').read_text()
    assert 'doubleClickInterval' not in source
    assert 'pending_screen' not in source
    assert "self.host.perform_edit('paint_screen',self.level" in source
