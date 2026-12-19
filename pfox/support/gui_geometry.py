"""Pixel-art sizing and placement-coordinate helpers."""
from __future__ import annotations
from PIL import Image


def fit_nearest(image: Image.Image, width: int, height: int, *,
                fractional: bool = False) -> Image.Image:
    """Fit without distortion and without interpolation; upscale by integer steps."""
    if min(image.size) <= 0 or min(width,height) <= 0:
        raise ValueError('Image and viewport dimensions must be positive')
    factor=min(width/image.width,height/image.height)
    if factor>=1 and not fractional:factor=max(1,int(factor))
    size=(round if fractional else int)
    target=(max(1,size(image.width*factor)),max(1,size(image.height*factor)))
    return image.resize(target,Image.Resampling.NEAREST)


def thumbnail_letterbox(image:Image.Image,width:int,height:int,
                         colour=(28,28,28), *, fractional=False) -> Image.Image:
    """Keep tall strips tall instead of stretching them into square thumbnails."""
    content=fit_nearest(image,width,height,fractional=fractional)
    if image.mode=='RGBA':
        out=Image.new('RGBA',(width,height),(*colour,255))
        out.alpha_composite(content,((width-content.width)//2,(height-content.height)//2))
    else:
        out=Image.new('RGB',(width,height),colour)
        out.paste(content,((width-content.width)//2,(height-content.height)//2))
    return out


def snap_for_tool(tool:str,x:float,y:float, *, event_type:int|None=None) -> tuple[int,int]:
    """Screens are 256×224. Pistons use an 8-pixel vertical grid."""
    dx,dy=(256,224) if tool=='Screen' else (16,16)
    if tool=='Event' and event_type in (0x40,0x42,0x46):dy=8
    return int(x)//dx*dx,int(y)//dy*dy
