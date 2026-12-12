"""Decode read-only, ROM-backed sprite recipes for the object previews.

Static tile IDs $000–$1BF are supported. Later dynamically uploaded tiles
cannot be reconstructed with the known source mapping.
"""
from __future__ import annotations

from PIL import Image
from pfox.rom.rom_assets import rebuild

TILE_LIMIT = 0x1C0  # $000-$1BF = 448 ROM-recovered tiles
ENEMY_IDS = (0x00,0x01,0x02,0x03,0x04,0x05,0x06,0x07,0x08,0x0C,0x11,0x16)
WORLD_NAMES = {str(i):f'World {i}' for i in range(1,8)} | {'warp':'Warp'}


def validate_recipe(recipe):
    """Return a canonical, safely validated copy suitable for JSON or drawing."""
    if not isinstance(recipe,dict):
        raise ValueError('A sprite recipe must be an object')
    tilesheet=recipe.get('tilesheet')
    if tilesheet not in WORLD_NAMES or type(tilesheet) is not str:
        raise ValueError('Recipe must specify a valid tilesheet library')
    cols,rows=recipe.get('cols'),recipe.get('rows')
    if type(cols) is not int or type(rows) is not int or not (2<=cols<=12 and 2<=rows<=12):
        raise ValueError('Sprite grid size must be 2..12 cells per axis')
    ax,ay=recipe.get('anchor_x'),recipe.get('anchor_y')
    if type(ax) is not int or type(ay) is not int or not (-128<=ax<=cols*8+128) or not (-128<=ay<=rows*8+128):
        raise ValueError('Invalid sprite anchor')
    pieces=recipe.get('pieces')
    if not isinstance(pieces,list):
        raise ValueError('Pieces must be a list')
    result=[]; coords=set()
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
        flip_x=piece.get('flip_x',False); flip_y=piece.get('flip_y',False)
        if not isinstance(flip_x,bool) or not isinstance(flip_y,bool):
            raise ValueError('Flip flags must be booleans')
        result.append({'col':col,'row':row,'tile':tile,
                       'flip_x':flip_x,'flip_y':flip_y})
    result.sort(key=lambda p:(p['row'],p['col']))
    return {'tilesheet':tilesheet,'cols':cols,'rows':rows,'anchor_x':ax,'anchor_y':ay,'pieces':result}


def _rgb(colour):
    return (85*(colour&3),85*((colour>>2)&3),85*((colour>>4)&3))


class SpriteTiles:
    """Decode palette-1 8x8 sprite patterns from a ROM for one world."""
    def __init__(self,rom:bytes,world):
        self.world=str(world)
        world_arg='warp' if self.world=='warp' else int(self.world)
        self.vram,self.cram=rebuild(rom,world_arg)
        self._cache={}

    def tile(self,index:int)->Image.Image:
        if not 0<=index<TILE_LIMIT:
            raise ValueError(f'Tile ${index:03X} cannot yet be sourced from ROM')
        if index not in self._cache:
            off=index*32
            pixels=[]
            for row in range(8):
                planes=self.vram[off+4*row:off+4*row+4]
                for col in range(8):
                    mask=0x80>>col
                    colour=sum(((planes[p]&mask)!=0)<<p for p in range(4))
                    if colour==0:
                        pixels.append((0,0,0,0))
                    else:
                        pixels.append(_rgb(self.cram[16+colour])+(255,))
            image=Image.new('RGBA',(8,8))
            image.putdata(pixels)
            self._cache[index]=image
        return self._cache[index]

    def compose(self,recipe)->Image.Image:
        recipe=validate_recipe(recipe)
        image=Image.new('RGBA',(recipe['cols']*8,recipe['rows']*8))
        for p in recipe['pieces']:
            tile=self.tile(p['tile'])
            if p['flip_x']:
                tile=tile.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            if p['flip_y']:
                tile=tile.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            image.alpha_composite(tile,(p['col']*8,p['row']*8))
        return image


