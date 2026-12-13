"""Rendering-only preference rules, independent of Qt and original ROM bytes."""
from pfox.support.appearance_preferences import (
    APPEARANCE_DEFAULTS, APPEARANCE_LABELS, draw_egg_line,
)


def test_appearance_defaults_and_labels():
    assert APPEARANCE_DEFAULTS == {
        'screen_grid': True,
        'event_sprites': True,
        'aligned_egg_lines_only': False,
        'event_trigger_lines': True,
    }
    assert APPEARANCE_LABELS['screen_grid'] == 'Show screen grid'
    assert APPEARANCE_LABELS['aligned_egg_lines_only'] == (
        'Only show egg-content lines for aligned eggs')


def test_egg_line_visibility_is_based_on_actual_aligned_terrain_eggs():
    assert all(draw_egg_line(n, False) for n in (0,1,2,3))
    assert not draw_egg_line(0, True)
    assert not draw_egg_line(1, True)
    assert draw_egg_line(2, True)
    assert draw_egg_line(3, True)
