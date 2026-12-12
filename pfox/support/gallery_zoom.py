"""Zoom geometry for the Structures definition and child-brush galleries.

Zoom is shared between banks for each structure type. At 100%, the
original thumbnail and cell dimensions are preserved.
"""
from __future__ import annotations

MIN_ZOOM = 40
MAX_ZOOM = 200
ZOOM_STEP = 10


def change_zoom(percent: int, direction: int) -> int:
    """Move one 10%-point step without exceeding the supported limits."""
    return max(MIN_ZOOM, min(MAX_ZOOM, int(percent) + (1 if direction > 0 else -1) * ZOOM_STEP))


def scaled_size(width: int, height: int, percent: int) -> tuple[int, int]:
    if percent < MIN_ZOOM or percent > MAX_ZOOM:
        raise ValueError('Gallery zoom is outside its supported range')
    return max(1, round(width * percent / 100)), max(1, round(height * percent / 100))
