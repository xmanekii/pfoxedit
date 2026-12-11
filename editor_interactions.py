"""Small, Qt-independent rules used by the editor's GUI interactions.

Testing these separately keeps the intended semantics clear even on systems
without a Qt runtime. The Qt event handlers live in the level and structure UI modules.
"""
from __future__ import annotations


def wrap_page(current: int, increment: int, pages: int) -> int:
    """Cycle through a paginated list in either direction.

    A zero-result gallery still displays one empty page (1/1).
    """
    if pages <= 0:
        raise ValueError('pages must be positive')
    return (current + increment) % pages


def should_paint_screen(tool: str, ctrl_held: bool) -> bool:
    """Screen-reference painting is always a deliberate Ctrl+click action."""
    return tool == 'Screen' and ctrl_held


def subdivision_at(boxes, x: float, y: float) -> int | None:
    """Return the index of the immediate child rectangle under the pointer."""
    for index, (left, top, width, height) in enumerate(boxes):
        if left <= x < left + width and top <= y < top + height:
            return index
    return None
