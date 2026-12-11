"""Decode per-level gameplay records directly from the supplied ROM.

These are read-only overlays, NOT sprite/collision boxes. In particular:
- enemy Y and event-object Y are decoded as game coordinates, then mapped
  from three 256-unit vertical bands onto the atlas's 224px-high bands;
- egg contents have X but NO Y (the egg artwork lives in background terrain);
- hidden warp entrances are PAIRS of terrain metatiles, not separate events;
- Fox's initial spawn marker is derived from the level-start routine;
- unusual enemy vertical bands are flagged and never silently placed.
Raw bytes and source offsets are exposed for independent verification.
"""
from dataclasses import dataclass, replace

EVENT_TYPES = {
    0x01: 'Whiplash Pole',
    0x20: 'Rising-right retracting staircase',
    0x21: 'Falling-right retracting staircase',
    0x22: 'Left-facing ball launcher',
    0x23: 'Right-facing ball launcher',
    0x31: 'Upward wind emitter',
    0x33: 'Horizontal wind emitter',
    0x40: 'Piston platforms (standard)',
    0x42: 'Piston platforms (alternate)',
    0x46: 'Piston platforms (mirrored)',
    0x4A: 'Falling-ball generator',
    0x4B: 'Mirrored falling-ball generator',
}
EGG_TYPES = {0:'Bird Fly', 1:'Screen-clearing wand (five-pointed)',
             2:'Money bag',3:'Psycho Stick',4:'Invincibility bottle',5:'Extra life',
             6:'Enemy $00',7:'Enemy $01'}
BOSS_TYPES = {2:0x11, 5:0x0C, 8:0x08, 11:0x0C,
              14:0x11, 17:0x08, 20:0x16}


def pointer(rom, pos):
    return int.from_bytes(rom[pos:pos+2], 'little')


def hx(value, width=2):
    return f'${value:0{width}X}'


def raw_x(value):
    return value.to_bytes(2, 'little').hex(' ').upper()


@dataclass(frozen=True)
class Record:
    category: str         # Enemy, Egg, Event, Warp exit, Warp entrance, Fox spawn
    ordinal: int
    x: int                # game world X, exact to record precision
    y: int | None         # projected atlas Y, None if absent/unmappable
    type_id: int
    name: str
    rom_offset: int
    raw: bytes
    details: str
    trigger_x: int | None = None

    @property
    def compact(self):
        return f'{self.category} ${self.type_id:02X}'

    @property
    def key(self):
        return self.category, self.ordinal


WARP_LEVEL_THRESHOLDS_ROM_OFFSET = 0x2CA7B
WARP_EXIT_POINTER_TABLE_ROM_OFFSET = 0x31E8


def warp_layout_for_stage(rom: bytes, stage_index: int) -> int:
    """Decode a stage's void destination using CURRENT ROM threshold/base bytes.

    The offset is editable in Game Data, so it must not be hardcoded to $15.
    The ROM comparison loop stops at the first threshold not yet reached.
    """
    from warp_logic import read_warp_settings, destination
    thresholds,base=read_warp_settings(rom)
    return destination(stage_index,thresholds,base)


def warp_exit_targets(rom: bytes, warp_level: int) -> list[int]:
    """The destinations configured for a warp layout (not for its entrance)."""
    if not 0x15 <= warp_level <= 0x1C:
        raise ValueError(f'Not a warp layout: {warp_level}')
    ix=warp_level-0x15
    p=pointer(rom,WARP_EXIT_POINTER_TABLE_ROM_OFFSET+ix*2)
    nxt=(pointer(rom,WARP_EXIT_POINTER_TABLE_ROM_OFFSET+(ix+1)*2)
         if ix<7 else 0x3218)
    if not 0x31F8 <= p <= nxt <= 0x3218 or (nxt-p)%2:
        raise ValueError('Unexpected warp exit pointer list')
    return [rom[o+1] for o in range(p,nxt,2)]


def normal_stage_label(level: int) -> str:
    return f'{level//3+1}-{level%3+1}' if 0<=level<0x15 else f'${level:02X}'


def game_y_to_atlas(game_y: int) -> int | None:
    """Translate ordinary game Y (high byte = vertical band) to atlas Y.

    The game uses bands of 256 coordinate units; the ROM atlas renders
    each band as 224 pixels. Special band selectors and positions in the
    unused bottom 32 units of a game band are deliberately not projected.
    """
    band, low = game_y >> 8, game_y & 0xFF
    if band not in (1, 2, 3) or low >= 224:
        return None
    return (band - 1) * 224 + low


def parse_level(rom: bytes, level: int, terrain=None) -> list[Record]:
    """Return gameplay and derived markers for level 0..0x1C, sorted by X.

    Pass an already-selected `structure.PsychoFox` as terrain to include
    hidden entrances read directly from the expanded terrain hierarchy.
    """
    if not 0 <= level <= 0x1C:
        raise ValueError(level)
    if terrain is not None and terrain.current_level != level:
        raise ValueError('Terrain model must first select the same level')
    result=[]
    if level < 0x15:
        result.extend(_read_enemies(rom, level))
        result.extend(_read_eggs(rom, level))
        result.extend(_read_events(rom, level))
    else:
        result.extend(_read_warp_exits(rom, level))
    if terrain is not None:
        result = _resolve_egg_terrain(result, terrain)
        result.extend(_find_hidden_warp_entrances(terrain))
    result.append(_read_initial_fox_spawn(rom, level))
    order={'Fox spawn':0, 'Warp entrance':1, 'Event':2,
           'Enemy':3, 'Egg':4, 'Warp exit':5}
    return sorted(result, key=lambda r: (r.x, order[r.category], r.ordinal))


def egg_tiles_for_level(model) -> dict[int, list[tuple[int,int]]]:
    """Return X → all corresponding (X, atlas-Y) egg metatiles in normal scenery.

    All three original terrain banks use metatile $18 for the graphical egg.
    We scan actual terrain references, rather than inferring Y from contents.
    Include the real END record (section N), not the spare/guard N+1.
    """
    if model.current_level >= 0x15:
        return {}
    d=model.descriptors[model.current_level]
    result={}
    for section in range(d.guard_start):
        for band in range(3):
            meta=model.get_screen(d,section,band).meta
            for row in range(14):
                for col in range(16):
                    if meta[row][col]==0x18:
                        x=section*256 + col*16
                        y=band*224 + row*16
                        result.setdefault(x,[]).append((x,y))
    return result


def _resolve_egg_terrain(records: list[Record], model) -> list[Record]:
    """Attach a vertical egg coordinate only when X selects exactly one tile.

    A contents record does not itself contain Y. This derived coordinate is
    deliberately not embedded into the original raw record bytes.
    """
    tiles=egg_tiles_for_level(model)
    result=[]
    for r in records:
        if r.category!='Egg':
            result.append(r)
            continue
        candidates=tiles.get(r.x,[])
        if len(candidates)==1:
            x,y=candidates[0]
            detail=(r.details+
                f'\n\nTerrain match: metatile $18 at X={x} Y={y} (atlas).\n'
                'This Y is derived from visible terrain, NOT stored in the egg record.\n'
                'Reward preview is drawn directly above the egg tile.')
            result.append(replace(r,y=y,details=detail))
        else:
            msg=('No visible metatile $18 at this X.' if not candidates else
                 'Multiple egg metatiles at this X: '+str(candidates))
            result.append(replace(r,details=r.details+'\n\nUnresolved egg terrain: '+msg+
                        '\nA full-height guide is shown; reward height is not guessed.'))
    return result


def _read_initial_fox_spawn(rom: bytes, level: int) -> Record:
    """The stage loader at ROM $43E9..$4441 sets Fox X=$0070.

    $4405 + level contains the initial Y band; the ROM's $4422 routine
    supplies low Y=$90 for a normal stage, or $10 for warp layouts.
    This is the *initialisation value*, not a respawn/transition policy.
    """
    o=0x4405+level
    band=rom[o]
    low=0x10 if level>=0x15 else 0x90
    game_y=(band<<8)|low
    atlas_y=game_y_to_atlas(game_y)
    x=0x0070
    name='Fox initial spawn'
    details=(f'{name} (derived from startup code)\n\n'
             f'Y-band table ROM offset: {hx(o,5)} ; byte: {hx(band)}\n'
             'Initialisation code: ROM $43E9-$4441\n'
             f'Initial world X: {x} = {hx(x,4)} ; RAM $C031-$C032 = {raw_x(x)}\n'
             f'Initial game Y: {hx(game_y,4)} ; RAM $C034-$C035 = {raw_x(game_y)}\n'
             f'Atlas Y: {atlas_y if atlas_y is not None else "not in normal bands"}\n'
             f'Y low byte: {hx(low)} ({"warp layout" if level>=0x15 else "normal stage"})\n\n'
             'This is the starting coordinate loaded by the normal level\n'
             'initialisation routine, not a sprite bounding rectangle.\n'
             'Respawns and in-game warp transitions might use other code.')
    return Record('Fox spawn',0,x,atlas_y,band,name,o,rom[o:o+1],details)


def _find_hidden_warp_entrances(model) -> list[Record]:
    """Find pairs of adjacent metatile $19 in normal stage terrain.

    There are eight known hidden entrances across the original stages.
    Pairing is done in world coordinates so adjacent section boundaries
    cannot accidentally split an entrance.
    """
    if model.current_level >= 0x15:
        return []
    desc=model.descriptors[model.current_level]
    found=set()
    for section in range(desc.guard_start):  # include real END, not spare/guard
        for band in range(3):
            meta=model.get_screen(desc,section,band).meta
            for row in range(14):
                for col in range(16):
                    if meta[row][col] == 0x19:
                        found.add((section*256+col*16, band*224+row*16))
    starts=sorted((x,y) for x,y in found
                  if (x+16,y) in found and (x-16,y) not in found)
    result=[]
    for ordinal,(x,y) in enumerate(starts):
        left=model.resolve(desc,model.path_at(desc,x,y,6))
        right=model.resolve(desc,model.path_at(desc,x+16,y,6))
        meta_addr=model.metatile_table+0x19*8
        raw_definition=model.read_bank(meta_addr,8)
        target=warp_layout_for_stage(model.rom, model.current_level)
        from warp_logic import read_warp_settings, destination_name
        thresholds,warp_base=read_warp_settings(model.rom)
        name=f'Void entrance → {destination_name(target)} [${target:02X}]'
        if 0x15 <= target <= 0x1C:
            # Only the eight dedicated warp layouts have exit-pointer lists.
            targets=warp_exit_targets(model.rom,target)
            exit_names=', '.join(normal_stage_label(v) for v in targets)
            destination_details=(
                f'ENTERS WARP LAYOUT: {destination_name(target)} [${target:02X}]\n'
                f'Exit destinations within that layout: {exit_names}\n')
        elif 0 <= target < 0x15:
            # A normal destination starts the stage directly; it has no
            # warp-layout exit list to read. The game supports this transition.
            destination_details=(
                f'ENTERS NORMAL LEVEL: {normal_stage_label(target)} [${target:02X}]\n'
                'The normal stage is the destination; no warp-layout exit table applies.\n')
        else:
            # Unrecognised external hacks should be inspectable without
            # crashing the GUI. Writing such destinations is prohibited.
            destination_details=(
                f'UNDEFINED DESTINATION: ${target:02X}\n'
                'No ROM-defined level descriptor exists for this index.\n')
        details=(f'{name}\n\n'
                 +destination_details+
                 f'Destination level index: {hx(target)} (RAM $C020 when entered)\n'
                 f'Void selection thresholds: ROM $2CA7B ({bytes(thresholds).hex(" ").upper()})\n'
                 f'Destination index offset: ${warp_base:02X} (ROM $2CA6C)\n'
                 'The entrance tile does not carry its own destination field:\n'
                 'the game calculates the destination from the current stage index.\n\n'
                 f'Atlas top-left: X={x} = {hx(x,4)}, Y={y}\n'
                 f'Footprint: 32 × 16 atlas pixels\n'
                 f'First metatile reference: ROM {hx(left["physical"],5)} '
                 f'(CPU {hx(left["cpu"],4)}), value $19\n'
                 f'Second metatile reference: ROM {hx(right["physical"],5)} '
                 f'(CPU {hx(right["cpu"],4)}), value $19\n'
                 f'Shared definition: bank {hx(model.bank)} CPU {hx(meta_addr,4)} '
                 f'(ROM {hx(model.physical(meta_addr),5)})\n'
                 f'Shared definition bytes: {raw_definition.hex(" ").upper()}\n\n'
                 'This is an entrance encoded IN THE TERRAIN; there is no\n'
                 'separate eight-byte event or entrance placement record.\n'
                 'The highlight indicates the hidden tile area, not\n'
                 'the state of its three-hit opening animation.')
        result.append(Record('Warp entrance',ordinal,x,y,0x19,name,
                             left['physical'],left['raw'],details))
    return result


def _read_enemies(rom, level):
    p=pointer(rom, 0x12400+2*level)
    if not 0x8000 <= p < 0xC000:
        raise ValueError(f'Bad monster pointer for level {level:02X}: {p:04X}')
    base=0x10000 + p-0x8000
    result=[]
    for ordinal in range(512):
        o=base+ordinal*4
        if rom[o] == 0x1F:
            return result
        b=rom[o:o+4]
        screen, packed, y_raw, t=b
        x=screen*256+(packed & 0xF0)
        band=packed&0x0F
        game_y=(band<<8)|y_raw
        y=game_y_to_atlas(game_y)
        is_boss=(level in BOSS_TYPES and t==BOSS_TYPES[level])
        name=('Boss candidate' if is_boss else 'Enemy')+f' type {hx(t)}'
        desc=(f'{name}  •  entry {ordinal}\n\n'
              f'ROM file offset: {hx(o,5)}\n'
              f'CPU address: {hx(p+ordinal*4,4)} (ROM bank $04)\n'
              f'Raw bytes: {b.hex(" ").upper()}\n'
              f'Section: {screen} ; X offset: {hx(packed&0xF0)}\n'
              f'WORLD X: {x} = {hx(x,4)}\n'
              f'X in RAM byte order: {raw_x(x)}\n'
              f'Packed position: {hx(packed)} (low nibble {hx(band)})\n'
              f'Raw Y field: {hx(y_raw)}\n'
              f'Decoded game Y: {hx(game_y,4)} ; RAM byte order {raw_x(game_y)}\n'
              f'Atlas Y: {"unmapped (special vertical selector)" if y is None else y}\n\n'
              'The Y coordinate encoding is confirmed in the enemy spawner.\n'
              'The marker is the object origin, not necessarily the sprite top-left.\n'
              'Unusual bands outside $01-$03 remain unprojected.')
        result.append(Record('Enemy',ordinal,x,y,t,name,o,b,desc))
    raise ValueError('Monster list missing terminator')


def _read_eggs(rom, level):
    p=pointer(rom,0x5753+2*level)
    if not 0x5000 <= p < 0x8000:
        raise ValueError(f'Bad egg pointer for level {level:02X}: {p:04X}')
    result=[]
    for ordinal in range(512):
        o=p+ordinal*2
        if rom[o] == 0xFF:
            return result
        b=rom[o:o+2]
        section, packed=b
        t=packed&0x0F
        x=section*256+(packed&0xF0)
        name=f'Egg ${t:X}: {EGG_TYPES.get(t,"unknown contents")}'
        desc=(f'{name}  •  entry {ordinal}\n\n'
              f'ROM file offset / CPU address: {hx(o,5)} / {hx(o,4)}\n'
              f'Raw bytes: {b.hex(" ").upper()}\n'
              f'Section {section}; local X: {hx(packed & 0xF0)}\n'
              f'WORLD X: {x} = {hx(x,4)}\n'
              f'X in RAM byte order: {raw_x(x)}\n'
              f'Contents nibble: {hx(t)}\n\n'
              'Y IS NOT STORED in an egg-contents record.\n'
              'The visible egg is encoded in background metatile $18.\n'
              'If exactly one egg tile shares this X, its atlas Y is derived\n'
              'and used to draw the reward preview above the egg. Otherwise\n'
              'the red X guide is retained without an invented Y coordinate.')
        result.append(Record('Egg',ordinal,x,None,t,name,o,b,desc))
    raise ValueError('Egg list missing terminator')


def _read_events(rom, level):
    p=pointer(rom,0x514C+2*level)
    if not 0x5000 <= p < 0x8000:
        raise ValueError(f'Bad event pointer for level {level:02X}: {p:04X}')
    result=[]
    for ordinal in range(512):
        o=p+ordinal*8
        if rom[o] == 0xFF:
            return result
        b=rom[o:o+8]
        tr_screen,tr_x,t=b[:3]
        x=int.from_bytes(b[3:5], 'little')
        raw_y=int.from_bytes(b[5:7], 'little')
        trigger=tr_screen*256+tr_x
        y=game_y_to_atlas(raw_y)
        name=f'Event {hx(t)}: {EVENT_TYPES.get(t,"unknown type")}'
        detail=(f'{name}  •  entry {ordinal}\n\n'
                f'ROM offset / CPU: {hx(o,5)} / {hx(o,4)}\n'
                f'Raw bytes: {b.hex(" ").upper()}\n'
                f'TRIGGER X: {trigger} = {hx(trigger,4)}\n'
                f'Trigger section {tr_screen}; X-within-section {hx(tr_x)}\n'
                f'OBJECT X: {x} = {hx(x,4)} ; RAM bytes {raw_x(x)}\n'
                f'OBJECT Y (raw game coordinate): {hx(raw_y,4)} ; bytes {raw_x(raw_y)}\n'
                f'Atlas Y (three 224px bands): {"unmapped" if y is None else y}\n'
                f'Last parameter byte: {hx(b[7])}\n')
        if t in (0x20,0x21) and b[7] in (0x40,0x50,0x60):
            detail+=f'Observed staircase span: {b[7]//16} retracting steps\n'
        detail+=('\nNOTE: trigger X is NOT the same as object X.\n'
                 'The game Y coordinate is decoded; a sprite or effect may\n'
                 'be drawn at an offset from this object reference point.')
        result.append(Record('Event',ordinal,x,y,t,name,o,b,detail,trigger))
    raise ValueError('Event list missing terminator')


def _read_warp_exits(rom, level):
    ix=level-0x15
    p=pointer(rom,0x31E8+ix*2)
    next_p=pointer(rom,0x31E8+(ix+1)*2) if ix<7 else 0x3218
    if p < 0x31F8 or next_p<p or (next_p-p)%2:
        raise ValueError(f'Bad warp exit list for warp {ix+1}')
    result=[]
    for ordinal, o in enumerate(range(p,next_p,2)):
        b=rom[o:o+2]
        packed,dest=b
        x=(packed & 0x0F)*256+(packed>>4)*16
        dest_name=(f'{dest//3+1}-{dest%3+1}' if dest<=0x14 else f'index {hx(dest)}')
        name=f'Warp exit {ordinal+1} → {dest_name}'
        detail=(f'{name}\n\nROM offset / CPU: {hx(o,5)} / {hx(o,4)}\n'
                f'Raw bytes: {b.hex(" ").upper()}\n'
                f'Packed X / section: {hx(packed)} / {packed & 0x0F}\n'
                f'Approximate X: {x} = {hx(x,4)} ; RAM bytes {raw_x(x)}\n'
                f'Destination level index: {hx(dest)} = {dest_name}\n\n'
                'The X representation follows the warp-exit table audit.\n'
                'Y and exact entrance/exit trigger semantics are not decoded.')
        result.append(Record('Warp exit',ordinal,x,None,dest,name,o,b,detail))
    return result
