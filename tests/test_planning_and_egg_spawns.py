"""Edit planning, relocation guards, and egg-contents tests."""
from pathlib import Path
import os,pytest
from pfox.rom.editor_core import EditorDocument, EditError, checksum
from pfox.rom.overlays import parse_level,egg_tiles_for_level
from pfox.rom.structure_library import LibraryIndex

ROOT=Path(__file__).resolve().parents[1]
ROM=Path(os.environ.get('PSYCHO_FOX_ROM',str(ROOT/'Psycho Fox.sms' if (ROOT/'Psycho Fox.sms').exists() else '/mnt/data/Psycho Fox.sms')))
if not ROM.exists():pytest.skip('Set PSYCHO_FOX_ROM',allow_module_level=True)

@pytest.fixture
def doc():return EditorDocument.open(ROM)

def test_plan_reports_pointer_relocation_without_edit(doc):
    original=doc.build_rom()
    plan=doc.plan_operation('place_enemy',0,560,608,1)
    assert plan['relocations'] and any('RELOCATE' in line for line in plan['warnings'])
    assert plan['relocations'][0][0:2]==('enemy',0)
    assert not doc.dirty
    assert doc.build_rom()==original
    doc.place_enemy(0,560,608,1)
    assert doc.export_relocations()
    assert doc.undo() and not doc.export_relocations()

def test_plan_reports_copies_for_new_void_without_edit(doc):
    original=doc.build_rom()
    plan=doc.plan_operation('paint_void',0,4016,592)
    assert plan['new_definitions'] and any('copy' in line.lower() for line in plan['warnings'])
    assert doc.build_rom()==original and not doc.dirty

def test_plan_has_no_allocations_for_reusing_screen(doc):
    plan=doc.plan_operation('paint_screen',0,0,2,4)
    assert not plan['new_definitions'] and not plan['relocations']
    assert not plan['warnings']

def test_egg_content_assignment_creates_no_new_egg_graphic(doc):
    original=doc.build_rom()
    original_positions=egg_tiles_for_level(doc.view(0))
    x=560
    assert x not in original_positions
    doc.place_egg_spawn(0,x,608,2)
    assert x not in egg_tiles_for_level(doc.view(0))
    assert doc.build_rom()[0x14000:0x20000]==original[0x14000:0x20000]
    rr=parse_level(doc.build_rom(),0,doc.view(0))
    rec=next(r for r in rr if r.category=='Egg' and r.x==x)
    assert rec.y is None  # red guide has no invented vertical coordinate
    doc.place_egg_spawn(0,x,608,5)
    assert len([r for r in doc.records('egg',0) if r[0]==2 and (r[1]&0xF0)==0x30])==1
    doc.place_egg_spawn(0,x,608,None)
    assert doc.build_rom()==original

def test_egg_spawn_existing_egg_changes_only_content_byte(doc):
    original=doc.build_rom()
    doc.place_egg_spawn(0,400,592,5)
    assert doc.records('egg',0)[0]==bytes([0x01,0x95])
    assert doc.build_rom()[0x14000:0x20000]==original[0x14000:0x20000]

def test_preserves_checksum_on_export(doc,tmp_path):
    doc.place_egg_spawn(0,560,608,5)
    path=tmp_path/'mod.sms'
    doc.save_rom(path)
    data=path.read_bytes()
    assert checksum(data)==int.from_bytes(data[0x7FFA:0x7FFC],'little')
    assert data!=ROM.read_bytes()
