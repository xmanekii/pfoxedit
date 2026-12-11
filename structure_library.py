"""Bank-local terrain-definition catalog, reference accounting and ROM renderer.

Reads the current edited ROM snapshot; definition writes belong to editor_core.
Distinct IDs remain distinct even if their definition bytes happen to match.
Counts include all stored stage records: ordinary sections, END and spare.
All reference counts follow the *expanded* hierarchy, rather than counting
mentions only in the definition tables.
"""
from __future__ import annotations
from collections import Counter, defaultdict
from collections import OrderedDict
from pathlib import Path
from PIL import Image, ImageDraw

from structure import BANK_TABLES, WORLD_BANK, LEVELS, PsychoFox

LAYERS = ('Screen', 'Halfscreen', 'Quarterscreen', 'Strip', 'Metatile', 'VDP tile')
BANK_WORLDS = {5: ('1', '2'), 6: ('3', '4', '6'), 7: ('5', '7', 'warp')}
BANK_NAMES = {
    5: 'Bank 05  ·  Worlds 1–2',
    6: 'Bank 06  ·  Worlds 3, 4, 6',
    7: 'Bank 07  ·  Worlds 5, 7 + warps',
}
BYTES_PER_RECORD = (2,2,8,7,8,0)


def bank_for_level(index):
    if index >= 0x15:
        return 7
    return WORLD_BANK[index//3+1]


class LibraryIndex:
    """Read ID-addressable definitions and count every occurrence in layouts."""
    def __init__(self, rom: bytes):
        if len(rom) != 0x40000:
            raise ValueError('Expected a 256 KiB Psycho Fox ROM')
        self.rom=rom
        self._tables={}
        self._defs={}
        self._counts={}
        self._per_level={}
        self._level_screens={}
        for bank in BANK_WORLDS:
            tables=BANK_TABLES[bank]
            # Layouts of contiguous tables limit the valid ID space.
            capacities=(
                (tables[1]-tables[0])//2,
                (tables[2]-tables[1])//2,
                (tables[3]-tables[2])//8,
                (tables[4]-tables[3])//7,
                256, 448,
            )
            self._tables[bank]=tables
            perkind={}
            for depth,kind in enumerate(LAYERS):
                if depth==5:
                    perkind[kind]=[tuple() for _ in range(capacities[depth])]
                    continue
                entries=[]
                for ident in range(capacities[depth]):
                    at=tables[depth]+ident*BYTES_PER_RECORD[depth]
                    off=bank*0x4000+at-0x8000
                    data=rom[off:off+BYTES_PER_RECORD[depth]]
                    if depth==4:
                        # Four VDP words; preserve per-word attributes separately.
                        children=tuple(int.from_bytes(data[k:k+2],'little')&0x1FF
                                       for k in range(0,8,2))
                    else:
                        children=tuple(data)
                    entries.append(children)
                perkind[kind]=entries
            self._defs[bank]=perkind
            self._counts[bank]={kind:Counter() for kind in LAYERS}
            self._per_level[bank]={kind:defaultdict(Counter) for kind in LAYERS}

        for name,level in LEVELS:
            desc_off=0x50D8+4*level
            p=int.from_bytes(rom[desc_off:desc_off+2],'little')
            length=rom[desc_off+2]
            bank=bank_for_level(level)
            off=bank*0x4000+p-0x8000
            sections=tuple(tuple(rom[off+3*i:off+3*i+3])
                           for i in range(length+2))
            self._level_screens[level]=sections
            frequencies=Counter(sid for section in sections for sid in section)
            weighted=frequencies
            for depth,kind in enumerate(LAYERS):
                self._counts[bank][kind].update(weighted)
                for ident,count in weighted.items():
                    self._per_level[bank][kind][ident][level]+=count
                if depth==5:
                    break
                nxt=Counter()
                for ident,count in weighted.items():
                    try:
                        next_ids=self._defs[bank][kind][ident]
                    except IndexError as exc:
                        raise ValueError(f'Bad {kind} ${ident:02X} in bank {bank}') from exc
                    for child in next_ids:
                        nxt[child]+=count
                weighted=nxt

    def with_updated_screen_layout(self,rom):
        """Copy the index and update only references changed in stage layouts.

        A screen-placement byte can be shared by more than one stage: detect
        all aliases through their ROM pointers instead of assuming a unique
        level. Immutable table definitions are shared; counts and affected
        level layouts are copied. Previously returned indexes never change.
        """
        if len(rom)!=0x40000:
            raise ValueError('Expected a 256 KiB ROM')
        changes=[]
        for level,sections in self._level_screens.items():
            bank=bank_for_level(level)
            desc=0x50D8+4*level
            pointer=int.from_bytes(rom[desc:desc+2],'little')
            base=bank*0x4000+pointer-0x8000
            for section,bands in enumerate(sections):
                for band,old_id in enumerate(bands):
                    new_id=rom[base+section*3+band]
                    if old_id!=new_id:
                        if not 0<=new_id<self.capacity(bank,'Screen'):
                            raise ValueError('Screen ID exceeds bank capacity')
                        changes.append((bank,level,section,band,old_id,new_id))
        if not changes:return self

        new=object.__new__(LibraryIndex)
        new.rom=rom
        new._tables=self._tables
        new._defs=self._defs
        new._level_screens=dict(self._level_screens)
        new._counts=dict(self._counts)
        new._per_level=dict(self._per_level)
        for bank in {change[0] for change in changes}:
            new._counts[bank]={kind:self._counts[bank][kind].copy() for kind in LAYERS}
            new._per_level[bank]={kind:defaultdict(Counter,self._per_level[bank][kind])
                                  for kind in LAYERS}
        for bank,level,section,band,old_id,new_id in changes:
            sections=list(new._level_screens[level])
            band_screens=list(sections[section])
            band_screens[band]=new_id
            sections[section]=tuple(band_screens)
            new._level_screens[level]=tuple(sections)
            old_weight=Counter((old_id,))
            new_weight=Counter((new_id,))
            for depth,kind in enumerate(LAYERS):
                delta=Counter(new_weight)
                delta.subtract(old_weight)
                bank_counts=new._counts[bank][kind]
                by_id=new._per_level[bank][kind]
                for ident,change in delta.items():
                    if change==0:continue
                    count=bank_counts[ident]+change
                    if count<0:raise AssertionError('Negative structure reference count')
                    if count:bank_counts[ident]=count
                    else:bank_counts.pop(ident,None)
                    per_stage=Counter(by_id.get(ident,{}))
                    new_count=per_stage[level]+change
                    if new_count<0:raise AssertionError('Negative stage reference count')
                    if new_count:per_stage[level]=new_count
                    else:per_stage.pop(level,None)
                    if per_stage:by_id[ident]=per_stage
                    else:by_id.pop(ident,None)
                if depth==len(LAYERS)-1:break
                defs=self._defs[bank][kind]
                next_old=Counter()
                next_new=Counter()
                for ident,count in old_weight.items():
                    for child in defs[ident]:next_old[child]+=count
                for ident,count in new_weight.items():
                    for child in defs[ident]:next_new[child]+=count
                old_weight,new_weight=next_old,next_new
        return new

    def with_updated_structure_definition(self, rom, bank, kind, ident):
        """Incrementally account for one changed shared definition.

        An edit to a definition cannot change its own number of occurrences,
        nor the counts of its ancestors. Only its children's *expanded*
        occurrences can change. Apply that difference once per occurrence of
        the parent, separately for each level, rather than rescanning every
        layout in all three terrain banks.

        A new immutable index is returned; historical indexes remain valid.
        """
        if len(rom)!=0x40000:
            raise ValueError('Expected a 256 KiB ROM')
        if bank not in BANK_WORLDS or kind not in LAYERS[:-1]:
            raise ValueError('Invalid terrain definition')
        depth=LAYERS.index(kind)
        if not 0<=ident<self.capacity(bank,kind):
            raise IndexError(ident)
        raw_offset=bank*0x4000+self._tables[bank][depth]-0x8000+ident*BYTES_PER_RECORD[depth]
        raw=rom[raw_offset:raw_offset+BYTES_PER_RECORD[depth]]
        if depth==4:
            children=tuple(int.from_bytes(raw[i:i+2],'little')&0x1FF
                           for i in range(0,8,2))
        else:
            children=tuple(raw)
        before=self._defs[bank][kind][ident]
        if before==children:
            # A word could differ only in its display attribute bits. Its
            # expanded reference counts are unchanged, but raw ROM matters.
            if self.rom==rom:return self
            new=object.__new__(LibraryIndex)
            new.__dict__=dict(self.__dict__)
            new.rom=rom
            return new

        new=object.__new__(LibraryIndex)
        new.rom=rom
        new._tables=self._tables
        new._level_screens=self._level_screens
        new._defs=dict(self._defs)
        new._defs[bank]=dict(self._defs[bank])
        new._defs[bank][kind]=list(self._defs[bank][kind])
        new._defs[bank][kind][ident]=children
        new._counts=dict(self._counts)
        new._counts[bank]={k:self._counts[bank][k].copy() for k in LAYERS}
        new._per_level=dict(self._per_level)
        new._per_level[bank]={k:defaultdict(Counter,self._per_level[bank][k])
                              for k in LAYERS}
        old_weight=Counter(before)
        new_weight=Counter(children)
        parent_usages=self._per_level[bank][kind].get(ident,{})
        for child_depth in range(depth+1,len(LAYERS)):
            child_kind=LAYERS[child_depth]
            delta=Counter(new_weight)
            delta.subtract(old_weight)
            for child_id,change in delta.items():
                if not change:continue
                count_change=change*sum(parent_usages.values())
                counts=new._counts[bank][child_kind]
                next_count=counts[child_id]+count_change
                if next_count<0:
                    raise AssertionError('Negative expanded reference count')
                if next_count:counts[child_id]=next_count
                else:counts.pop(child_id,None)
                per_stage=Counter(new._per_level[bank][child_kind].get(child_id,{}))
                for level,uses in parent_usages.items():
                    level_count=per_stage[level]+uses*change
                    if level_count<0:
                        raise AssertionError('Negative per-level reference count')
                    if level_count:per_stage[level]=level_count
                    else:per_stage.pop(level,None)
                if per_stage:new._per_level[bank][child_kind][child_id]=per_stage
                else:new._per_level[bank][child_kind].pop(child_id,None)
            if child_depth==len(LAYERS)-1:break
            old_next=Counter()
            new_next=Counter()
            for child_id,count in old_weight.items():
                for descendant in self._defs[bank][child_kind][child_id]:
                    old_next[descendant]+=count
            for child_id,count in new_weight.items():
                for descendant in self._defs[bank][child_kind][child_id]:
                    new_next[descendant]+=count
            old_weight,new_weight=old_next,new_next
        return new

    def capacity(self,bank,kind):
        return len(self._defs[bank][kind])

    def children(self,bank,kind,ident):
        return self._defs[bank][kind][ident]

    def raw(self,bank,kind,ident):
        depth=LAYERS.index(kind)
        if depth==5:
            return None
        p=self._tables[bank][depth]+ident*BYTES_PER_RECORD[depth]
        off=bank*0x4000+p-0x8000
        return self.rom[off:off+BYTES_PER_RECORD[depth]]

    def cpu(self,bank,kind,ident):
        depth=LAYERS.index(kind)
        if depth==5:
            return None
        return self._tables[bank][depth]+ident*BYTES_PER_RECORD[depth]

    def count(self,bank,kind,ident):
        return self._counts[bank][kind][ident]

    def usages(self,bank,kind,ident):
        """A dict of level-index -> number of actual terrain placements."""
        return dict(self._per_level[bank][kind].get(ident,{}))

    def ids(self,bank,kind):
        return range(self.capacity(bank,kind))


def child_boxes(kind):
    """Immediate subdivision rectangles in original pixel coordinates."""
    if kind=='Screen':
        return [(0,0,128,224),(128,0,128,224)]
    if kind=='Halfscreen':
        return [(0,0,128,112),(0,112,128,112)]
    if kind=='Quarterscreen':
        return [(i*16,0,16,112) for i in range(8)]
    if kind=='Strip':
        return [(0,i*16,16,16) for i in range(7)]
    if kind=='Metatile':
        return [((i%2)*8,(i//2)*8,8,8) for i in range(4)]
    return []


class LibraryRenderer:
    """Reconstruct ROM artwork with a bounded, dependency-aware image cache.

    Definition edits invalidate the changed ID and every ancestor that uses it.
    Layout-only edits retain the rendered pixels. The cache has a byte budget,
    rather than a count of entries with wildly different image dimensions.
    """
    def __init__(self,rom_path:Path | None,index:LibraryIndex,*,rom_bytes:bytes|None=None):
        self.path=Path(rom_path) if rom_path is not None else None
        self.rom_bytes=bytes(rom_bytes) if rom_bytes is not None else None
        self.index=index
        self.models={}
        self._images=OrderedDict()
        self._image_bytes=0
        self.image_cache_limit=64*1024*1024
        self._versions={}

    def image_version(self,bank,kind,ident):
        """Change counter for an individual definition's rendered pixels."""
        return self._versions.get((bank,kind,ident),0)

    def update_index(self,new_index,*,definitions_changed=True):
        """Carry unchanged artwork across revisions; invalidate dependants.

        The UI edits only bank-local definitions or level/object placement
        records. A new ROM load always constructs a separate renderer.
        """
        old=self.index
        if not definitions_changed:
            self.index=new_index
            return
        affected=set()
        for bank in BANK_WORLDS:
            changed=set()
            for depth,kind in enumerate(LAYERS[:-1]):
                old_defs=old._defs[bank][kind]
                new_defs=new_index._defs[bank][kind]
                for ident,(before,after) in enumerate(zip(old_defs,new_defs)):
                    if before!=after or (kind=='Metatile'
                                          and old.raw(bank,kind,ident)
                                          !=new_index.raw(bank,kind,ident)):
                        # Metatiles store 9-bit tile IDs plus VDP display
                        # attributes. A flip/palette/priority change can
                        # alter the rendered image without changing the ID.
                        changed.add((bank,depth,ident))
            # Propagate bottom-up. A screen using a modified child is invalid,
            # but an unrelated screen/tilesheet retains the exact same pixels.
            for depth in range(len(LAYERS)-2,-1,-1):
                child_ids={ident for b,d,ident in changed if b==bank and d==depth+1}
                if not child_ids:continue
                for ident,children in enumerate(new_index._defs[bank][LAYERS[depth]]):
                    if any(child in child_ids for child in children):
                        changed.add((bank,depth,ident))
            affected.update((b,LAYERS[d],i) for b,d,i in changed)
        self.index=new_index
        if not affected:
            return
        for key in affected:
            self._versions[key]=self._versions.get(key,0)+1
        for key in list(self._images):
            if key[:3] in affected:
                image=self._images.pop(key)
                self._image_bytes-=image.width*image.height*3
        # Existing model() instances are used for tile graphics only; no
        # structure artwork is read from their stale hierarchy after edits.

    def model(self,world_key):
        key=str(world_key)
        if key not in self.models:
            if key=='warp':
                level=0x15
            else:
                level=(int(key)-1)*3
            self.models[key]=PsychoFox(self.path,level,rom_bytes=self.rom_bytes)
        return self.models[key]

    def render(self,bank,kind,ident,tilesheet):
        """Pillow RGB image at native resolution, with bounded reuse."""
        key=(bank,kind,ident,str(tilesheet))
        cached=self._images.get(key)
        if cached is not None:
            self._images.move_to_end(key)
            return cached
        image=self._render_uncached(bank,kind,ident,str(tilesheet))
        size=image.width*image.height*3
        if size<=self.image_cache_limit:
            previous=self._images.pop(key,None)
            if previous is not None:
                self._image_bytes-=previous.width*previous.height*3
            self._images[key]=image
            self._image_bytes+=size
            while self._image_bytes>self.image_cache_limit:
                removed=self._images.popitem(last=False)[1]
                self._image_bytes-=removed.width*removed.height*3
        return image

    def _render_uncached(self,bank,kind,ident,tilesheet):
        tilesheet=str(tilesheet)
        if tilesheet not in BANK_WORLDS[bank]:
            raise ValueError(f'{tilesheet} is not a tilesheet for terrain bank {bank}')
        m=self.model(tilesheet)
        dims={
            'Screen':(256,224),'Halfscreen':(128,224),
            'Quarterscreen':(128,112),'Strip':(16,112),
            'Metatile':(16,16),'VDP tile':(8,8)
        }
        if not 0<=ident<self.index.capacity(bank,kind):
            raise IndexError(ident)
        if kind=='VDP tile':
            return m.pattern(ident).copy()
        raw=self.index.raw(bank,kind,ident)
        if kind=='Metatile':
            words=[int.from_bytes(raw[i:i+2],'little') for i in range(0,8,2)]
            if raw==b'\xff'*8:
                return self._empty((16,16))
            im=Image.new('RGB',(16,16),'#151e2a')
            for i,word in enumerate(words):
                im.paste(m.pattern(word),((i%2)*8,(i//2)*8))
            return im
        im=Image.new('RGB',dims[kind],'#151e2a')
        children=self.index.children(bank,kind,ident)
        nextkind=LAYERS[LAYERS.index(kind)+1]
        for i,(x,y,w,h) in enumerate(child_boxes(kind)):
            child=children[i]
            if not 0<=child<self.index.capacity(bank,nextkind):
                sub=self._empty((w,h))
            else:
                sub=self.render(bank,nextkind,child,tilesheet)
            im.paste(sub,(x,y))
        return im

    @staticmethod
    def _empty(size):
        im=Image.new('RGB',size,'#202a37')
        d=ImageDraw.Draw(im)
        d.line((0,0,size[0]-1,size[1]-1),fill='#DB7385',width=1)
        d.line((size[0]-1,0,0,size[1]-1),fill='#DB7385',width=1)
        return im
