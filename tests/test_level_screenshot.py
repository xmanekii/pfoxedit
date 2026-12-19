"""Level screenshot composition and annotation tests."""
from pathlib import Path
from types import SimpleNamespace as S
import sys

from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pfox.rom.level_screenshot import (compose_level_screenshot, EGG_RED,
                              ENEMY_PURPLE)
from pfox.support.void_geometry import VOID_PURPLE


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
        return Image.new('RGBA',(8,120),(255,100,100,255)),{'anchor_x':0,'anchor_y':0,'cols':1,'rows':15}
    return None


def test_native_dimensions_cropped_at_guard_and_editor_guides_omitted():
    records=[record('Enemy',80,50,0),record('Fox spawn',120,50),
             record('Egg',32,None,2),record('Void entrance',160,80,0x19),
             record('Warp exit',240,100),record('Event',200,150,1)]
    pic=compose_level_screenshot(DummyLevel(),0,b'',lookup,records=records,
                                 terrain_eggs={32:[(32,100)]})
    assert pic.mode=='RGB'
    assert pic.size==(512,672)
    assert pic.getpixel((510,300))==(90,70,50)  # Real END scenery.
    assert pic.getpixel((0,300))==(9,21,33)
    assert pic.getpixel((72,42))==(20,220,30)  # Enemy, native 16 pixels.
    assert pic.getpixel((112,42))==(235,200,75)  # Fox; no triangle or F.
    assert pic.getpixel((204,30))==(255,100,100)  # Shifted-down pole top.
    assert pic.getpixel((204,142))==(255,100,100)  # Lower tile lies just above record.
    assert pic.getpixel((200,142))==(9,21,33)  # Pole occupies only 8 pixels across.
    assert pic.getpixel((200,150))==(9,21,33)  # No placement marker in PNG.
    # No screen-grid, END line, guard line, exit line, or vertical egg line.
    for xy in ((256,200),(255,200),(240,300),(32,300),(160,0),(0,224)):
        assert pic.getpixel(xy) in ((9,21,33),(90,70,50))
    # A void record on its own does not replace terrain.
    assert pic.getpixel((160,80))==(9,21,33)
    assert pic.getpixel((161,81))==(9,21,33)
    assert pic.getpixel((175,88))==(9,21,33)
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


def test_unknown_ordinary_enemy_has_marker_not_missing_placement():
    pic=compose_level_screenshot(DummyLevel(),0,b'',lookup,
        records=[record('Enemy',32,32,0x07)],terrain_eggs={})
    assert pic.getpixel((32,32))==ENEMY_PURPLE
    assert pic.getpixel((48,40))==(9,21,33)


def test_boss_and_helper_export_without_outlines_or_marker():
    def boss_art(kind, ident):
        if ident==0x0C and kind=='boss':
            return Image.new('RGBA',(48,40),(200,75,25,255)),{}
        if ident==0x0C and kind=='boss_helper':
            return Image.new('RGBA',(24,32),(35,180,200,255)),{}
        return None

    pic=compose_level_screenshot(DummyLevel(),0,b'',boss_art,
        records=[record('Enemy',496,248,0x0C),record('Enemy',240,70,0x08)],
        terrain_eggs={})
    assert pic.crop((288,360,336,400)).getcolors()==[(48*40,(200,75,25))]
    assert pic.crop((464,304,488,336)).getcolors()==[(24*32,(35,180,200))]
    for xy in ((287,360),(336,399),(463,304),(488,335),(496,248),(511,380)):
        assert pic.getpixel(xy)==(90,70,50)
    assert pic.getpixel((240,70))==(9,21,33)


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


def test_open_void_recipe_only_replaces_exact_horizontal_pairs():
    calls=[]
    def lookup_void(kind,identifier):
        calls.append((kind,identifier))
        if kind=='void':
            return (Image.new('RGBA',(32,16),(165,30,225,255)),
                    {'anchor_x':0,'anchor_y':0})
        return None
    terrain_voids=((16,32),(32,32),      # exact pair, draw
                   (64,32),(80,32),(96,32), # run of three, do not draw
                   (128,48),            # orphan, do not draw
                   (240,64),(256,64))   # a pair across 256px screen boundary
    pic=compose_level_screenshot(DummyLevel(),0,b'',lookup_void,
          records=[],terrain_eggs={},terrain_voids=terrain_voids)
    assert ('void',None) in calls
    assert pic.getpixel((64,32))==(9,21,33)
    assert pic.getpixel((80,32))==(9,21,33)
    assert pic.getpixel((128,48))==(9,21,33)
    assert pic.getpixel((240,64))==VOID_PURPLE
    assert pic.getpixel((271,79))==VOID_PURPLE
    # The two metatiles share one outline; no middle seam or V is added.
    assert pic.getpixel((16,32))==VOID_PURPLE
    assert pic.getpixel((17,33))==(165,30,225)
    assert pic.getpixel((47,47))==VOID_PURPLE
    assert pic.getpixel((31,34))==(165,30,225)
    assert pic.getpixel((32,34))==(165,30,225)
    assert pic.getpixel((18,34))==(165,30,225)
    # Invalid runs and orphan cells have neither asset nor outlines.
    assert pic.getpixel((64,32))==(9,21,33)
    assert pic.getpixel((128,48))==(9,21,33)


def test_unfilled_void_slot_draws_a_black_opening():
    pic=compose_level_screenshot(DummyLevel(),0,b'',lambda kind,identifier:None,
           records=[record('Void entrance',16,32,0x19)],terrain_eggs={},
           terrain_voids=((16,32),(32,32)))
    assert pic.getpixel((16,32))==VOID_PURPLE
    assert pic.getpixel((24,40))==(0,0,0)


def test_void_outline_is_visible_over_black_artwork_and_kept_inside_pair():
    def black_void(kind,identifier):
        if kind=='void':
            return (Image.new('RGBA',(32,16),(0,0,0,255)),
                    {'anchor_x':0,'anchor_y':0})
        return None
    pic=compose_level_screenshot(DummyLevel(),0,b'',black_void,
        records=[],terrain_eggs={},terrain_voids=((16,32),(32,32)))
    assert pic.getpixel((16,32))==VOID_PURPLE
    assert pic.getpixel((17,33))==(0,0,0)
    assert pic.getpixel((47,47))==VOID_PURPLE
    assert pic.getpixel((18,34))==(0,0,0)
    # The outline is drawn inward, not onto adjacent terrain.
    assert pic.getpixel((15,32))==(9,21,33)
    assert pic.getpixel((48,32))==(9,21,33)
    # The 32×16 rectangle has no interior division between metatiles.
    assert pic.getpixel((31,34))==(0,0,0)
    assert pic.getpixel((32,34))==(0,0,0)


def test_piston_pairs_are_drawn_at_both_level_editor_positions_in_png():
    from pfox.support.event_artwork import event_art_positions
    offsets={0x40:-64, 0x42:-32, 0x46:48}
    for ident,dx in offsets.items():
        def piston(kind,identifier):
            if kind=='event' and identifier==ident:
                return (Image.new('RGBA',(16,16),(180,70,210,255)),
                        {'anchor_x':0,'anchor_y':0,'cols':2,'rows':2})
            return None
        rec=record('Event',128,144,ident)
        pic=compose_level_screenshot(DummyLevel(),0,b'',piston,
                    records=[rec],terrain_eggs={},terrain_voids=())
        expected=event_art_positions(128,144,ident,{'anchor_x':0,'anchor_y':0,'cols':2,'rows':2})
        assert expected==((128,144),(128+dx,144))
        for x,y in expected:
            assert pic.getpixel((x+4,y+4))==(180,70,210)
        assert pic.getpixel((128+dx//2,130))==(9,21,33)


def test_round_number_tiles_follow_level_and_spawn_band():
    from pfox.support.fox_spawn import SPAWN_BAND_TABLE

    class RoundLevel(DummyLevel):
        def __init__(self):
            self.descriptors = [S(guard_start=2)] * 29
            self.calls = []

        def get_screen(self, desc, section, band):
            assert section == 0
            return S(words=[[0x091B] * 32 for _ in range(28)])

        def pattern(self, word):
            self.calls.append(word)
            return Image.new('RGB', (8, 8), (word & 255, word >> 8, 99))

    rom = bytearray(SPAWN_BAND_TABLE + 29)
    for level in range(29):
        for band in (1, 2, 3):
            rom[SPAWN_BAND_TABLE + level] = band
            model = RoundLevel()
            pic = compose_level_screenshot(model, level, rom, lookup,
                records=[], terrain_eggs={}, terrain_voids=())
            y = (band - 1) * 224 + 152
            if level >= 0x15:
                assert model.calls == []
                assert pic.getpixel((64, y)) == (9, 21, 33)
                continue
            assert model.calls == [0x110 + level // 3, 0x917 + level % 3]
            assert pic.getpixel((64, y)) == (0x10 + level // 3, 1, 99)
            assert pic.getpixel((79, y + 7)) == (0x17 + level % 3, 9, 99)
            for xy in ((63, y), (80, y), (64, y - 1), (64, y + 8)):
                assert pic.getpixel(xy) == (9, 21, 33)


def test_disabled_round_number_leaves_background():
    from pfox.support.fox_spawn import SPAWN_BAND_TABLE
    rom = bytearray(SPAWN_BAND_TABLE + 29)
    rom[SPAWN_BAND_TABLE] = 1
    rom[0x41AE] = 0xC9
    pic = compose_level_screenshot(DummyLevel(), 0, rom, lookup,
        records=[], terrain_eggs={}, terrain_voids=())
    assert pic.getpixel((64, 152)) == (9, 21, 33)


def test_preopened_void_outline_preserves_native_artwork():
    from pfox.support.void_geometry import VOID_RED
    pic=compose_level_screenshot(DummyLevel(),0,b'',lambda *args:None,
        records=[],terrain_eggs={},terrain_voids=((16,32),(32,32)),
        terrain_preopened_voids=((64,32),))
    assert pic.getpixel((16,32))==VOID_PURPLE
    assert pic.getpixel((64,32))==VOID_RED
    assert pic.getpixel((95,47))==VOID_RED
    assert pic.getpixel((79,40))==pic.getpixel((80,40))==(9,21,33)


def test_stealth_enemies_have_brown_outline_only():
    from pfox.rom.level_screenshot import STEALTH_BROWN
    def art(kind, ident):
        return Image.new('RGBA',(16,24),(20,220,30,255)), {'anchor_x':8,'anchor_y':8}
    pic=compose_level_screenshot(DummyLevel(),0,b'',art,
        records=[record('Enemy',x,50,i) for x,i in ((40,5),(80,6),(120,4))],terrain_eggs={})
    for x in (40,80):
        assert pic.getpixel((x-8,42))==STEALTH_BROWN
        assert pic.getpixel((x+7,65))==STEALTH_BROWN
        assert pic.getpixel((x,50))==(20,220,30)
    assert pic.getpixel((112,42))==(20,220,30)


def test_void_destination_pixel_labels_both_modes_and_toggle():
    from pfox.rom.warp_logic import (CODE_START,CODE_END,ORIGINAL_CODE,
        DIRECT_CODE,THRESHOLD_OFFSET,DEFAULT_THRESHOLDS)
    from pfox.support.void_geometry import VOID_RED
    rom=bytearray(0x40000)
    rom[CODE_START:CODE_END]=ORIGINAL_CODE
    rom[CODE_END:THRESHOLD_OFFSET]=bytes.fromhex('3220C0 3E0C 320EC0 AF 32DAC1 C9')
    rom[THRESHOLD_OFFSET:THRESHOLD_OFFSET+7]=bytes(DEFAULT_THRESHOLDS)
    kwargs=dict(records=[],terrain_eggs={},terrain_voids=((32,32),(48,32)),
                terrain_preopened_voids=((96,32),))
    def render(enabled=True):
        return compose_level_screenshot(DummyLevel(),0,rom,lookup,
            show_void_destination_text=enabled,**kwargs)
    # Avoid unrelated round-number drawing in the dummy model.
    rom[0x41AE]=0xC9
    warp=render()
    off=render(False)
    for x,color in ((32,VOID_PURPLE),(96,VOID_RED)):
        assert color in set(warp.crop((x,25,x+32,31)).getdata())
        assert color not in set(off.crop((x,25,x+32,31)).getdata())
        assert warp.getpixel((x,32))==off.getpixel((x,32))==color
    rom[CODE_START:CODE_END]=DIRECT_CODE
    rom[THRESHOLD_OFFSET:THRESHOLD_OFFSET+29]=bytes([10]*29)
    direct=render()
    assert direct.crop((32,25,64,31)).tobytes()!=warp.crop((32,25,64,31)).tobytes()
    assert direct.crop((32,32,64,48)).tobytes()==warp.crop((32,32,64,48)).tobytes()
