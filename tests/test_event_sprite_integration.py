"""Version-3 ROM sprite recipes and event-specific preview placement."""
from pathlib import Path
from types import SimpleNamespace as S
import json

from PIL import Image

from pfox.rom.rom_assets import GRAPHICS_OVERLAYS, rebuild
from pfox.rom.sprite_recipes import SpriteTiles, validate_recipe
from pfox.support.event_artwork import (
    MARKER_ONLY_EVENTS, PISTON_SPACING, BALL_EVENTS, LEVEL_ART_EVENTS, SCREENSHOT_ART_EVENTS,
    event_art_origin, event_art_positions, event_art_bounds, event_preview_image,
)
from pfox.rom.level_screenshot import compose_level_screenshot

ROOT=Path(__file__).resolve().parents[1]


def test_all_consolidated_recipes_are_valid_v3():
    data=json.loads((ROOT/'object_sprites.json').read_text())
    recipes=data['recipes']
    assert data['version']==3
    assert len(recipes)==38
    assert all(validate_recipe(r)==r for r in recipes.values())
    assert 'void' in recipes  # May be an empty slot or a completed user recipe.
    assert set(('event:20','event:21','event:01','event:4a','event:4b')) <= set(recipes)
    assert all(recipes[f'boss:{i:02x}']['pieces'] for i in (8,12,17,22))
    assert all(recipes[f'boss_helper:{i:02x}']['pieces'] for i in (0x11,0x0C,0x16))
    assert (recipes['event:01']['cols'],recipes['event:01']['rows'])==(1,15)
    assert all(recipes[f'event:{i:02x}']['palette']=='background' for i in (0x20,0x21))
    assert set(k for k in recipes if k.startswith('event:')) == {
        f'event:{i:02x}' for i in (1,0x20,0x21,0x22,0x23,0x31,0x33,0x40,0x42,0x46,0x4a,0x4b)
    }


def test_recovered_graphics_sources_and_palettes():
    rom=bytearray(0x40000)
    # Set one distinctive 8x8 pattern in the boss overlay source.
    source,dest,length=GRAPHICS_OVERLAYS['boss_w1']
    rom[source:source+32]=bytes([0x80,0,0,0]*8)
    rom[0x257+1]=0x03
    base_vram,_=rebuild(bytes(rom),1)
    boss_vram,_=rebuild(bytes(rom),1,'boss_w1')
    assert base_vram[dest:dest+32]!=boss_vram[dest:dest+32]
    assert boss_vram[dest:dest+32] == rom[source:source+32]
    recipe={'tilesheet':'1','graphics_source':'boss_w1','palette':'sprite',
            'cols':1,'rows':1,'anchor_x':0,'anchor_y':0,
            'pieces':[{'col':0,'row':0,'tile':dest//32,'flip_x':False,'flip_y':False}]}
    image=SpriteTiles(bytes(rom),'1','boss_w1','sprite').compose(recipe)
    assert image.size==(8,8)
    assert image.getpixel((0,0))==(255,0,0,255)
    assert image.getpixel((1,0))[3]==0


def test_whiplash_palette_thumbnail_is_square_but_recipe_remains_tall():
    source=Image.new('RGBA',(8,120),(50,120,210,255))
    short=event_preview_image(source,0x01,palette_icon=True)
    full=event_preview_image(source,0x01,palette_icon=False)
    assert short.size==(16,16)
    assert short.getpixel((4,0))==(50,120,210,255)
    assert short.getpixel((0,0))[3]==0
    assert full.size==(8,120)
    assert source.size==(8,120)


def test_event_offsets_and_editor_artwork_policies():
    recipe={'anchor_x':0,'anchor_y':0}
    pole={'anchor_x':0,'anchor_y':0,'cols':1,'rows':15}
    # The pole is centred horizontally and shifted 8px lower than before.
    assert event_art_origin(160,200,0x01,pole)==(164,80)
    assert event_art_bounds(160,200,0x01,pole,(8,120))==(160,80,176,216)
    assert event_art_origin(160,200,0x22,recipe)==(160,184)
    assert event_art_origin(160,200,0x23,recipe)==(160,184)
    assert event_art_origin(160,200,0x4a,recipe)==(160,184)
    assert event_art_origin(160,200,0x4b,recipe)==(160,184)
    assert event_art_origin(160,200,0x31,recipe)==(160,184)
    assert event_art_origin(160,200,0x33,recipe)==(176,200)
    assert event_art_bounds(160,200,0x31,recipe,(16,16))==(160,184,176,216)
    assert event_art_bounds(160,200,0x33,recipe,(16,16))==(160,200,192,216)
    assert len(BALL_EVENTS)==4 and BALL_EVENTS <= LEVEL_ART_EVENTS
    assert not (BALL_EVENTS & SCREENSHOT_ART_EVENTS)
    assert not (MARKER_ONLY_EVENTS & LEVEL_ART_EVENTS)
    assert PISTON_SPACING=={0x40:-64,0x42:-32,0x46:48}
    for ident,offset in PISTON_SPACING.items():
        assert event_art_positions(160,200,ident,recipe)==((160,200),(160+offset,200))
        assert ident in LEVEL_ART_EVENTS and ident in SCREENSHOT_ART_EVENTS
    # Blue arrows have the corrected launch direction; the overlay now
    # includes a horizontal shaft as well as a triangular arrowhead.
    from pfox.support.event_artwork import BALL_DIRECTION, BALL_COLOUR
    assert BALL_DIRECTION == {0x22:'left',0x23:'right',0x4a:'left',0x4b:'right'}
    for event_id in BALL_EVENTS:
        art=Image.new('RGBA',(16,16),(120,120,120,255))
        annotated=event_preview_image(art,event_id)
        assert annotated.tobytes()!=art.tobytes()
        assert art.getpixel((8,8))==(120,120,120,255)
        sign = -1 if BALL_DIRECTION[event_id]=='left' else 1
        assert annotated.getpixel((8+3*sign,8)) == BALL_COLOUR[event_id]
        assert annotated.getpixel((8-4*sign,8)) == BALL_COLOUR[event_id]


class DummyLevel:
    def __init__(self): self.descriptors=[S(guard_start=1)]
    def render_level(self,level): return Image.new('RGB',(512,672),(8,16,24))


def test_screenshot_exports_pole_wind_and_pistons_but_not_ball_or_stairs():
    records=[S(category='Event',x=32,y=100,type_id=0x01),
             S(category='Event',x=64,y=100,type_id=0x22),
             S(category='Event',x=96,y=100,type_id=0x4a),
             S(category='Event',x=128,y=100,type_id=0x31),
             S(category='Event',x=160,y=100,type_id=0x33),
             S(category='Event',x=192,y=100,type_id=0x20),
             S(category='Event',x=224,y=100,type_id=0x40)]
    def lookup(kind,ident):
        if kind!='event': return None
        if ident==1:
            return (Image.new('RGBA',(8,120),(120,240,10,255)),
                    {'anchor_x':0,'anchor_y':0,'cols':1,'rows':15})
        return Image.new('RGBA',(8,8),(120,240,10,255)),{'anchor_x':0,'anchor_y':0}
    pic=compose_level_screenshot(DummyLevel(),0,b'',lookup,records=records,terrain_eggs={})
    assert pic.getpixel((36,92))==(120,240,10)  # Pole's lower tile
    assert pic.getpixel((32,92))==(8,16,24)      # Centred in 16px column
    assert pic.getpixel((36,100))==(8,16,24)     # Ends at the record
    assert pic.getpixel((128,84))==(120,240,10)  # Vertical wind
    assert pic.getpixel((176,100))==(120,240,10) # Horizontal wind
    for x in (64,96,192):
        assert pic.getpixel((x,84))==(8,16,24)
        assert pic.getpixel((x,100))==(8,16,24)
    # The primary piston sits on the record and the secondary 4 metatiles left.
    assert pic.getpixel((224,100))==(120,240,10)
    assert pic.getpixel((160,100))==(120,240,10)


def test_screenshot_uses_boss_recipes_without_placement_markers():
    calls=[]
    def lookup(kind,ident):
        calls.append((kind,ident))
        if kind=='boss':
            return Image.new('RGBA',(32,64),(245,20,55,255)),{}
        return None
    pic=compose_level_screenshot(DummyLevel(),0,b'',lookup,
        records=[S(category='Enemy',x=64,y=100,type_id=0x08),
                 S(category='Enemy',x=128,y=100,type_id=0x0c),
                 S(category='Enemy',x=192,y=100,type_id=0x11),
                 S(category='Enemy',x=224,y=100,type_id=0x16)],terrain_eggs={})
    assert calls==[(kind,ident) for ident in (0x08,0x0C,0x11,0x16)
                   for kind in ('boss','boss_helper')]
    assert pic.getpixel((0,100))==(245,20,55)
    for x in (64,128,192,224):
        assert pic.getpixel((x,100))==(8,16,24)


def test_piston_screenshot_policy_includes_double_artwork():
    positions=[]
    for ident,offset in PISTON_SPACING.items():
        recipe={'anchor_x':0,'anchor_y':0}
        assert event_art_positions(160,200,ident,recipe)==((160,200),(160+offset,200))
        positions.extend(event_art_positions(160,200,ident,recipe))
    assert len(positions)==6
    assert PISTON_SPACING.keys() <= SCREENSHOT_ART_EVENTS
