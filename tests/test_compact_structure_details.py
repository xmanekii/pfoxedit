"""Per-level definition references used by the compact Structures detail pane."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from devtools.synthetic_rom import synthetic_rom
from structure import LEVELS
from structure_library import LibraryIndex, LAYERS, bank_for_level


def test_usages_provide_unique_level_names_without_coordinates():
    index=LibraryIndex(synthetic_rom())
    for bank in (5,6,7):
        for kind in LAYERS:
            for ident in (0, index.capacity(bank,kind)-1):
                usages=index.usages(bank,kind,ident)
                names=[LEVELS[level][0] for level in sorted(usages)]
                assert len(names)==len(set(names))
                assert all(bank_for_level(level)==bank for level in usages)
                assert all(isinstance(count,int) and count>0
                           for count in usages.values())


def test_exact_position_indexes_are_no_longer_maintained():
    index=LibraryIndex(synthetic_rom())
    assert not hasattr(index,'_locations_cache')
    assert not hasattr(index,'_contains_cache')
    assert not hasattr(index,'locations')
