"""Pixel-art aspect-ratio and placement-snapping tests."""
from PIL import Image
from pfox.support.gui_geometry import fit_nearest,thumbnail_letterbox,snap_for_tool


def test_strip_aspect_ratio_is_preserved():
    image=Image.new('RGB',(16,112),(255,100,50))
    thumb=thumbnail_letterbox(image,76,68)
    # The narrow strip keeps its aspect ratio when letterboxed.
    assert thumb.size==(76,68)
    assert thumb.getpixel((0,0))==(28,28,28)
    child=fit_nearest(image,76,68)
    assert child.size==(9,68)
    assert child.getpixel((0,0))==(255,100,50)


def test_tile_16_upscales_with_nearest_neighbor():
    im=Image.new('RGBA',(16,16))
    im.putpixel((0,0),(255,0,0,255))
    out=fit_nearest(im,72,72)
    assert out.size==(64,64)
    assert out.getpixel((0,0))==(255,0,0,255)
    assert out.getpixel((3,3))==(255,0,0,255)
    assert out.getpixel((4,4))==(0,0,0,0)


def test_screen_ratio_retained():
    im=Image.new('RGB',(256,224),(3,5,7))
    assert fit_nearest(im,128,112).size==(128,112)


def test_sprite_snapping():
    assert snap_for_tool('Enemy',543,609)==(528,608)
    assert snap_for_tool('Event',32,222)==(32,208)
    assert snap_for_tool('Egg',400,500)==(400,496)
    assert snap_for_tool('Screen',544,609)==(512,448)


def test_piston_vertical_half_metatile_snap():
    for ident in (0x40, 0x42, 0x46):
        assert snap_for_tool('Event', 39, 219, event_type=ident) == (32, 216)
        assert snap_for_tool('Event', 39, 211, event_type=ident) == (32, 208)
    assert snap_for_tool('Event', 39, 219, event_type=0x20) == (32, 208)
    assert snap_for_tool('Enemy', 39, 219, event_type=0x40) == (32, 208)
