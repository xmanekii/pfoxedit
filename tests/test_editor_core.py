"""ROM-byte editing and pointer-integrity tests."""
from pathlib import Path
import os
import sys
import pytest

PROJECT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROJECT))
from pfox.rom.editor_core import (EditorDocument,EditError,checksum,physical,POOL1,POOL4,
                         read_pointer,quantize_x,xy_to_game_y)
from pfox.rom.structure import PsychoFox, BANK_TABLES
from pfox.rom.structure_library import LibraryIndex
from pfox.rom.overlays import parse_level,egg_tiles_for_level,warp_layout_for_stage

ROM=Path(os.environ.get('PSYCHO_FOX_ROM',
                str(PROJECT/'Psycho Fox.sms' if (PROJECT/'Psycho Fox.sms').exists() else '/mnt/data/Psycho Fox.sms')))
if not ROM.exists():
    pytest.skip('Developer reference ROM not present; use smoke_test.py with your own ROM',allow_module_level=True)

@pytest.fixture()
def doc():
    return EditorDocument.open(ROM)


def test_original_noop_roundtrip(doc):
    assert doc.build_rom()==ROM.read_bytes()
    assert doc.dirty is False
    assert checksum(doc.original)==int.from_bytes(doc.original[0x7FFA:0x7FFC],'little')


def test_original_lists_preserved(doc):
    assert sum(len(doc.records('enemy',x)) for x in range(21))==1068
    assert sum(len(doc.records('egg',x)) for x in range(21))==282
    assert sum(len(doc.records('event',x)) for x in range(21))==185


def test_record_codec_and_raw_endian(doc):
    assert xy_to_game_y(608)==0x03A0
    assert quantize_x(543)==528
    rec=doc.place_enemy(0,528,608,1)
    assert rec==bytes.fromhex('02 13 A0 01')
    enemies=doc.records('enemy',0)
    assert rec in enemies
    # Event trigger bytes are [section][local x], unlike LE object coordinates.
    ev=doc.place_event(0,0x250,608,0x20,trigger_x=0x170,param=0x50)
    assert ev==bytes.fromhex('01 70 20 50 02 A0 03 50')
    assert ev in doc.records('event',0)


def test_expanded_enemy_and_event_lists_are_relocated(doc):
    old=doc.original
    orig_enemy_ptr=read_pointer(old,0x12400)
    orig_event_ptr=read_pointer(old,0x514C)
    doc.place_enemy(0,560,608,2)
    doc.place_event(0,0x220,608,0x33,trigger_x=0x140)
    patched=doc.build_rom()
    new_mon=read_pointer(patched,0x12400)
    new_evt=read_pointer(patched,0x514C)
    assert new_mon != orig_enemy_ptr
    assert new_evt != orig_event_ptr
    assert POOL4[0] <= physical(4,new_mon)<POOL4[1]
    assert POOL1[0] <= new_evt<POOL1[1]
    # The original lists remain intact, and unrelated pointers are unchanged.
    assert patched[doc.slots['enemy',0].start:doc.slots['enemy',0].orig_end] == old[doc.slots['enemy',0].start:doc.slots['enemy',0].orig_end]
    assert patched[doc.slots['event',0].start:doc.slots['event',0].orig_end] == old[doc.slots['event',0].start:doc.slots['event',0].orig_end]
    assert patched[0x12402:0x1242A]==old[0x12402:0x1242A]
    assert patched[0x514E:0x5176]==old[0x514E:0x5176]
    mm=PsychoFox(rom_bytes=patched)
    rr=parse_level(patched,0,mm)
    assert len([r for r in rr if r.category=='Enemy'])==42
    assert len([r for r in rr if r.category=='Event'])==3


def test_in_place_replacement_and_delete_egg(doc):
    orig=doc.records('egg',0)
    x=orig[0][0]*256+(orig[0][1]&0xF0)
    doc.move_object('egg',0,0,x,type_id=5)
    updated=doc.build_rom()
    assert read_pointer(updated,0x5753)==read_pointer(doc.original,0x5753)
    assert doc.records('egg',0)[0][1]&0x0F==5
    doc.remove_object('egg',0,0)
    assert len(doc.records('egg',0))==len(orig)-1
    assert doc.undo()
    assert len(doc.records('egg',0))==len(orig)


def test_egg_spawn_edits_contents_only_and_never_paints_terrain(doc):
    before=doc.build_rom()
    original_model=doc.view(0)
    x=560;y=608
    assert x not in egg_tiles_for_level(original_model)
    planned=doc.plan_operation('place_egg_spawn',0,x,y,3)
    assert planned['warnings'] # list grows -> relocated and MUST confirm
    assert planned['relocations'][0][0]=='egg'
    assert doc.build_rom()==before  # dry run never mutates the real document
    doc.place_egg_spawn(0,x,y,3)
    after=doc.build_rom()
    assert bytes.fromhex('02 33') in doc.records('egg',0)
    # The only terrain change permitted is NONE, even without an egg at X.
    assert before[0x14000:0x20000]==after[0x14000:0x20000]
    assert x not in egg_tiles_for_level(doc.view(0))
    doc.place_egg_spawn(0,x,y,None)
    assert bytes.fromhex('02 33') not in doc.records('egg',0)
    assert doc.build_rom()==before


def test_no_egg_terrain_edit_when_moving_assignment(doc):
    before=doc.build_rom()
    doc.move_object('egg',0,0,560,type_id=1)
    assert doc.build_rom()[0x14000:0x20000]==before[0x14000:0x20000]
    assert bytes.fromhex('02 31') in doc.records('egg',0)


def test_void_paint_and_derived_layout(doc):
    from pfox.support.void_geometry import level_void_cells, valid_void_pairs

    level=0;x=4016;y=592
    original_rom=doc.build_rom()
    original_cells=set(level_void_cells(doc.view(level),level))
    doc.paint_void(level,x,y)
    mm=doc.view(level)
    cells=level_void_cells(mm,level)
    assert set(cells)==original_cells | {(x,y),(x+16,y)}
    assert (x,y) in valid_void_pairs(cells)
    rr=parse_level(doc.build_rom(),level,mm)
    assert any(r.category=='Void entrance' and (r.x,r.y)==(x,y) for r in rr)
    assert warp_layout_for_stage(doc.build_rom(),level)==0x15
    assert doc.undo()
    assert doc.build_rom()==original_rom


def test_shared_structure_definition_write_and_undo(doc):
    idx=doc.library();bank=5
    # Pick a commonly used screen so this edit affects multiple references.
    screen=4
    children=idx.children(bank,'Screen',screen)
    assert idx.count(bank,'Screen',screen)>1
    replacement=children[0]+1
    if replacement>=idx.capacity(bank,'Halfscreen'): replacement=0
    addr=physical(bank,BANK_TABLES[bank][0]+screen*2)
    before=doc.build_rom()
    doc.paint_structure(bank,'Screen',screen,0,replacement)
    after=doc.build_rom()
    assert after[addr]==replacement
    assert doc.library().children(bank,'Screen',screen)[0]==replacement
    assert doc.undo()
    assert doc.build_rom()==before
    assert doc.redo()
    assert doc.build_rom()==after


def test_screen_paint_is_level_local(doc):
    before=doc.build_rom()
    mod=doc.view(0)
    old=mod.section(mod.descriptors[0],0)[2]
    new=(old+1)%doc.library().capacity(5,'Screen')
    doc.paint_screen(0,0,2,new)
    assert doc.view(0).section(doc.view(0).descriptors[0],0)[2]==new
    mm0=PsychoFox(rom_bytes=before,level_index=1)
    mm1=doc.view(1)
    assert mm0.section(mm0.descriptors[1],0)==mm1.section(mm1.descriptors[1],0)


def test_pool_overflow_is_atomic(doc):
    prior=doc.build_rom()
    many=[bytes.fromhex('01 13 A0 01')]*1200
    with pytest.raises(EditError,match='free bytes'):
        doc._transaction(lambda:doc._set_records('enemy',0,many))
    assert doc.build_rom()==prior
    assert not doc.dirty


def test_boss_and_event_positions_and_parameter(doc):
    boss=doc.place_enemy(2,0x1000,610,0x11,boss=True)
    assert boss[3]==0x11
    event=doc.place_event(0,0x200,608,0x21)
    assert event[0:3]==bytes([1,0x80,0x21])
    assert event[-1]==0x60


def test_roundtrip_export_checksum_and_no_source_overwrite(doc,tmp_path):
    doc.place_event(0,528,608,0x31)
    doc.place_enemy(0,560,608,1)
    p=tmp_path/'Psycho_Fox_Modified.sms'
    result=doc.save_rom(p)
    output=p.read_bytes()
    assert result['size']==0x40000
    assert output!=doc.original
    assert checksum(output)==int.from_bytes(output[0x7FFA:0x7FFC],'little')
    assert p.stat().st_size==0x40000
    with pytest.raises(EditError,match='overwrit'):
        doc.save_rom(ROM)


def test_invalid_editor_inputs_refused(doc):
    prior=doc.build_rom()
    with pytest.raises(EditError):doc.place_enemy(0,0x1F00,608,1)
    with pytest.raises(EditError):doc.paint_structure(5,'Screen',0,0,999)
    with pytest.raises(EditError):doc.place_egg(0,400,608,8)
    with pytest.raises(EditError):doc.paint_void(0x15,128,608)
    assert doc.build_rom()==prior


def test_egg_contents_empty_reuses_tile(doc):
    orig=doc.view(0)
    x=400
    ys=egg_tiles_for_level(orig).get(x,[])
    assert len(ys)==1
    y=ys[0][1]
    doc.place_egg(0,x,y,None)
    assert not any(rec[0]*256+(rec[1]&0xF0)==x for rec in doc.records('egg',0))
    mm=doc.view(0)
    assert egg_tiles_for_level(mm).get(x)==ys


def test_input_rom_source_not_written(doc):
    before=ROM.read_bytes()
    doc.place_enemy(0,560,608,1)
    assert ROM.read_bytes()==before


def test_reopen_exported_rom_and_continue_editing(doc,tmp_path):
    doc.place_enemy(0,544,608,1)
    doc.place_egg(0,560,608,2)
    doc.place_event(0,544,608,0x31)
    first=tmp_path/'edit1.sms'
    doc.save_rom(first)
    reopened=EditorDocument.open(first)
    assert len(reopened.records('enemy',0))==42
    assert len(reopened.records('egg',0))==16
    assert len(reopened.records('event',0))==3
    reopened.place_enemy(0,576,608,1)
    reopened.place_event(0,640,608,0x33)
    second=tmp_path/'edit2.sms'
    reopened.save_rom(second)
    r2=EditorDocument.open(second)
    assert len(r2.records('enemy',0))==43
    assert len(r2.records('event',0))==4
    assert checksum(second.read_bytes())==int.from_bytes(second.read_bytes()[0x7FFA:0x7FFC],'little')
