"""Checks gallery and sidebar wrapping at different viewport widths."""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
pytest.importorskip('PyQt6.QtWidgets')
from PyQt6 import QtWidgets as W, QtCore as C

from pfox.gui.ui_widgets import CompactObjectGrid, ResponsiveBrushGrid
from pfox.support.gallery_zoom import thumbnail_cell_size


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
                # Resizing wraps cells, without distributing spare width.
                assert grid.gridSize() == grid.iconSize().grownBy(
                    C.QMargins(4, 11, 4, 11))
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
    """Ensure splitter resizing also shrinks the outer palette container."""
    from pfox.gui.ui_levels import LevelPanel
    from pfox.gui.qt_theme import use_theme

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
            # Verify the container itself shrinks, not only the item grid.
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


def test_fixed_gaps_in_screens_and_structure_galleries():
    """Both gallery classes keep their geometry when only viewport width varies."""
    from pfox.gui.ui_widgets import DefinitionGallery
    from pfox.support.gallery_zoom import scaled_size

    app = W.QApplication.instance() or W.QApplication([])
    for cls, default_icon in ((ResponsiveBrushGrid, (56, 58)),
                              (DefinitionGallery, (76, 68))):
        grid = cls()
        grid.setViewMode(W.QListView.ViewMode.IconMode)
        for i in range(32):
            grid.addItem(W.QListWidgetItem(f'${i:02X}'))
        grid.show()
        try:
            for zoom in (70, 100, 150, 200, 300):
                iw, ih = scaled_size(*default_icon, zoom)
                cw, ch = thumbnail_cell_size(iw, ih)
                if isinstance(grid, ResponsiveBrushGrid):
                    grid.set_thumbnail_metrics(iw, ih, cw, ch)
                else:
                    grid.set_zoom_metrics(iw, ih, cw, ch)
                for width in (max(240, cw + 22), 400, 680):
                    grid.resize(width, 360)
                    for _ in range(4):
                        app.processEvents()
                    assert grid.gridSize() == C.QSize(cw, ch)
                    assert grid.iconSize() == C.QSize(iw, ih)
                    assert grid.spacing() == 2
                    rect = grid.visualItemRect(grid.item(0))
                    assert not rect.isEmpty()
                    assert rect.left() <= 5  # Starts at the left, not centred.
        finally:
            grid.close()


def test_structures_left_sidebar_expands_and_child_gallery_stays_compact():
    """A wide definition browser and 300%-zoom child palette need no ROM."""
    from types import SimpleNamespace
    from pfox.gui.ui_structures import StructureEditor
    from pfox.support.structure_view_preferences import StructureViewPreferences
    from pfox.support.gallery_zoom import scaled_size

    app = W.QApplication.instance() or W.QApplication([])
    prefs = StructureViewPreferences()
    panel = SimpleNamespace(view_preferences={'Screen': prefs},
                            tilesheet_worlds={5: '1'})
    owner = SimpleNamespace(parent_panel=panel, go_back=lambda: None,
                            go_forward=lambda: None)
    pane = StructureEditor(SimpleNamespace(document=None), owner, 5, 'Screen')
    pane.resize(1800, 850)
    pane.show()
    try:
        assert pane.gallery_wrap.maximumWidth() == 850
        pane.main_split.setSizes([800, 650, 280])
        for _ in range(5):
            app.processEvents()
        assert pane.gallery_wrap.width() > 430

        prefs.definition_zoom = 300
        prefs.child_zoom = 300
        pane.apply_shared_gallery_zooms()
        for _ in range(4):
            app.processEvents()

        dw, dh = scaled_size(76, 68, 300)
        assert pane.gallery.gridSize() == C.QSize(*thumbnail_cell_size(dw, dh))
        assert pane.gallery_wrap.minimumWidth() >= pane.gallery.gridSize().width() + 14

        bw, bh = scaled_size(56, 58, 300)
        assert pane.brush_gallery.iconSize() == C.QSize(bw, bh)
        assert pane.brush_gallery.gridSize() == C.QSize(*thumbnail_cell_size(bw, bh))
        assert pane.brush_gallery.spacing() == 2
        assert pane.brush_gallery.frameShape() == W.QFrame.Shape.NoFrame
        assert pane.brush_gallery.parentWidget().layout().contentsMargins().left() == 3
    finally:
        pane.close()


def test_structures_tall_thumbnails_use_tight_icons_and_fixed_cells():
    """Both Structures galleries use real aspect ratios, without letterboxing."""
    from types import SimpleNamespace
    from pfox.gui.ui_structures import StructureEditor
    from pfox.support.structure_view_preferences import StructureViewPreferences
    from pfox.support.gallery_zoom import (
        fitted_structure_icon_size, structure_thumbnail_cell_size, scaled_size,
    )
    from pfox.rom.structure_library import LAYERS

    app = W.QApplication.instance() or W.QApplication([])
    for kind in ('Halfscreen', 'Quarterscreen', 'Strip'):
        prefs = StructureViewPreferences()
        panel = SimpleNamespace(view_preferences={kind: prefs},
                                tilesheet_worlds={5: '1'})
        owner = SimpleNamespace(parent_panel=panel, go_back=lambda: None,
                                go_forward=lambda: None)
        pane = StructureEditor(SimpleNamespace(document=None), owner, 5, kind)
        try:
            for zoom in (100, 200, 300):
                prefs.definition_zoom = zoom
                prefs.child_zoom = zoom
                pane.apply_shared_gallery_zooms()
                box = scaled_size(76, 68, zoom)
                icon = fitted_structure_icon_size(kind, *box,
                                                  fractional=zoom != 100)
                assert pane.gallery.iconSize() == C.QSize(*icon)
                assert pane.gallery.gridSize() == C.QSize(
                    *structure_thumbnail_cell_size(kind, *icon))
                childkind = LAYERS[LAYERS.index(kind) + 1]
                child_box = scaled_size(56, 58, zoom)
                child_icon = fitted_structure_icon_size(childkind, *child_box,
                                                        fractional=zoom != 100)
                assert pane.brush_gallery.iconSize() == C.QSize(*child_icon)
                assert pane.brush_gallery.gridSize() == C.QSize(
                    *structure_thumbnail_cell_size(childkind, *child_icon))
        finally:
            pane.close()
