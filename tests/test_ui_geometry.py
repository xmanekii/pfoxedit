"""Pure geometric/palette rules for the adaptive editor controls."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
from preview_geometry import auto_fit_zoom
from level_screen_gallery import present_screen_counts,screen_palette_ids
from editor_core import EditorDocument
ROM=Path('/mnt/data/Psycho Fox.sms')


def test_auto_fit_uses_all_available_space_without_discrete_zoom_jumps():
    from pytest import approx

    dims = (256, 224)
    assert auto_fit_zoom(dims, (800, 500), 2) == 2  # preferred zoom remains the cap
    assert auto_fit_zoom(dims, (800, 420), 2) == approx(412 / 224)
    assert auto_fit_zoom(dims, (500, 200), 2) == approx(192 / 224)
    assert auto_fit_zoom(dims, (500, 112), 2) == approx(104 / 224)
    assert auto_fit_zoom((16, 112), (420, 250), 4) == approx(242 / 112)
    assert auto_fit_zoom((8, 8), (100, 100), 8) == 8


def test_auto_fit_scales_smoothly_near_resizing_thresholds():
    from pytest import approx

    # The previous halving logic dropped a 256x224 image abruptly from 2x
    # to 1x just below a 456px-tall viewport. Continuous fit leaves no gap.
    assert auto_fit_zoom((256, 224), (700, 456), 2) == 2
    assert auto_fit_zoom((256, 224), (700, 455), 2) == approx(447 / 224)
    for viewport in ((330, 310), (330, 190), (290, 115)):
        z = auto_fit_zoom((256, 224), viewport, 2)
        available = (viewport[0] - 8, viewport[1] - 8)
        assert 256 * z <= available[0] + 1e-6
        assert 224 * z <= available[1] + 1e-6
        # At least one dimension fills the available area, unless capped.
        assert min(abs(256*z-available[0]), abs(224*z-available[1])) < 1e-6


def test_auto_fit_rejects_invalid_dimensions_and_zoom():
    import pytest
    for image, viewport, zoom in [((0, 16), (100, 100), 2),
                                  ((16, 16), (0, 100), 2),
                                  ((16, 16), (100, 100), 0)]:
        with pytest.raises(ValueError):
            auto_fit_zoom(image, viewport, zoom)


def test_screen_palette_full_and_present_filter():
    assert screen_palette_ids(211)==list(range(211))
    assert screen_palette_ids(211,{0,4,0xD2},'',True)==[0,4,0xD2]
    assert screen_palette_ids(211,(), 'D',False)==list(range(0xD0,0xD3))
    assert screen_palette_ids(211,(), 'Q',False)==[]


def test_screen_counts_exclude_guard_not_real_end():
    if not ROM.exists():return
    doc=EditorDocument.open(ROM)
    stage=doc.view(0)
    desc=stage.descriptors[0]
    sections=[stage.section(desc,i) for i in range(desc.guard_start+1)]
    counts=present_screen_counts(sections,desc.guard_start)
    assert sum(counts.values())==desc.guard_start*3
    assert desc.guard_start==18
    assert len(screen_palette_ids(doc.library().capacity(5,'Screen'),counts))==211
