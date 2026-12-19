"""ROM editing and serialization for 256 KiB Psycho Fox cartridges.

Definitions use bank-local IDs and remain shared between their references.
Placement lists may relocate only into verified free-space regions. The input
ROM is immutable; exports are separate files with an updated Sega checksum.
"""
from __future__ import annotations
from dataclasses import dataclass
from copy import deepcopy, copy
from pathlib import Path
import hashlib

from pfox.rom.structure import BANK_TABLES, LEVELS, PsychoFox
from pfox.rom.structure_library import LibraryIndex, LAYERS, BYTES_PER_RECORD, bank_for_level
from pfox.rom.overlays import EVENT_TYPES, EGG_TYPES
from pfox.rom.boss_relocation import (
    BOSS_IDS, CODE_START, CODE_END, STOCK_TRIGGERS, has_relocation,
    install_relocation, supports_relocation,
)
from pfox.rom.boss_graphics import (
    CODE_START as GRAPHICS_CODE_START,
    has_graphics_restore,
)
from pfox.rom.patches import read_patch, patch_writes
from pfox.support.fox_spawn import SPAWN_BAND_TABLE, SPAWN_BANDS
from pfox.rom.warp_logic import (read_warp_settings, validate_settings, WarpLogicError,
                        THRESHOLD_OFFSET, BASE_IMMEDIATE_OFFSET, COUNT_IMMEDIATE_OFFSET)

ROM_SIZE=0x40000
POOL1=(0x6D46, 0x7B00)     # bank 1: known all-FF region (eggs + events)
POOL4=(0x134AA, 0x14000)    # bank 4: known all-FF region (enemies)
# Canonical placement-list spans, retained when individual lists relocate.
REPACK_REGIONS={'egg':(0x577D,0x59C6), 'event':(0x5176,0x5753)}
LIST_TABLES={'enemy':0x12400,'egg':0x5753,'event':0x514C}
RECORD_SIZES={'enemy':4,'egg':2,'event':8}
TERMINATORS={'enemy':b'\x1F\x00\x00\x00','egg':b'\xFF','event':b'\xFF'}
ENEMY_TYPES=(0,1,2,3,4,5,6,7,8,0x0C,0x11,0x16)

class EditError(ValueError):
    """An edit cannot safely be encoded in the original ROM format."""


def physical(bank:int,cpu:int)->int:
    if not 0x8000<=cpu<0xC000:
        raise EditError(f'Invalid banked CPU address ${cpu:04X}')
    return bank*0x4000 + cpu-0x8000


def read_pointer(rom:bytes|bytearray,addr:int)->int:
    return int.from_bytes(rom[addr:addr+2],'little')


def checksum(data:bytes|bytearray)->int:
    return (sum(data[:0x7FF0])+sum(data[0x8000:])) & 0xFFFF


def xy_to_game_y(y:int)->int:
    """Atlas Y (0..671) -> game coordinate; rejects non-visible 32px bands."""
    if not 0<=y<672:
        raise EditError('Y must be within the three 224-pixel atlas bands')
    return ((y//224+1)<<8) | (y%224)


def quantize_x(x:int)->int:
    return (int(x)//16)*16


@dataclass(frozen=True)
class Slot:
    kind: str
    level: int
    pointer: int
    start: int
    orig_end: int
    orig_bytes: bytes

    @property
    def capacity(self):
        return len(self.orig_bytes)


class EditorDocument:
    """Persistent edit state, deterministic reassembly, and multilevel undo.

    Every changed list is serialized on export. An expanded list is relocated
    into a preverified FF pool; its pointer is changed in the original table.
    The input ROM is kept immutable so empty padding is never mistaken for
    user-created capacity on a subsequent operation.
    """
    def __init__(self,rom:bytes,*,source_path:Path|None=None):
        if len(rom)!=ROM_SIZE:
            raise EditError(f'Expected 262144-byte headerless ROM; got {len(rom)}')
        self.original=bytes(rom)
        self.source_path=Path(source_path) if source_path is not None else None
        self.struct_edits:dict[int,int]={}
        self.list_edits:dict[tuple[str,int],list[bytes]]={}
        self.repack_kinds:set[str]=set()
        self.undo_stack=[]
        self.redo_stack=[]
        self.revision=0
        self._rom_cache=None
        self._library_cache=None
        self.slots={}
        self._init_slots()
        # Reserve live lists before scanning verified free-space intervals.
        self._library_cache=LibraryIndex(self.original)

    @classmethod
    def open(cls,path:Path|str):
        path=Path(path)
        return cls(path.read_bytes(),source_path=path)

    def _init_slots(self):
        for kind,table in LIST_TABLES.items():
            if kind=='enemy':
                ptrs=[read_pointer(self.original,table+i*2) for i in range(21)]
                starts=[physical(4,p) for p in ptrs]
            else:
                ptrs=[read_pointer(self.original,table+i*2) for i in range(21)]
                starts=list(ptrs)
            for level,start in enumerate(starts):
                size=RECORD_SIZES[kind]
                termin=TERMINATORS[kind]
                pos=start
                for _ in range(4096):
                    if self.original[pos:pos+len(termin)]==termin:
                        end=pos+len(termin)
                        self.slots[kind,level]=Slot(kind,level,ptrs[level],start,end,
                                                    self.original[start:end])
                        break
                    pos+=size
                    if pos >=len(self.original) or pos-start>0x3000:
                        raise EditError(f'Unterminated {kind} list for {LEVELS[level][0]}')
                else:
                    raise EditError(f'Excessive list for {kind} {level}')

    def plan_operation(self,method_name,*args,**kwargs):
        """Dry-run an edit on a detached document and report structural side effects.

        The real document, undo history, and original ROM are not mutated.
        Caller must obtain explicit approval for every reported relocation or
        newly-used terrain definition BEFORE invoking the real operation.
        Invalid operations raise exactly as ordinary edits would.
        """
        if method_name not in ('place_enemy','place_event','place_egg_spawn',
                               'paint_void','paint_screen','paint_structure',
                               'move_object','remove_object','edit_warp_exit','update_warp_logic',
                               'set_fox_spawn_band',
                               'repack_lists'):
            raise EditError('Unsupported planned edit')
        # Fixed-size reference writes need validation, not speculative reassembly.
        if method_name in ('paint_screen','paint_structure','set_fox_spawn_band'):
            if method_name=='paint_screen':
                offset,replacement=self._screen_write(*args,**kwargs)
            elif method_name=='paint_structure':
                offset,replacement=self._structure_write(*args,**kwargs)
            else:
                offset,replacement=self._fox_spawn_write(*args,**kwargs)
            before=self.build_rom()[offset:offset+len(replacement)]
            return {'warnings':[], 'relocations':[], 'new_definitions':[],
                    'bytes_changed':sum(a!=b for a,b in zip(before,replacement))}
        preview=copy(self)
        preview.struct_edits,preview.list_edits,preview.repack_kinds=self._snapshot()
        preview.undo_stack=[]
        preview.redo_stack=[]
        preview._rom_cache=None
        preview._library_cache=None
        old_rom=self.build_rom()
        getattr(preview,method_name)(*args,**kwargs)
        new_rom=preview.build_rom()
        warnings=[]
        relocations=[]
        for kind,base in LIST_TABLES.items():
            for level in range(21):
                pointer_before=read_pointer(old_rom,base+level*2)
                pointer_after=read_pointer(new_rom,base+level*2)
                if pointer_before!=pointer_after:
                    relocations.append((kind,level,pointer_before,pointer_after))
                    warnings.append(f'{kind.capitalize()} table for {LEVELS[level][0]} will '
                                    f'RELOCATE from ${pointer_before:04X} to '
                                    f'${pointer_after:04X} because the original list '
                                    'has insufficient room. Its pointer will change.')
        if method_name=='repack_lists':
            kind=args[0] if args else kwargs.get('kind')
            warnings.insert(0,
                f'Repacking {kind} lists rewrites placement data and can change '
                'multiple stage pointers. The original ROM is not overwritten. ')
        allocated=[]
        if method_name=='paint_void':
            before=self.library()
            after=preview.library()
            for bank in BANK_TABLES:
                for kind in ('Screen','Halfscreen','Quarterscreen','Strip'):
                    for ident in before.ids(bank,kind):
                        if before.count(bank,kind,ident)==0 and after.count(bank,kind,ident)>0:
                            allocated.append((bank,kind,ident))
                            warnings.append(f'Bank ${bank:02X}: previously unused {kind} '
                                            f'${ident:02X} will be claimed and its '
                                            'definition copied (copy-on-write).')
        return {'warnings':warnings,'relocations':relocations,
                'new_definitions':allocated,
                'bytes_changed':sum(a!=b for a,b in zip(old_rom,new_rom))}

    def export_relocations(self):
        """Report pointer changes pending export (compared to loaded source)."""
        current=self.build_rom()
        result=[]
        for kind,base in LIST_TABLES.items():
            for level in range(21):
                orig=read_pointer(self.original,base+2*level)
                new=read_pointer(current,base+2*level)
                if orig!=new:result.append((kind,level,orig,new))
        return result

    def _snapshot(self):
        return (dict(self.struct_edits),deepcopy(self.list_edits),set(self.repack_kinds))

    def _restore(self,snapshot):
        self.struct_edits,self.list_edits,self.repack_kinds=snapshot
        self._rom_cache=None
        self._library_cache=None
        self.revision+=1

    def undo(self)->bool:
        if not self.undo_stack:return False
        self.redo_stack.append(self._snapshot())
        self._restore(self.undo_stack.pop())
        return True

    def redo(self)->bool:
        if not self.redo_stack:return False
        self.undo_stack.append(self._snapshot())
        self._restore(self.redo_stack.pop())
        return True

    @property
    def dirty(self):
        return bool(self.struct_edits or self.list_edits or self.repack_kinds)

    def _transaction(self,action,*,check_library=False,validate_rom=True):
        """Apply atomically; avoid reconstructing the cartridge for a safe byte edit.

        Screen and shared-definition references are validated before entry, so
        they need neither relocation checks nor a second hierarchy traversal.
        Operations that can move tables still rebuild/validate the entire ROM.
        """
        old=self._snapshot()
        old_rom,old_library=self._rom_cache,self._library_cache
        try:
            action()
            self._rom_cache=None
            self._library_cache=None
            if validate_rom or check_library:
                data=self.build_rom()
                if check_library:
                    self._library_cache=LibraryIndex(data)
        except Exception:
            self.struct_edits,self.list_edits,self.repack_kinds=old
            self._rom_cache,self._library_cache=old_rom,old_library
            raise
        if old!=self._snapshot():
            self.undo_stack.append(old)
            self.redo_stack.clear()
            self.revision+=1
        else:
            self._rom_cache,self._library_cache=old_rom,old_library

    def _write(self,offset:int,data:bytes):
        if not 0<=offset<=ROM_SIZE-len(data):
            raise EditError(f'ROM write out of range: ${offset:05X}')
        if any(0x7FF0<=p<0x8000 for p in range(offset,offset+len(data))):
            raise EditError('Header is reserved for checksum writer')
        for i,b in enumerate(data):
            pos=offset+i
            if b==self.original[pos]:
                self.struct_edits.pop(pos,None)
            else:
                self.struct_edits[pos]=b

    def _boss_relocation_needed(self, rom):
        def placements(records):
            return {(r[3], r[0] * 256 + (r[1] & 0xF0))
                    for r in records if r[3] in BOSS_IDS}

        if supports_relocation(rom):
            # This also upgrades relocated boss records from older editor exports.
            return any(placements(self._records('enemy', level))
                       - {STOCK_TRIGGERS.get(level)} for level in range(21))

        # Leave hand-patched inputs usable, but reject a move the engine
        # in that input might not support.
        for (kind, level), records in self.list_edits.items():
            if kind != 'enemy':
                continue
            original = self.slots[kind, level].orig_bytes[:-4]
            before = (original[i:i + 4] for i in range(0, len(original), 4))
            if placements(records) - placements(before):
                raise EditError('Boss relocation requires the stock boss code or a supported export.')
        return False

    def build_rom(self,*,with_checksum:bool=False)->bytes:
        # Cache assembled bytes by revision; discard after an edit.
        if self._rom_cache is not None:
            if with_checksum:
                out=bytearray(self._rom_cache)
                out[0x7FFA:0x7FFC]=checksum(out).to_bytes(2,'little')
                return bytes(out)
            return self._rom_cache
        out=bytearray(self.original)
        for pos,b in self.struct_edits.items():
            out[pos]=b
        relocation = has_relocation(out)
        if not relocation and self._boss_relocation_needed(out):
            if any(slot.kind == 'enemy' and slot.start < CODE_END
                   and slot.orig_end > CODE_START for slot in self.slots.values()):
                raise EditError('A live enemy list overlaps the boss relocation code range.')
            try:
                install_relocation(out)
            except ValueError as exc:
                raise EditError(str(exc)) from exc
            relocation = True
        graphics_restore = has_graphics_restore(out)
        bank4_pool = (POOL4[0], GRAPHICS_CODE_START if graphics_restore and relocation else
                      CODE_START if relocation else POOL4[1])
        if (graphics_restore or relocation) and any(
                slot.kind == 'enemy' and slot.start < POOL4[1]
                and slot.orig_end > bank4_pool[1] for slot in self.slots.values()):
            raise EditError('A live enemy list overlaps reserved boss patch space.')
        if graphics_restore and any(slot.kind == 'enemy' and
                slot.start < CODE_START and slot.orig_end > GRAPHICS_CODE_START
                for slot in self.slots.values()):
            raise EditError('A live enemy list overlaps boss graphics restoration space.')
        free_source = bytes(out)
        # Treat complete lists, including terminators, as occupied.
        reserved={'bank1':[], 'bank4':[]}
        for slot in self.slots.values():
            pool='bank4' if slot.kind=='enemy' else 'bank1'
            start,end=bank4_pool if pool=='bank4' else POOL1
            if slot.start<end and slot.orig_end>start:
                reserved[pool].append((slot.start,slot.orig_end))
        if graphics_restore:
            reserved['bank4'].append((GRAPHICS_CODE_START, CODE_START))
        allocated={'bank1':[], 'bank4':[]}

        def first_fit(pool, payload):
            start,end=bank4_pool if pool=='bank4' else POOL1
            occupied=reserved[pool]+allocated[pool]
            for pos in range(start,end-len(payload)+1):
                stop=pos+len(payload)
                if any(pos<hi and stop>lo for lo,hi in occupied):
                    continue
                if free_source[pos:stop]!=b'\xFF'*len(payload):
                    continue
                allocated[pool].append((pos,stop))
                return pos
            nfree=sum(b==255 for b in free_source[start:end])
            raise EditError(f'No contiguous room for {len(payload)} bytes in '
                            f'{pool} (only {nfree} original FF free bytes).')

        def write_list(kind,level,pos,payload):
            out[pos:pos+len(payload)]=payload
            pointer=(0x8000+pos-4*0x4000) if kind=='enemy' else pos
            table=LIST_TABLES[kind]+level*2
            out[table:table+2]=pointer.to_bytes(2,'little')

        packed=set()
        # Egg/event tables are contiguous and can be compacted as a group.
        # Enemy tables can overlap or alias; they cannot use this strategy.
        for kind in ('egg','event'):
            if kind not in self.repack_kinds:
                continue
            slots=[self.slots[kind,i] for i in range(21)]
            start,stop=REPACK_REGIONS[kind]
            # Repack only lists in the canonical block or its verified reserve.
            # Unknown pointer destinations are not safe to overwrite.
            for slot in slots:
                within_original=(start<=slot.start and slot.orig_end<=stop)
                within_pool=(POOL1[0]<=slot.start and slot.orig_end<=POOL1[1])
                if not (within_original or within_pool):
                    raise EditError(f'Cannot safely repack {kind}: stage '
                                    f'{LEVELS[slot.level][0]} references an '
                                    'unrecognised external data region.')
            payloads=[b''.join(self._records(kind,i))+TERMINATORS[kind]
                      for i in range(21)]
            blob=b''.join(payloads)
            if len(blob)<=stop-start:
                # Live lists may not straddle the canonical block boundary.
                pos=start
                for level,payload in enumerate(payloads):
                    write_list(kind,level,pos,payload)
                    pos+=len(payload)
                packed.add(kind)
            else:
                # Fall back to per-list relocation when the packed group grows.
                pass

        for (kind,level),records in sorted(self.list_edits.items(),key=lambda item:(item[0][0],item[0][1])):
            if kind in packed:
                continue
            size=RECORD_SIZES[kind]
            for rec in records:
                if len(rec)!=size:
                    raise EditError(f'Bad {kind} record length')
            payload=b''.join(records)+TERMINATORS[kind]
            slot=self.slots[kind,level]
            if len(payload)<=slot.capacity:
                pos=slot.start
            else:
                pool='bank4' if kind=='enemy' else 'bank1'
                try:pos=first_fit(pool,payload)
                except EditError as exc:
                    raise EditError(f'Cannot expand {kind} list for '
                                    f'{LEVELS[level][0]}: {exc}') from exc
            write_list(kind,level,pos,payload)
        self._rom_cache=bytes(out)
        if with_checksum:
            out[0x7FFA:0x7FFC]=checksum(out).to_bytes(2,'little')
            return bytes(out)
        return self._rom_cache

    def patch_value(self, name):
        try:
            return read_patch(self.build_rom(), name)
        except ValueError as exc:
            raise EditError(str(exc)) from exc

    def set_patch(self, name, value):
        rom = self.build_rom()
        try:
            writes = patch_writes(rom, name, value)
        except ValueError as exc:
            raise EditError(str(exc)) from exc
        def apply():
            for offset, data in writes:
                self._write(offset, data)
        self._transaction(apply)

    def repack_lists(self,kind:str):
        """Explicitly compact a contiguous placement-list group.

        Eggs/events can repack into their original block if total data fits.
        If larger, retain more efficient per-list relocation instead.
        Enemy source tables overlap in
        level order, so automatic original-block repacking is unsafe there.
        """
        if kind not in ('egg','event'):
            raise EditError('Safe full repacking is available for eggs and events only; '
                            'enemy lists can already relocate individually.')
        if kind in self.repack_kinds:
            return
        size=sum(len(self._records(kind,i))*RECORD_SIZES[kind]
                 +len(TERMINATORS[kind]) for i in range(21))
        a,b=REPACK_REGIONS[kind]
        if size>b-a:
            raise EditError(f'Cannot repack {kind} lists in place: '
                            f'{size} bytes required, only {b-a} bytes in the '
                            'original group. Keep individual relocation(s) or '
                            'delete records from another stage first.')
        self._transaction(lambda:self.repack_kinds.add(kind))

    def allocation_report(self):
        """List current serialized placement addresses, bytes and verified pool space.

        Free-space counts refer ONLY to the two conservative editor pools,
        never to arbitrary FF runs elsewhere in the ROM.
        """
        rom=self.build_rom()
        graphics_restore = has_graphics_restore(rom)
        relocation = has_relocation(rom)
        bank4_pool = (POOL4[0], GRAPHICS_CODE_START if graphics_restore and relocation else
                      CODE_START if relocation else POOL4[1])
        rows=[]
        occupied={'bank1':[],'bank4':[]}
        for kind in ('egg','event','enemy'):
            for level in range(21):
                slot=self.slots[kind,level]
                ptr=read_pointer(rom,LIST_TABLES[kind]+2*level)
                pos=physical(4,ptr) if kind=='enemy' else ptr
                count=len(self._records(kind,level))
                size=count*RECORD_SIZES[kind]+len(TERMINATORS[kind])
                pool='bank4' if kind=='enemy' else 'bank1'
                start,end=bank4_pool if pool=='bank4' else POOL1
                if start<=pos and pos+size<=end:
                    occupied[pool].append((pos,pos+size))
                rows.append(dict(kind=kind,level=level,label=LEVELS[level][0],
                                 pointer=ptr,start=pos,end=pos+size,length=size,
                                 count=count,original=slot.start,
                                 original_capacity=slot.capacity,
                                 moved=pos!=slot.start,
                                 reserve=(pool if start<=pos and pos+size<=end else None)))
        if graphics_restore:
            occupied['bank4'].append((GRAPHICS_CODE_START, CODE_START))
        pools=[]
        for name,(lo,hi) in [('bank1',POOL1),('bank4',bank4_pool)]:
            ranges=list(occupied[name])
            for slot in self.slots.values():
                if (name=='bank4')!=(slot.kind=='enemy'):
                    continue
                if lo<slot.orig_end and slot.start<hi:
                    ranges.append((slot.start,slot.orig_end))
            free_intervals=[]
            cursor=lo
            for a,b in sorted((max(lo,a),min(hi,b)) for a,b in ranges if a<hi and b>lo):
                if cursor<a:free_intervals.append((cursor,a))
                cursor=max(cursor,b)
            if cursor<hi:free_intervals.append((cursor,hi))
            # Allocate only verified, untouched $FF ranges.
            spans=[]
            for a,b in free_intervals:
                run=None
                for off in range(a,b):
                    if rom[off]==255 and self.struct_edits.get(off, self.original[off])==255:
                        if run is None:run=off
                    elif run is not None:
                        spans.append((run,off));run=None
                if run is not None:spans.append((run,b))
            pools.append(dict(name=name,start=lo,end=hi,total=hi-lo,
                              available=sum(b-a for a,b in spans),
                              largest=max((b-a for a,b in spans),default=0),
                              spans=spans))
        return dict(rows=rows,pools=pools, boss_patch_bytes=
                    (240 if relocation else 0)+(128 if graphics_restore else 0))

    def save_rom(self,path:Path|str)->dict:
        path=Path(path)
        if self.source_path and path.resolve()==self.source_path.resolve():
            raise EditError('Refusing to overwrite the source ROM. Choose another filename.')
        output=self.build_rom(with_checksum=True)
        LibraryIndex(output)
        if checksum(output)!=int.from_bytes(output[0x7FFA:0x7FFC],'little'):
            raise EditError('Checksum verification failed')
        path.parent.mkdir(parents=True,exist_ok=True)
        tmp=path.with_name(path.name+'.tmp')
        tmp.write_bytes(output)
        tmp.replace(path)
        changed=sum(a!=b for a,b in zip(self.original,output))
        return {'path':str(path),'bytes_changed':changed,'sha256':hashlib.sha256(output).hexdigest(),
                'checksum':checksum(output),'size':len(output)}

    def view(self,level=0)->PsychoFox:
        return PsychoFox(level_index=level,rom_bytes=self.build_rom())

    def library(self)->LibraryIndex:
        if self._library_cache is None:
            self._library_cache=LibraryIndex(self.build_rom())
        return self._library_cache

    def _records(self,kind:str,level:int)->list[bytes]:
        if not 0<=level<21 or kind not in LIST_TABLES:
            raise EditError('Enemy/egg/event lists only exist for the 21 normal stages')
        key=(kind,level)
        if key in self.list_edits:
            return list(self.list_edits[key])
        slot=self.slots[key]
        data=slot.orig_bytes[:-len(TERMINATORS[kind])]
        n=RECORD_SIZES[kind]
        return [data[i:i+n] for i in range(0,len(data),n)]

    def records(self,kind,level)->tuple[bytes,...]:
        return tuple(self._records(kind,level))

    def _set_records(self,kind,level,items):
        if any(len(x)!=RECORD_SIZES[kind] for x in items):
            raise EditError(f'Incorrect {kind} record size')
        if kind=='enemy':
            if any(rec[0]>=0x1F for rec in items):
                raise EditError('Enemy section must be less than $1F (terminator)')
            items=sorted(items,key=lambda b:(b[0],b[1]&0xF0))
        elif kind=='egg':
            if any(rec[0]==0xFF for rec in items):
                raise EditError('Egg section cannot equal $FF (terminator)')
            items=sorted(items,key=lambda b:(b[0],b[1]&0xF0))
        elif kind=='event':
            if any(rec[0]==0xFF for rec in items):
                raise EditError('Event trigger section cannot equal $FF')
            items=sorted(items,key=lambda b:(b[0],b[1]))
        original=self.slots[kind,level].orig_bytes
        if b''.join(items)+TERMINATORS[kind]==original:
            self.list_edits.pop((kind,level),None)
        else:
            self.list_edits[kind,level]=items

    @staticmethod
    def _fox_spawn_write(level: int, band: int) -> tuple[int, bytes]:
        """Validate one existing stage-loader table byte (no new ROM code)."""
        if not 0 <= level < len(LEVELS):
            raise EditError('Invalid level for Fox starting band')
        if type(band) is not int or band not in SPAWN_BANDS:
            raise EditError('Fox starting Y band must be $01, $02 or $03')
        return SPAWN_BAND_TABLE + level, bytes((band,))

    def set_fox_spawn_band(self, level: int, band: int):
        """Edit only the existing per-level initial Y-band selector."""
        offset, value = self._fox_spawn_write(level, band)
        self._transaction(lambda: self._write(offset, value), validate_rom=False)

    def place_enemy(self,level:int,x:int,atlas_y:int,type_id:int,*,boss=False):
        if type_id not in ENEMY_TYPES:
            raise EditError(f'Unknown enemy type ${type_id:02X}')
        if boss and type_id not in BOSS_IDS:
            raise EditError('Choose one of the four known boss type IDs')
        if not boss and type_id in BOSS_IDS:
            raise EditError('Boss types must use the Boss palette')
        x=quantize_x(x)
        stage_len=self.view(level).descriptors[level].guard_start*256
        if not 0<=x<stage_len or x//256>=0x1F:
            raise EditError('Enemy X lies outside the representable, non-guard stage area')
        y=xy_to_game_y(atlas_y)
        record=bytes((x//256,(x%256)&0xF0 | (y>>8),y&0xFF,type_id))
        self._transaction(lambda:self._set_records('enemy',level,self._records('enemy',level)+[record]))
        return record

    def place_egg_spawn(self,level:int,x:int,atlas_y:int,contents:int|None):
        """Add/change/remove an egg CONTENT assignment, NEVER paint terrain.

        Contents records store X but not Y. An assignment may be placed
        even without a visible terrain egg, yielding a red guide in the UI.
        If multiple eggs share X they all correspond to the SAME assignment.
        No terrain structure is ever created or modified by this operation.

        None means an EMPTY egg: delete an existing assignment, if present.
        """
        if not 0<=level<0x15:
            raise EditError('Egg contents apply only to normal stages')
        if contents is not None and contents not in EGG_TYPES:
            raise EditError('Unknown egg contents')
        x=quantize_x(x)
        model=self.view(level)
        if not 0<=x<model.descriptors[level].guard_start*256:
            raise EditError('Egg contents X outside normal/END area')
        # Egg contents are keyed by X alone; Y is not stored in the ROM.
        if atlas_y is not None and not 0<=atlas_y<672:
            raise EditError('Egg spawn Y outside atlas')
        def action():
            records=[rec for rec in self._records('egg',level)
                     if rec[0]*256+(rec[1]&0xF0)!=x]
            if contents is not None:
                records.append(bytes((x//256,(x%256)|contents)))
            self._set_records('egg',level,records)
        self._transaction(action)

    def place_egg(self,level:int,x:int,atlas_y:int,contents:int|None):
        """Alias for editing an egg contents record."""
        return self.place_egg_spawn(level,x,atlas_y,contents)

    def remove_object(self,kind:str,level:int,ordinal:int):
        if kind not in LIST_TABLES:
            raise EditError('Only enemy/egg/event records may be deleted')
        def action():
            records=self._records(kind,level)
            if not 0<=ordinal<len(records):
                raise EditError(f'No {kind} record at index {ordinal}')
            records.pop(ordinal)
            self._set_records(kind,level,records)
        self._transaction(action)

    def move_object(self,kind:str,level:int,ordinal:int,x:int,atlas_y:int|None=None,
                    *,type_id:int|None=None,trigger_x:int|None=None,param:int|None=None):
        """Modify a selected raw record, preserving otherwise unknown fields."""
        x=quantize_x(x)
        if x<0 or x >= self.view(level).descriptors[level].guard_start*256:
            raise EditError('New object X lies outside the ordinary/END stage area')
        def action():
            rr=self._records(kind,level)
            if not 0<=ordinal<len(rr):
                raise EditError('Unknown record index')
            b=bytearray(rr[ordinal])
            if kind=='enemy':
                if x//256>=0x1F:raise EditError('Enemy X section exceeds limit')
                b[0]=x//256; b[1]=(x%256)| (b[1]&0x0F)
                if atlas_y is not None:
                    y=xy_to_game_y(atlas_y)
                    b[1]=(b[1]&0xF0)|(y>>8); b[2]=y&0xFF
                if type_id is not None:
                    if type_id not in ENEMY_TYPES:raise EditError('Unknown enemy type')
                    b[3]=type_id
            elif kind=='egg':
                if atlas_y is not None:
                    raise EditError('Egg content assignments do not encode Y')
                oldx=b[0]*256+(b[1]&0xF0)
                if x!=oldx and any(i!=ordinal and rec[0]*256+(rec[1]&0xF0)==x
                           for i,rec in enumerate(rr)):
                    raise EditError('Another egg assignment already uses this X')
                b[0]=x//256; b[1]=(x%256)|(b[1]&0x0F)
                if type_id is not None:
                    if type_id not in EGG_TYPES:raise EditError('Unknown egg contents')
                    b[1]=(b[1]&0xF0)|type_id
            elif kind=='event':
                b[3:5]=x.to_bytes(2,'little')
                if atlas_y is not None:
                    b[5:7]=xy_to_game_y(atlas_y).to_bytes(2,'little')
                if type_id is not None:
                    if type_id not in EVENT_TYPES:raise EditError('Unknown event type')
                    b[2]=type_id
                if trigger_x is not None:
                    if not 0<=trigger_x<0x10000:raise EditError('Bad trigger X')
                    b[0:2]=bytes((trigger_x>>8,trigger_x & 0xFF))
                if param is not None:
                    if not 0<=param<=0xFF:raise EditError('Bad event parameter')
                    if b[2] in (0x20,0x21) and param & 0x0F:
                        raise EditError('Staircase length must be a multiple of $10')
                    b[7]=param
            rr[ordinal]=bytes(b)
            self._set_records(kind,level,rr)
        self._transaction(action)

    def place_event(self,level:int,x:int,atlas_y:int,type_id:int,*,trigger_x:int|None=None,param:int|None=None):
        if type_id not in EVENT_TYPES:raise EditError('Unknown event type')
        x=quantize_x(x)
        if not 0<=x<self.view(level).descriptors[level].guard_start*256:
            raise EditError('Event X outside stage')
        y=xy_to_game_y(atlas_y)
        tx=max(0,x-0x80) if trigger_x is None else int(trigger_x)
        if not 0<=tx<=0xFFFF:raise EditError('Trigger X must be a 16-bit coordinate')
        par=(0x60 if type_id in (0x20,0x21) else 0xFF) if param is None else param
        if not 0<=par<=0xFF:raise EditError('Event parameter must be byte')
        if type_id in (0x20,0x21) and par & 0x0F:
            raise EditError('Staircase length must be a multiple of $10')
        rec=bytes((tx>>8,tx & 0xFF,type_id))+x.to_bytes(2,'little')+y.to_bytes(2,'little')+bytes((par,))
        self._transaction(lambda:self._set_records('event',level,self._records('event',level)+[rec]))
        return rec

    def void_mode(self):
        from pfox.rom.warp_logic import mapping_mode
        try:
            return mapping_mode(self.build_rom())
        except WarpLogicError as exc:
            raise EditError(str(exc)) from exc

    def void_destinations(self):
        from pfox.rom.warp_logic import read_destinations
        try:
            return read_destinations(self.build_rom())
        except WarpLogicError as exc:
            raise EditError(str(exc)) from exc

    def set_void_mode(self, mode):
        from pfox.rom.warp_logic import (CODE_START, DIRECT_CODE, ORIGINAL_CODE,
            DEFAULT_THRESHOLDS, LEVEL_COUNT)
        current=self.void_mode()
        if mode not in ('direct','threshold'):
            raise EditError('Unknown void mapping mode')
        if current==mode:return
        if mode=='direct':
            old,_=self.warp_settings()
            rom=self.build_rom()
            if any(b!=255 for b in rom[THRESHOLD_OFFSET+len(old):THRESHOLD_OFFSET+LEVEL_COUNT]):
                raise EditError('Direct void mapping expansion space is occupied')
            code,table=DIRECT_CODE,bytes(self.void_destinations())
        else:
            code,table=ORIGINAL_CODE,bytes(DEFAULT_THRESHOLDS).ljust(LEVEL_COUNT,b'\xff')
        def apply():
            self._write(CODE_START,code)
            self._write(THRESHOLD_OFFSET,table)
        self._transaction(apply)

    def update_direct_void_mapping(self, targets):
        from pfox.rom.warp_logic import LEVEL_COUNT
        targets=tuple(targets)
        if self.void_mode()!='direct' or len(targets)!=LEVEL_COUNT or any(not isinstance(t,int) or not 0<=t<=255 for t in targets):
            raise EditError('Invalid direct void mapping')
        self._transaction(lambda:self._write(THRESHOLD_OFFSET,bytes(targets)))

    def warp_settings(self) -> tuple[tuple[int,...],int]:
        """Read current void-selection settings, including unexported changes."""
        try:
            return read_warp_settings(self.build_rom())
        except WarpLogicError as exc:
            raise EditError(str(exc)) from exc

    def update_warp_logic(self,thresholds,base):
        """Change the ROM threshold count, list and immediate ADD base.

        The ROM's fixed code loops in increasing threshold order. It may
        select an ordinary stage ($00-$14), a warp layout ($15-$1C), or
        an undefined index after explicit confirmation in the GUI. Editing uses the
        standard undo/redo transaction and ROM checksum path.
        """
        try:
            rom=self.build_rom()
            old,_=read_warp_settings(rom)  # verifies instructions
            thresholds,base=validate_settings(thresholds,base,allow_undefined=True)
            if len(thresholds)>len(old):
                extra=rom[THRESHOLD_OFFSET+len(old):THRESHOLD_OFFSET+len(thresholds)]
                if any(b!=0xFF for b in extra):
                    raise WarpLogicError('Void threshold expansion space is occupied')
        except WarpLogicError as exc:
            raise EditError(str(exc)) from exc
        def apply():
            self._write(COUNT_IMMEDIATE_OFFSET,bytes([len(thresholds)]))
            self._write(THRESHOLD_OFFSET,bytes(thresholds)+b'\xff'*max(0,len(old)-len(thresholds)))
            self._write(BASE_IMMEDIATE_OFFSET,bytes([base]))
        self._transaction(apply)

    def edit_warp_exit(self,level:int,ordinal:int,x:int,destination:int):
        """Rewrite an existing 2-byte exit entry without changing list length.

        The exit table stores X as [local-X high nibble | section low nibble].
        This does not create additional exits or change the per-warp lengths.
        """
        if not 0x15<=level<=0x1C:
            raise EditError('Warp exits belong only to warp layouts $15-$1C')
        if not 0<=destination<0x15:
            raise EditError('Exit destination must be one of the 21 ordinary stages')
        x=quantize_x(x)
        max_x=self.view(level).descriptors[level].guard_start*256
        if not 0<=x<min(0x1000,max_x):
            raise EditError('Warp-exit X exceeds packed format or ordinary/END area')
        ix=level-0x15
        current=self.build_rom()
        p=read_pointer(current,0x31E8+ix*2)
        end=(read_pointer(current,0x31E8+(ix+1)*2) if ix<7 else 0x3218)
        if p<0x31F8 or end<p or (end-p)%2:
            raise EditError('Warp-exit pointer table is invalid')
        if not 0<=ordinal<(end-p)//2:
            raise EditError('Invalid warp exit number')
        packed=((x%256)&0xF0)|(x//256)
        self._transaction(lambda:self._write(p+ordinal*2,bytes((packed,destination))))

    def _screen_write(self,level:int,section:int,band:int,screen_id:int):
        """Validate one placement and return (ROM offset, replacement byte)."""
        if not 0<=level<len(LEVELS):
            raise EditError('Invalid level')
        rom=self.build_rom()
        ptr=int.from_bytes(rom[0x50D8+4*level:0x50DA+4*level],'little')
        sections=rom[0x50DA+4*level]
        if not 0<=section<=sections:
            raise EditError('Only ordinary and END sections are paintable (not guard)')
        if band not in (0,1,2):raise EditError('Band must be 0-2')
        bank=bank_for_level(level)
        if not 0<=screen_id<self.library().capacity(bank,'Screen'):
            raise EditError('Screen ID not present in this bank')
        return physical(bank,ptr+section*3+band),bytes((screen_id,))

    def paint_screen(self,level:int,section:int,band:int,screen_id:int):
        off,replacement=self._screen_write(level,section,band,screen_id)
        previous_index=self._library_cache
        revision=self.revision
        self._transaction(lambda:self._write(off,replacement),validate_rom=False)
        if self.revision!=revision and previous_index is not None:
            self._library_cache=previous_index.with_updated_screen_layout(
                self.build_rom())

    def _structure_write(self,bank:int,kind:str,ident:int,slot:int,child_id:int):
        """Validate the child and preserve VDP attributes for metatile edits."""
        if bank not in BANK_TABLES or kind not in LAYERS[:-1]:
            raise EditError('Unknown library or structure kind')
        depth=LAYERS.index(kind)
        idx=self.library()
        if not 0<=ident<idx.capacity(bank,kind):raise EditError('Invalid parent ID')
        if not 0<=slot<(2,2,8,7,4)[depth]:raise EditError('Invalid subdivision slot')
        next_kind=LAYERS[depth+1]
        if not 0<=child_id<idx.capacity(bank,next_kind):
            raise EditError(f'Invalid {next_kind} ID ${child_id:X}')
        base=physical(bank,BANK_TABLES[bank][depth]+ident*BYTES_PER_RECORD[depth])
        if kind=='Metatile':
            pos=base+slot*2
            old=int.from_bytes(self.build_rom()[pos:pos+2],'little')
            return pos,((old & 0xFE00)|child_id).to_bytes(2,'little')
        return base+slot,bytes((child_id,))

    def paint_structure(self,bank:int,kind:str,ident:int,slot:int,child_id:int):
        """Edit a shared definition, after validating the bank-local child ID."""
        pos,replacement=self._structure_write(bank,kind,ident,slot,child_id)
        previous_index=self._library_cache
        previous_revision=self.revision
        self._transaction(lambda:self._write(pos,replacement),validate_rom=False)
        if self.revision!=previous_revision and previous_index is not None:
            self._library_cache=previous_index.with_updated_structure_definition(
                self.build_rom(),bank,kind,ident)

    def _free_id(self,idx,bank,kind):
        # An unused static reference does not guarantee the engine never reads it.
        for ident in reversed(range(idx.capacity(bank,kind))):
            if idx.count(bank,kind,ident)==0:
                return ident
        raise EditError(f'Bank ${bank:02X}: no unreferenced {kind} IDs remain '
                        'for local copy-on-write terrain editing')

    def _set_metatile_local(self,level:int,x:int,y:int,new_id:int):
        model=self.view(level)
        desc=model.descriptors[level]
        idx=self.library()
        if not 0<=new_id<idx.capacity(model.bank,'Metatile'):
            raise EditError('Metatile ID unavailable in this ROM bank')
        s=x//256; band=y//224
        if not 0<=s<desc.guard_start or not 0<=band<3:
            raise EditError('Cannot paint outside ordinary/END terrain')
        path=model.path_at(desc,x,y,6)
        sec,band,hi,q,st,row=path
        node=model.resolve(desc,path)
        if node['id']==new_id:return
        parent_off=model.physical(desc.pointer+sec*3+band)
        parent_id=model.rom[parent_off]
        # Copy only shared ancestors along the screen-to-strip reference path.
        for depth,child_slot in enumerate((hi,q,st,row)):
            kind=LAYERS[depth]
            table=BANK_TABLES[model.bank][depth]
            size=BYTES_PER_RECORD[depth]
            source=addr=physical(model.bank,table+parent_id*size)
            if idx.count(model.bank,kind,parent_id)>1:
                new=self._free_id(idx,model.bank,kind)
                addr=physical(model.bank,table+new*size)
                self._write(addr,idx.raw(model.bank,kind,parent_id))
                self._write(parent_off,bytes([new]))
            if depth==3:
                self._write(addr+child_slot,bytes([new_id]))
                return
            parent_off=addr+child_slot
            parent_id=model.rom[source+child_slot]
        raise AssertionError('copy-on-write traversal failed')

    def paint_void(self,level:int,x:int,y:int):
        if level>=0x15:raise EditError('Voids can only be placed in normal levels')
        x=quantize_x(x)
        y=(int(y)//16)*16
        def action():
            self._set_metatile_local(level,x,y,0x19)
            # The second tile must see the copies allocated for the first.
            self._rom_cache=None
            self._library_cache=None
            self._set_metatile_local(level,x+16,y,0x19)
        self._transaction(action,check_library=True)

    def edit_summary(self)->str:
        return (f'{len(self.struct_edits)} edited raw byte(s); '
                f'{len(self.list_edits)} replaced placement list(s); '
                f'undo {len(self.undo_stack)}, redo {len(self.redo_stack)}')
