"""Native-pixel screenshot checks; these do not need Qt or a ROM image."""
from pathlib import Path
from types import SimpleNamespace as S
import sys

from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from level_screenshot import (compose_level_screenshot, EGG_RED, VOID_PURPLE,
                              ENEMY_PURPLE)


def record(category,x,y=None,type_id=0):
    return S(category=category,x=x,y=y,type_id=type_id)


class DummyLevel:
    def __init__(self):
        self.descriptors=[S(guard_start=2)]
        self.current_level=0

    def render_level(self,level):
        # 1 normal section, 1 real END section, 1 forbidden guard section.
        terrain=Image.new('RGB',(768,672),(9,21,33))
        terrain.paste((90,70,50),(256,0,512,672))
        terrain.paste((210,140,10),(512,0,768,672))
        return terrain


def lookup(kind,identifier):
    if kind=='enemy' and identifier==0:
        return Image.new('RGBA',(16,16),(20,220,30,255)),{'anchor_x':8,'anchor_y':8}
    if kind=='egg' and identifier==2:
        return Image.new('RGBA',(16,16),(30,100,220,255)),{'anchor_x':8,'anchor_y':16}
    if kind=='fox':
        return Image.new('RGBA',(16,16),(235,200,75,255)),{'anchor_x':8,'anchor_y':8}
    if kind=='event' and identifier==1:
        return Image.new('RGBA',(8,8),(255,100,100,255)),{'anchor_x':0,'anchor_y':0}
    return None


def test_native_dimensions_cropped_at_guard_and_editor_guides_omitted():
    records=[record('Enemy',80,50,0),record('Fox spawn',120,50),
             record('Egg',32,None,2),record('Warp entrance',160,80,0x19),
             record('Warp exit',240,100),record('Event',200,150,1)]
    pic=compose_level_screenshot(DummyLevel(),0,b'',lookup,records=records,
                                 terrain_eggs={32:[(32,100)]})
    assert pic.mode=='RGB'
    assert pic.size==(512,672)
    assert pic.getpixel((510,300))==(90,70,50)  # Real END scenery.
    assert pic.getpixel((0,300))==(9,21,33)
    assert pic.getpixel((72,42))==(20,220,30)  # Enemy, native 16 pixels.
    assert pic.getpixel((112,42))==(235,200,75)  # Fox; no triangle or F.
    assert pic.getpixel((200,150))==(255,100,100)  # Real event sprite, if available.
    # No screen-grid, END line, guard line, exit line, or vertical egg line.
    for xy in ((256,200),(255,200),(240,300),(32,300),(160,0),(0,224)):
        assert pic.getpixel(xy) in ((9,21,33),(90,70,50))
    assert pic.getpixel((160,80))==VOID_PURPLE
    assert pic.getpixel((161,81))==VOID_PURPLE
    assert pic.getpixel((175,88))==(9,21,33)  # Untinted inside entrance.
    assert pic.getpixel((32,84))==EGG_RED  # Egg contents bounding box.
    assert pic.getpixel((33,85))==(30,100,220)
    assert pic.getpixel((32,150))==(9,21,33)  # No egg guide at other Y.


def test_egg_contents_repeated_for_every_matching_terrain_egg():
    pic=compose_level_screenshot(DummyLevel(),0,b'',lookup,
        records=[record('Egg',32,None,2)],
        terrain_eggs={32:[(32,100),(32,300)]})
    assert pic.getpixel((32,84))==EGG_RED
    assert pic.getpixel((32,284))==EGG_RED
    assert pic.getpixel((33,285))==(30,100,220)
    assert pic.getpixel((32,200))==(9,21,33)


def test_unknown_enemy_has_marker_not_missing_placement():
    pic=compose_level_screenshot(DummyLevel(),0,b'',lookup,
        records=[record('Enemy',32,32,0x11)],terrain_eggs={})
    assert pic.getpixel((32,32))==ENEMY_PURPLE
    assert pic.getpixel((48,40))==(9,21,33)


def test_egg_enemy_uses_special_egg_anchor_and_red_outline():
    # Enemy $00 summoned by egg $06: align base with the top of terrain egg.
    pic=compose_level_screenshot(DummyLevel(),0,b'',lookup,
        records=[record('Egg',32,None,6)],terrain_eggs={32:[(32,100)]})
    assert pic.getpixel((32,76))==EGG_RED
    assert pic.getpixel((33,77))==(20,220,30)
    assert pic.getpixel((32,95))==(9,21,33)


def test_unresolved_egg_receives_local_red_box_only():
    pic=compose_level_screenshot(DummyLevel(),0,b'',lookup,
        records=[record('Egg',32,None,15)],terrain_eggs={32:[(32,100)]})
    assert pic.getpixel((32,84))==EGG_RED
    assert pic.getpixel((32,150))==(9,21,33)


def test_no_editor_annotations_when_no_object_records():
    pic=compose_level_screenshot(DummyLevel(),0,b'',lookup,records=[],terrain_eggs={})
    assert pic.getpixel((256,0))==(90,70,50)
    assert pic.getpixel((255,224))==(9,21,33)
