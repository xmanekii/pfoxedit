"""Qt-independent geometry and filtering for the structure brush gallery.

Every available child ID should be directly visible, without a pager or
individual-ID spinner. Keeping filtering/column calculation pure makes the
layout rules easy to exercise without a GUI environment.
"""
from __future__ import annotations

MIN_CELL_WIDTH = 78
CELL_HEIGHT = 88


def grid_columns(viewport_width: int, minimum_cell_width: int = MIN_CELL_WIDTH) -> tuple[int, int]:
    """Number of columns and cell width, maximizing columns at minimum size.

    The width is measured from the list viewport (excluding scrollbars), not
    the window as a whole; this avoids horizontal scroll/clipped last items.
    """
    if minimum_cell_width <= 0:
        raise ValueError('minimum_cell_width must be positive')
    width = max(1, int(viewport_width))
    count = max(1, width // minimum_cell_width)
    return count, max(1, width // count)


def palette_ids(capacity: int, already_present=(), query: str = '', only_present: bool = False) -> list[int]:
    """Filter valid child IDs, using a case-insensitive hexadecimal prefix.

    The default is EVERY addressable child ID in the bank, including entries
    that are not currently referenced. This matters for reusing ROM tables.
    """
    if capacity < 0:
        raise ValueError('capacity must be nonnegative')
    prefix = query.strip().upper().removeprefix('$').removeprefix('0X')
    if prefix and any(c not in '0123456789ABCDEF' for c in prefix):
        return []
    allowed = set(already_present) if only_present else None
    digits = max(2, len(f'{max(capacity-1,0):X}'))
    return [i for i in range(capacity)
            if (allowed is None or i in allowed)
            and (not prefix or f'{i:0{digits}X}'.startswith(prefix))]
