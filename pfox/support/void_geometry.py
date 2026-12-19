"""Locate metatile $19 within terrain definitions.

A hidden void entrance is made of *two adjacent* $19 metatiles. Marking a
single $19 as a potential component is useful when painting structures, but
is not a claim that every single metatile is a complete entrance.
"""
from __future__ import annotations
from functools import lru_cache
from pfox.rom.structure_library import LAYERS, child_boxes


def void_metatile_cells(index, bank:int, kind:str, ident:int) -> tuple[tuple[int,int],...]:
    """Top-left coordinates of $19 metatiles in this rendered definition."""
    if kind=='VDP tile':
        return ()

    @lru_cache(maxsize=None)
    def descendants(layer, node):
        if layer=='Metatile':
            return ((0,0),) if node==0x19 else ()
        cells=[]
        layer_index=LAYERS.index(layer)
        next_layer=LAYERS[layer_index+1]
        for child, (x,y,_w,_h) in zip(index.children(bank,layer,node),child_boxes(layer)):
            for local_x,local_y in descendants(next_layer,child):
                cells.append((x+local_x,y+local_y))
        return tuple(cells)

    return descendants(kind,ident)


VOID_PURPLE=(183,107,250)
VOID_RED=(255,64,64)
VOID_SELECTED="#FFE04D"
VOID_V_PURPLE=(227,174,255)
VOID_V_SHADOW=(18,8,28)
# A centred 9×7 pixel V, deliberately rendered without font antialiasing.
VOID_V_BITMAP=(
    '100000001',
    '100000001',
    '010000010',
    '010000010',
    '001000100',
    '001000100',
    '000111000',
)


def draw_void_letter(draw, x, y):
    """Rasterise a crisp, black-edged purple V on a native 16×16 metatile."""
    foreground={(x+3+col,y+4+row) for row,line in enumerate(VOID_V_BITMAP)
                for col,pixel in enumerate(line) if pixel=='1'}
    for px,py in foreground:
        for dy in (-1,0,1):
            for dx in (-1,0,1):
                if (px+dx,py+dy) not in foreground:
                    draw.point((px+dx,py+dy),fill=VOID_V_SHADOW)
    for px,py in foreground:
        draw.point((px,py),fill=VOID_V_PURPLE)


def mark_void_tiles(image, cells):
    """Outline every $19 tile separately, keeping the 2px border inside."""
    if not cells:
        return image
    from PIL import ImageDraw
    marked=image.copy()
    draw=ImageDraw.Draw(marked)
    for x,y in cells:
        # Pillow draws a 2px-wide rectangle inward from these coordinates.
        draw.rectangle((x,y,x+15,y+15),outline=VOID_PURPLE,width=2)
        draw_void_letter(draw,x,y)
    return marked


def valid_void_pairs(cells):
    """Return only isolated, precisely two-metatile horizontal void entrances.

    Reject touching $19 cells on every side, including across section boundaries.
    """
    cells=set(cells)
    pairs=[]
    for x,y in cells:
        if (x+16,y) not in cells or (x-16,y) in cells or (x+32,y) in cells:
            continue
        if any((x+dx,y+dy) in cells for dx in (-16,0,16,32) for dy in (-16,16)):
            continue
        pairs.append((x,y))
    return tuple(sorted(pairs,key=lambda cell:(cell[1],cell[0])))


def level_void_cells(model, level):
    """Read actual $19 terrain cells, including END but excluding guard."""
    if level>=0x15:
        return ()
    desc=model.descriptors[level]
    result=[]
    for section in range(desc.guard_start):
        for band in range(3):
            meta=model.get_screen(desc,section,band).meta
            for row in range(14):
                for col in range(16):
                    if meta[row][col]==0x19:
                        result.append((section*256+col*16,band*224+row*16))
    return tuple(result)


def level_preopened_void_pairs(model, level):
    """Find $87/$88 pairs in atlas coordinates, including warp layouts."""
    desc=model.descriptors[level]
    left=set()
    right=set()
    for section in range(desc.guard_start):
        for band in range(3):
            meta=model.get_screen(desc,section,band).meta
            for row in range(14):
                for col in range(16):
                    tile=meta[row][col]
                    if tile in (0x87,0x88):
                        (left if tile==0x87 else right).add(
                            (section*256+col*16,band*224+row*16))
    return tuple(sorted(((x,y) for x,y in left if (x+16,y) in right),
                        key=lambda cell:(cell[1],cell[0])))


def void_thumbnail(image, cells, width:int, height:int, *, fractional=False):
    """Scale the same marked terrain artwork used in the editor canvas."""
    from pfox.support.gui_geometry import thumbnail_letterbox
    return thumbnail_letterbox(mark_void_tiles(image,cells),width,height,
                               fractional=fractional)



def fitted_void_thumbnail(image, cells, box_width: int, box_height: int,
                          *, fractional: bool = False):
    """Aspect-preserving thumbnail with no grey pixels outside the artwork.

    Structures galleries manage their own clickable-cell padding. Keeping the
    QIcon tight prevents that padding from growing with thumbnail zoom.
    Other previews continue using void_thumbnail() where letterboxing helps.
    """
    from pfox.support.gui_geometry import fit_nearest
    return fit_nearest(mark_void_tiles(image, cells), box_width, box_height,
                       fractional=fractional)
