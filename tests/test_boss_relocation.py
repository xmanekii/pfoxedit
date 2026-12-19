"""Regression coverage for exporting and reopening relocated bosses."""
import os
from pathlib import Path

import pytest

from pfox.rom.boss_graphics import CODE_START as GRAPHICS_CODE_START, has_graphics_restore
from pfox.rom.boss_relocation import CODE_START, CODE_END, has_relocation, install_relocation
from pfox.rom.editor_core import EditError, EditorDocument, checksum


@pytest.fixture
def rom():
    path = Path(os.environ.get('PSYCHO_FOX_ROM', '/mnt/data/Psycho Fox.sms'))
    if not path.is_file():
        pytest.skip('Specify PSYCHO_FOX_ROM')
    return path.read_bytes()


def move_boss(doc, level, type_id, x):
    ordinal = next(i for i, row in enumerate(doc.records('enemy', level))
                   if row[3] == type_id)
    doc.move_object('enemy', level, ordinal, x)


def boss_x(doc, level, type_id):
    row = next(row for row in doc.records('enemy', level) if row[3] == type_id)
    return row[0] * 256 + (row[1] & 0xF0)


def test_shared_bosses_reopen_with_independent_x_and_reserved_code(rom, tmp_path):
    doc = EditorDocument(rom)
    doc.place_enemy(0, 0x200, 590, 1)  # needs a relocated list
    move_boss(doc, 2, 0x11, 0x10C0)
    assert has_relocation(doc.build_rom())
    assert boss_x(doc, 14, 0x11) == 0x1100
    move_boss(doc, 14, 0x11, 0x1000)
    report = doc.allocation_report()
    assert report['pools'][1]['end'] == CODE_START
    assert not has_graphics_restore(doc.build_rom())
    assert all(row['end'] <= CODE_START or row['start'] >= CODE_END
               for row in report['rows'] if row['kind'] == 'enemy')

    output = tmp_path / 'edited.sms'
    doc.save_rom(output)
    exported = output.read_bytes()
    reopened = EditorDocument.open(output)
    assert reopened.build_rom() == exported
    assert has_relocation(exported)
    assert checksum(exported) == int.from_bytes(exported[0x7FFA:0x7FFC], 'little')
    assert boss_x(reopened, 2, 0x11) == 0x10C0
    assert boss_x(reopened, 14, 0x11) == 0x1000

    move_boss(reopened, 2, 0x11, 0x1040)
    assert reopened.build_rom()[CODE_START:CODE_END] == exported[CODE_START:CODE_END]
    assert boss_x(reopened, 14, 0x11) == 0x1000
    assert reopened.undo()
    assert reopened.build_rom() == exported


def test_old_editor_boss_move_is_patched_on_export(rom):
    legacy = bytearray(rom)
    legacy[0x1267E:0x12680] = b'\x10\xC1'
    doc = EditorDocument(legacy)
    assert has_relocation(doc.build_rom())
    assert boss_x(doc, 2, 0x11) == 0x10C0


def test_occupied_code_area_refuses_boss_move_without_mutation(rom):
    modified = bytearray(rom)
    modified[CODE_START] = 0
    doc = EditorDocument(modified)
    with pytest.raises(EditError, match='unused space'):
        move_boss(doc, 2, 0x11, 0x10C0)
    assert doc.build_rom() == modified
    assert not doc.dirty


def test_previous_relocation_export_preserves_disabled_graphics_restore(rom):
    previous = bytearray(rom)
    previous[0x1267E:0x12680] = b'\x10\xC1'
    install_relocation(previous)
    doc = EditorDocument(previous)
    patched = doc.build_rom()
    assert not has_graphics_restore(patched)
    assert patched[CODE_START:CODE_END] == previous[CODE_START:CODE_END]
    assert boss_x(doc, 2, 0x11) == 0x10C0
    assert EditorDocument(patched).build_rom() == patched


def test_normal_enemy_after_stock_boss_does_not_enable_graphics_restore(rom):
    doc = EditorDocument(rom)
    doc.place_enemy(2, 0x1150, 170, 1)
    patched = doc.build_rom()
    assert not has_graphics_restore(patched)
    assert not has_relocation(patched)
    assert boss_x(doc, 2, 0x11) == 0x1100
    assert doc.undo()
    assert doc.build_rom() == rom
