"""Restore the world patterns overwritten by a boss's VRAM upload."""

from pfox.rom.boss_relocation import BANK_OFFSET, BOSS_IDS, CODE_START as RELOCATION_START
from pfox.rom.rom_assets import GRAPHICS_OFFSETS


CODE_START = RELOCATION_START - 0x80
CODE_CPU = CODE_START - BANK_OFFSET
CHUNK_SIZE = 0x40


def needs_graphics_restore(records):
    """A normal enemy after a boss needs the world patterns on the same stage."""
    seen_boss = False
    for record in records:
        if record[3] in BOSS_IDS:
            seen_boss = True
        elif seen_boss:
            return True
    return False


def _word(value):
    return value.to_bytes(2, "little")


def _build_patch():
    descriptors = bytearray()
    for world in range(1, 8):
        # The stock boss upload covers VRAM $1800-$1FFF, or $1000-$1FFF
        # in world 7. That world's two source blocks are consecutive.
        start = 0x1000 if world == 7 else 0x1800
        size = 0x2000 - start
        source = GRAPHICS_OFFSETS[world][start // 0x800]
        bank, address = divmod(source, 0x4000)
        descriptors.extend(_word(start) + _word(0x8000 + address) +
                           _word(CHUNK_SIZE) + bytes((bank, size // CHUNK_SIZE)))

    # At $855B, only schedule a transfer if the encounter was active.
    # Install the descriptor in $CAC0-$CAC7 and set $CAC8=2 to distinguish
    # the restoration from the original boss upload ($CAC8=1).
    # Keep the camera locked through the last chunk. Continue stock cleanup
    # at $8562, with $CAB4 cleared so the stock routine restores level music.
    prefix = bytes.fromhex("3A B4 CA B7")  # LD A,($CAB4); OR A
    select = bytes.fromhex("3A 21 C0 07 07 07 4F 06 00 21")  # HL = table + world*8
    queue = bytes.fromhex("09 11 C0 CA 0E 08 ED B0 3E 02 32 C8 CA")
    clear_lock = bytes.fromhex("32 21 C2")
    cleanup_tail = bytes.fromhex("AF 32 B4 CA C3 62 85")
    cleanup_size = len(prefix + select + queue + clear_lock + cleanup_tail) + 6

    # At $9C63, release the scroll lock only after a restoration.
    finish = bytes.fromhex("3A C8 CA FE 02 20 04 AF 32 21 C2 AF 32 C8 CA C9")
    # $8000 may reach the scanner on the same frame that cleanup queues
    # a transfer. Leave the next record pending until the world tiles are back.
    scan = bytes.fromhex("3A C8 CA FE 02 C8 C3 20 80")

    descriptor_address = CODE_CPU + cleanup_size + len(finish) + len(scan)
    schedule = select + _word(descriptor_address) + queue
    cleanup = (prefix + bytes((0x28, len(schedule) + 2)) + schedule +
               bytes((0x18, len(clear_lock))) + clear_lock + cleanup_tail)
    assert len(cleanup) == cleanup_size
    code = cleanup + finish + scan + descriptors
    assert CODE_START + len(code) <= RELOCATION_START

    hooks = (
        (0x855B, bytes.fromhex("AF 32 B4 CA 32 21 C2"), CODE_CPU),
        (0x9C63, bytes.fromhex("AF 32 C8 CA C9"), CODE_CPU + len(cleanup)),
        (0x801C, bytes.fromhex("CD 20 80"), CODE_CPU + len(cleanup) + len(finish)),
    )
    return bytes(code), tuple((BANK_OFFSET + site, original, b"\xC3" + _word(target) +
                               bytes(len(original) - 3))
                              for site, original, target in hooks)


CODE, HOOKS = _build_patch()
CODE_END = CODE_START + len(CODE)


def has_graphics_restore(rom):
    return (rom[CODE_START:CODE_END] == CODE and
            all(rom[addr:addr + len(patch)] == patch for addr, _, patch in HOOKS))


def install_graphics_restore(rom):
    if any(rom[addr:addr + len(stock)] != stock for addr, stock, _ in HOOKS):
        raise ValueError("Boss graphics restoration requires the stock cleanup code or a supported export.")
    if rom[CODE_START:CODE_END] != b"\xFF" * len(CODE):
        raise ValueError("Boss graphics restoration needs unused space at the end of ROM bank $04.")
    rom[CODE_START:CODE_END] = CODE
    for addr, _, patch in HOOKS:
        rom[addr:addr + len(patch)] = patch
