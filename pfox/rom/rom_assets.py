"""Rebuild static background VRAM and CRAM solely from a Psycho Fox ROM.

Each 0x800-byte range is a verified exact match to the user's Gearsystem
world/warp dump, with one documented exception: World 7 has two tile patterns
modified at runtime in its dump, so we deliberately load their ROM originals.
The final VRAM 0x3800:0x4000 is not static background pattern data.
"""

# World number 1..7, plus 'warp'. Source physical offsets for VRAM
# destinations 0x0000,0x0800,...,0x3000. Sizes are always 0x800 bytes.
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
# First 16 CRAM bytes vary; palette 1 (last 16) always from ROM $257.
PALETTE0_OFFSETS = {1:0x247, 2:0x7C8E, 3:0x7C5E, 4:0x247,
                    5:0x7C6E, 6:0x7C7E, 7:0x7C6E, 'warp':0x7C6E}


def rebuild(rom: bytes, world):
    if len(rom) != 0x40000:
        raise ValueError('Expected a headerless 256 KiB Psycho Fox ROM')
    vram = bytearray(0x4000)
    for block, source in enumerate(GRAPHICS_OFFSETS[world]):
        vram[block*0x800:(block+1)*0x800] = rom[source:source+0x800]
    cram = rom[PALETTE0_OFFSETS[world]:PALETTE0_OFFSETS[world]+16] + rom[0x257:0x267]
    return bytes(vram), cram
