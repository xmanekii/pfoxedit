"""Headless zoom and drag invariants, including non-movable ROM objects."""
import sys
from pathlib import Path
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from pfox.support.gallery_zoom import change_zoom, scaled_size, MIN_ZOOM, MAX_ZOOM
from pfox.support.gui_geometry import fit_nearest, thumbnail_letterbox
from pfox.support.object_drag import movable_record, drag_position, shifted_event_trigger
from pfox.support.void_geometry import void_thumbnail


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
    assert scaled_size(100,94,150)==(150,141)


def test_drag_only_regular_enemies_and_events():
    bosses={0x11,0x16}
    assert movable_record('Enemy',0x01,bosses)
    assert movable_record('Event',0x01,bosses)
    assert not movable_record('Enemy',0x11,bosses)
    for cat in ('Boss','Egg','Screen','Fox spawn','Warp entrance','Warp exit'):
        assert not movable_record(cat,1,bosses)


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
