"""Optional Qt verification for version-3 sprite sources and icon variants."""
from pathlib import Path
import os
import pytest

QtWidgets=pytest.importorskip('PyQt6.QtWidgets')
from pfox.gui.qt_graphics import ObjectSprites

ROOT=Path(__file__).resolve().parents[1]


def test_integrated_sprite_lookup_with_expanded_rom_sources():
    app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    sprites=ObjectSprites(ROOT/'object_sprites.json')
    rom=bytes(0x40000)
    assert sprites.recipe('enemy',0x08)==sprites.recipe('boss',0x08)
    boss=sprites.sprite(rom,'boss',0x08)
    assert (boss[0].width(),boss[0].height())==(32,64)
    assert sprites.sprite(rom,'enemy',0x08)[0].size()==boss[0].size()
    pole=sprites.sprite(rom,'event',0x01)
    thumbnail=sprites.sprite(rom,'event',0x01,palette_icon=True)
    assert (pole[0].width(),pole[0].height())==(8,120)
    assert (thumbnail[0].width(),thumbnail[0].height())==(16,16)
    assert sprites.sprite_image(rom,'event',0x01)[0].size==(8,120)
    assert sprites.sprite(rom,'event',0x20)[0].size().width()==16
    assert len(sprites._tile_sources)>=3
    sprites.clear()
    assert not sprites._tile_sources and not sprites._cache
