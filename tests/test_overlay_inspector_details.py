"""Inspector descriptions should present values, rather than implementation notes."""
from pfox.rom import overlays


def sample_rom():
    rom=bytearray(0x20000)
    # Synthetic enemy table at ROM $10000, with a single enemy entry.
    rom[0x12400:0x12402]=(0x8000).to_bytes(2,'little')
    rom[0x10000:0x10005]=bytes((0,0x11,0x40,0x03,0x1f))
    # Synthetic egg and event tables, with one record apiece.
    rom[0x5753:0x5755]=(0x5000).to_bytes(2,'little')
    rom[0x5000:0x5003]=bytes((0,0x20,0xff))
    rom[0x514c:0x514e]=(0x5200).to_bytes(2,'little')
    rom[0x5200:0x5209]=bytes((0,0x10,0x01,0x20,0,0x40,1,0,0xff))
    rom[0x4405]=1
    # Warp-exit pointers for layout 0x15.
    rom[0x31e8:0x31ea]=(0x31f8).to_bytes(2,'little')
    rom[0x31ea:0x31ec]=(0x31fa).to_bytes(2,'little')
    rom[0x31f8:0x31fa]=bytes((0,1))
    return bytes(rom)


def test_inspector_records_are_factual_and_compact():
    rom=sample_rom()
    enemy=overlays._read_enemies(rom,0)[0]
    egg=overlays._read_eggs(rom,0)[0]
    event=overlays._read_events(rom,0)[0]
    spawn=overlays._read_initial_fox_spawn(rom,0)
    exit_record=overlays._read_warp_exits(rom,0x15)[0]
    descriptions=(enemy.details,egg.details,event.details,spawn.details,exit_record.details)
    for description in descriptions:
        assert 'ROM ' in description
        assert '\n\nThe ' not in description
        assert '\nNOTE:' not in description
    assert 'Decoded game Y:' in enemy.details
    assert 'The marker is' not in enemy.details
    assert 'Y field: not stored' in egg.details
    assert 'TRIGGER X:' in event.details
    assert 'OBJECT X:' in event.details
    assert 'Y-band table ROM offset:' in spawn.details
    assert 'Respawns and in-game' not in spawn.details
    assert 'Destination level index:' in exit_record.details
    assert 'table audit' not in exit_record.details
