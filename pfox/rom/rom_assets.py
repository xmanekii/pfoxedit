"""Reconstruct known Psycho Fox graphics states from the original ROM.

World graphics are the baseline. Character and boss graphics overwrite selected
VRAM ranges during gameplay; the offsets below were matched byte-for-byte
against VRAM captures. The final 2 KiB of VRAM stores video tables, not an
additional static sprite atlas.
"""
from __future__ import annotations

# Seven 0x800-byte blocks loaded at VRAM $0000 through $37FF.
GRAPHICS_OFFSETS = {
    1: (0x30000, 0x30800, 0x34000, 0x34800, 0x38000, 0x38800, 0x37800),
    2: (0x30000, 0x30800, 0x34000, 0x35000, 0x38000, 0x39000, 0x37800),
    3: (0x30000, 0x30800, 0x34000, 0x34800, 0x39800, 0x3A000, 0x37800),
    4: (0x30000, 0x30800, 0x34000, 0x34800, 0x38000, 0x38800, 0x37800),
    5: (0x30000, 0x30800, 0x34000, 0x34800, 0x38000, 0x3A800, 0x37800),
    6: (0x30000, 0x30800, 0x34000, 0x35000, 0x38000, 0x3B000, 0x37800),
    7: (0x30000, 0x30800, 0x34000, 0x34800, 0x38000, 0x3B800, 0x37800),
    'warp': (0x30000, 0x30800, 0x34000, 0x34800, 0x38000, 0x3B800, 0x37800),
}

PALETTE0_OFFSETS = {1:0x247, 2:0x7C8E, 3:0x7C5E, 4:0x247,
                    5:0x7C6E, 6:0x7C7E, 7:0x7C6E, 'warp':0x7C6E}

# source offset, destination in VRAM, byte count; captured from gameplay.
GRAPHICS_OVERLAYS = {
    'fox':     (0x30000, 0x0000, 0x0C00),
    'tiger':   (0x31000, 0x0000, 0x0C00),
    'pig':     (0x32000, 0x0000, 0x0C00),
    'hippo':   (0x32000, 0x0000, 0x0C00),
    'monkey':  (0x33000, 0x0000, 0x0C00),
    'boss_w1': (0x36800, 0x1800, 0x0800),
    'boss_w2': (0x35800, 0x1800, 0x0800),
    'boss_w3': (0x36000, 0x1800, 0x0800),
    'boss_w7': (0x20000, 0x1000, 0x1000),
}
GRAPHICS_SOURCE_NAMES = {
    'base': 'Normal world',
    'fox': 'Fox',
    'tiger': 'Tiger',
    'pig': 'Hippo',       # Older recipe source name.
    'hippo': 'Hippo',
    'monkey': 'Monkey',
    'boss_w1': 'Boss — World 1',
    'boss_w2': 'Boss — World 2',
    'boss_w3': 'Boss — World 3',
    'boss_w7': 'Boss — World 7',
}
PALETTE_NAMES = {'sprite': 'Sprite', 'background': 'Background'}


def rebuild(rom: bytes, world, graphics_source: str = 'base') -> tuple[bytes, bytes]:
    """Return the captured-style VRAM pattern region and ROM-backed CRAM."""
    if len(rom) != 0x40000:
        raise ValueError('Expected a headerless 256 KiB Psycho Fox ROM')
    if world not in GRAPHICS_OFFSETS:
        raise ValueError(f'Unknown world: {world!r}')
    if graphics_source not in GRAPHICS_SOURCE_NAMES:
        raise ValueError(f'Unknown graphics source: {graphics_source!r}')

    vram = bytearray(0x4000)
    for block, source in enumerate(GRAPHICS_OFFSETS[world]):
        vram[block*0x800:(block+1)*0x800] = rom[source:source+0x800]
    if graphics_source != 'base':
        source, dest, length = GRAPHICS_OVERLAYS[graphics_source]
        vram[dest:dest+length] = rom[source:source+length]

    cram = rom[PALETTE0_OFFSETS[world]:PALETTE0_OFFSETS[world]+16] + rom[0x257:0x267]
    return bytes(vram), cram
