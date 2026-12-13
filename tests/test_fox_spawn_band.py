"""Native Fox spawn-band editing: existing table bytes only, no ROM patches."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pfox.rom.editor_core import EditorDocument, EditError, ROM_SIZE
from pfox.rom.overlays import _read_initial_fox_spawn
from pfox.support.fox_spawn import atlas_spawn_y, snapped_spawn_band, SPAWN_BAND_TABLE


def synthetic_doc():
    """Isolate one-byte writes from unrelated original-ROM pointer tables."""
    doc = EditorDocument.__new__(EditorDocument)
    data = bytearray(ROM_SIZE)
    for level in range(29):
        data[SPAWN_BAND_TABLE + level] = 1 if level >= 21 else 3
    doc.original = bytes(data)
    doc.source_path = None
    doc.struct_edits = {}
    doc.list_edits = {}
    doc.repack_kinds = set()
    doc.undo_stack = []
    doc.redo_stack = []
    doc.revision = 0
    doc._rom_cache = None
    doc._library_cache = None
    doc.slots = {}
    return doc


def test_original_fox_spawn_positions_and_drag_snap():
    assert [atlas_spawn_y(0, b) for b in (1, 2, 3)] == [144, 368, 592]
    assert [atlas_spawn_y(0x15, b) for b in (1, 2, 3)] == [16, 240, 464]
    for level in (0, 21):
        for band in (1, 2, 3):
            y = atlas_spawn_y(level, band)
            assert snapped_spawn_band(level, y, 0) == band
            assert snapped_spawn_band(level, y + 7, 7) == band
    assert snapped_spawn_band(0, -1) is None
    assert snapped_spawn_band(0, 672) is None
    assert snapped_spawn_band(0, 260) == 2
    assert snapped_spawn_band(21, 128) == 1
    assert snapped_spawn_band(21, 129) == 2
    with pytest.raises(ValueError):
        atlas_spawn_y(0, 4)


def test_native_band_edits_change_only_one_ROM_byte_and_support_undo():
    doc = synthetic_doc()
    orig = doc.build_rom()
    plan = doc.plan_operation('set_fox_spawn_band', 0, 1)
    assert plan == {'warnings': [], 'relocations': [], 'new_definitions': [],
                    'bytes_changed': 1}
    doc.set_fox_spawn_band(0, 1)
    altered = doc.build_rom()
    assert [(i, a, b) for i, (a, b) in enumerate(zip(orig, altered)) if a != b] == [
        (SPAWN_BAND_TABLE, 3, 1)
    ]
    assert _read_initial_fox_spawn(altered, 0).y == 144
    assert doc.dirty
    assert doc.undo()
    assert doc.build_rom() == orig
    assert doc.redo()
    assert doc.build_rom() == altered
    doc.set_fox_spawn_band(0, 3)
    assert doc.build_rom() == orig
    assert not doc.dirty


def test_warp_band_edits_keep_the_special_within_band_offset():
    doc = synthetic_doc()
    doc.set_fox_spawn_band(21, 2)
    rec = _read_initial_fox_spawn(doc.build_rom(), 21)
    assert rec.type_id == 2
    assert rec.y == 240
    assert 'Initial game Y: $0210' in rec.details
    assert rec.x == 112
    assert _read_initial_fox_spawn(doc.build_rom(), 22).y == 16


@pytest.mark.parametrize('level,band', [(-1,1),(29,1),(0,0),(0,4),(0,255),(0,2.0),(0,True)])
def test_invalid_spawn_table_inputs_cannot_modify_ROM(level,band):
    doc = synthetic_doc()
    orig = doc.build_rom()
    with pytest.raises(EditError):
        doc.set_fox_spawn_band(level, band)
    assert doc.build_rom() == orig
    assert not doc.undo_stack


def test_reselecting_original_band_is_noop():
    doc = synthetic_doc()
    doc.set_fox_spawn_band(0, 3)
    assert not doc.dirty
    assert not doc.undo_stack
