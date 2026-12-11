"""Generated desktop icon frames must preserve the exact 16px source art."""
from pathlib import Path
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/'assets'


def test_pixel_icon_layers_match_original_nearest_neighbour():
    original=Image.open(ASSETS/'icon_16.png').convert('RGBA')
    assert original.size==(16,16)
    ico=Image.open(ASSETS/'pfoxedit.ico')
    for size in (16,32,48,64,96,128,256):
        expected=original.resize((size,size),Image.Resampling.NEAREST)
        png=Image.open(ASSETS/f'icon_{size}.png').convert('RGBA')
        assert png.tobytes()==expected.tobytes()
        ico.size=(size,size)
        assert ico.convert('RGBA').tobytes()==expected.tobytes()
    assert Image.open(ASSETS/'icon_512.png').size==(512,512)
