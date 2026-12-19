"""Headless zoom and drag invariants, including non-movable ROM objects."""
import sys
from pathlib import Path
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from pfox.support.gallery_zoom import (
    change_zoom, scaled_size, thumbnail_cell_size, MIN_ZOOM, MAX_ZOOM,
    fitted_structure_icon_size, structure_thumbnail_cell_size, STRUCTURE_PIXELS,
    DEFAULT_LEVEL_SCREEN_ZOOM,
)
from pfox.support.gui_geometry import fit_nearest, thumbnail_letterbox
from pfox.support.object_drag import movable_record, drag_position, shifted_event_trigger
from pfox.support.void_geometry import void_thumbnail, fitted_void_thumbnail


def test_gallery_zoom_100_percent_preserves_current_metrics():
    assert scaled_size(76,68,100)==(76,68)
    assert scaled_size(100,94,100)==(100,94)
    assert scaled_size(56,58,100)==(56,58)
    assert scaled_size(78,88,100)==(78,88)
    image=Image.new('RGB',(16,112),'red')
    assert thumbnail_letterbox(image,76,68)==void_thumbnail(image,(),76,68)
    assert fit_nearest(image,76,68).size==(9,68)


def test_fractional_zoom_uses_noninteger_image_scaling_but_preserves_aspect():
    img=Image.new('RGB',(8,8),'red')
    assert fit_nearest(img,9,9).size==(8,8)  # historic integer upscale
    assert fit_nearest(img,9,9,fractional=True).size==(9,9)
    strip=Image.new('RGB',(16,112),'red')
    larger=thumbnail_letterbox(strip,95,85,fractional=True)
    assert larger.size==(95,85)
    assert larger.getpixel((0,0))==(28,28,28)  # letterbox remains intact
    assert void_thumbnail(strip,(),95,85,fractional=True).size==(95,85)


def test_zoom_steps_and_clamps():
    assert change_zoom(100,1)==110
    assert change_zoom(100,-1)==90
    assert change_zoom(MAX_ZOOM,1)==MAX_ZOOM
    assert change_zoom(MIN_ZOOM,-1)==MIN_ZOOM
    assert MAX_ZOOM==300
    assert scaled_size(100,94,150)==(150,141)
    assert scaled_size(76,68,300)==(228,204)
    assert scaled_size(56,58,300)==(168,174)


def test_drag_enemies_including_bosses_and_events():
    assert movable_record('Enemy')
    assert movable_record('Event')
    for cat in ('Egg','Screen','Fox spawn','Void entrance','Warp exit'):
        assert not movable_record(cat)


def test_drag_snap_preserves_pointer_offset_and_rejects_guard_and_outside():
    # Object starts at 32,64 and is grabbed 6px right and 8px below anchor.
    offset=(6,8)
    assert drag_position(38,72,offset,2048)==(32,64)
    assert drag_position(70,88,offset,2048)==(64,80)
    assert drag_position(-12,88,offset,2048) is None
    assert drag_position(2054,88,offset,2048) is None
    assert drag_position(70,680,offset,2048) is None


def test_event_trigger_moves_by_same_horizontal_delta():
    assert shifted_event_trigger(200,32)==232
    assert shifted_event_trigger(200,-32)==168
    assert shifted_event_trigger(None,32) is None
    assert shifted_event_trigger(0,-16) is None
    assert shifted_event_trigger(0xffff,16) is None


def test_thumbnail_padding_is_fixed_at_all_zooms():
    for base in ((56,58),(76,68)):
        for zoom in (40,70,100,150,200,300):
            iw, ih = scaled_size(*base, zoom)
            cw, ch = thumbnail_cell_size(iw, ih)
            assert cw-iw == 8
            assert ch-ih == 22
    assert thumbnail_cell_size(56,58) == (64,80)
    assert thumbnail_cell_size(76,68) == (84,90)


def test_structure_icons_do_not_letterbox_skinny_artwork():
    """The actual thumbnail image should have no grey band at any zoom."""
    for kind in ('Halfscreen', 'Strip'):
        source = Image.new('RGB', STRUCTURE_PIXELS[kind], '#E02040')
        for zoom in (40, 100, 130, 200, 300):
            box_w, box_h = scaled_size(76, 68, zoom)
            expected = fitted_structure_icon_size(
                kind, box_w, box_h, fractional=zoom != 100)
            icon = fitted_void_thumbnail(source, (), box_w, box_h,
                                         fractional=zoom != 100)
            assert icon.size == expected
            assert icon.getpixel((0, 0)) == (224, 32, 64)
            assert icon.getpixel((icon.width - 1, icon.height - 1)) == (224, 32, 64)
            assert icon.width < box_w  # No hidden fixed-width background.


def test_structure_cells_have_fixed_layout_padding_not_zoomed_image_padding():
    for kind in ('Halfscreen', 'Strip'):
        for base in ((76, 68), (56, 58)):
            for zoom in (40, 100, 150, 300):
                box_w, box_h = scaled_size(*base, zoom)
                iw, ih = fitted_structure_icon_size(
                    kind, box_w, box_h, fractional=zoom != 100)
                cw, ch = structure_thumbnail_cell_size(kind, iw, ih)
                assert ch - ih == 22
                assert cw >= iw + (10 if kind == 'Strip' else 8)
                assert cw >= (30 if kind == 'Strip' else 38)  # Room for the ID.
    assert fitted_structure_icon_size('Strip', 76, 68) == (9, 68)
    assert fitted_structure_icon_size('Halfscreen', 76, 68) == (38, 68)


def test_compact_strips_and_new_default_screen_size():
    # Strip artwork has fixed gutters, not proportional grey padding.
    strip_box=scaled_size(76,68,140)
    strip_icon=fitted_structure_icon_size('Strip',*strip_box,fractional=True)
    assert strip_icon[0] < strip_box[0]
    strip_cell=structure_thumbnail_cell_size('Strip',*strip_icon)
    assert strip_cell[0]==30  # Formerly 38 pixels, even for a very thin strip.
    # Three screen brush cells fit into the existing 400px Levels sidebar.
    assert DEFAULT_LEVEL_SCREEN_ZOOM == 160
    iw,ih=scaled_size(56,58,DEFAULT_LEVEL_SCREEN_ZOOM)
    assert (iw,ih)==(90,93)
    cw,ch=thumbnail_cell_size(iw,ih)
    assert 3*cw+2*2 < 400
    assert MIN_ZOOM <= 100 < 140 < 160 <= MAX_ZOOM


def test_piston_drag_preserves_half_metatile_snap():
    for ident in (0x40, 0x42, 0x46):
        assert drag_position(39, 221, (3, 3), 1024, event_type=ident) == (32, 216)
    assert drag_position(39, 221, (3, 3), 1024, event_type=0x20) == (32, 208)
