"""Warp destination preview alignment tests."""
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pfox.rom.warp_logic import format_ranges_aligned


def test_destination_arrows_share_one_column():
    names=[f'{i//3+1}-{i%3+1}' for i in range(21)]+[f'Warp {i}' for i in range(1,9)]
    lines=format_ranges_aligned((1,2,4,5,8,11,16),0x15,names)
    assert len(lines)==8
    assert len({line.index('→') for line in lines})==1
    assert lines[0].strip().startswith('1-1')
    assert any('1-3 – 2-1' in line for line in lines)
    assert lines[-1].endswith('Warp 8 ($1C)')


def test_invalid_destination_is_explicit_in_preview():
    names=[f'{i//3+1}-{i%3+1}' for i in range(21)]+[f'Warp {i}' for i in range(1,9)]
    lines=format_ranges_aligned((1,2,4,5,8,11,16),0x16,names)
    assert any('Undefined level ($1D)' in line for line in lines)
    assert len({line.index('→') for line in lines})==1
