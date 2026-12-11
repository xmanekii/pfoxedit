"""Browser navigation semantics, independent of PyQt and ROM availability."""
import sys
from pathlib import Path
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from structure_history import StructureHistory


def test_empty_history_is_safe():
    h=StructureHistory()
    assert h.current is None
    assert h.back() is None
    assert h.forward() is None
    assert not h.can_back and not h.can_forward


def test_drill_down_and_back_forward_across_kinds_and_banks():
    h=StructureHistory()
    screen=(5,'Screen',0x11)
    half=(5,'Halfscreen',0x12)
    strip=(5,'Strip',0x33)
    other_bank=(7,'Metatile',0x19)
    h.reset(screen)
    for location in (half,strip,other_bank):
        assert h.visit(location)
    assert [h.back(),h.back(),h.back()]==[strip,half,screen]
    assert h.back() is None
    assert [h.forward(),h.forward(),h.forward()]==[half,strip,other_bank]
    assert h.forward() is None


def test_duplicate_entries_are_ignored_and_new_visit_discards_forward():
    h=StructureHistory()
    a,b,c,d=((5,'Screen',i) for i in range(4))
    h.reset(a)
    assert not h.visit(a)
    h.visit(b)
    h.visit(c)
    assert h.back()==b
    assert not h.visit(b)
    assert h.can_forward
    assert h.visit(d)
    assert h.current==d
    assert not h.can_forward
    assert h.back()==b
    assert h.back()==a


def test_depth_limit_and_reset_on_new_rom():
    h=StructureHistory(max_depth=5)
    for i in range(30):
        h.visit((5,'Screen',i))
    assert h.length==5
    assert h.current==(5,'Screen',29)
    assert [h.back() for _ in range(4)]==[
        (5,'Screen',28),(5,'Screen',27),(5,'Screen',26),(5,'Screen',25)]
    assert h.back() is None
    h.reset((7,'Strip',12))
    assert h.current==(7,'Strip',12)
    assert h.length==1
    assert not h.can_back and not h.can_forward


def test_invalid_limit_rejected():
    with pytest.raises(ValueError):
        StructureHistory(0)
