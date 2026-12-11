"""Psycho Fox hierarchy decoder for all 21 stages and eight warp layouts.

Static tile graphics, palettes and terrain are all extracted from the ROM.
Physical ROM file offsets and banked Z80 CPU addresses are kept separate.
This decoder reads an in-memory ROM copy; editing/export is in editor_core.

IMPORTANT: the layout matching the validated World 1 atlas is:
  screen 256x224 -> LEFT/RIGHT halfscreens 128x224 ->
  TOP/BOTTOM quarters 128x112 -> eight 16x112 strips ->
  seven 16x16 metatiles per strip -> four 8x8 VDP tile entries.
"""
from __future__ import annotations
from dataclasses import dataclass
from cache_utils import instance_lru_cache
from collections import Counter
from pathlib import Path
import colorsys

from PIL import Image, ImageDraw
from rom_assets import rebuild

BANK_SIZE = 0x4000
SCREEN_W, SCREEN_H = 256, 224
DESCRIPTORS = 0x50D8
BANK_TABLES = {
    5: (0x8186, 0x832C, 0x852C, 0x8D24, 0x9416),
    6: (0x8243, 0x8443, 0x8643, 0x8E3B, 0x9534),
    7: (0x822E, 0x8426, 0x8624, 0x8E14, 0x950D),
}
WORLD_BANK = {1:5, 2:5, 3:6, 4:6, 5:7, 6:6, 7:7}
LEVELS = [(f'{w}-{n}', (w-1)*3+n-1) for w in range(1, 8) for n in range(1,4)] + [(f'Warp {w} [$%02X]' % (0x14+w), 0x14+w) for w in range(1,9)]
LAYER_NAMES = ('Level', 'Section', 'Screen', 'Halfscreen', 'Quarterscreen',
               'Strip', 'Metatile', 'VDP tile')
BANDS = ('Top', 'Middle', 'Bottom')
TILE_CORNERS = ('TL', 'TR', 'BL', 'BR')


def hx(value, width=2):
    return f'${value:0{width}X}'


def raw_le(value):
    """Two hex bytes in the same order as Gearsystem's RAM viewer."""
    return value.to_bytes(2, 'little').hex(' ').upper()


def id_color(value, depth):
    value = int(value)
    hue = (value * .61803398875 + depth * .087) % 1.0
    r, g, b = colorsys.hsv_to_rgb(hue, .48, .83)
    return (round(r * 255), round(g * 255), round(b * 255))


@dataclass(frozen=True)
class Descriptor:
    label: str
    level: int
    pointer: int
    sections: int
    extra: int

    @property
    def records(self):
        # Physical storage includes an ordinary end section and a spare/guard.
        return self.sections + 2

    @property
    def end_section(self):
        """First record past the stated section count: real END scenery."""
        return self.sections

    @property
    def guard_start(self):
        """Only the final stored record is classified as spare/guard."""
        return self.sections + 1


@dataclass(frozen=True)
class ScreenData:
    sid: int
    halves: tuple
    quarters: tuple  # [left/right][top/bottom]
    strips: tuple    # [left/right][top/bottom][0..7]
    meta: tuple      # [14 rows][16 cols]
    words: tuple     # [28 rows][32 cols]


class PsychoFox:
    def __init__(self, rom_path: Path | None = None, level_index=0, *, rom_bytes: bytes | None = None):
        self.rom_path = Path(rom_path) if rom_path is not None else None
        if rom_bytes is None and rom_path is None:
            raise ValueError("Pass a ROM filename or in-memory ROM data")
        self.rom = bytes(rom_bytes) if rom_bytes is not None else self.rom_path.read_bytes()
        if len(self.rom) != 0x40000:
            raise ValueError(f'Expected the headerless 256 KiB Psycho Fox ROM; got {len(self.rom)} bytes')
        self.descriptors = [self.descriptor(label, index) for label,index in LEVELS]
        self.set_level(level_index)

    def set_level(self, level_index):
        if not 0 <= level_index < len(self.descriptors):
            raise ValueError(f'Bad level index: {level_index}')
        self.current_level = level_index
        self.world = ('warp' if level_index >= 0x15 else level_index//3+1)
        self.bank = 7 if self.world == 'warp' else WORLD_BANK[self.world]
        (self.screen_table, self.half_table, self.quarter_table,
         self.strip_table, self.metatile_table) = BANK_TABLES[self.bank]
        self.vram, cram = rebuild(self.rom, self.world)
        self.palette = [((c & 3) * 85, ((c >> 2) & 3) * 85, ((c >> 4) & 3) * 85)
                        for c in cram]
        # Every cached item below is bank/VRAM/palette-specific. Invalidating on
        # selection avoids accidentally interpreting the same ID in another bank.
        for cached in (self.screen, self.pattern, self.render_screen,
                       self.render_level, self.render_id_level,
                       self.occurrence_counts):
            cached.cache_clear()
        self.read_bank(self.descriptors[level_index].pointer,
                       self.descriptors[level_index].records * 3)

    def physical(self, address):
        if not (0x8000 <= address < 0xC000):
            raise ValueError(f'Address {hx(address, 4)} not in banked CPU window')
        return self.bank * BANK_SIZE + address - 0x8000

    def read_bank(self, address, count=1):
        if address < 0x8000 or address + count > 0xC000:
            raise ValueError(f'Bank {self.bank}: read ${address:04X} + {count} exceeds $8000-$BFFF')
        pos = self.physical(address)
        return self.rom[pos:pos+count]

    def descriptor(self, label, index):
        entry = self.rom[DESCRIPTORS+4*index:DESCRIPTORS+4*index+4]
        return Descriptor(label, index, int.from_bytes(entry[:2], 'little'), entry[2], entry[3])

    def section(self, desc, section):
        if not 0 <= section < desc.records:
            raise IndexError(section)
        return tuple(self.read_bank(desc.pointer + section*3, 3))

    @instance_lru_cache(maxsize=256)
    def screen(self, sid):
        halves = tuple(self.read_bank(self.screen_table + 2*sid, 2))
        quarters = tuple(tuple(self.read_bank(self.half_table + 2*half, 2)) for half in halves)
        strips = tuple(tuple(tuple(self.read_bank(self.quarter_table + 8*qid, 8))
                                   for qid in half) for half in quarters)
        meta = [[None] * 16 for _ in range(14)]
        for side in range(2):
            for vertical in range(2):
                for strip in range(8):
                    strip_id = strips[side][vertical][strip]
                    metatiles = self.read_bank(self.strip_table+strip_id*7, 7)
                    for row, metatile in enumerate(metatiles):
                        meta[vertical*7+row][side*8+strip] = metatile
        words = [[0]*32 for _ in range(28)]
        for y, row in enumerate(meta):
            for x, metatile in enumerate(row):
                b = self.read_bank(self.metatile_table + metatile*8, 8)
                values = [int.from_bytes(b[i:i+2], 'little') for i in (0,2,4,6)]
                words[y*2][x*2:x*2+2] = values[:2]
                words[y*2+1][x*2:x*2+2] = values[2:]
        return ScreenData(sid, halves, quarters, strips,
                          tuple(map(tuple, meta)), tuple(map(tuple, words)))

    def get_screen(self, desc, section, band):
        sid = self.section(desc, section)[band]
        return self.screen(sid)

    def bounds(self, desc, path):
        """Global pixel rectangle of the placement path (section, band, ...)."""
        x, y, w, h = 0, 0, desc.records*256, 672
        if len(path) >= 1:
            x, w = path[0]*256, 256
        if len(path) >= 2:
            y, h = path[1]*224, 224
        if len(path) >= 3:
            x, w = x + path[2]*128, 128
        if len(path) >= 4:
            y, h = y + path[3]*112, 112
        if len(path) >= 5:
            x, w = x + path[4]*16, 16
        if len(path) >= 6:
            y, h = y + path[5]*16, 16
        if len(path) >= 7:
            x, y, w, h = x + (path[6]%2)*8, y + (path[6]//2)*8, 8, 8
        return x, y, w, h

    def path_at(self, desc, x, y, depth):
        x, y = int(x), int(y)
        x = max(0, min(desc.records*256 - 1, x))
        y = max(0, min(672-1, y))
        parts = (x//256, y//224, (x%256)//128, (y%224)//112,
                 (x%128)//16, (y%112)//16,
                 ((y%16)//8)*2 + (x%16)//8)
        return parts[:depth]

    def resolve(self, desc, path):
        """Return information for a concrete *placement* at one hierarchy depth."""
        if not path:
            addr = DESCRIPTORS + 4*desc.level
            return {'kind':'Level','id':desc.level,'cpu':addr,'physical':addr,
                    'raw':self.rom[addr:addr+4],'next':desc.pointer,
                    'info':f'{desc.sections} ordinary scrolling sections + 1 END section + 1 spare/guard section; 3 screen IDs per section'}
        s = path[0]
        source = desc.pointer + s*3
        if len(path) == 1:
            return {'kind':'Section','id':s,'cpu':source,'physical':self.physical(source),
                    'raw':self.read_bank(source,3),'next':None,
                    'info':f'Three screen IDs in top/middle/bottom order; '
                           f'{"SPARE / GUARD (look-ahead)" if s >= desc.guard_start else "REAL END SECTION" if s == desc.end_section else "ordinary scrolling section"}'}
        band = path[1]
        sid = self.section(desc,s)[band]
        screen = self.screen(sid)
        if len(path) == 2:
            cpu = source + band; nxt = self.screen_table + 2*sid
            info = f'Screen definition: 2 halfscreen IDs ({"left, right"}).'
            nodeid=sid
        else:
            hi = path[2]
            half = screen.halves[hi]
            if len(path) == 3:
                cpu = self.screen_table + 2*sid + hi
                nxt = self.half_table + half*2
                nodeid=half
                info = 'Halfscreen definition: 2 quarter IDs (top, bottom).'
            else:
                q = path[3]
                quarter = screen.quarters[hi][q]
                if len(path) == 4:
                    cpu = self.half_table + 2*half+q
                    nxt=self.quarter_table+quarter*8
                    nodeid=quarter
                    info='Quarter definition: 8 strip IDs (left to right).'
                else:
                    st = path[4]
                    strip = screen.strips[hi][q][st]
                    if len(path) == 5:
                        cpu = self.quarter_table+quarter*8+st
                        nxt=self.strip_table+strip*7
                        nodeid=strip
                        info='Strip definition: 7 metatile IDs (top to bottom).'
                    else:
                        my = path[5]
                        metatile = screen.meta[q*7+my][hi*8+st]
                        if len(path) == 6:
                            cpu = self.strip_table + strip*7+my
                            nxt=self.metatile_table+metatile*8
                            nodeid=metatile
                            info='Metatile definition: four 16-bit VDP words (TL, TR, BL, BR).'
                        else:
                            corner = path[6]
                            cpu = self.metatile_table+metatile*8+corner*2
                            nxt=None
                            nodeid=screen.words[(q*7+my)*2+(corner//2)][(hi*8+st)*2+(corner%2)]
                            tileid = nodeid & 0x1FF
                            info=(f'VDP word {hx(nodeid,4)}: tile #{tileid} / {hx(tileid,3)}; '
                                  f'palette {1 if nodeid & 0x800 else 0}; '
                                  f'flip H={bool(nodeid&0x200)}, V={bool(nodeid&0x400)}; '
                                  f'priority={bool(nodeid&0x1000)}. Pattern at VRAM ${tileid*32:04X}.')
        if len(path)==7:
            size=2
            raw=self.read_bank(cpu,2)
        else:
            size=1
            raw=self.read_bank(cpu,1)
        return {'kind':LAYER_NAMES[len(path)],'id':nodeid,'cpu':cpu,
                'physical':self.physical(cpu),'raw':raw,'next':nxt,'info':info}

    def definition(self, path, node):
        if node['next'] is None:
            return None
        count = {0:0,2:2,3:2,4:8,5:7,6:8}.get(len(path), 0)
        if count:
            return self.read_bank(node['next'], count)
        return None

    def node_label(self, desc, path):
        if not path:
            return f'LEVEL {desc.label} · ${desc.pointer:04X}'
        node = self.resolve(desc,path)
        if len(path)==1:
            extra = (' [guard]' if path[0] >= desc.guard_start else
                     ' [END]' if path[0] == desc.end_section else '')
            return f'Section {path[0]:02d}{extra} · x={path[0]*256}'
        prefixes = [None,None,BANDS[path[1]], ('Left','Right')[path[2]] if len(path)>=3 else '',
                    ('Upper','Lower')[path[3]] if len(path)>=4 else '',
                    f'Strip {path[4]}' if len(path)>=5 else '',
                    f'Row {path[5]}' if len(path)>=6 else '',
                    TILE_CORNERS[path[6]] if len(path)>=7 else '']
        name = prefixes[len(path)]
        if len(path) == 7:
            return f'{name} · tile ${node["id"]&0x1FF:03X} (word ${node["id"]:04X})'
        return f'{name} · {node["kind"]} {hx(node["id"])}'

    def children(self, desc, path):
        level = len(path)
        counts = (desc.records, 3, 2, 2, 8, 7, 4)
        if level >= 7:
            return []
        return [path + (n,) for n in range(counts[level])]

    def cells(self, desc, s, band, depth):
        """Yield (local x,y,w,h,value,path) for each tile at a chosen layer."""
        screen = self.get_screen(desc, s, band)
        if depth <= 1:
            yield 0,0,256,224,s,(s,)
        elif depth == 2:
            yield 0,0,256,224,screen.sid,(s,band)
        elif depth == 3:
            for hi in range(2):
                yield hi*128,0,128,224,screen.halves[hi],(s,band,hi)
        elif depth == 4:
            for hi in range(2):
                for q in range(2):
                    yield hi*128,q*112,128,112,screen.quarters[hi][q],(s,band,hi,q)
        elif depth == 5:
            for hi in range(2):
                for q in range(2):
                    for st in range(8):
                        yield hi*128+st*16,q*112,16,112,screen.strips[hi][q][st],(s,band,hi,q,st)
        elif depth == 6:
            for y in range(14):
                for x in range(16):
                    yield x*16,y*16,16,16,screen.meta[y][x], (s,band,x//8,y//7,x%8,y%7)
        elif depth == 7:
            for y in range(28):
                for x in range(32):
                    word = screen.words[y][x]
                    yield x*8,y*8,8,8,word & 0x1FF,(s,band,x//16,y//14,(x//2)%8,(y//2)%7,(y%2)*2+x%2)

    @instance_lru_cache(maxsize=2048)
    def pattern(self, vdp_word):
        index = vdp_word & 0x1FF
        if index*32+32 > len(self.vram):
            raise ValueError('Tile pattern outside VRAM')
        base = index*32
        pbase = 16 if vdp_word & 0x800 else 0
        pixels=bytearray()
        for y in range(8):
            srcy=7-y if vdp_word & 0x400 else y
            for x in range(8):
                srcx=7-x if vdp_word & 0x200 else x
                mask=1 << (7-srcx)
                colour=0
                for plane in range(4):
                    colour |= (1 if self.vram[base+srcy*4+plane] & mask else 0)<<plane
                pixels.extend(self.palette[pbase+colour])
        return Image.frombytes('RGB',(8,8),bytes(pixels))

    @instance_lru_cache(maxsize=256)
    def render_screen(self,sid):
        screen=self.screen(sid)
        out=Image.new('RGB',(256,224))
        for y,row in enumerate(screen.words):
            for x,word in enumerate(row):
                out.paste(self.pattern(word), (x*8,y*8))
        return out

    @instance_lru_cache(maxsize=3)
    def render_level(self, level_index):
        desc=self.descriptors[level_index]
        out=Image.new('RGB', (desc.records*256,672))
        for section in range(desc.records):
            for band,sid in enumerate(self.section(desc,section)):
                out.paste(self.render_screen(sid),(section*256,band*224))
        return out

    @instance_lru_cache(maxsize=12)
    def render_id_level(self, level_index, depth):
        desc=self.descriptors[level_index]
        out=Image.new('RGB',(desc.records*256,672), '#101b26')
        draw=ImageDraw.Draw(out)
        for s in range(desc.records):
            for b in range(3):
                xoff,yoff=s*256,b*224
                for x,y,w,h,value,_ in self.cells(desc,s,b,depth):
                    color=id_color(value, depth)
                    draw.rectangle((x+xoff,y+yoff,x+xoff+w-1,y+yoff+h-1),fill=color)
        return out

    @instance_lru_cache(maxsize=24)
    def occurrence_counts(self, level_index, depth):
        """Number of placements referencing each ID at this layer (incl. guards)."""
        desc=self.descriptors[level_index]
        counter=Counter()
        for section in range(desc.records):
            for band in range(3):
                for _x,_y,_w,_h,value,_path in self.cells(desc,section,band,depth):
                    counter[value]+=1
        return counter

    def node_details(self,desc,path):
        node=self.resolve(desc,path)
        x,y,w,h=self.bounds(desc,path)
        lines=[f'{node["kind"].upper()}  •  {desc.label}',
               f'Location: X {x}–{x+w-1}, atlas Y {y}–{y+h-1}',
               f'X start: numeric {hx(x,4)} ; RAM-style bytes {raw_le(x)}',
               f'Size: {w} × {h} pixels',
               '', f'CPU address: {hx(node["cpu"],4)}'
                     + (f' (bank {self.bank} mapped at $8000)' if node['cpu']>=0x8000 else ' (fixed ROM)'),
               f'ROM file offset: {hx(node["physical"],5)}',
               f'Bytes at this reference: {node["raw"].hex(" ").upper()}',
               f'Identifier/word: {hx(node["id"], 4 if len(path)==7 else 2)}']
        if len(path) >= 2:
            key = node['id'] & 0x1FF if len(path) == 7 else node['id']
            times = self.occurrence_counts(desc.level,len(path))[key]
            lines.append(f'Reused at this layer: {times} placements in {desc.label} (incl. guards)')
        if node['next'] is not None:
            lines.append(f'Next definition: CPU {hx(node["next"],4)}')
            data=self.definition(path,node)
            if data:
                lines.append(f'Definition bytes: {data.hex(" ").upper()}')
        lines.extend(['',node['info']])
        if len(path)>=2:
            breadcrumbs=[]
            for d in range(2,len(path)+1):
                n=self.resolve(desc,path[:d])
                breadcrumbs.append(f'{n["kind"]}: {hx(n["id"],4 if d==7 else 2)}')
            lines+=['', 'CHAIN OF REFERENCES', *breadcrumbs]
        return '\n'.join(lines)
