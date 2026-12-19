"""Decoding, validation and preview of Psycho Fox's void destinations.

Verified from ROM bank $0B, CPU $8A5B-$8A81:
  LD A,($C020); LD BC,$0700; LD HL,$8A7B
  CP (HL); JR C,finished; INC C; INC HL; DJNZ loop
  LD A,$15; ADD A,C; LD ($C020),A

The loop STOPS at the first threshold larger than the current level.
An ascending (nondecreasing) threshold sequence is therefore required for
predictable groups. This module is pure Python and has no GUI dependency.
"""
from __future__ import annotations
from dataclasses import dataclass

THRESHOLD_OFFSET = 0x2CA7B
BASE_IMMEDIATE_OFFSET = 0x2CA6C
THRESHOLD_COUNT = 7  # Original ROM count
COUNT_IMMEDIATE_OFFSET = 0x2CA60
DEFAULT_THRESHOLDS = (0x01,0x02,0x04,0x05,0x08,0x0B,0x10)
DEFAULT_BASE = 0x15
NORMAL_LEVELS = 21
WARP_FIRST = 0x15
WARP_LAST = 0x1C
LEVEL_COUNT = WARP_LAST + 1
MAX_THRESHOLDS = LEVEL_COUNT - 1

# Surrounding instructions are checked, but the editable operands are not.
_SIGNATURES = (
    (0x2CA5B, bytes.fromhex('3A 20 C0 01 00')),
    (0x2CA61, bytes.fromhex('21 7B 8A BE 38 04 0C 23 10 F9 3E')),
    (0x2CA6D, bytes.fromhex('81 32 20 C0 3E 0C 32 0E C0 AF 32 DA C1 C9')),
)

class WarpLogicError(ValueError):
    pass

@dataclass(frozen=True)
class WarpRange:
    start: int
    end: int
    layout: int


def validate_rom_site(rom: bytes):
    if len(rom) != 0x40000:
        raise WarpLogicError('Expected a headerless 256 KiB ROM')
    for offset, signature in _SIGNATURES:
        if rom[offset:offset+len(signature)] != signature:
            raise WarpLogicError(
                f'Warp-selection code no longer matches the supported routine at ROM ${offset:05X}; '
                'refusing to rewrite an unknown or modified routine')


def read_warp_settings(rom: bytes) -> tuple[tuple[int,...],int]:
    validate_rom_site(rom)
    count=rom[COUNT_IMMEDIATE_OFFSET]
    if not 1<=count<=MAX_THRESHOLDS:
        raise WarpLogicError(f'Unsupported void threshold count: {count}')
    thresholds=tuple(rom[THRESHOLD_OFFSET:THRESHOLD_OFFSET+count])
    return thresholds,rom[BASE_IMMEDIATE_OFFSET]


def destination(level: int, thresholds, base: int) -> int:
    """Simulate the actual loop, which exits at its FIRST failed comparison."""
    if not 0<=level<LEVEL_COUNT:
        raise WarpLogicError(f'Invalid level index ${level:02X}')
    count=0
    for threshold in thresholds:
        if level<threshold:
            break
        count+=1
    return (base+count)&0xFF


def level_ranges(thresholds,base) -> tuple[WarpRange,...]:
    destinations=[destination(level,thresholds,base) for level in range(LEVEL_COUNT)]
    out=[]
    start=0
    for i in range(1,LEVEL_COUNT+1):
        if i==LEVEL_COUNT or destinations[i]!=destinations[start]:
            out.append(WarpRange(start,i-1,destinations[start]))
            start=i
    return tuple(out)


def validate_settings(thresholds,base,*,strict_targets=False,allow_undefined=False):
    thresholds=tuple(int(t) for t in thresholds)
    if not 1<=len(thresholds)<=MAX_THRESHOLDS:
        raise WarpLogicError(f'Between 1 and {MAX_THRESHOLDS} thresholds must be supplied')
    if any(not 1<=value<=0xFF for value in thresholds):
        raise WarpLogicError('Each threshold must be a nonzero byte ($01–$FF)')
    if any(a>b for a,b in zip(thresholds,thresholds[1:])):
        raise WarpLogicError('Thresholds must be in ascending order (equal values are allowed)')
    if not 0<=int(base)<=0xFF:
        raise WarpLogicError('Warp index offset must be a byte ($00–$FF)')
    # Both normal stages and warp layouts are valid; indices above $1C are not.
    computed=[(level,destination(level,thresholds,int(base)))
              for level in range(LEVEL_COUNT)]
    bad=[(level,target) for level,target in computed if target>WARP_LAST]
    if bad and not allow_undefined:
        level,target=bad[0]
        raise WarpLogicError(
            f'Level index ${level:02X} would enter undefined level ${target:02X}; '
            'valid destination indices are $00–$1C (ordinary stages and warp layouts).')
    if strict_targets:
        bad=[(level,target) for level,target in computed if target<WARP_FIRST]
        if bad:
            level,target=bad[0]
            raise WarpLogicError(f'Level index ${level:02X} would enter ordinary stage '
                                 f'${target:02X}, outside warp layouts ($15–$1C).')
    return thresholds,int(base)


def undefined_destinations(thresholds,base):
    """Source and destination indices that lack original level descriptors."""
    return tuple((source,destination(source,thresholds,base))
                 for source in range(LEVEL_COUNT)
                 if destination(source,thresholds,base)>WARP_LAST)


def destination_name(index: int) -> str:
    """Human-readable name for any defined stage, normal OR warp layout."""
    if 0 <= index < NORMAL_LEVELS:
        return f'Level {index//3+1}-{index%3+1}'
    if WARP_FIRST <= index <= WARP_LAST:
        return f'Warp {index-WARP_FIRST+1}'
    return 'Undefined level'


def destination_label(index: int) -> str:
    return f'{destination_name(index)} (${index:02X})'


def format_ranges(thresholds,base,names) -> tuple[str,...]:
    return tuple(f'{names[r.start]}{(" – " + names[r.end]) if r.end != r.start else ""}'
                 f'   →   {destination_label(r.layout)}'
                 for r in level_ranges(thresholds,base))


def format_ranges_aligned(thresholds,base,names) -> tuple[str,...]:
    """Monospaced destination preview with a consistent arrow column."""
    ranges=level_ranges(thresholds,base)
    sources=[names[r.start]+(' – '+names[r.end] if r.end!=r.start else '')
             for r in ranges]
    width=max(map(len,sources),default=0)
    return tuple(f'{source:<{width}}   →   {destination_label(r.layout)}'
                 for source,r in zip(sources,ranges))

CODE_START = 0x2CA5B
CODE_END = 0x2CA6E
ORIGINAL_CODE = bytes.fromhex('3A20C0 010007 217B8A BE 3804 0C 23 10F9 3E15 81')
DIRECT_CODE = bytes.fromhex('3A20C0 4F 0600 217B8A 09 7E').ljust(CODE_END-CODE_START,b'\0')


def mapping_mode(rom):
    if len(rom)==0x40000 and rom[CODE_START:CODE_END]==DIRECT_CODE:
        if rom[CODE_END:THRESHOLD_OFFSET]!=bytes.fromhex('3220C0 3E0C 320EC0 AF 32DAC1 C9'):
            raise WarpLogicError('Unknown void transition routine')
        return 'direct'
    read_warp_settings(rom)
    return 'threshold'


def read_destinations(rom):
    if mapping_mode(rom)=='direct':
        return tuple(rom[THRESHOLD_OFFSET:THRESHOLD_OFFSET+LEVEL_COUNT])
    thresholds,base=read_warp_settings(rom)
    return tuple(destination(i,thresholds,base) for i in range(LEVEL_COUNT))
