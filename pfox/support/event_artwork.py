"""Event preview conventions independent of ROM sprite recipes.

Coordinates here describe where the game displays an event's representative
artwork relative to the object's stored placement. They do not move records.
"""
from __future__ import annotations

from PIL import Image, ImageDraw

# Staircases use geometry outlines rather than sprite recipes.
MARKER_ONLY_EVENTS = frozenset((0x20, 0x21))
STAIRCASE_IDS = MARKER_ONLY_EVENTS


def staircase_steps(x, y, ident, param):
    """Additional metatile origins, excluding the top-step marker."""
    if ident not in STAIRCASE_IDS:
        return ()
    dx = -16 if ident == 0x20 else 16
    return tuple((x + dx*i, y + 16*i) for i in range(1, param >> 4))


PISTON_SPACING = {0x40: -4*16, 0x42: -2*16, 0x46: 3*16}
BALL_EVENTS = frozenset((0x22, 0x23, 0x4A, 0x4B))
LEVEL_ART_EVENTS = frozenset((0x01, 0x22, 0x23, 0x31, 0x33,
                              0x40, 0x42, 0x46, 0x4A, 0x4B))
# Ball launchers already have terrain metatiles; screenshots must not add balls.
SCREENSHOT_ART_EVENTS = frozenset((0x01, 0x31, 0x33, 0x40, 0x42, 0x46))

# Offsets are in native pixels from the ROM's event-position coordinate.
EVENT_OFFSET = {
    0x22: (0, -16), 0x23: (0, -16),
    0x31: (0, -16),
    0x33: (16, 0),
    0x4A: (0, -16), 0x4B: (0, -16),
}

# Orientation of the falling-ball objects follows their normal/mirrored forms.
# This controls editor annotations only, not the ROM's ball physics.
BALL_DIRECTION = {0x22: 'left', 0x23: 'right', 0x4A: 'left', 0x4B: 'right'}
BALL_COLOUR = {0x22: (245, 75, 75, 255), 0x23: (245, 75, 75, 255),
               0x4A: (75, 160, 255, 255), 0x4B: (75, 160, 255, 255)}


def event_art_origin(x: int, y: int, ident: int, recipe: dict) -> tuple[int, int]:
    """Top-left corner of sprite art, accounting for its recipe anchor."""
    if ident == 0x01:
        # The pole's lower end sits just above its 16px placement marker.
        # Centre its 8px artwork in the 16px metatile column.
        width = recipe['cols'] * 8
        height = recipe['rows'] * 8
        return (x + (16 - width)//2 - recipe['anchor_x'],
                y - height - recipe['anchor_y'])
    dx, dy = EVENT_OFFSET.get(ident, (0, 0))
    return x + dx - recipe['anchor_x'], y + dy - recipe['anchor_y']


def event_art_positions(x, y, ident, recipe):
    """Artwork top-left positions for one event (two for piston mechanisms)."""
    first=event_art_origin(x,y,ident,recipe)
    if ident in PISTON_SPACING:
        return first,(first[0]+PISTON_SPACING[ident],first[1])
    return (first,)


def event_art_bounds(x, y, ident, recipe, size):
    """Bounding rectangle of marker and sprite, as (left, top, right, bottom)."""
    ax, ay = event_art_origin(x, y, ident, recipe)
    w, h = size
    return min(x, ax), min(y, ay), max(x+16, ax+w), max(y+16, ay+h)


def event_preview_image(image: Image.Image, ident: int, *, palette_icon=False):
    """Return editor-only artwork; never modifies its source PIL image."""
    if palette_icon and ident == 0x01:
        # The pole is 8×120; a compact square thumbnail shows its distinctive cap.
        short = image.crop((0, 0, 8, min(16, image.height)))
        image = Image.new('RGBA', (16, 16), (0, 0, 0, 0))
        image.alpha_composite(short, ((16-short.width)//2, 0))
    elif ident in BALL_EVENTS:
        image = image.copy().convert('RGBA')
        d = ImageDraw.Draw(image)
        # A filled arrowhead and horizontal shaft, rather than a < or > glyph.
        # Use a dark stroke so both red and blue remain legible on the ball.
        cx, cy = image.width // 2, image.height // 2
        sign = -1 if BALL_DIRECTION[ident] == 'left' else 1
        colour = BALL_COLOUR[ident]
        shadow = (12, 25, 35, 255)
        tip = cx + 5 * sign
        base = cx - sign
        tail = cx - 5 * sign
        d.line(((tail, cy), (base, cy)), fill=shadow, width=5)
        d.polygon(((tip + sign, cy), (base - sign, cy - 5),
                   (base - sign, cy + 5)), fill=shadow)
        d.line(((tail, cy), (base, cy)), fill=colour, width=3)
        d.polygon(((tip, cy), (base, cy - 3), (base, cy + 3)), fill=colour)
    return image
