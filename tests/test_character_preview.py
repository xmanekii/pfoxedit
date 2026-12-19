import json
from pathlib import Path

from pfox.rom.patches import INIT, TAIL, PREFIX, initialisation
from pfox.rom.sprite_recipes import character_preview_recipe, validate_recipe


def test_character_preview_uses_existing_art_and_preserves_anchors():
    recipes={k:validate_recipe(v) for k,v in json.loads(
        (Path(__file__).resolve().parents[1]/'object_sprites.json').read_text())['recipes'].items()}
    for character, name in enumerate(('fox','hippo','monkey','tiger')):
        rom=bytearray(TAIL+64)
        rom[INIT:TAIL]=PREFIX
        code=initialisation(0,character)
        rom[TAIL:TAIL+len(code)]=code
        for kind, ident, key in [('fox',None,'fox'),('egg',5,'egg:05')]:
            original=recipes[key]
            actual=character_preview_recipe(rom,recipes,kind,ident,original)
            assert actual['graphics_source']==recipes[name]['graphics_source']
            assert actual['pieces']==recipes[name]['pieces']
            assert (actual['anchor_x'],actual['anchor_y'])==(original['anchor_x'],original['anchor_y'])
        assert character_preview_recipe(rom,recipes,'egg',4,recipes['egg:04'])==recipes['egg:04']
    assert character_preview_recipe(b'',recipes,'fox',None,recipes['fox'])==recipes['fox']
