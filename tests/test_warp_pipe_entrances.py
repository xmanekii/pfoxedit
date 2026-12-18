from types import SimpleNamespace as NS

from pfox.rom.overlays import warp_pipe_entrances


def test_pipe_pairs_require_order_adjacency_and_same_row():
    screens={(s,b): [[0]*16 for _ in range(14)]
             for s in range(3) for b in range(3)}
    screens[0,0][2][3:5]=[0x98,0x99]
    screens[0,1][2][3:5]=[0x98,0x99]
    screens[0,0][4][3:5]=[0x99,0x98]
    screens[0,0][5][4]=0x99
    screens[0,2][0][15]=0x98
    screens[1,2][0][0]=0x99
    screens[1,0][0][15]=0x98
    screens[2,0][0][0]=0x99  # guard section
    model=NS(current_level=0x15, descriptors={0x15:NS(guard_start=2)},
             get_screen=lambda d,s,b:NS(meta=screens[s,b]))
    assert warp_pipe_entrances(model)=={48:[32,256],240:[448]}
    model.current_level=0
    assert warp_pipe_entrances(model)=={}
