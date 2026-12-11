"""Qt6-only drawing utilities for ROM-decoded artwork and object previews."""
from __future__ import annotations
import json
from pathlib import Path
from PIL import Image
from PyQt6 import QtGui
from sprite_recipes import SpriteTiles, validate_recipe


def pil_pixmap(image:Image.Image)->QtGui.QPixmap:
    """Make a detached pixmap (no borrowed Python byte buffer)."""
    mode='RGBA' if image.mode=='RGBA' else 'RGB'
    if image.mode!=mode:
        image=image.convert(mode)
    raw=image.tobytes()
    fmt=(QtGui.QImage.Format.Format_RGBA8888 if mode=='RGBA' else QtGui.QImage.Format.Format_RGB888)
    qimg=QtGui.QImage(raw,image.width,image.height,image.width*(4 if mode=='RGBA' else 3),fmt)
    return QtGui.QPixmap.fromImage(qimg.copy())


class ObjectSprites:
    """Read-only sprite recipe data supports bare enemy IDs and scoped keys.

    Examples: '01', 'enemy:01', 'egg:00', 'fox', 'event:01'.
    The editor never writes the recipe file.
    """
    def __init__(self,path:Path):
        self.path=Path(path)
        self.recipes={}
        if self.path.exists():
            data=json.loads(self.path.read_text(encoding='utf8'))
            if not isinstance(data.get('recipes'),dict):
                raise ValueError('object_sprites.json is missing a recipes object')
            for k,v in data['recipes'].items():
                self.recipes[k.lower()]=validate_recipe(v)
        self._tile_sources={}
        self._cache={}

    def recipe(self,kind:str,ident:int|None=None):
        if kind=='fox':return self.recipes.get('fox')
        if ident is None:return None
        keys=[f'{kind}:{ident:02x}']
        if kind=='enemy':keys.append(f'{ident:02x}')
        return next((self.recipes[k] for k in keys if k in self.recipes),None)

    def sprite(self,rom:bytes,kind:str,ident:int|None=None)->tuple[QtGui.QPixmap,dict]|None:
        recipe=self.recipe(kind,ident)
        if recipe is None or not recipe['pieces']:
            return None
        world=recipe['tilesheet']
        key=(world,kind,ident)
        if key not in self._cache:
            tiles=self._tile_sources.get(world)
            if tiles is None:
                tiles=SpriteTiles(rom,world)
                self._tile_sources[world]=tiles
            img=tiles.compose(recipe)
            self._cache[key]=(pil_pixmap(img),recipe)
        return self._cache[key]

    def sprite_image(self,rom:bytes,kind:str,ident:int|None=None)->tuple[Image.Image,dict]|None:
        """Unscaled, transparent PIL sprite for native-resolution PNG exports.

        Use the same ROM-recovered patterns and recipes as the live editor;
        the QPixmap cache must not be screenshotted or scaled for this purpose.
        """
        recipe=self.recipe(kind,ident)
        if recipe is None or not recipe['pieces']:
            return None
        world=recipe['tilesheet']
        tiles=self._tile_sources.get(world)
        if tiles is None:
            tiles=SpriteTiles(rom,world)
            self._tile_sources[world]=tiles
        return tiles.compose(recipe),recipe

    def clear(self):
        self._cache.clear()
        self._tile_sources.clear()
