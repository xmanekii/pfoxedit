"""Warp-rule encoding, range calculation, and ROM export tests."""
from pathlib import Path
import sys
import pytest
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
from pfox.rom.warp_logic import (read_warp_settings,validate_settings,level_ranges,destination,
                        format_ranges, WarpLogicError, THRESHOLD_OFFSET,BASE_IMMEDIATE_OFFSET)
from pfox.rom.editor_core import EditorDocument, EditError, checksum
from pfox.rom.structure import LEVELS
ROM=Path('/mnt/data/Psycho Fox.sms')
if not ROM.exists():
    pytest.skip('Original Psycho Fox ROM unavailable',allow_module_level=True)
ROM_BYTES=ROM.read_bytes()


def test_exact_original_code_and_threshold_mapping():
    thresholds,base=read_warp_settings(ROM_BYTES)
    assert thresholds==(1,2,4,5,8,11,16)
    assert base==0x15
    assert [destination(i,thresholds,base) for i in (0,1,2,4,5,8,11,16,20)]==list(range(0x15,0x1D)) +[0x1C]
    assert level_ranges(thresholds,base)[-1].end==28
    text=format_ranges(thresholds,base,[name for name,_ in LEVELS])
    assert '1-1' in text[0] and 'Warp 1 ($15)' in text[0]
    assert 'Warp 8' in text[-1] and 'Warp 8 ($1C)' in text[-1]


def test_thresholds_are_ordered_and_in_byte_range():
    with pytest.raises(WarpLogicError,match='Between 1 and 28'):
        validate_settings((),0x15)
    with pytest.raises(WarpLogicError,match='ascending'):
        validate_settings((1,3,2,4,5,6,7),0x15)
    with pytest.raises(WarpLogicError,match='byte'):
        validate_settings((1,2,3,4,5,6,256),0x15)
    # User may collapse a group by making two equal thresholds.
    assert validate_settings((1,2,2,4,5,6,7),0x15)
    assert validate_settings((1,2,4,5,8,11,16),0x11)
    assert validate_settings((1,2,4,5,8,11,16),0x00)
    # Index $1D and above have no original level descriptor.
    with pytest.raises(WarpLogicError,match='undefined level'):
        validate_settings((1,2,4,5,8,11,16),0x16)
    assert validate_settings((1,2,4,5,8,11,16),0x16,allow_undefined=True)
    # Strict mode accepts warp layouts only.
    with pytest.raises(WarpLogicError,match='outside warp layouts'):
        validate_settings((1,2,4,5,8,11,16),0x11,strict_targets=True)


def test_later_base_offset_can_be_used_with_unreachable_threshold():
    thresholds=(1,2,4,5,8,11,0xFF)
    assert validate_settings(thresholds,0x16)==(thresholds,0x16)
    assert destination(20,thresholds,0x16)==0x1C
    assert len(level_ranges(thresholds,0x16))==7


def test_opcode_site_compatibility_checked():
    wrong=bytearray(ROM_BYTES)
    wrong[0x2CA5B]=0x00
    with pytest.raises(WarpLogicError,match='no longer matches'):
        read_warp_settings(wrong)


def test_warp_setting_edit_undo_export_reopen(tmp_path):
    doc=EditorDocument(ROM_BYTES)
    initial=doc.warp_settings()
    values=(2,2,4,5,8,11,16)
    plan=doc.plan_operation('update_warp_logic',values,0x15)
    assert plan['new_definitions']==[] and plan['relocations']==[]
    assert doc.warp_settings()==initial
    assert not doc.dirty
    doc.update_warp_logic(values,0x15)
    assert doc.dirty and doc.warp_settings()==(values,0x15)
    assert doc.build_rom()[THRESHOLD_OFFSET]==2
    assert doc.undo() and doc.warp_settings()==initial
    assert doc.redo() and doc.warp_settings()==(values,0x15)
    path=tmp_path/'warps.sms'
    doc.save_rom(path)
    reread=EditorDocument.open(path)
    assert reread.warp_settings()==(values,0x15)
    new=path.read_bytes()
    assert int.from_bytes(new[0x7FFA:0x7FFC],'little')==checksum(new)
    diff={i for i,(a,b) in enumerate(zip(ROM_BYTES,new)) if a!=b}
    assert diff <= {THRESHOLD_OFFSET,0x7FFA,0x7FFB}
    # A patched ROM can be edited further without moving code or tables.
    reread.update_warp_logic((1,2,4,5,8,11,0xFF),0x16)
    assert reread.build_rom()[BASE_IMMEDIATE_OFFSET]==0x16


def test_undefined_void_destinations_are_exported_and_undoable():
    from pfox.rom.warp_logic import undefined_destinations
    doc=EditorDocument(ROM_BYTES)
    before=doc.build_rom()
    thresholds=(1,2,4,5,8,11,16)
    assert undefined_destinations(thresholds,0x16)==tuple((i,0x1D) for i in range(16,29))
    doc.update_warp_logic(thresholds,0x16)
    assert doc.warp_settings()==(thresholds,0x16)
    assert doc.undo() and doc.build_rom()==before
    assert doc.redo() and doc.warp_settings()==(thresholds,0x16)


def test_invalid_threshold_order_still_rejected_without_mutation():
    doc=EditorDocument(ROM_BYTES)
    before=doc.build_rom()
    with pytest.raises(EditError,match='ascending'):
        doc.update_warp_logic((1,3,2,4,5,8,11),0x16)
    assert not doc.undo_stack and doc.build_rom()==before


def test_void_inspector_uses_new_base_offset_not_original_constant():
    from pfox.rom.overlays import warp_layout_for_stage,parse_level
    doc=EditorDocument(ROM_BYTES)
    doc.update_warp_logic((1,2,4,5,8,11,0xFF),0x16)
    patch=doc.build_rom()
    assert warp_layout_for_stage(patch,0)==0x16
    assert warp_layout_for_stage(patch,20)==0x1C
    model=doc.view(0)
    entrances=[r for r in parse_level(patch,0,model) if r.category=='Void entrance']
    assert len(entrances)==1
    assert 'Warp 2' in entrances[0].details
    assert 'ROM $2CA6C' in entrances[0].details
    assert 'Warp 2' in entrances[0].name


def test_normal_destination_preview_and_no_negative_warp_numbers():
    from pfox.rom.warp_logic import destination_name, destination_label
    names=[name for name,_ in LEVELS]
    thresholds=(1,2,4,5,8,11,16)
    # Base $11 produces a mixture of normal levels and warp layouts.
    assert destination_name(0x11)=='Level 6-3'
    assert destination_label(0x11)=='Level 6-3 ($11)'
    assert destination_label(0x14)=='Level 7-3 ($14)'
    assert destination_label(0x15)=='Warp 1 ($15)'
    preview=format_ranges(thresholds,0x11,names)
    assert '1-1   →   Level 6-3 ($11)' in preview[0]
    assert '2-2   →   Level 7-3 ($14)' in preview[3]
    assert '2-3' in preview[4] and 'Warp 1 ($15)' in preview[4]
    assert all('Warp -' not in line for line in preview)
    assert 'Undefined level' in destination_label(0x1D)


def test_normal_only_mapping_export_reopen_and_undo(tmp_path):
    from pfox.rom.overlays import parse_level
    doc=EditorDocument(ROM_BYTES)
    original=doc.build_rom()
    thresholds=(1,2,4,5,8,11,16)
    plan=doc.plan_operation('update_warp_logic',thresholds,0x00)
    assert not plan['new_definitions'] and not plan['relocations']
    assert doc.build_rom()==original
    doc.update_warp_logic(thresholds,0x00)
    patched=doc.build_rom()
    for source in range(21):
        expected=destination(source,thresholds,0x00)
        assert 0<=expected<=7
        model=doc.view(source)
        for r in parse_level(patched,source,model):
            if r.category=='Void entrance':
                assert f'Level {expected//3+1}-{expected%3+1}' in r.name
                assert 'ENTERS NORMAL LEVEL' in r.details
                assert 'Destination level index:' in r.details
                assert 'Warp -' not in r.name
    assert doc.undo() and doc.build_rom()==original
    assert doc.redo() and doc.build_rom()==patched
    out=tmp_path/'direct_to_normal.sms'
    doc.save_rom(out)
    reopened=EditorDocument.open(out)
    assert reopened.warp_settings()==(thresholds,0x00)
    assert reopened.build_rom()[BASE_IMMEDIATE_OFFSET]==0x00
    assert checksum(out.read_bytes())==int.from_bytes(out.read_bytes()[0x7FFA:0x7FFC],'little')


def test_void_inspector_direct_to_stage_6_3_does_not_read_warp_exits(monkeypatch):
    from pfox.rom import overlays
    doc=EditorDocument(ROM_BYTES)
    doc.update_warp_logic((1,2,4,5,8,11,16),0x11)
    patched=doc.build_rom()
    assert overlays.warp_layout_for_stage(patched,0)==0x11
    def forbidden(*args,**kwargs):
        raise AssertionError('Must not read warp-exit table for a normal destination')
    monkeypatch.setattr(overlays,'warp_exit_targets',forbidden)
    entrance=[r for r in overlays.parse_level(patched,0,doc.view(0))
              if r.category=='Void entrance']
    assert len(entrance)==1
    assert entrance[0].name=='Void entrance → Level 6-3 [$11]'
    assert 'ENTERS NORMAL LEVEL: 6-3 [$11]' in entrance[0].details
    assert 'ROM $2CA6C' in entrance[0].details


def test_invalid_undefined_destination_is_rejected_without_mutation():
    doc=EditorDocument(ROM_BYTES)
    before=doc.build_rom()
    with pytest.raises(EditError,match='undefined level'):
        doc.update_warp_logic((1,2,4,5,8,11,16),0x16)
    assert doc.build_rom()==before
    assert not doc.undo_stack


def test_variable_threshold_roundtrip(tmp_path):
    doc=EditorDocument(ROM_BYTES)
    original=doc.build_rom()
    values=tuple(range(1,29))
    doc.update_warp_logic(values,0)
    expanded=doc.build_rom()
    assert expanded[0x2CA60]==28
    assert [destination(i,*doc.warp_settings()) for i in range(29)]==list(range(29))
    assert doc.undo() and doc.build_rom()==original
    assert doc.redo() and doc.build_rom()==expanded
    path=tmp_path/'expanded.sms'
    doc.save_rom(path)
    reopened=EditorDocument.open(path)
    assert reopened.warp_settings()==(values,0)
    reopened.update_warp_logic((1,),0x15)
    assert reopened.build_rom()[THRESHOLD_OFFSET+1:THRESHOLD_OFFSET+28]==b'\xff'*27
    assert reopened.undo() and reopened.warp_settings()==(values,0)


def test_threshold_expansion_checks_padding_and_limits():
    rom=bytearray(ROM_BYTES)
    rom[THRESHOLD_OFFSET+7]=0x42
    doc=EditorDocument(bytes(rom))
    before=doc.build_rom()
    for values in ((),(0,),tuple(range(1,30)),(1,2,4,5,8,11,16,255)):
        with pytest.raises(EditError):
            doc.update_warp_logic(values,0x15)
        assert doc.build_rom()==before and not doc.undo_stack


def test_undefined_destination_only_in_warp_levels():
    from pfox.rom.warp_logic import undefined_destinations
    values=(0x15,)
    assert destination(0x14,values,0x1C)==0x1C
    assert undefined_destinations(values,0x1C)==tuple((i,0x1D) for i in range(0x15,0x1D))
    with pytest.raises(WarpLogicError,match='undefined level'):
        validate_settings(values,0x1C)


def test_direct_mapping_roundtrip(tmp_path):
    from pfox.rom.overlays import warp_layout_for_stage
    doc=EditorDocument(ROM_BYTES)
    doc.update_warp_logic((2,4),0x10)
    before=doc.build_rom()
    targets=doc.void_destinations()
    doc.set_void_mode('direct')
    assert doc.void_destinations()==targets
    assert doc.undo() and doc.build_rom()==before
    assert doc.redo() and doc.void_mode()=='direct'
    targets=list(targets)
    targets[0]=3
    targets[21]=0
    doc.update_direct_void_mapping(targets)
    assert warp_layout_for_stage(doc.build_rom(),21)==0
    path=tmp_path/'direct.sms'
    doc.save_rom(path)
    doc=EditorDocument.open(path)
    assert doc.void_destinations()==tuple(targets)
    doc.set_void_mode('threshold')
    assert doc.warp_settings()==((1,2,4,5,8,11,16),21)
    assert doc.undo() and doc.void_destinations()==tuple(targets)


def test_direct_mapping_occupied_padding():
    rom=bytearray(ROM_BYTES)
    rom[THRESHOLD_OFFSET+28]=0
    doc=EditorDocument(bytes(rom))
    before=doc.build_rom()
    with pytest.raises(EditError,match='occupied'):
        doc.set_void_mode('direct')
    assert doc.build_rom()==before
