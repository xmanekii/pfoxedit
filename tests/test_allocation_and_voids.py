"""Placement-list allocation and void-metatile tests."""
from pathlib import Path
import os
import sys
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from pfox.rom.editor_core import EditorDocument, EditError, RECORD_SIZES, TERMINATORS
from pfox.rom.structure_library import LibraryIndex, LAYERS
from pfox.support.void_geometry import void_metatile_cells

ROM=Path(os.environ.get('PSYCHO_FOX_ROM','/mnt/data/Psycho Fox.sms'))
if not ROM.exists():pytest.skip('Specify PSYCHO_FOX_ROM',allow_module_level=True)

@pytest.fixture
def doc():
    return EditorDocument.open(ROM)


def test_allocation_report_63_lists_and_full_verified_pools(doc):
    info=doc.allocation_report()
    assert len(info['rows'])==3*21
    eggs=[row for row in info['rows'] if row['kind']=='egg']
    assert len(eggs)==21
    for e in eggs:
        assert e['length']==2*e['count']+1
        assert e['start']==doc.slots['egg',e['level']].start
        assert e['end']-e['start']==e['length']
    assert [(p['name'],p['available'],p['largest']) for p in info['pools']]==[
        ('bank1',3514,3514),('bank4',2902,2902)]


@pytest.mark.parametrize('kind',('egg','event'))
def test_repack_distributes_existing_records_without_pool_relocation(doc,kind):
    """Moving one original record between stages is a case repack solves."""
    before=tuple(doc.records(kind,i) for i in range(21))
    x=list(before[0]);record=x.pop()
    y=list(before[1]);y.append(record)
    doc._transaction(lambda:(doc._set_records(kind,0,x),
                             doc._set_records(kind,1,y)))
    assert doc.allocation_report()['pools'][0]['available']<3514
    prior=doc.build_rom()
    snapshot=doc._snapshot()
    plan=doc.plan_operation('repack_lists',kind)
    assert plan['warnings']
    assert doc._snapshot()==snapshot and doc.build_rom()==prior
    doc.repack_lists(kind)
    assert kind in doc.repack_kinds
    report=doc.allocation_report()
    assert report['pools'][0]['available']==3514
    expected=tuple(doc.records(kind,i) for i in range(21))
    exported=EditorDocument(doc.build_rom(with_checksum=True))
    assert tuple(exported.records(kind,i) for i in range(21))==expected
    assert doc.undo()
    assert kind not in doc.repack_kinds
    assert doc.build_rom()==prior
    assert doc.redo()
    assert tuple(doc.records(kind,i) for i in range(21))==expected


def test_repack_refuses_more_than_original_block_can_hold(doc):
    saved=doc._snapshot()
    egg0=list(doc.records('egg',0))
    egg0.append(egg0[0])
    doc._transaction(lambda:doc._set_records('egg',0,egg0))
    current=doc._snapshot()
    free=doc.allocation_report()['pools'][0]['available']
    with pytest.raises(EditError,match='Cannot repack egg lists in place'):
        doc.repack_lists('egg')
    assert doc._snapshot()==current
    assert doc.allocation_report()['pools'][0]['available']==free
    assert current!=saved


def test_repack_does_not_offer_unsafe_enemy_in_place(doc):
    with pytest.raises(EditError,match='egg'):
        doc.repack_lists('enemy')


def test_void_marker_nested_cells_and_no_vdp_tile(doc):
    idx=doc.library()
    for bank in (5,6,7):
        assert void_metatile_cells(idx,bank,'Metatile',0x19)==((0,0),)
        assert void_metatile_cells(idx,bank,'Metatile',0x18)==()
        assert void_metatile_cells(idx,bank,'VDP tile',0x19)==()
    # Prove a strip with a direct $19 reference has the right Y coordinate.
    found=False
    for bank in (5,6,7):
        for ident in idx.ids(bank,'Strip'):
            children=idx.children(bank,'Strip',ident)
            if 0x19 in children:
                y=children.index(0x19)*16
                assert (0,y) in void_metatile_cells(idx,bank,'Strip',ident)
                found=True
                break
    assert found
    # A screen's metatile references must remain inside its pixel bounds.
    for bank in (5,6,7):
        for sid in (0,1,5,20):
            cells=void_metatile_cells(idx,bank,'Screen',sid)
            assert all(0<=x<=240 and 0<=y<=208 and x%16==y%16==0
                       for x,y in cells)


def test_void_thumbnail_outlines_are_purple_and_aspect_correct(doc):
    from PIL import Image
    from pfox.support.void_geometry import void_thumbnail
    source=Image.new('RGB',(16,112),(12,34,56))
    marked=void_thumbnail(source,((0,16),),72,72)
    assert marked.size==(72,72)
    assert any(marked.getpixel((x,y))==(183,107,250)
               for y in range(72) for x in range(72))
    assert source.getpixel((0,16))==(12,34,56)  # input unchanged
    blank=void_thumbnail(source,(),72,72)
    assert not any(blank.getpixel((x,y))==(183,107,250)
                   for y in range(72) for x in range(72))


def test_repack_after_reopening_editor_export(doc):
    # First produce a valid exported ROM with one list moved into the pool,
    # while deleting an equal-sized record from another level.
    records0=list(doc.records('egg',0))
    records1=list(doc.records('egg',1))
    moved=records0.pop()
    records1.append(moved)
    doc._transaction(lambda:(doc._set_records('egg',0,records0),
                             doc._set_records('egg',1,records1)))
    exported=doc.build_rom(with_checksum=True)
    reopened=EditorDocument(exported)
    assert any(r['reserve']=='bank1' for r in reopened.allocation_report()['rows']
               if r['kind']=='egg')
    expected=tuple(reopened.records('egg',i) for i in range(21))
    reopened.repack_lists('egg')
    roundtrip=EditorDocument(reopened.build_rom(with_checksum=True))
    assert tuple(roundtrip.records('egg',i) for i in range(21))==expected
    # The already-written reserve contents remain protected: they cannot
    # automatically be treated as virgin FF bytes after reopening.
    assert reopened.allocation_report()['pools'][0]['available'] < 3514


def test_new_egg_can_be_added_after_successful_repack(doc):
    a=list(doc.records('egg',0));one=a.pop()
    b=list(doc.records('egg',1));b.append(one)
    doc._transaction(lambda:(doc._set_records('egg',0,a),doc._set_records('egg',1,b)))
    doc.repack_lists('egg')
    assert doc.allocation_report()['pools'][0]['available']==3514
    # Grow beyond the total original egg group. The conservative per-list
    # relocator must take over rather than blocking all future egg placement.
    a=list(doc.records('egg',0));a.append(one);a.append(one)
    doc._transaction(lambda:doc._set_records('egg',0,a))
    assert doc.allocation_report()['pools'][0]['available']<3514
    assert len(EditorDocument(doc.build_rom()).records('egg',0))==len(a)
