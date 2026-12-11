"""Benchmark core painting and cached artwork with a non-playable fixture.

Run from the project directory with ``python devtools/benchmark_painting.py``.
These are non-GUI, CPU-only measurements, not Qt responsiveness timings.
"""
from __future__ import annotations

import statistics
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from devtools.synthetic_rom import synthetic_rom
from editor_core import EditorDocument
from structure_library import LibraryRenderer


def measure(label, action, repetitions=25):
    timings=[]
    for _ in range(repetitions):
        start=perf_counter()
        action()
        timings.append((perf_counter()-start)*1_000)
    print(f'{label:<35s} {statistics.median(timings):8.3f} ms median '
          f'({min(timings):.3f}–{max(timings):.3f} ms)')


def main():
    doc=EditorDocument(synthetic_rom(sections=24))
    renderer=LibraryRenderer(None,doc.library(),rom_bytes=doc.build_rom())
    renderer.render(5,'Screen',0,'1')
    palette_ids=list(doc.library().ids(5,'Screen'))
    for ident in palette_ids:
        renderer.render(5,'Screen',ident,'1')

    next_screen=[0]
    def screen_paint():
        next_screen[0]^=1
        ident=60+next_screen[0]
        doc.plan_operation('paint_screen',0,4,1,ident)
        doc.paint_screen(0,4,1,ident)
        renderer.update_index(doc.library(),definitions_changed=False)
        renderer.render(5,'Screen',ident,'1')
    measure('Screen plan + edit + index + art',screen_paint)

    next_child=[0]
    def structure_paint():
        next_child[0]^=1
        ident=32+next_child[0]
        doc.plan_operation('paint_structure',5,'Screen',0,0,ident)
        doc.paint_structure(5,'Screen',0,0,ident)
        renderer.update_index(doc.library())
        renderer.render(5,'Screen',0,'1')
    measure('Structure plan + edit + art',structure_paint)

    measure('Cached screen gallery lookup',
            lambda:[renderer.render(5,'Screen',i,'1') for i in palette_ids],8)
    print('\nExcludes Qt event handling, pixel transfers and scene updates; '
          'measure those in an actual GUI session before distribution.')


if __name__=='__main__':
    main()
