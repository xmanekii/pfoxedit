"""Pure coordinate rules for dragging existing level enemy/event records."""
from __future__ import annotations
from pfox.support.gui_geometry import snap_for_tool


def movable_record(category: str, type_id: int, boss_ids=()) -> bool:
    """Eggs, bosses, screens, triggers and derived overlays aren't movable."""
    return category == 'Event' or (category == 'Enemy' and type_id not in boss_ids)


def drag_position(pointer_x: float, pointer_y: float, pointer_offset: tuple[float,float],
                  stage_limit_x: int) -> tuple[int,int] | None:
    """Preserve the pointer's grab offset and snap to game placement cells.

    Return None for a drop beyond playable terrain. Callers must leave the ROM
    unchanged for invalid drops; the visible preview may still follow the mouse.
    """
    x,y=snap_for_tool('Event',pointer_x-pointer_offset[0],pointer_y-pointer_offset[1])
    if not (0 <= x < stage_limit_x and 0 <= y < 672):
        return None
    return x,y


def shifted_event_trigger(trigger_x: int|None, delta_x: int) -> int|None:
    """Keep an event's trigger-to-object distance unchanged when dragging."""
    if trigger_x is None:
        return None
    result=trigger_x+delta_x
    if not 0<=result<=0xFFFF:
        return None
    return result
