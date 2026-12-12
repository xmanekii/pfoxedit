"""Generate a noncommercial, structurally valid fixture for speed/regression tests.

The resulting bytes are NOT a playable game; they exercise the editor's ROM
parsing and rendering without distributing copyrighted cartridge data.
"""
from pfox.rom.structure import BANK_TABLES, LEVELS
from pfox.rom.editor_core import LIST_TABLES, TERMINATORS, checksum

def synthetic_rom(sections=16):
    out=bytearray(0x40000)
    # Graphics have deliberately varied patterns to make raster work measurable.
    for n in range(0x30000,0x40000):
        out[n]=(n*37 + (n>>5)*13)&255
    for n in range(0x247,0x267):out[n]=(n*3)&63
    for bank in (5,6,7):
        # Every ID refers to another legal ID, with many screens distinct.
        screen,half,quarter,strip,meta=BANK_TABLES[bank]
        base=bank*0x4000-0x8000
        for i in range((half-screen)//2):
            out[base+screen+i*2:base+screen+i*2+2]=bytes((i%200,(i+5)%200))
        for i in range((quarter-half)//2):
            out[base+half+i*2:base+half+i*2+2]=bytes(((i*3)%250,(i*3+1)%250))
        for i in range((strip-quarter)//8):
            out[base+quarter+i*8:base+quarter+i*8+8]=bytes((i*7+j)%250 for j in range(8))
        for i in range((meta-strip)//7):
            out[base+strip+i*7:base+strip+i*7+7]=bytes((i*11+j)%250 for j in range(7))
        for i in range(256):
            for j in range(4):
                val=(i*3+j)%448
                at=base+meta+i*8+j*2
                out[at:at+2]=val.to_bytes(2,'little')
        layout=base+0xB000
        for section in range(sections+2):
            out[layout+section*3:layout+section*3+3]=bytes(((section*3+k)%180 for k in range(3)))
    for name,level in LEVELS:
        pos=0x50D8+4*level
        out[pos:pos+4]=(0xB000).to_bytes(2,'little')+bytes([sections,0])
    for level in range(21):
        for kind,ptr,base in (('enemy',0xA500+4*level,0x12500+4*level),
                              ('egg',0x5800+2*level,0x5800+2*level),
                              ('event',0x5200+8*level,0x5200+8*level)):
            table=LIST_TABLES[kind]+level*2
            out[table:table+2]=ptr.to_bytes(2,'little')
            term=TERMINATORS[kind]
            out[base:base+len(term)]=term
    # Warp-exit table uses empty lists and the correct pointer boundaries.
    for i in range(8):out[0x31E8+2*i:0x31EA+2*i]=(0x31F8).to_bytes(2,'little')
    out[0x31F8:0x3218]=b'\x00'*0x20
    out[0x7FFA:0x7FFC]=checksum(out).to_bytes(2,'little')
    return bytes(out)

if __name__=='__main__':
    from pathlib import Path
    Path('/tmp/psycho_fox_synthetic.sms').write_bytes(synthetic_rom())
