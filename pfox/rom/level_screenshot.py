"""Native-resolution level screenshot composition.

The full stored level includes a real END scenery section and then an unused
spare/guard section.  Export the former, never the latter.  Object/void
locations come from the same decoded ROM records displayed by the GUI, while
sprite artwork comes from the same (editor-preview) ROM sprite recipes.
"""
from __future__ import annotations

from PIL import ImageDraw, ImageFont

from pfox.support.boss_artwork import boss_art_origin
from pfox.support.fox_spawn import SPAWN_BAND_TABLE, SPAWN_BANDS, ATLAS_BAND_HEIGHT
from pfox.support.egg_render_geometry import egg_sprite_top_left
from pfox.support.void_geometry import level_void_cells, valid_void_pairs, VOID_PURPLE, VOID_RED
from pfox.rom.overlays import egg_tiles_for_level, parse_level
from pfox.rom.editor_core import BOSS_IDS
from pfox.rom.warp_logic import read_destinations, destination_name, WarpLogicError
from pfox.support.pixel_text import draw_void_destination
from pfox.support.event_artwork import SCREENSHOT_ART_EVENTS, event_art_positions

EGG_RED=(239,109,112)     # Matches editor egg-content outline #EF6D70.
ENEMY_PURPLE=(167,118,221)
STEALTH_BROWN=(210,170,120)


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


def _draw_round_number(image, model, level, rom):
    """Reproduce the initial background tile writes at ROM $41AE."""
    if rom[0x41AE:0x41AF] == b"\xc9":
        return
    if level >= 0x15 or len(rom) <= SPAWN_BAND_TABLE + level:
        return
    band = rom[SPAWN_BAND_TABLE + level]
    if band not in SPAWN_BANDS:
        return
    world, round_index = divmod(level, 3)
    y = (band - 1) * ATLAS_BAND_HEIGHT + 152
    # The first tile receives a fixed attribute byte $01. The second
    # receives only a new low byte, retaining its terrain attributes.
    screen = model.get_screen(model.descriptors[level], 0, band - 1)
    second_word = (screen.words[19][9] & 0xFF00) | (0x17 + round_index)
    image.paste(model.pattern(0x110 + world), (64, y))
    image.paste(model.pattern(second_word), (72, y))


def compose_level_screenshot(model, level, rom, sprite_lookup, *, records=None,
                             terrain_eggs=None, terrain_voids=None, terrain_preopened_voids=None,
                             show_void_destination_text=True):
    """Return an unscaled RGB PIL image of a level, excluding the guard section.

    `sprite_lookup(kind, ident)` returns (transparent PIL image, anchor recipe)
    or None. Optional records/terrain_eggs/terrain_voids facilitate tests
    without a ROM.
    Screenshots deliberately ignore display-grid, selected-record, start/end,
    exit, trigger, drag/hover and egg vertical-guide graphics.
    """
    desc=model.descriptors[level]
    width=desc.guard_start*256  # Include the actual END; omit only spare/guard.
    base=model.render_level(level).crop((0,0,width,672)).convert('RGBA')
    _draw_round_number(base, model, level, rom)
    if records is None:
        records=parse_level(rom,level,model)
    if terrain_eggs is None:
        terrain_eggs=egg_tiles_for_level(model) if level<0x15 else {}
    if terrain_voids is None:
        terrain_voids=level_void_cells(model,level) if hasattr(model,'get_screen') else ()

    # Draw open voids at terrain level, before gameplay sprites.
    labels=[]
    pairs=valid_void_pairs(terrain_voids)
    if pairs:
        void_sprite=sprite_lookup('void',None)
        draw=ImageDraw.Draw(base)
        for x,y in pairs:
            if not 0<=x<=width-32:
                continue
            bounds=(x,y,x+31,y+15)
            if void_sprite is None:
                draw.rectangle(bounds,fill=(0,0,0))
            else:
                pic,recipe=void_sprite
                _paste_sprite(base,pic,x-recipe['anchor_x'],y-recipe['anchor_y'])
            draw.rectangle(bounds,outline=VOID_PURPLE,width=1)
            labels.append((x,y,VOID_PURPLE))

    if terrain_preopened_voids is None:
        terrain_preopened_voids=((r.x,r.y) for r in records
                                 if r.category=='Void entrance' and r.type_id==0x87)
    draw=ImageDraw.Draw(base)
    for x,y in terrain_preopened_voids:
        if 0<=x<=width-32:
            draw.rectangle((x,y,x+31,y+15),outline=VOID_RED,width=1)
            labels.append((x,y,VOID_RED))

    for rec in records:
        if rec.category!='Enemy' or rec.y is None or rec.x>=width:
            continue
        if rec.type_id in BOSS_IDS:
            for kind in ('boss','boss_helper'):
                sprite=sprite_lookup(kind,rec.type_id)
                if sprite is not None:
                    pic,_recipe=sprite
                    px,py=boss_art_origin(rec.x,rec.y,rec.type_id,pic.width,pic.height,
                                          helper=kind=='boss_helper')
                    _paste_sprite(base,pic,px,py)
            continue
        sprite=sprite_lookup('enemy',rec.type_id)
        if sprite is None:
            _draw_unresolved_enemy(ImageDraw.Draw(base),rec)
            continue
        pic,recipe=sprite
        px,py=rec.x-recipe['anchor_x'],rec.y-recipe['anchor_y']
        _paste_sprite(base,pic,px,py)
        if rec.type_id in (0x05,0x06):
            ImageDraw.Draw(base).rectangle((px,py,px+pic.width-1,py+pic.height-1),
                                           outline=STEALTH_BROWN,width=1)

    for rec in records:
        if rec.category not in ('Fox spawn','Event') or rec.y is None or rec.x>=width:
            continue
        if rec.category=='Event' and rec.type_id not in SCREENSHOT_ART_EVENTS:
            # Ball launchers already have terrain graphics. Retracting
            # staircases still need runtime-geometry reconstruction.
            continue
        kind='fox' if rec.category=='Fox spawn' else 'event'
        sprite=sprite_lookup(kind,None if kind=='fox' else rec.type_id)
        if sprite is None:
            continue
        pic,recipe=sprite
        if kind=='event':
            # Pistons use the same two artwork positions as the Levels editor.
            for px,py in event_art_positions(rec.x,rec.y,rec.type_id,recipe):
                _paste_sprite(base,pic,px,py)
        else:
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

    if show_void_destination_text and labels:
        try:
            target=read_destinations(rom)[level]
        except WarpLogicError:
            # Unknown ROM routine: do not invent a destination.
            pass
        else:
            name=destination_name(target).removeprefix('Level ')
            if name=='Undefined level':
                name='?'
            draw=ImageDraw.Draw(base)
            for x,y,color in labels:
                draw_void_destination(draw,x,y,name,color,width)

    return base.convert('RGB')
