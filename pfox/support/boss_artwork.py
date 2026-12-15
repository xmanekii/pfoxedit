"""Levels canvas coordinates for boss markers and their artwork."""

from pfox.rom.structure import SCREEN_W, SCREEN_H


METATILE = 16
BOSS_MARKER_Y = {0x11: 24, 0x0C: 24, 0x16: 16}


def snap_boss_marker(x, y, type_id):
    """Snap within the section and vertical screen band under the cursor."""
    x = int(x // METATILE) * METATILE
    if type_id in (0x11, 0x0C):
        x = x // SCREEN_W * SCREEN_W
        if type_id == 0x0C:
            x += SCREEN_W - METATILE
    band_top = int(y // SCREEN_H) * SCREEN_H
    y = band_top + BOSS_MARKER_Y.get(type_id, int((y - band_top) // METATILE) * METATILE)
    return x, y


def boss_art_origin(x, y, type_id, width, height, *, helper=False):
    """Return the top-left pixel of a sprite relative to its marker and band."""
    band_top = y // SCREEN_H * SCREEN_H
    band_bottom = band_top + SCREEN_H
    marker_right = x + METATILE
    if type_id == 0x08:
        return x - 5 * METATILE, y
    if type_id == 0x11:
        right = x - (2 if helper else 7) * METATILE
        bottom = band_bottom - 3 * METATILE
    elif type_id == 0x0C:
        right = marker_right - (40 if helper else 176)
        bottom = band_bottom - (112 if helper else 48)
    else:  # $16
        if not helper:
            return marker_right - 6 * METATILE - width, band_top + METATILE
        right = marker_right - 4 * METATILE
        bottom = band_bottom - 3 * METATILE
    return right - width, bottom - height
