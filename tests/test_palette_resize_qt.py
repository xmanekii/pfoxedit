"""Qt regression test: expanding a palette must not strand items at the right.

Run with QT_QPA_PLATFORM=offscreen python -m pytest -q.  No ROM required.
"""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtWidgets as W

from ui_widgets import CompactObjectGrid, ResponsiveBrushGrid
from brush_gallery_logic import grid_columns, CELL_HEIGHT


@pytest.mark.parametrize('grid_class,count', [
    (CompactObjectGrid, 12),
    (ResponsiveBrushGrid, 128),
])
def test_palette_rewraps_when_expanded_then_shrunk(grid_class, count):
    app = W.QApplication.instance() or W.QApplication([])
    wrapper = W.QScrollArea()
    wrapper.setWidgetResizable(True)
    holder = W.QWidget()
    layout = W.QVBoxLayout(holder)
    grid = grid_class()
    for i in range(count):
        grid.addItem(W.QListWidgetItem(f'${i:02X}'))
    if isinstance(grid, CompactObjectGrid):
        grid._resize_grid()
    layout.addWidget(grid)
    layout.addStretch()
    wrapper.setWidget(holder)
    wrapper.show()
    try:
        for width in (240, 680, 230, 450, 205, 800, 240):
            wrapper.resize(width, 550)
            for _ in range(4):
                app.processEvents()
            # Reflow must consider the *current* viewport, not any older
            # width used before the panel was dragged narrower.
            viewport_width = grid.viewport().width()
            if isinstance(grid, CompactObjectGrid):
                cols = max(1, viewport_width // grid.CELL_WIDTH)
                rows = (count + cols - 1) // cols
                assert grid.gridSize().width() == grid.CELL_WIDTH
                assert grid.height() >= rows * grid.CELL_HEIGHT
            else:
                _, expected_width = grid_columns(max(1, viewport_width - 9))
                assert grid.gridSize().width() == max(1, expected_width - 2)
                assert grid.gridSize().height() == CELL_HEIGHT
            # Qt must have wrapped every item into the available width.
            # The compact grid has all rows exposed by the outer scroll area;
            # the larger screen gallery scrolls internally.
            grid.doItemsLayout()
            for i in range(grid.count()):
                rect = grid.visualItemRect(grid.item(i))
                if rect.isEmpty():
                    continue  # batched icon views may defer offscreen items
                assert rect.left() >= 0, (width, i, rect)
                assert rect.right() < viewport_width, (width, i, rect)
                if isinstance(grid, CompactObjectGrid):
                    assert rect.bottom() < grid.viewport().height(), (width, i, rect)
    finally:
        wrapper.close()


def test_real_level_sidebar_shrinks_instead_of_scrolling_horizontally():
    """Reproduce the Levels screenshot: shrink after expanding the splitter.

    Testing a bare grid is insufficient: the bug was that *other controls*
    imposed a wider minimum size on the outer scroll-area content, so grids
    laid out correctly inside a sidebar that extended offscreen.
    """
    from ui_levels import LevelPanel
    from qt_theme import use_theme

    app = W.QApplication.instance() or W.QApplication([])
    use_theme(app)
    panel = LevelPanel(object())  # construction needs no ROM
    grids = (panel.screen_gallery, panel.enemy_grid, panel.boss_grid,
             panel.egg_grid, panel.event_grid)
    for grid in grids:
        for i in range(14):
            grid.addItem(W.QListWidgetItem(f'${i:02X}'))
        if isinstance(grid, CompactObjectGrid):
            grid._resize_grid()

    panel.resize(1480, 900)
    panel.show()
    try:
        for left_width in (440, 190, 630, 185, 315, 185):
            panel.level_split.setSizes([left_width, 1480-left_width-270, 270])
            for _ in range(6):
                app.processEvents()

            area = panel.palettes_scroll
            content = panel.palettes_content
            # A wide child widget with a clipped horizontal scrollbar would
            # pass the older isolated-grid tests, but must fail here.
            assert content.width() <= area.viewport().width() + 1, (
                left_width, content.width(), area.viewport().width())
            assert area.horizontalScrollBar().maximum() == 0
            for grid in grids:
                grid.doItemsLayout()
                for i in range(grid.count()):
                    rect = grid.visualItemRect(grid.item(i))
                    if rect.isEmpty():
                        continue
                    assert rect.right() < grid.viewport().width(), (
                        left_width, type(grid).__name__, i, rect)
                    if isinstance(grid, CompactObjectGrid):
                        assert rect.bottom() < grid.viewport().height(), (
                            left_width, type(grid).__name__, i, rect)
    finally:
        panel.close()
