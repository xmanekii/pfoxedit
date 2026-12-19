"""Decode ROM-linked recipe tiles with configurable graphics sources and palettes."""
from __future__ import annotations

from PIL import Image
from pfox.rom.rom_assets import GRAPHICS_SOURCE_NAMES, PALETTE_NAMES, rebuild

TILE_LIMIT = 0x1C0  # The recovered pattern area is VRAM $0000-$37FF.
ENEMY_IDS = tuple(range(0x08))
WORLD_NAMES = {str(i):f'World {i}' for i in range(1,8)} | {'warp':'Warp'}


def validate_recipe(recipe):
    """Validate the version-3 recipe fields and return a canonical copy."""
    if not isinstance(recipe,dict):
        raise ValueError('A sprite recipe must be an object')
    tilesheet=recipe.get('tilesheet')
    if tilesheet not in WORLD_NAMES or type(tilesheet) is not str:
        raise ValueError('Recipe must specify a valid world tilesheet')
    graphics_source=recipe.get('graphics_source','base')
    if type(graphics_source) is not str or graphics_source not in GRAPHICS_SOURCE_NAMES:
        raise ValueError('Invalid graphics source')
    palette=recipe.get('palette','sprite')
    if type(palette) is not str or palette not in PALETTE_NAMES:
        raise ValueError('Invalid palette')
    cols,rows=recipe.get('cols'),recipe.get('rows')
    if type(cols) is not int or type(rows) is not int or not (1<=cols<=12 and 1<=rows<=32):
        raise ValueError('Sprite grid must have 1–12 columns and 1–32 rows')
    ax,ay=recipe.get('anchor_x'),recipe.get('anchor_y')
    if type(ax) is not int or type(ay) is not int or not (-128<=ax<=cols*8+128) or not (-128<=ay<=rows*8+128):
        raise ValueError('Invalid sprite anchor')
    pieces=recipe.get('pieces')
    if not isinstance(pieces,list):
        raise ValueError('Pieces must be a list')
    result=[];coords=set()
    for piece in pieces:
        if not isinstance(piece,dict):
            raise ValueError('Invalid piece')
        col,row,tile=piece.get('col'),piece.get('row'),piece.get('tile')
        if any(type(x) is not int for x in (col,row,tile)):
            raise ValueError('Tile/column/row must be integer')
        if not (0<=col<cols and 0<=row<rows and 0<=tile<TILE_LIMIT):
            raise ValueError('Piece position or ROM tile outside supported range')
        if (col,row) in coords:
            raise ValueError('Multiple tiles occupy the same cell')
        coords.add((col,row))
        flip_x=piece.get('flip_x',False);flip_y=piece.get('flip_y',False)
        if not isinstance(flip_x,bool) or not isinstance(flip_y,bool):
            raise ValueError('Flip flags must be booleans')
        result.append({'col':col,'row':row,'tile':tile,
                       'flip_x':flip_x,'flip_y':flip_y})
    result.sort(key=lambda p:(p['row'],p['col']))
    return {
        'tilesheet':tilesheet,
        'graphics_source':graphics_source,
        'palette':palette,
        'cols':cols,'rows':rows,'anchor_x':ax,'anchor_y':ay,'pieces':result,
    }


def _rgb(colour):
    return (85*(colour&3),85*((colour>>2)&3),85*((colour>>4)&3))


class SpriteTiles:
    """An 8×8 tile atlas for one world, graphics source and palette."""
    def __init__(self,rom:bytes,world,graphics_source='base',palette='sprite'):
        self.world=str(world)
        world_arg='warp' if self.world=='warp' else int(self.world)
        if graphics_source not in GRAPHICS_SOURCE_NAMES:
            raise ValueError(f'Invalid graphics source: {graphics_source}')
        if palette not in PALETTE_NAMES:
            raise ValueError(f'Invalid palette: {palette}')
        self.graphics_source=graphics_source
        self.palette=palette
        self.vram,self.cram=rebuild(rom,world_arg,graphics_source)
        self._cache={}

    def tile(self,index:int)->Image.Image:
        if not 0<=index<TILE_LIMIT:
            raise ValueError(f'Tile ${index:03X} outside recovered pattern area')
        if index not in self._cache:
            off=index*32
            pixels=[]
            palette_offset=16 if self.palette=='sprite' else 0
            for row in range(8):
                planes=self.vram[off+4*row:off+4*row+4]
                for col in range(8):
                    mask=0x80>>col
                    colour=sum(((planes[p]&mask)!=0)<<p for p in range(4))
                    if colour==0:
                        pixels.append((0,0,0,0))
                    else:
                        pixels.append(_rgb(self.cram[palette_offset+colour])+(255,))
            image=Image.new('RGBA',(8,8))
            image.putdata(pixels)
            self._cache[index]=image
        return self._cache[index]

    def compose(self,recipe)->Image.Image:
        recipe=validate_recipe(recipe)
        if (recipe['tilesheet']!=self.world or
            recipe['graphics_source']!=self.graphics_source or
            recipe['palette']!=self.palette):
            raise ValueError('SpriteTiles state does not match the recipe graphics state')
        image=Image.new('RGBA',(recipe['cols']*8,recipe['rows']*8))
        for p in recipe['pieces']:
            tile=self.tile(p['tile'])
            if p['flip_x']:
                tile=tile.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            if p['flip_y']:
                tile=tile.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            image.alpha_composite(tile,(p['col']*8,p['row']*8))
        return image


def character_preview_recipe(rom, recipes, kind, ident, recipe):
    """Use starting-character artwork, retaining the placement-specific anchor."""
    if not (kind == 'fox' and ident is None or kind == 'egg' and ident == 5):
        return recipe
    from pfox.rom.patches import read_patch
    try:
        character = read_patch(rom, 'character')
    except ValueError:
        return recipe
    if not character or recipe is None:
        return recipe
    artwork = recipes.get(('fox', 'hippo', 'monkey', 'tiger')[character])
    if artwork is None:
        return recipe
    return dict(artwork, anchor_x=recipe['anchor_x'], anchor_y=recipe['anchor_y'])
