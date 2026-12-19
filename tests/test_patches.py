"""Engine patch recognition, transactions and allocation."""
import os
from pathlib import Path

import pytest

from pfox.rom.editor_core import EditorDocument, EditError
from pfox.rom.boss_graphics import CODE_START, has_graphics_restore
from pfox.rom.patches import TAIL, initialisation


@pytest.fixture
def rom():
    path = Path(os.environ.get('PSYCHO_FOX_ROM', '/mnt/data/Psycho Fox.sms'))
    if not path.is_file():
        pytest.skip('Specify PSYCHO_FOX_ROM')
    return path.read_bytes()


def test_round_trip(rom):
    doc = EditorDocument(rom)
    settings = dict(start_level=20, character=3, infinite_lives=True,
                    disable_round_number=True, disable_bonus=True, disable_air_running=True,
                    disable_enemy_drops=True, graphics_restore=True)
    for name, value in settings.items():
        doc.set_patch(name, value)
    patched = doc.build_rom()
    assert doc.dirty
    assert doc.undo() and not has_graphics_restore(doc.build_rom())
    assert doc.redo() and doc.build_rom() == patched
    reopened = EditorDocument(patched)
    assert not reopened.dirty
    for name, value in settings.items():
        assert reopened.patch_value(name) == value
        reopened.set_patch(name, 0 if type(value) is int else False)
    assert reopened.build_rom() == rom
    assert reopened.allocation_report()['pools'] == EditorDocument(rom).allocation_report()['pools']


def test_occupied_padding(rom):
    data = bytearray(rom)
    data[TAIL+len(initialisation(0, 0))] = 0
    doc = EditorDocument(data)
    with pytest.raises(EditError, match='padding'):
        doc.set_patch('character', 1)
    assert not doc.dirty and doc.build_rom() == data


def test_occupied_graphics(rom):
    data = bytearray(rom)
    data[CODE_START] = 0
    doc = EditorDocument(data)
    with pytest.raises(EditError, match='unused space'):
        doc.set_patch('graphics_restore', True)
    assert not doc.dirty and doc.build_rom() == data


def test_unknown_code_preserved(rom):
    data = bytearray(rom)
    data[0x41AE] = 0
    doc = EditorDocument(data)
    with pytest.raises(EditError, match='Unrecognised'):
        doc.set_patch('disable_round_number', True)
    doc.set_patch('infinite_lives', True)
    assert doc.build_rom()[0x41AE] == 0


def test_graphics_toggle_with_relocation(rom):
    doc = EditorDocument(rom)
    i = next(i for i, row in enumerate(doc.records('enemy', 2)) if row[3] == 0x11)
    doc.move_object('enemy', 2, i, 0x10c0)
    baseline = doc.build_rom()
    available = doc.allocation_report()['pools'][1]['available']
    doc.set_patch('graphics_restore', True)
    assert doc.allocation_report()['pools'][1]['available'] == available - 128
    doc.set_patch('graphics_restore', False)
    assert doc.build_rom() == baseline


def test_graphics_only_reserves_128_bytes(rom):
    doc = EditorDocument(rom)
    available = doc.allocation_report()['pools'][1]['available']
    doc.set_patch('graphics_restore', True)
    assert doc.allocation_report()['pools'][1]['available'] == available - 128
    doc.set_patch('graphics_restore', False)
    assert doc.build_rom() == rom


@pytest.mark.parametrize('level',range(0x15,0x1d))
def test_warp_start_round_trip(rom,level):
    doc=EditorDocument(rom)
    doc.set_patch('start_level',level)
    doc.set_patch('character',3)
    reopened=EditorDocument(doc.build_rom())
    assert reopened.patch_value('start_level')==level
    assert reopened.patch_value('character')==3
    reopened.set_patch('start_level',0)
    reopened.set_patch('character',0)
    assert reopened.build_rom()==rom


def test_undefined_start_level_rejected(rom):
    doc=EditorDocument(rom)
    with pytest.raises(EditError,match='Invalid starting condition'):
        doc.set_patch('start_level',0x1d)
    assert doc.build_rom()==rom


def test_air_running_patch_exact_bytes(rom):
    doc = EditorDocument(rom)
    assert doc.patch_value('disable_air_running') is False
    pools = doc.allocation_report()['pools']
    doc.set_patch('disable_air_running', True)
    expected = bytearray(rom)
    expected[0x0A4F:0x0A59] = bytes.fromhex('c3 8b 0a') + bytes(7)
    assert doc.build_rom() == expected
    assert doc.allocation_report()['pools'] == pools
    assert doc.undo() and doc.build_rom() == rom
    assert doc.redo() and doc.build_rom() == expected
    reopened = EditorDocument(expected)
    assert reopened.patch_value('disable_air_running') is True
    reopened.set_patch('disable_air_running', False)
    assert reopened.build_rom() == rom


@pytest.mark.parametrize('address', [0x0902, 0x0A45, 0x0A4F, 0x0A67, 0x0A8B])
def test_air_running_unknown_code(rom, address):
    data = bytearray(rom)
    data[address] ^= 0xff
    doc = EditorDocument(data)
    with pytest.raises(EditError, match='Unrecognised'):
        doc.set_patch('disable_air_running', True)
    assert not doc.dirty and doc.build_rom() == data


def test_enemy_drops_exact_bytes(rom):
    doc = EditorDocument(rom)
    assert doc.patch_value('disable_enemy_drops') is False
    pools = doc.allocation_report()['pools']
    doc.set_patch('disable_enemy_drops', True)
    expected = bytearray(rom)
    expected[0x037E] = 0
    assert doc.build_rom() == expected
    assert doc.allocation_report()['pools'] == pools
    assert doc.undo() and doc.build_rom() == rom
    assert doc.redo() and doc.build_rom() == expected
    reopened = EditorDocument(expected)
    assert reopened.patch_value('disable_enemy_drops') is True
    reopened.set_patch('disable_enemy_drops', False)
    assert reopened.build_rom() == rom


@pytest.mark.parametrize('address', [0x037A, 0x037E, 0x0381, 0x038F])
def test_enemy_drops_unknown_code(rom, address):
    data = bytearray(rom)
    data[address] ^= 0xff
    doc = EditorDocument(data)
    with pytest.raises(EditError, match='Unrecognised'):
        doc.set_patch('disable_enemy_drops', True)
    assert not doc.dirty and doc.build_rom() == data
