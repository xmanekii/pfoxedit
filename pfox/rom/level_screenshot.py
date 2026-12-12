"""Native-resolution level screenshot composition.

The full stored level includes a real END scenery section and then an unused
spare/guard section.  Export the former, never the latter.  Object/void
locations come from the same decoded ROM records displayed by the GUI, while
sprite artwork comes from the same (editor-preview) ROM sprite recipes.
"""
from __future__ import annotations

from PIL import ImageDraw, ImageFont

from pfox.support.egg_render_geometry import egg_sprite_top_left
from pfox.rom.overlays import egg_tiles_for_level, parse_level

EGG_RED=(239,109,112)     # Matches editor egg-content outline #EF6D70.
VOID_PURPLE=(237,136,226) # Matches editor void entrance #ED88E2.
ENEMY_PURPLE=(167,118,221)


def _paste_sprite(image, sprite, x, y):
    """Place 1:1 pixel art with alpha but without antialiasing or resampling."""
    if sprite.mode!='RGBA':
        sprite=sprite.convert('RGBA')
    image.paste(sprite,(int(x),int(y)),sprite)


def _draw_unresolved_enemy(draw, record):
    """Keep enemy records visible when no sprite recipe has been recovered."""
    x,y=int(record.x),int(record.y)
    draw.rectangle((x,y,x+15,y+15),outline=ENEMY_PURPLE,width=1)
    draw.text((x+1,y+1),f'{record.type_id:02X}',fill=(255,225,168),
              font=ImageFont.load_default(size=9))


def compose_level_screenshot(model, level, rom, sprite_lookup, *, records=None,
                             terrain_eggs=None):
    """Return an unscaled RGB PIL image of a level, excluding the guard section.

    `sprite_lookup(kind, ident)` returns (transparent PIL image, anchor recipe)
    or None.  Optional records/terrain_eggs facilitate tests without a ROM.
    Screenshots deliberately ignore display-grid, selected-record, start/end,
    exit, trigger, drag/hover and egg vertical-guide graphics.
    """
    desc=model.descriptors[level]
    width=desc.guard_start*256  # Include the actual END; omit only spare/guard.
    base=model.render_level(level).crop((0,0,width,672)).convert('RGBA')
    if records is None:
        records=parse_level(rom,level,model)
    if terrain_eggs is None:
        terrain_eggs=egg_tiles_for_level(model) if level<0x15 else {}

    # Draw sprites and markers in the same stacking order as the editor.
    for rec in records:
        if rec.category!='Enemy' or rec.y is None or rec.x>=width:
            continue
        sprite=sprite_lookup('enemy',rec.type_id)
        if sprite is None:
            _draw_unresolved_enemy(ImageDraw.Draw(base),rec)
            continue
        pic,recipe=sprite
        _paste_sprite(base,pic,rec.x-recipe['anchor_x'],rec.y-recipe['anchor_y'])

    for rec in records:
        if rec.category not in ('Fox spawn','Event') or rec.y is None or rec.x>=width:
            continue
        kind='fox' if rec.category=='Fox spawn' else 'event'
        sprite=sprite_lookup(kind,None if kind=='fox' else rec.type_id)
        if sprite is None:
            # Export event sprite art, not editor-only placement markers.
            continue
        pic,recipe=sprite
        _paste_sprite(base,pic,rec.x-recipe['anchor_x'],rec.y-recipe['anchor_y'])

    for rec in records:
        if rec.category!='Egg' or rec.x>=width:
            continue
        # Contents assignments apply to all terrain eggs at the recorded X.
        sprite_kind='enemy' if rec.type_id in (6,7) else 'egg'
        sprite_id=rec.type_id-6 if rec.type_id in (6,7) else rec.type_id
        sprite=sprite_lookup(sprite_kind,sprite_id)
        for _ex,ey in terrain_eggs.get(rec.x,()):
            if sprite is None:
                # Mark unresolved contents without the editor's vertical guide.
                ImageDraw.Draw(base).rectangle((rec.x,ey-16,rec.x+15,ey-1),
                                               outline=EGG_RED,width=1)
                continue
            pic,recipe=sprite
            px,py=egg_sprite_top_left(rec.x,ey,rec.type_id,recipe)
            _paste_sprite(base,pic,px,py)
            ImageDraw.Draw(base).rectangle((px,py,px+pic.width-1,py+pic.height-1),
                                           outline=EGG_RED,width=1)

    draw=ImageDraw.Draw(base)
    for rec in records:
        if rec.category=='Warp entrance' and rec.y is not None and rec.x<width:
            # Distinguish void cells with a solid, unfilled outline.
            draw.rectangle((rec.x,rec.y,rec.x+31,rec.y+15),
                           outline=VOID_PURPLE,width=2)

    return base.convert('RGB')
