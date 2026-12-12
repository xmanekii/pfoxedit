"""Integration checks for every stage and the bank-aware graphics hierarchy.

Run with PSYCHO_FOX_ROM=/path/to/your/Psycho Fox.sms pytest -q .
"""
from pathlib import Path
import json,sys,os
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
ROM=Path(os.environ.get('PSYCHO_FOX_ROM',
    str(ROOT/'Psycho Fox.sms' if (ROOT/'Psycho Fox.sms').exists() else '/mnt/data/Psycho Fox.sms')))
if not ROM.exists():
    pytest.skip('Set PSYCHO_FOX_ROM to the original ROM path',allow_module_level=True)
from pfox.rom.editor_core import EditorDocument,checksum,physical
from pfox.rom.structure import PsychoFox,BANK_TABLES,LEVELS
from pfox.rom.structure_library import LibraryIndex,LibraryRenderer,BANK_WORLDS,bank_for_level,LAYERS,child_boxes
from pfox.rom.overlays import parse_level,warp_layout_for_stage


def test_all_29_levels_and_components():
    src=ROM.read_bytes()
    idx=LibraryIndex(src)
    for level in range(29):
        m=PsychoFox(rom_bytes=src,level_index=level)
        desc=m.descriptors[level]
        assert len(m.section(desc,0))==3
        assert m.render_screen(m.section(desc,0)[2]).size==(256,224)
        assert m.get_screen(desc,0,2).meta[0][0] < 256
        records=parse_level(src,level,m)
        assert any(r.category=='Fox spawn' for r in records)
        assert m.bank==bank_for_level(level)
        for b in range(3):
            assert all(s < idx.capacity(m.bank,'Screen') for s in m.section(desc,0))
    assert len(LEVELS)==29


def test_bank_05_06_07_have_distinct_definitions_and_worlds():
    idx=LibraryIndex(ROM.read_bytes())
    assert set(BANK_WORLDS)=={5,6,7}
    for bank in BANK_WORLDS:
        assert idx.capacity(bank,'Screen')>=197
        assert idx.capacity(bank,'VDP tile')==448
        assert len(idx.children(bank,'Screen',4))==2
        assert len(idx.children(bank,'Metatile',0))==4
    assert idx.children(5,'Screen',4)!=idx.children(6,'Screen',4)


def test_library_renderer_tile_sheet_switch_and_child_sizes():
    src=ROM.read_bytes()
    index=LibraryIndex(src)
    render=LibraryRenderer(None,index,rom_bytes=src)
    for bank in (5,6,7):
        for kind,size in [('Screen',(256,224)),('Halfscreen',(128,224)),
                          ('Quarterscreen',(128,112)),('Strip',(16,112)),
                          ('Metatile',(16,16)),('VDP tile',(8,8))]:
            pic=render.render(bank,kind,0,BANK_WORLDS[bank][0])
            assert pic.size==size
            if kind!='VDP tile':
                assert len(child_boxes(kind))==len(index.children(bank,kind,0))


def test_shared_definition_changes_only_target_bank():
    d=EditorDocument.open(ROM)
    before=d.build_rom()
    ident=0
    target_idx=d.library()
    kids=target_idx.children(5,'Screen',ident)
    chosen=(kids[0]+1)%target_idx.capacity(5,'Halfscreen')
    d.paint_structure(5,'Screen',ident,0,chosen)
    after=d.build_rom()
    assert d.library().children(5,'Screen',ident)[0]==chosen
    assert after[5*0x4000:6*0x4000]!=before[5*0x4000:6*0x4000]
    assert after[6*0x4000:8*0x4000]==before[6*0x4000:8*0x4000]


def test_warp_exit_fixed_record_edit():
    d=EditorDocument.open(ROM)
    level=0x15
    r0=next(r for r in parse_level(d.original,level,d.view(level)) if r.category=='Warp exit')
    d.edit_warp_exit(level,r0.ordinal,r0.x+16,5)
    r1=next(r for r in parse_level(d.build_rom(),level,d.view(level)) if r.category=='Warp exit')
    assert r1.x==r0.x+16
    assert r1.type_id==5
    assert d.build_rom()[0x31E8:0x31F8]==d.original[0x31E8:0x31F8]


def test_bundled_object_sprite_recipes():
    from pfox.rom.sprite_recipes import validate_recipe
    data=json.loads((ROOT/'object_sprites.json').read_text())
    assert data['version']==2
    assert len(data['recipes'])==15
    assert {f'enemy:{i:02X}' for i in range(8)} <= set(data['recipes'])
    assert {f'egg:{i:02X}' for i in range(6)} <= set(data['recipes'])
    assert 'fox' in data['recipes']
    assert data['recipes']['enemy:05']['tilesheet']=='4'
    assert data['recipes']['egg:05']['anchor_y']==32
    for k,recipe in data['recipes'].items():
        assert len(validate_recipe(recipe)['pieces'])>0,k


def test_original_rom_input_never_modified(tmp_path):
    orig=ROM.read_bytes()
    doc=EditorDocument(orig)
    doc.paint_screen(0,0,2,1)
    output=tmp_path/'changed.sms'
    doc.save_rom(output)
    assert ROM.read_bytes()==orig
    assert checksum(output.read_bytes())==int.from_bytes(output.read_bytes()[0x7FFA:0x7FFC],'little')
