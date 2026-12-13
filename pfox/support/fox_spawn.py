"""Existing stage-loader starting-band coordinates (no engine patching)."""

SPAWN_BAND_TABLE = 0x4405
SPAWN_BANDS = (1, 2, 3)
ATLAS_BAND_HEIGHT = 224


def atlas_spawn_y(level: int, band: int) -> int:
    """Atlas marker Y for the game's starting band and level-type Y offset."""
    if not 0 <= level <= 0x1C or band not in SPAWN_BANDS:
        raise ValueError('Expected level $00-$1C and starting band $01-$03')
    low = 0x10 if level >= 0x15 else 0x90
    return (band - 1) * ATLAS_BAND_HEIGHT + low


def snapped_spawn_band(level: int, pointer_y: float, grab_offset_y: float = 0) -> int | None:
    """Snap a dragged Fox spawn to the nearest of its three existing positions.

    Use the original pointer grab offset so the marker doesn't jump when the
    user begins dragging by its artwork rather than by the marker itself.
    """
    desired_y = pointer_y - grab_offset_y
    if not 0 <= desired_y < 3 * ATLAS_BAND_HEIGHT:
        return None
    return min(SPAWN_BANDS, key=lambda band: abs(atlas_spawn_y(level, band) - desired_y))
