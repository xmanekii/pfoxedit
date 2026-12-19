"""Qt pixel conversion and sprite-preview helpers."""
from __future__ import annotations
import json
from pathlib import Path
from PIL import Image
from PyQt6 import QtGui
from pfox.rom.sprite_recipes import SpriteTiles, validate_recipe, character_preview_recipe
from pfox.support.event_artwork import event_preview_image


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
    """Sprite lookup using ID or object-type-qualified recipe keys.

    Examples: '01', 'enemy:01', 'egg:00', 'fox', 'event:01'.
    The editor never writes the recipe file.
    """
    def __init__(self,path:Path):
        self.path=Path(path)
        self.recipes={}
        if self.path.exists():
            data=json.loads(self.path.read_text(encoding='utf8'))
            if data.get('version') not in (2,3):
                raise ValueError('Unsupported sprite recipe version')
            if not isinstance(data.get('recipes'),dict):
                raise ValueError('object_sprites.json is missing a recipes object')
            for k,v in data['recipes'].items():
                self.recipes[k.lower()]=validate_recipe(v)
        self._tile_sources={}
        self._cache={}

    def recipe(self,kind:str,ident:int|None=None):
        if kind in ('fox','void') and ident is None:
            return self.recipes.get(kind)
        if ident is None:return None
        keys=[f'{kind}:{ident:02x}']
        if kind=='enemy':
            # Boss records are stored in the enemy table.
            keys += [f'boss:{ident:02x}',f'{ident:02x}']
        return next((self.recipes[k] for k in keys if k in self.recipes),None)

    def sprite(self,rom:bytes,kind:str,ident:int|None=None,*,palette_icon=False)->tuple[QtGui.QPixmap,dict]|None:
        recipe=character_preview_recipe(rom,self.recipes,kind,ident,self.recipe(kind,ident))
        if recipe is None or not recipe['pieces']:
            return None
        key=(kind,ident,palette_icon,recipe['graphics_source'])
        if key not in self._cache:
            image=self._compose(rom,recipe)
            if kind=='event':
                image=event_preview_image(image,ident,palette_icon=palette_icon)
            self._cache[key]=(pil_pixmap(image),recipe)
        return self._cache[key]

    def sprite_image(self,rom:bytes,kind:str,ident:int|None=None)->tuple[Image.Image,dict]|None:
        """Unscaled, transparent PIL sprite for native-resolution PNG exports.

        Use the same ROM-recovered patterns and recipes as the live editor;
        the QPixmap cache must not be screenshotted or scaled for this purpose.
        """
        recipe=character_preview_recipe(rom,self.recipes,kind,ident,self.recipe(kind,ident))
        if recipe is None or not recipe['pieces']:
            return None
        return self._compose(rom,recipe),recipe

    def _compose(self,rom,recipe):
        state=(recipe['tilesheet'],recipe['graphics_source'],recipe['palette'])
        tiles=self._tile_sources.get(state)
        if tiles is None:
            tiles=SpriteTiles(rom,*state)
            self._tile_sources[state]=tiles
        return tiles.compose(recipe)

    def clear(self):
        self._cache.clear()
        self._tile_sources.clear()
