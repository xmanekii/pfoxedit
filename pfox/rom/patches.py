"""Recognise and encode the supported, reversible engine patches."""
from itertools import product

from pfox.rom.structure import LEVELS
from pfox.rom.boss_graphics import CODE, CODE_START, HOOKS, has_graphics_restore

INIT = 0x2DEDD
TAIL = 0x2DEF5
PREFIX = bytes.fromhex('3e 0e 32 0e c0 af 32 d6 c1 32 1d c0 21 17 c0 11 18 c0 01 04 00 77 ed b0')
LIVES_INIT = bytes.fromhex('3e 03 32 16 c0 3a 00 df fe 60 d0')


def initialisation(level, character):
    code = (bytes((0x3e, character, 0x32, 0x17, 0xc0)) if character else b'')
    code += LIVES_INIT
    code += bytes((0x3e, level)) if level else b'\xaf'
    return code + bytes.fromhex('32 20 c0 c9')


# Match the actual code, including the shared conditional return.
INIT_VARIANTS = {initialisation(l, c): (l, c) for l, c in product(range(len(LEVELS)), range(4))}
SIMPLE = {
    'infinite_lives': (0x0F30, bytes.fromhex('21 16 c0 35 28 08 af 32 19 c0 3e 0e 18 07 3e 01 32 10 c0 3e 0d 32 0e c0'), 3, b'\0'*3),
    'disable_round_number': (0x41AE, bytes.fromhex('3a 20 c0 fe 15 d0'), 0, b'\xc9'),
    'disable_air_running': (0x0A45, bytes.fromhex('3a 4a c2 b7 28 04 af 32 4a c2 3e 60 32 27 c2 3e 0c c3 02 09'), 10, bytes.fromhex('c3 8b 0a') + bytes(7)),
    'disable_enemy_drops': (0x037A, bytes.fromhex('cd 2e 7f e6 0f fe 0c d8 fe 0e 30 06 3e 03 1e ac 18 04 3e 04 1e 88'), 4, b'\0'),
    'disable_bonus': (0x2D0D2, bytes.fromhex('3a 19 c0 b7 20 0d 3e 06 77 3e 3c 32 d4 c1'), 4, b'\0'*2),
}


def read_patch(rom, name):
    if name in ('start_level', 'character'):
        if rom[INIT:TAIL] == PREFIX:
            for code, values in INIT_VARIANTS.items():
                if rom[TAIL:TAIL+len(code)] == code:
                    return values[name == 'character']
    elif name == 'graphics_restore':
        if has_graphics_restore(rom):
            return True
        if all(rom[a:a+len(stock)] == stock for a, stock, _ in HOOKS):
            return False
    else:
        if name == 'disable_air_running':
            for addr, signature in (
                    (0x0902, '32 03 c2 c9'),
                    (0x0A67, '21 27 c2 35 28 1e'),
                    (0x0A8B, '3e 04 32 07 c2 3e 02 c3 02 09')):
                expected = bytes.fromhex(signature)
                if rom[addr:addr+len(expected)] != expected:
                    raise ValueError('Unrecognised ROM code for disable air running; patch unavailable.')
        addr, stock, offset, replacement = SIMPLE[name]
        patched = stock[:offset] + replacement + stock[offset+len(replacement):]
        actual = rom[addr:addr+len(stock)]
        if actual == stock:
            return False
        if actual == patched:
            return True
    raise ValueError(f'Unrecognised ROM code for {name.replace("_", " ")}; patch unavailable.')


def patch_writes(rom, name, value):
    current = read_patch(rom, name)
    if name in ('start_level', 'character'):
        limit = len(LEVELS) if name == 'start_level' else 4
        if type(value) is not int or not 0 <= value < limit:
            raise ValueError('Invalid starting condition.')
        level, character = (read_patch(rom, k) for k in ('start_level', 'character'))
        old = initialisation(level, character)
        new = initialisation(value if name == 'start_level' else level,
                             value if name == 'character' else character)
        if len(new) > len(old) and rom[TAIL+len(old):TAIL+len(new)] != b'\xff'*(len(new)-len(old)):
            raise ValueError('Starting conditions need unused padding in ROM bank $0B.')
        return [(TAIL, new.ljust(max(len(old), len(new)), b'\xff'))]
    if type(value) is not bool:
        raise ValueError('Expected a patch toggle.')
    if current == value:
        return []
    if name == 'graphics_restore':
        if value and rom[CODE_START:CODE_START+len(CODE)] != b'\xff'*len(CODE):
            raise ValueError('Boss graphics restoration needs unused space in ROM bank $04.')
        return [(CODE_START, CODE if value else b'\xff'*len(CODE))] + [
            (addr, patched if value else stock) for addr, stock, patched in HOOKS]
    addr, stock, offset, replacement = SIMPLE[name]
    return [(addr+offset, replacement if value else stock[offset:offset+len(replacement)])]
