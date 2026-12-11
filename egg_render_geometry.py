"""Visual-only egg-spawn anchors for reuse of ordinary enemy sprite recipes.

Neither function edits ROM coordinates, enemy placement recipes, or gameplay.
"""


def egg_sprite_anchor(egg_code, recipe):
    """Anchor relative to the centre-top of the egg's 16px metatile.

    Egg $06 spawns enemy $00 (2x3 tiles = 16x24): centred horizontally
    and its base meets the egg's top.
    Egg $07 spawns enemy $01 (2x2 tiles = 16x16) likewise.
    Other item recipes continue using their saved custom anchor.
    """
    if egg_code == 6:
        return (8,24)
    if egg_code == 7:
        return (8,16)
    return recipe['anchor_x'],recipe['anchor_y']


def egg_sprite_top_left(x,y,egg_code,recipe):
    ax,ay=egg_sprite_anchor(egg_code,recipe)
    return x+8-ax,y-ay
