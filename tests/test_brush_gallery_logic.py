"""Dense substructure brush gallery requirements (no Qt installation needed)."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from brush_gallery_logic import grid_columns, palette_ids
from structure_library import LibraryIndex, LAYERS, BANK_WORLDS


def test_grid_adapts_to_width_without_clipping():
    for width in (1,70,77,78,90,155,156,240,315,400,650,800,1200):
        columns,cell=grid_columns(width)
        assert columns>=1
        assert cell>=1
        assert columns*cell<=max(1,width)
        if width>=78:
            assert columns==width//78
        else:
            assert columns==1


def test_more_width_produces_more_columns():
    assert grid_columns(250)[0] < grid_columns(500)[0] < grid_columns(900)[0]
    assert grid_columns(780)[0]==10


def test_every_child_id_is_accessible_by_default():
    for capacity in (1,211,254,255,256,448):
        ids=palette_ids(capacity)
        assert ids==list(range(capacity))
        assert ids[-1]==capacity-1


def test_already_present_is_optional_filter_not_the_default():
    all_ids=palette_ids(256,already_present={0x02,0x10,0xD0})
    assert len(all_ids)==256
    assert palette_ids(256,already_present={0x02,0x10,0xD0},only_present=True)==[0x02,0x10,0xD0]
    assert palette_ids(256,already_present=[],only_present=True)==[]


def test_hex_filter_and_9bit_tile_ids():
    assert palette_ids(256,query='$1')==list(range(0x10,0x20))
    assert palette_ids(256,query='0xF')==list(range(0xF0,0x100))
    assert palette_ids(448,query='1A')==list(range(0x1A0,0x1B0))
    assert palette_ids(256,query='G')==[]
    assert palette_ids(448,query='$1BF')==[0x1BF]


def test_bank_local_limits_from_original_rom():
    rom=Path('/mnt/data/Psycho Fox.sms')
    if not rom.is_file():return
    idx=LibraryIndex(rom.read_bytes())
    for bank in BANK_WORLDS:
        for kind in LAYERS[:-1]:
            child_kind=LAYERS[LAYERS.index(kind)+1]
            cap=idx.capacity(bank,child_kind)
            ids=palette_ids(cap,idx.children(bank,kind,0))
            assert len(ids)==cap
            assert all(0<=v<cap for v in ids)
