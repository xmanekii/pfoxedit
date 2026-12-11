"""Locate ROM metatile $19 in any terrain definition (no Qt dependency).

A hidden void entrance is made of *two adjacent* $19 metatiles. Marking a
single $19 as a potential component is useful when painting structures, but
is not a claim that every single metatile is a complete entrance.
"""
from __future__ import annotations
from functools import lru_cache
from structure_library import LAYERS, child_boxes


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


def void_thumbnail(image, cells, width:int, height:int, *, fractional=False):
    """Letterboxed tile thumbnail with per-$19 purple *outline* overlays."""
    from PIL import ImageDraw
    from gui_geometry import fit_nearest, thumbnail_letterbox
    thumb=thumbnail_letterbox(image,width,height,fractional=fractional)
    if not cells:
        return thumb
    content=fit_nearest(image,width,height,fractional=fractional)
    dx=(width-content.width)//2
    dy=(height-content.height)//2
    sx=content.width/image.width
    sy=content.height/image.height
    painter=ImageDraw.Draw(thumb)
    for x,y in cells:
        left=dx+round(x*sx)
        top=dy+round(y*sy)
        right=max(left,dx+round((x+16)*sx)-1)
        bottom=max(top,dy+round((y+16)*sy)-1)
        painter.rectangle((left,top,right,bottom),outline=(183,107,250),width=1)
    return thumb
