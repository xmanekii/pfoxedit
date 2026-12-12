"""Incremental reference-index and artwork-cache consistency tests."""
import gc
import sys
import weakref
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from devtools.synthetic_rom import synthetic_rom
from pfox.rom.editor_core import EditorDocument, checksum
from pfox.rom.structure import PsychoFox
from pfox.rom.structure_library import LibraryIndex, LibraryRenderer, LAYERS


def compare_indexes(actual, expected):
    for bank in (5,6,7):
        for kind in LAYERS:
            for ident in expected.ids(bank,kind):
                assert actual.count(bank,kind,ident)==expected.count(bank,kind,ident)
                assert actual.usages(bank,kind,ident)==expected.usages(bank,kind,ident)


def test_incremental_screen_index_matches_full_rebuild_and_preserves_old_view():
    doc=EditorDocument(synthetic_rom())
    old_index=doc.library()
    old_screens=old_index._level_screens[0]
    old_usages=old_index.usages(5,'Screen',0)
    for level,section,band,ident in ((0,0,0,92),(1,1,2,33),(15,2,1,88),(21,3,0,30)):
        expected_bytes=doc.plan_operation('paint_screen',level,section,band,ident)['bytes_changed']
        assert expected_bytes in (0,1)
        doc.paint_screen(level,section,band,ident)
        compare_indexes(doc.library(),LibraryIndex(doc.build_rom()))
    assert old_index._level_screens[0]==old_screens
    assert old_index.usages(5,'Screen',0)==old_usages
    # The fixture deliberately aliases the same bank-local layout across
    # several stages. The incremental index must account for every alias.
    assert doc.library()._level_screens[0][0][0]==92
    assert doc.library()._level_screens[1][0][0]==92
    assert doc.library().usages(5,'Screen',92)==LibraryIndex(doc.build_rom()).usages(5,'Screen',92)


def test_screen_plan_is_side_effect_free_and_empty_edits_have_no_revision():
    doc=EditorDocument(synthetic_rom())
    before=doc.build_rom()
    old_revision=doc.revision
    plan=doc.plan_operation('paint_screen',0,0,0,54)
    assert plan=={'warnings':[],'relocations':[], 'new_definitions':[], 'bytes_changed':1}
    assert doc.build_rom()==before
    assert doc.revision==old_revision
    doc.paint_screen(0,0,0,54)
    updated=doc.build_rom()
    doc.paint_screen(0,0,0,54)
    assert doc.revision==old_revision+1
    assert doc.build_rom()==updated
    assert doc.undo()
    assert doc.build_rom()==before
    assert doc.redo()
    assert doc.build_rom()==updated


def test_definition_cache_invalidation_matches_fresh_renderer():
    doc=EditorDocument(synthetic_rom())
    renderer=LibraryRenderer(None,doc.library(),rom_bytes=doc.build_rom())
    old0=renderer.render(5,'Screen',0,'1')
    unrelated=renderer.render(5,'Screen',1,'1')
    # Painting a placement does not change the definition's picture.
    doc.paint_screen(0,0,0,89)
    renderer.update_index(doc.library(),definitions_changed=False)
    assert renderer.render(5,'Screen',0,'1') is old0
    # Editing a child definition invalidates its parent screen only.
    half_id=doc.library().children(5,'Screen',0)[0]
    original=doc.library().children(5,'Halfscreen',half_id)[0]
    child=(original+2)%doc.library().capacity(5,'Quarterscreen')
    doc.paint_structure(5,'Halfscreen',half_id,0,child)
    renderer.update_index(doc.library())
    assert renderer.render(5,'Screen',0,'1') is not old0
    assert renderer.render(5,'Screen',1,'1') is unrelated
    fresh=LibraryRenderer(None,doc.library(),rom_bytes=doc.build_rom())
    for ident in (0,1,2,25):
        assert renderer.render(5,'Screen',ident,'1').tobytes()==fresh.render(5,'Screen',ident,'1').tobytes()
    assert renderer.render(5,'Halfscreen',half_id,'1').tobytes()==fresh.render(5,'Halfscreen',half_id,'1').tobytes()


def test_image_cache_has_memory_budget_and_decoder_models_collect():
    rom=synthetic_rom()
    index=LibraryIndex(rom)
    renderer=LibraryRenderer(None,index,rom_bytes=rom)
    renderer.image_cache_limit=300_000
    for ident in index.ids(5,'Screen'):
        renderer.render(5,'Screen',ident,'1')
    assert renderer._image_bytes<=renderer.image_cache_limit
    model=PsychoFox(rom_bytes=rom)
    model.render_screen(0)
    assert model.render_screen.cache_info().currsize==1
    ref=weakref.ref(model)
    del model
    gc.collect()
    assert ref() is None


def test_native_screenshot_and_export_bytes_are_consistent(tmp_path):
    rom=synthetic_rom()
    doc=EditorDocument(rom)
    before=doc.view(0).render_screen(0).tobytes()
    doc.paint_structure(5,'Screen',0,0,23)
    assert doc.view(0).render_screen(0).tobytes()!=before
    file=tmp_path/'output.sms'
    info=doc.save_rom(file)
    data=file.read_bytes()
    assert len(data)==0x40000
    assert data[:0x40000]!=rom
    assert checksum(data)==int.from_bytes(data[0x7FFA:0x7FFC],'little')
    assert info['size']==len(data)
    reopened=EditorDocument(data)
    assert reopened.library().children(5,'Screen',0)[0]==23


def test_incremental_structure_counts_match_full_rebuild_at_every_layer():
    doc=EditorDocument(synthetic_rom())
    old_index=doc.library()
    old_counts=old_index.usages(5,'Halfscreen',0)
    operations=(
        (5,'Screen',0,0,32),
        (5,'Halfscreen',3,1,42),
        (6,'Quarterscreen',2,5,66),
        (7,'Strip',3,6,84),
        (5,'Metatile',5,2,275),
        (5,'Screen',0,0,44),
    )
    for args in operations:
        doc.paint_structure(*args)
        assert doc.library().rom==doc.build_rom()
        compare_indexes(doc.library(),LibraryIndex(doc.build_rom()))
    # Keep indexes from other revisions stable for history and inspectors.
    assert old_index.usages(5,'Halfscreen',0)==old_counts
    assert old_index.children(5,'Screen',0)!=(44,5)
    assert doc.undo()
    compare_indexes(doc.library(),LibraryIndex(doc.build_rom()))
    assert doc.redo()
    compare_indexes(doc.library(),LibraryIndex(doc.build_rom()))


def test_incremental_structure_index_preserves_unmodified_tables():
    doc=EditorDocument(synthetic_rom())
    before=doc.library()
    child=before.children(5,'Strip',2)[0]
    doc.paint_structure(5,'Strip',2,0,(child+1)%256)
    after=doc.library()
    assert before is not after
    assert before._defs[5]['Strip'] is not after._defs[5]['Strip']
    assert before._defs[6] is after._defs[6]
    assert before._level_screens is after._level_screens
    assert before.children(5,'Strip',2)[0]==child
    assert after.children(5,'Strip',2)[0]!=(child)


def test_vdp_attribute_only_change_invalidates_image_cache():
    source=synthetic_rom()
    idx=LibraryIndex(source)
    renderer=LibraryRenderer(None,idx,rom_bytes=source)
    previous=renderer.render(5,'Metatile',4,'1')
    # Attribute bit 15 changes display behavior, not the 9-bit tile index.
    from pfox.rom.structure import BANK_TABLES
    address=5*0x4000+BANK_TABLES[5][4]-0x8000+4*8+1
    changed=bytearray(source)
    changed[address]^=0x80
    updated=LibraryIndex(bytes(changed))
    assert updated.children(5,'Metatile',4)==idx.children(5,'Metatile',4)
    renderer.update_index(updated)
    assert renderer.image_version(5,'Metatile',4)==1
    assert renderer.render(5,'Metatile',4,'1') is not previous
