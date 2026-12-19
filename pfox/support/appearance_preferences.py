"""Display-only preferences for the Levels editor."""
from __future__ import annotations

APPEARANCE_DEFAULTS = {
    'screen_grid': True,
    'event_sprites': True,
    'aligned_egg_lines_only': True,
    'event_trigger_lines': False,
    'void_destination_text': True,
}

APPEARANCE_LABELS = {
    'screen_grid': 'Show screen grid',
    'event_sprites': 'Draw event object sprites',
    'aligned_egg_lines_only': 'Only show egg-content lines for aligned eggs & unassigned contents',
    'event_trigger_lines': 'Draw object trigger lines',
    'void_destination_text': 'Show void destination text in PNG export',
}


def draw_egg_line(number_of_eggs: int, aligned_only: bool) -> bool:
    """Egg content is shared by all terrain eggs at a level-wide X position."""
    return not aligned_only or number_of_eggs != 1
