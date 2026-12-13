"""Zoom geometry for the Structures definition and child-brush galleries.

Zoom is shared between banks for each structure type. At 100%, the
original thumbnail and cell dimensions are preserved.
"""
from __future__ import annotations

MIN_ZOOM = 40
MAX_ZOOM = 300
ZOOM_STEP = 10
DEFAULT_LEVEL_SCREEN_ZOOM = 160


def change_zoom(percent: int, direction: int) -> int:
    """Move one 10%-point step without exceeding the supported limits."""
    return max(MIN_ZOOM, min(MAX_ZOOM, int(percent) + (1 if direction > 0 else -1) * ZOOM_STEP))


def thumbnail_cell_size(icon_width: int, icon_height: int) -> tuple[int, int]:
    """Fixed, zoom-independent padding for a gallery icon and its text label.

    Only the artwork scales with zoom. Qt can wrap these fixed-width cells
    into fewer/more columns when the list viewport is resized.
    """
    return max(1, int(icon_width)) + 8, max(1, int(icon_height)) + 22


def scaled_size(width: int, height: int, percent: int) -> tuple[int, int]:
    if percent < MIN_ZOOM or percent > MAX_ZOOM:
        raise ValueError('Gallery zoom is outside its supported range')
    return max(1, round(width * percent / 100)), max(1, round(height * percent / 100))


# Native dimensions are fixed by the game's structure hierarchy.
STRUCTURE_PIXELS = {
    'Screen': (256, 224),
    'Halfscreen': (128, 224),
    'Quarterscreen': (128, 112),
    'Strip': (16, 112),
    'Metatile': (16, 16),
    'VDP tile': (8, 8),
}


def fitted_structure_icon_size(kind: str, box_width: int, box_height: int,
                               *, fractional: bool = False) -> tuple[int, int]:
    """Size of the terrain pixels fitted into a gallery's maximum icon bounds.

    This mirrors fit_nearest() without allocating an image. In particular,
    narrow strips use their actual width, not the width of a grey letterbox.
    """
    native_width, native_height = STRUCTURE_PIXELS[kind]
    if min(box_width, box_height) <= 0:
        raise ValueError('Thumbnail dimensions must be positive')
    factor = min(box_width / native_width, box_height / native_height)
    if factor >= 1 and not fractional:
        factor = max(1, int(factor))
    convert = round if fractional else int
    return (max(1, convert(native_width * factor)),
            max(1, convert(native_height * factor)))


def structure_thumbnail_cell_size(kind: str, icon_width: int,
                                  icon_height: int) -> tuple[int, int]:
    """Keep padding outside artwork and independent of zoom.

    Strips have a little extra side spacing; very thin artwork also needs a
    minimum hit target for its hexadecimal ID. Neither rule adds image pixels.
    """
    side_padding = 10 if kind == 'Strip' else 8
    minimum_width = 30 if kind == 'Strip' else 38 if kind == 'Halfscreen' else 0
    return max(icon_width + side_padding, minimum_width), icon_height + 22
