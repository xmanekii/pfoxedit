"""Bank $04 Z80 patches for trigger-relative boss encounters."""

BOSS_IDS = (0x08, 0x0C, 0x11, 0x16)
STOCK_TRIGGERS = {
    2: (0x11, 0x1100),
    5: (0x0C, 0x10F0),
    8: (0x08, 0x1100),
    11: (0x0C, 0x10F0),
    14: (0x11, 0x1100),
    17: (0x08, 0x1700),
    20: (0x16, 0x10F0),
}

BANK_OFFSET = 0x8000  # Add to bank $04 CPU addresses to get file offsets.
CODE_CPU = 0xBF10
CODE_START = BANK_OFFSET + CODE_CPU


def _word(value):
    return (value & 0xFFFF).to_bytes(2, "little")


def _build_patch():
    code = bytearray()
    hooks = []

    def routine(body):
        address = CODE_CPU + len(code)
        code.extend(body)
        return address

    def hook(address, original, replacement):
        assert len(original) == len(replacement)
        hooks.append((BANK_OFFSET + address, original, replacement))

    # HL = ((camera X + $F8) & $FFF0) + DE. This is the X the
    # record scanner matched. The boss lock keeps camera X fixed in battle.
    # Preserve AF and BC, leaving both index registers and DE alone.
    arena_x = routine(bytes.fromhex(
        "F5 C5 2A 22 C0 01 F8 00 09 7D E6 F0 6F 19 C1 F1 C9"
    ))

    # Original LD HL,nn sites each fit a CALL. A low-byte-only store in
    # the $16 setup instead needs a full store from the replacement routine.
    spawns = (
        # CPU site, stock trigger X, stock object X, original store width.
        (0x8C4A, 0x1700, 0x16C0, 2),  # $08, default branch
        (0x8C50, 0x1100, 0x10B0, 2),  # $08, 3-3 branch
        (0x8EF1, 0x10F0, 0x1020, 2),  # $0C body
        (0x8F05, 0x10F0, 0x1018, 2),
        (0x8F18, 0x10F0, 0x10C8, 2),
        (0x8F2B, 0x10F0, 0x10C0, 2),
        (0x925C, 0x1100, 0x1070, 2),  # $11 body and segments
        (0x9283, 0x1100, 0x10D0, 2),  # $11 helper
        (0x96BB, 0x1100, 0x10C8, 2),  # $11 helper's later projectile
        (0x9762, 0x10F0, 0x1068, 2),  # $16 body
        (0x9776, 0x10F0, 0x10A8, 1),
        (0x9788, 0x10F0, 0x10A0, 1),
        (0x979A, 0x10F0, 0x10B8, 1),
    )
    for site, trigger, x, width in spawns:
        # PUSH DE; LD DE,offset; CALL arena_x; POP DE; [store HL]; RET
        body = b"\xD5\x11" + _word(x - trigger) + b"\xCD" + _word(arena_x) + b"\xD1"
        store = b"\x22\x82\xCA" if width == 1 else b""
        address = routine(body + store + b"\xC9")
        call = b"\xCD" + _word(address)
        if width == 1:
            hook(site, bytes((0x3E, x & 0xFF, 0x32, 0x82, 0xCA)), call + b"\0\0")
        else:
            hook(site, b"\x21" + _word(x), call)

    # $0C uses the helper's live X. Subtract $14 from both bytes together.
    hook(0x91D1, bytes.fromhex("2E 42 7E D6 14 32 82 CA 2C 7E 32 83 CA"),
         bytes.fromhex("2A 42 CB 11 EC FF 19 22 82 CA 00 00 00"))

    # Clamp HL to [anchor + DE, anchor + DE + BC]. Return Z if the
    # candidate was inside (upper bound exclusive, as in the original).
    clamp_x = routine(
        b"\xE5\xCD" + _word(arena_x) + bytes.fromhex(
            "EB E1 B7 ED 52 38 09 B7 ED 42 30 07 09 19 AF C9 "
            "EB 18 02 EB 09 3E 01 B7 C9"
        )
    )

    # $16 body during horizontal movement. Its moving X is in the
    # alternate register set at this hook. The old facing toggle expects
    # the main register set and the object's page in H.
    body_clamp = routine(
        bytes.fromhex("11 30 FF 01 90 00 CD") + _word(clamp_x) +
        bytes.fromhex("28 07 22 02 CB D9 C3 29 98 D9 C9")
    )
    hook(0x9814, bytes.fromhex("7D D9 FE"), b"\xC3" + _word(body_clamp))

    # $16 moving helper and its two associated objects. The old path
    # updated three low bytes and set the helper's state at a boundary.
    helper_clamp = routine(
        bytes.fromhex("11 30 FF 01 B0 00 CD") + _word(clamp_x) +
        bytes.fromhex(
            "28 03 22 42 CB F5 11 F8 FF 19 22 62 CB "
            "11 18 00 19 22 82 CB F1 C8 C3 1D 9B"
        )
    )
    hook(0x9AF4, bytes.fromhex("7D FE D0"), b"\xC3" + _word(helper_clamp))

    assert CODE_CPU + len(code) <= 0xC000
    return bytes(code), tuple(hooks)


CODE, HOOKS = _build_patch()
CODE_END = CODE_START + len(CODE)


def has_relocation(rom):
    return (rom[CODE_START:CODE_END] == CODE and
            all(rom[addr:addr + len(patch)] == patch for addr, _, patch in HOOKS))


def supports_relocation(rom):
    return all(rom[addr:addr + len(stock)] == stock for addr, stock, _ in HOOKS)


def install_relocation(rom):
    """Install into a ROM after the caller has checked live list ranges."""
    if not supports_relocation(rom):
        raise ValueError("Boss relocation requires the stock boss code or a supported export.")
    if rom[CODE_START:CODE_END] != b"\xFF" * len(CODE):
        raise ValueError("Boss relocation needs unused space at the end of ROM bank $04.")
    rom[CODE_START:CODE_END] = CODE
    for addr, _, patch in HOOKS:
        rom[addr:addr + len(patch)] = patch
