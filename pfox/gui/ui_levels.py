"""Level canvas, paint palettes, and gameplay-object markers."""
from __future__ import annotations

from PyQt6 import QtWidgets as W, QtGui as G, QtCore as C

from pfox.rom.editor_core import EditError, ENEMY_TYPES, BOSS_IDS
from pfox.rom.structure import LEVELS
from pfox.rom.structure_library import bank_for_level
from pfox.rom.overlays import parse_level, egg_tiles_for_level, warp_pipe_entrances, EVENT_TYPES, EGG_TYPES
from pfox.gui.qt_graphics import pil_pixmap
from pfox.support.egg_render_geometry import egg_sprite_top_left
from pfox.support.void_geometry import void_metatile_cells, mark_void_tiles, void_thumbnail, VOID_PURPLE, VOID_SELECTED
from pfox.support.gui_geometry import snap_for_tool
from pfox.support.boss_artwork import BOSS_MARKER_Y, boss_art_origin, snap_boss_marker
from pfox.support.level_screen_gallery import present_screen_counts, screen_palette_ids
from pfox.support.gallery_zoom import change_zoom as step_gallery_zoom, scaled_size, thumbnail_cell_size, MIN_ZOOM, MAX_ZOOM, DEFAULT_LEVEL_SCREEN_ZOOM
from pfox.support.appearance_preferences import APPEARANCE_DEFAULTS, draw_egg_line
from pfox.support.editor_interactions import should_paint_screen
from pfox.support.object_drag import movable_record, drag_position, shifted_event_trigger
from pfox.support.fox_spawn import atlas_spawn_y, snapped_spawn_band
from pfox.support.event_artwork import (
    LEVEL_ART_EVENTS, PISTON_SPACING, event_art_origin, event_art_positions,
    event_art_bounds, STAIRCASE_IDS, staircase_steps,
)



from pfox.gui.ui_widgets import AlignedXSpin, EventParameterSpin, hex_spin, qlabel, section_label, scene_text, palette_icon, ResponsiveBrushGrid, CompactObjectGrid, ArtworkPreview, PixelView

EVENT_BORDER_COLOUR = '#7AD1CF'
EVENT_SELECTED_COLOUR = '#FFE04D'
FOX_BORDER_COLOUR = '#95E6A1'
BOSS_GUIDE_COLOUR = '#E89BDF'
FOX_SELECTED_COLOUR = '#FFAA35'
WARP_BORDER_COLOUR = '#BDB1F5'
WARP_SELECTED_COLOUR = EVENT_SELECTED_COLOUR
WARP_TEXT_COLOUR = '#CFC6FC'

class LevelPanel(W.QWidget):
    """Artwork, gameplay overlay, paint palettes and record inspector."""
    def __init__(self,host):
        super().__init__()
        self.host=host
        self.level=0
        self.tool='Select'
        self.zoom_values=[.25,.5,1,2,3,4]
        self.zoom_index=2
        self.record_items=[]
        self.selected=None
        self.ghost=None
        self.hover_pos=None
        self.palette_buttons={}
        self.screen_brush_selected=False
        self._ctrl_in_canvas=False
        self._needs_render=False
        self._object_drag=None
        settings=getattr(host,'settings',None)
        zoom=settings.value('levels/screens_zoom',DEFAULT_LEVEL_SCREEN_ZOOM,type=int) if settings else DEFAULT_LEVEL_SCREEN_ZOOM
        self.screen_zoom=max(MIN_ZOOM,min(MAX_ZOOM,zoom))
        fraction=settings.value('levels/screens_height_percent',55,type=int) if settings else 55
        self._screens_height_percent=max(20,min(80,fraction))
        self._build()

    def _build(self):
        outer=W.QVBoxLayout(self)
        outer.setContentsMargins(6,6,6,6)
        toolbar=W.QHBoxLayout()
        toolbar.addWidget(qlabel('Stage'))
        self.level_box=W.QComboBox()
        self.level_box.addItems([f'[${index:02X}] {name.split(" [", 1)[0]}'
                                 for name, index in LEVELS])
        self.level_box.setMinimumWidth(120)
        self.level_box.currentIndexChanged.connect(self.change_level)
        toolbar.addWidget(self.level_box)
        toolbar.addSpacing(12)
        self.zoom_out=W.QPushButton('−')
        self.zoom_out.clicked.connect(lambda:self.adjust_zoom(-1))
        toolbar.addWidget(self.zoom_out)
        self.zoom_box=W.QComboBox()
        self.zoom_box.addItems(['25%','50%','100%','200%','300%','400%'])
        self.zoom_box.setCurrentIndex(self.zoom_index)
        self.zoom_box.currentIndexChanged.connect(self.change_zoom)
        toolbar.addWidget(self.zoom_box)
        self.zoom_in=W.QPushButton('+')
        self.zoom_in.clicked.connect(lambda:self.adjust_zoom(1))
        toolbar.addWidget(self.zoom_in)
        toolbar.addSpacing(10)
        self.show_objects=W.QCheckBox('Object overlays')
        self.show_objects.setChecked(True)
        self.show_objects.toggled.connect(self.render)
        toolbar.addWidget(self.show_objects)
        toolbar.addStretch()
        self.stage_hint=qlabel('Top, middle and bottom bands · right-click drag to pan',muted=True)
        toolbar.addWidget(self.stage_hint)
        outer.addLayout(toolbar)

        split=W.QSplitter(C.Qt.Orientation.Horizontal)
        outer.addWidget(split,1)
        sidebar=W.QSplitter(C.Qt.Orientation.Vertical)
        sidebar.setMinimumWidth(185)
        sidebar.setMaximumWidth(850)
        sidebar.setChildrenCollapsible(False)
        palettes_scroll=W.QScrollArea()
        palettes_scroll.setWidgetResizable(True)
        palettes_scroll.setMinimumWidth(185)
        palettes_scroll.setMaximumWidth(850)
        # The palette container must shrink to the splitter width for grid wrapping.
        palettes_scroll.setHorizontalScrollBarPolicy(
            C.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        palettes=W.QWidget()
        palettes.setMinimumWidth(0)
        palettes.setSizePolicy(W.QSizePolicy.Policy.Ignored,
                               W.QSizePolicy.Policy.Preferred)
        v=W.QVBoxLayout(palettes)
        v.setSizeConstraint(W.QLayout.SizeConstraint.SetNoConstraint)
        v.setSpacing(4)
        v.setContentsMargins(4,4,4,4)
        def flexible_group(title):
            # Text can clip; palette items must remain vertically scrollable.
            group=W.QGroupBox(title)
            group.setMinimumWidth(0)
            group.setSizePolicy(W.QSizePolicy.Policy.Ignored,
                                W.QSizePolicy.Policy.Preferred)
            return group
        g=flexible_group('Screens')
        g.setMinimumHeight(185)
        h=W.QVBoxLayout(g)
        h.setSizeConstraint(W.QLayout.SizeConstraint.SetNoConstraint)
        h.setContentsMargins(3,7,3,6)
        h.setSpacing(2)
        # Preserve a numeric brush selection alongside the icon palette.
        self.screen_id=hex_spin()
        self.screen_usage=qlabel('')
        self.screen_usage.setWordWrap(True)
        h.addWidget(self.screen_usage)
        self.screen_filter=W.QLineEdit()
        self.screen_filter.setPlaceholderText('Filter hex IDs  ·  e.g. 1A')
        self.screen_filter.setClearButtonEnabled(True)
        self.screen_filter.textChanged.connect(lambda _text:self.refresh_screen_gallery())
        h.addWidget(self.screen_filter)
        self.screen_only_present=W.QCheckBox('Present in level')
        self.screen_only_present.toggled.connect(lambda _checked:self.refresh_screen_gallery())
        h.addWidget(self.screen_only_present)
        self.screen_gallery=ResponsiveBrushGrid()
        self.screen_gallery.verticalScrollBar().setSingleStep(16)
        self.screen_gallery.setMinimumHeight(105)
        self.screen_gallery.itemClicked.connect(
            lambda item:self.select_screen_brush(item.data(C.Qt.ItemDataRole.UserRole)))
        self.screen_gallery.itemDoubleClicked.connect(self.open_gallery_screen)
        h.addWidget(self.screen_gallery,1)
        self.screen_gallery_hint=qlabel('All screens in this bank are shown by default')
        self.screen_gallery_hint.setWordWrap(True)
        zoom_row=W.QHBoxLayout()
        zoom_row.setContentsMargins(0,0,0,0)
        zoom_row.setSpacing(5)
        zoom_row.addStretch(1)
        zoom_in=W.QToolButton()
        zoom_in.setText('+')
        zoom_in.setToolTip('Zoom in screen thumbnails')
        zoom_in.clicked.connect(lambda:self.adjust_screen_zoom(1))
        zoom_row.addWidget(zoom_in)
        self.screen_zoom_label=qlabel(f'{self.screen_zoom}%')
        self.screen_zoom_label.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
        self.screen_zoom_label.setMinimumWidth(48)
        zoom_row.addWidget(self.screen_zoom_label)
        zoom_out=W.QToolButton()
        zoom_out.setText('−')
        zoom_out.setToolTip('Zoom out screen thumbnails')
        zoom_out.clicked.connect(lambda:self.adjust_screen_zoom(-1))
        zoom_row.addWidget(zoom_out)
        zoom_row.addStretch(1)
        h.addLayout(zoom_row)
        self._apply_screen_zoom_metrics()
        self.screen_id.valueChanged.connect(lambda _=None:self._update_screen_hint())
        self._screen_icons={}
        self._screen_icon_versions={}
        self._screen_icons_key=None
        self._gallery_counts=None
        self._gallery_counts_key=None
        sidebar.addWidget(g)
        self.screens_group=g

        g=flexible_group('Enemies')
        h=W.QVBoxLayout(g)
        h.setSizeConstraint(W.QLayout.SizeConstraint.SetNoConstraint)
        h.setContentsMargins(6,7,6,6)
        h.setSpacing(2)
        self.enemy_box=W.QComboBox()
        for type_id in ENEMY_TYPES:
            if type_id not in BOSS_IDS:
                self.enemy_box.addItem(f'${type_id:02X} · Enemy',type_id)
        self.enemy_box.currentIndexChanged.connect(lambda _i:self._update_brush_hover())
        # Keep the ID combobox for keyboard access alongside the icon palette.
        self.enemy_box.setVisible(False)  # Keyboard-accessible ID selection.
        self.enemy_grid=CompactObjectGrid()
        self.enemy_grid_layout=self.enemy_grid
        self.enemy_grid.itemClicked.connect(
            lambda item,k='Enemy':self.select_object_brush(k,item.data(C.Qt.ItemDataRole.UserRole)))
        h.addWidget(self.enemy_grid)
        v.addWidget(g)

        g=flexible_group('Egg content')
        h=W.QVBoxLayout(g)
        h.setSizeConstraint(W.QLayout.SizeConstraint.SetNoConstraint)
        h.setContentsMargins(6,7,6,6)
        h.setSpacing(2)
        self.egg_box=W.QComboBox()
        self.egg_box.addItem('Empty egg · remove reward assignment',None)
        for key,name in EGG_TYPES.items():self.egg_box.addItem(f'${key:02X} · {name}',key)
        self.egg_box.currentIndexChanged.connect(lambda _i:self._update_brush_hover())
        self.egg_box.setVisible(False)  # Keyboard-accessible ID selection.
        self.egg_grid=CompactObjectGrid()
        self.egg_grid_layout=self.egg_grid
        self.egg_grid.itemClicked.connect(
            lambda item,k='Egg':self.select_object_brush(k,item.data(C.Qt.ItemDataRole.UserRole)))
        h.addWidget(self.egg_grid)
        v.addWidget(g)

        g=flexible_group('Event objects')
        h=W.QVBoxLayout(g)
        h.setSizeConstraint(W.QLayout.SizeConstraint.SetNoConstraint)
        h.setContentsMargins(6,7,6,6)
        h.setSpacing(2)
        self.event_box=W.QComboBox()
        for key,name in EVENT_TYPES.items():self.event_box.addItem(f'${key:02X} · {name}',key)
        self.event_box.currentIndexChanged.connect(lambda _i:self._update_brush_hover())
        self.event_box.setVisible(False)  # Keyboard-accessible ID selection.
        self.event_grid=CompactObjectGrid()
        self.event_grid_layout=self.event_grid
        self.event_grid.itemClicked.connect(
            lambda item,k='Event':self.select_object_brush(k,item.data(C.Qt.ItemDataRole.UserRole)))
        h.addWidget(self.event_grid)
        v.addWidget(g)

        g=flexible_group('Bosses')
        h=W.QVBoxLayout(g)
        h.setSizeConstraint(W.QLayout.SizeConstraint.SetNoConstraint)
        h.setContentsMargins(6,7,6,6)
        h.setSpacing(2)
        self.boss_box=W.QComboBox()
        for ident in BOSS_IDS:self.boss_box.addItem(f'${ident:02X} · Boss archetype',ident)
        self.boss_box.currentIndexChanged.connect(lambda _i:self._update_brush_hover())
        self.boss_box.setVisible(False)  # Keyboard-accessible ID selection.
        self.boss_grid=CompactObjectGrid()
        self.boss_grid_layout=self.boss_grid
        self.boss_grid.itemClicked.connect(
            lambda item,k='Boss':self.select_object_brush(k,item.data(C.Qt.ItemDataRole.UserRole)))
        h.addWidget(self.boss_grid)
        v.addWidget(g)

        v.addStretch(1)
        palettes_scroll.setWidget(palettes)
        self.palettes_scroll=palettes_scroll
        self.palettes_content=palettes
        self.level_split=split
        sidebar.addWidget(palettes_scroll)
        sidebar.setStretchFactor(0,5)
        sidebar.setStretchFactor(1,4)
        sidebar.setSizes([self._screens_height_percent*5,
                          (100-self._screens_height_percent)*5])
        sidebar.splitterMoved.connect(self._remember_screen_split)
        self.sidebar_split=sidebar
        split.addWidget(sidebar)
        self.canvas=PixelView(wheel_zoom=False)
        self.canvas.clicked.connect(self.click_canvas)
        self.canvas.double_clicked.connect(self.open_screen_on_double_click)
        self.canvas.hovered.connect(self.move_ghost)
        self.canvas.control_key_changed.connect(self._canvas_control_changed)
        self.canvas.pointer_left.connect(self.hide_ghost)
        for key, direction in (('Ctrl++', 1), ('Ctrl+=', 1), ('Ctrl+-', -1)):
            shortcut=G.QShortcut(G.QKeySequence(key), self)
            shortcut.setContext(C.Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda step=direction:self.adjust_zoom(step))
        self.canvas.drag_predicate=self._may_drag_record
        self.canvas.drag_started.connect(self._start_object_drag)
        self.canvas.drag_moved.connect(self._move_object_drag)
        self.canvas.drag_finished.connect(self._finish_object_drag)
        self.canvas.drag_cancelled.connect(self._cancel_object_drag)
        split.addWidget(self.canvas)

        inspector=W.QWidget()
        inspector.setMinimumWidth(235)
        inspector.setMaximumWidth(460)
        iv=W.QVBoxLayout(inspector)
        iv.addWidget(section_label('Selected to draw'))
        self.selected_screen_name=qlabel('None selected')
        self.selected_screen_name.setWordWrap(True)
        iv.addWidget(self.selected_screen_name)
        self.selected_screen_preview=ArtworkPreview(integer_scale=True)
        self.selected_screen_preview.setToolTip('Click to open this screen in Structures')
        self.selected_screen_preview.activated.connect(self.browse_screens)
        iv.addWidget(self.selected_screen_preview)
        iv.addWidget(section_label('Selection / ROM record'))
        self.info=W.QPlainTextEdit()
        self.info.setReadOnly(True)
        self.info.setPlaceholderText('None selected')
        self.info.setFont(G.QFont('DejaVu Sans Mono',9))
        iv.addWidget(self.info,2)
        fields=W.QGroupBox('Edit selected placement')
        form=W.QFormLayout(fields)
        self.edit_x=AlignedXSpin()
        self.edit_y=W.QSpinBox();self.edit_y.setRange(0,671)
        self.edit_type=hex_spin()
        self.edit_trigger=hex_spin(0,0xFFFF)
        self.edit_trigger.setReadOnly(True)
        self.edit_trigger.setButtonSymbols(W.QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.edit_param=EventParameterSpin()
        form.addRow('World X',self.edit_x)
        form.addRow('Atlas Y',self.edit_y)
        self.type_label=W.QLabel('Type / contents')
        form.addRow(self.type_label,self.edit_type)
        form.addRow('Trigger X',self.edit_trigger)
        self.param_label=W.QLabel('Event byte 7')
        form.addRow(self.param_label,self.edit_param)
        self.edit_type.valueChanged.connect(self._update_event_parameter)
        self.edit_x.valueChanged.connect(self._update_trigger_preview)
        iv.addWidget(fields)
        self.apply_button=W.QPushButton('Apply record changes')
        self.apply_button.clicked.connect(self.apply_record)
        iv.addWidget(self.apply_button)
        self.delete_button=W.QPushButton('Delete selected record')
        self.delete_button.clicked.connect(self.delete_selected)
        iv.addWidget(self.delete_button)
        self.delete_shortcut=G.QShortcut(G.QKeySequence(C.Qt.Key.Key_Delete),self)
        self.delete_shortcut.setContext(C.Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.delete_shortcut.activated.connect(self.delete_keyboard_selection)
        self.escape_shortcut=G.QShortcut(G.QKeySequence(C.Qt.Key.Key_Escape),self)
        self.escape_shortcut.setContext(C.Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.escape_shortcut.activated.connect(self.clear_brush)
        self._record_fields=(self.edit_x,self.edit_y,self.edit_type,
                             self.edit_trigger,self.edit_param)
        self._record_inputs=tuple(field.findChild(W.QLineEdit)
                                  for field in self._record_fields)
        for field,editor in zip(self._record_fields,self._record_inputs):
            field.installEventFilter(self)
            if editor is not None:
                editor.installEventFilter(self)
        iv.addStretch(1)
        split.addWidget(inspector)
        split.setChildrenCollapsible(False)
        split.setStretchFactor(0,3)
        split.setStretchFactor(1,7)
        split.setStretchFactor(2,2)
        split.setSizes([400,850,310])

    def _fill_icon_grid(self,grid,kind,ids,box,maxcols=0):
        """Compact, width-aware icon palette. No fixed number of columns."""
        grid.blockSignals(True)
        grid.clear()
        rom=self.host.document.build_rom()
        for ident in ids:
            category=('boss' if kind=='Boss' else
                      'enemy' if kind=='Enemy' or (kind=='Egg' and ident in (6,7))
                      else 'egg' if kind=='Egg' else 'event')
            actual=ident-6 if kind=='Egg' and ident in (6,7) else ident
            pair=self._sprite(rom,category,actual,palette_icon=True) if ident is not None else None
            sprite=pair[0] if pair else None
            border={'Enemy':'#B780EE','Boss':'#E89BDF',
                    'Egg':'#F2747C','Event':'#7AD1CF'}[kind]
            icon=palette_icon(sprite,border=border,size=40)
            tag='∅' if ident is None else f'${ident:02X}'
            item=W.QListWidgetItem(icon,tag)
            item.setTextAlignment(C.Qt.AlignmentFlag.AlignCenter)
            item.setData(C.Qt.ItemDataRole.UserRole,ident)
            j=box.findData(ident)
            item.setToolTip(box.itemText(j) if j>=0 else tag)
            grid.addItem(item)
            if self.tool==kind and box.currentData()==ident:item.setSelected(True)
        grid.blockSignals(False)
        grid._resize_grid()

    def select_object_brush(self,kind,ident):
        for other in ('Enemy','Boss','Egg','Event'):
            if other!=kind:
                getattr(self,other.lower()+'_grid').clearSelection()
        box=getattr(self,kind.lower()+'_box')
        i=box.findData(ident)
        if i>=0:box.setCurrentIndex(i)
        self.set_tool(kind)

    def refresh_palettes(self):
        if not self.host.document:return
        self._fill_icon_grid(self.enemy_grid,'Enemy',
                             [self.enemy_box.itemData(i) for i in range(self.enemy_box.count())],self.enemy_box)
        self._fill_icon_grid(self.boss_grid,'Boss',
                             [self.boss_box.itemData(i) for i in range(self.boss_box.count())],self.boss_box)
        self._fill_icon_grid(self.egg_grid,'Egg',
                             [self.egg_box.itemData(i) for i in range(self.egg_box.count())],self.egg_box)
        self._fill_icon_grid(self.event_grid,'Event',
                             [self.event_box.itemData(i) for i in range(self.event_box.count())],self.event_box)

    def _update_brush_hover(self):
        self._update_draw_preview()
        if self.hover_pos is not None and self.tool!='Select':
            self.move_ghost(*self.hover_pos)

    def _ghost_image(self):
        if self.tool=='Screen':
            try:
                bank=bank_for_level(self.level)
                world='warp' if self.level>=0x15 else str(self.level//3+1)
                ident=self.screen_id.value()
                pic=self.host.renderer().render(bank,'Screen',ident,world)
                cells=void_metatile_cells(self.host.index(),bank,'Screen',ident)
                return ((pil_pixmap(mark_void_tiles(pic,cells)),None),'#E6E6E6')
            except (ValueError,IndexError):return None,'#E6E6E6'
        if self.tool in ('Enemy','Egg','Event'):
            typ={'Enemy':self.enemy_box,
                 'Egg':self.egg_box,'Event':self.event_box}[self.tool].currentData()
            if typ is None:return None,'#EF6D70'
            kind=('enemy' if self.tool=='Enemy' or (self.tool=='Egg' and typ in (6,7))
                  else 'egg' if self.tool=='Egg' else 'event')
            idx=(typ-6 if self.tool=='Egg' and typ in (6,7) else typ)
            pair=(self._sprite(self.host.document.build_rom(),kind,idx)
                  if kind!='event' or (idx in LEVEL_ART_EVENTS and
                                       self.appearance_enabled('event_sprites')) else None)
            return pair,{'Enemy':'#FF56CB',
                         'Egg':'#EF6D70','Event':'#7AD1CF'}[self.tool]
        return None,'#F5ACEE'

    def _screen_control_held(self):
        return bool(W.QApplication.keyboardModifiers() &
                    C.Qt.KeyboardModifier.ControlModifier) or self._ctrl_in_canvas

    def _canvas_control_changed(self,pressed):
        self._ctrl_in_canvas=bool(pressed)
        if self.hover_pos is not None:
            self.move_ghost(*self.hover_pos)

    def hide_ghost(self):
        self.hover_pos=None
        if self.ghost is not None:
            self.canvas.scene().removeItem(self.ghost)
            self.ghost=None

    def move_ghost(self,x,y):
        self.hover_pos=(x,y)
        if self.ghost is not None:
            self.canvas.scene().removeItem(self.ghost)
            self.ghost=None
        if (not self.host.document or self.tool=='Select' or not 0<=y<672
                or not 0<=x<self.current_model.descriptors[self.level].guard_start*256):
            return
        if self.tool=='Screen' and not self._screen_control_held():
            return
        snapx,snapy=snap_for_tool(self.tool,x,y, event_type=self.event_box.currentData() if self.tool=='Event' else None)
        scene=self.canvas.scene()
        if self.tool=='Boss':
            self._draw_boss_ghost(scene, x, y)
            return
        sprite_info,color=self._ghost_image()
        if sprite_info is not None:
            sprite,recipe=sprite_info
            it=scene.addPixmap(sprite)
            if self.tool=='Egg':
                ident=self.egg_box.currentData()
                px,py=egg_sprite_top_left(snapx,snapy,ident,recipe)
                it.setPos(px,py)
            elif recipe:
                if self.tool=='Event':
                    it.setPos(*event_art_origin(snapx,snapy,self.event_box.currentData(),recipe))
                else:
                    it.setPos(snapx-recipe['anchor_x'],snapy-recipe['anchor_y'])
            else:
                it.setPos(snapx,snapy)
            self.ghost=it
        else:
            width,height=(256,224) if self.tool=='Screen' else (16,16)
            self.ghost=scene.addRect(snapx,snapy,width,height,
                G.QPen(G.QColor(color),2),G.QBrush(G.QColor(100,100,100,50)))
        self.ghost.setOpacity(.72)
        self.ghost.setZValue(1000)
        self.ghost.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
        if self.tool=='Egg' and draw_egg_line(
                len(getattr(self,'_terrain_eggs',{}).get(snapx,())),
                self.appearance_enabled('aligned_egg_lines_only')):
            px=self.ghost.pos().x();py=self.ghost.pos().y()
            line=W.QGraphicsLineItem(snapx-px,0-py,snapx-px,672-py,self.ghost)
            line.setPen(G.QPen(G.QColor('#EF6D70'),1,C.Qt.PenStyle.DashLine))
            line.setZValue(-1)
            line.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
        if self.tool=='Event' and self.event_box.currentData() in STAIRCASE_IDS:
            for left,top in staircase_steps(snapx,snapy,self.event_box.currentData(),0x60):
                rect=W.QGraphicsRectItem(left-self.ghost.pos().x(),top-self.ghost.pos().y(),16,16,self.ghost)
                rect.setPen(G.QPen(G.QColor(color),1.5))
                rect.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
        if sprite_info is not None and self.tool in ('Enemy','Egg','Event'):
            rect=W.QGraphicsRectItem(self.ghost.boundingRect(),self.ghost)
            rect.setPen(G.QPen(G.QColor(color),1.6))
            rect.setBrush(G.QBrush(C.Qt.BrushStyle.NoBrush))
            if self.tool=='Event':
                # Placement remains visible when artwork is offset from its record.
                mx=snapx-self.ghost.pos().x()
                my=snapy-self.ghost.pos().y()
                if self.event_box.currentData() in PISTON_SPACING:
                    offset=PISTON_SPACING[self.event_box.currentData()]
                    sibling=W.QGraphicsPixmapItem(sprite,self.ghost)
                    sibling.setPos(offset,0)
                    sibling.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
                marker=W.QGraphicsRectItem(mx,my,16,16,self.ghost)
                marker.setPen(G.QPen(G.QColor(color),1.6))
                marker.setBrush(G.QBrush(G.QColor(10,35,35,100)))

    def open_screen_on_double_click(self,x,y,meta):
        if not self.host.document or not 0<=y<672 or x<0:return
        model=self.host.document.view(self.level)
        sec=int(x)//256;band=int(y)//224
        if not 0<=sec<model.descriptors[self.level].guard_start:return
        screen_id=model.section(model.descriptors[self.level],sec)[band]
        bank=bank_for_level(self.level)
        self.host.structures_panel.open_definition(bank,'Screen',screen_id)

    def delete_keyboard_selection(self):
        focus=W.QApplication.focusWidget()
        if isinstance(focus,(W.QLineEdit,W.QPlainTextEdit,W.QTextEdit,W.QAbstractSpinBox)):
            return
        self.delete_selected()

    def clear_brush(self):
        self.screen_brush_selected=False
        for grid in (self.screen_gallery,self.enemy_grid,self.egg_grid,
                     self.event_grid,self.boss_grid):
            grid.clearSelection()
        self.hide_ghost()
        self.set_tool('Select')

    def set_tool(self,tool):
        self.tool=tool
        if tool=='Screen':
            description='Ctrl+click to paint a level screen; click normally to select'
        elif tool=='Select':
            description='Click a marker to inspect; drag enemies/events; Delete removes selected records'
        elif tool in ('Egg','Boss'):
            description='Click existing markers to inspect; click empty space to place'
        else:
            description='Drag enemies/events to move; click empty space to place'
        self.host.statusBar().showMessage('Tool: '+tool+'  ·  '+description,3500)
        if tool=='Select':
            for buttons in self.palette_buttons.values():
                for btn in buttons:btn.setChecked(False)
        self._update_brush_hover()

    def _update_screen_hint(self):
        if not self.host.document:return
        bank=bank_for_level(self.level)
        idx=self.host.index()
        ident=self.screen_id.value()
        if not 0<=ident<idx.capacity(bank,'Screen'):
            self.screen_usage.setText('Selected screen ID is outside this bank')
            return
        self.screen_usage.setText(
            f'Screen ${ident:02X} · Bank ${bank:02X} · '
            f'{idx.count(bank,"Screen",ident):,} uses')
        if self.tool=='Screen':
            self._update_draw_preview()

    def _update_draw_preview(self):
        """Reflect the active brush (not the last selected screen) in the inspector."""
        preview=self.selected_screen_preview
        if not self.host.document or self.tool=='Select':
            self.selected_screen_name.setText('None selected')
            preview.set_artwork(None)
            preview.set_interactive(False)
            preview.setToolTip('')
            return
        if self.tool=='Screen':
            if not self.screen_brush_selected:
                self.selected_screen_name.setText('No screen selected')
                preview.set_artwork(None)
                preview.set_interactive(False)
                return
            bank=bank_for_level(self.level)
            ident=self.screen_id.value()
            self.selected_screen_name.setText(f'Screen ${ident:02X} · Bank ${bank:02X}')
            preview.set_interactive(True)
            preview.setToolTip('Click to open this screen in Structures')
            try:
                world='warp' if self.level>=0x15 else str(self.level//3+1)
                image=self.host.renderer().render(bank,'Screen',ident,world)
                cells=void_metatile_cells(self.host.index(),bank,'Screen',ident)
                preview.set_artwork(pil_pixmap(mark_void_tiles(image,cells)))
            except (ValueError,IndexError):
                preview.set_artwork(None)
            return
        box={'Enemy':self.enemy_box,'Boss':self.boss_box,
             'Egg':self.egg_box,'Event':self.event_box}[self.tool]
        ident=box.currentData()
        if self.tool=='Enemy':
            name=f'Enemy ${ident:02X}' if ident is not None else 'Enemy'
        elif self.tool=='Boss':
            name=f'Boss ${ident:02X} · Experimental' if ident is not None else 'Boss'
        elif self.tool=='Egg':
            name='Egg content · Empty' if ident is None else f'Egg content ${ident:02X} · {EGG_TYPES.get(ident, "Unknown")}'
        else:
            name=(f'Event ${ident:02X} · {EVENT_TYPES.get(ident, "Unknown").capitalize()}'
                  if ident is not None else 'Event')
        self.selected_screen_name.setText(name)
        preview.set_interactive(False)
        preview.setToolTip('')
        if ident is None:
            preview.set_artwork(None)
            preview.setText('Empty egg')
            return
        kind=('boss' if self.tool=='Boss' else
              'enemy' if self.tool=='Enemy' or
              (self.tool=='Egg' and ident in (6,7)) else
              'egg' if self.tool=='Egg' else 'event')
        sprite_id=ident-6 if self.tool=='Egg' and ident in (6,7) else ident
        pair=self._sprite(self.host.document.build_rom(),kind,sprite_id)
        preview.set_artwork(pair[0] if pair else None)
        if pair is None:
            preview.setText('Sprite unavailable')

    def browse_screens(self):
        if self.tool!='Screen' or not self.screen_brush_selected or not self.host.document:
            return
        bank=bank_for_level(self.level)
        self.host.structures_panel.open_definition(bank,'Screen',self.screen_id.value())

    def refresh_screen_gallery(self,model=None):
        """Refresh counts and affected artwork without rebuilding 200+ Qt items."""
        if not self.host.document:return
        if model is None:model=self.host.document.view(self.level)
        desc=model.descriptors[self.level]
        bank=model.bank
        idx=self.host.index()
        renderer=self.host.renderer()
        count=present_screen_counts(
            [model.section(desc,i) for i in range(desc.guard_start)],
            desc.guard_start)
        self._gallery_counts=count
        self._gallery_counts_key=(self.level,bank)
        ids=screen_palette_ids(idx.capacity(bank,'Screen'),count,
                               self.screen_filter.text(),self.screen_only_present.isChecked())
        world='warp' if self.level>=0x15 else str(self.level//3+1)
        key=(id(self.host.document),bank,world)
        if key!=self._screen_icons_key:
            self._screen_icons.clear()
            self._screen_icon_versions.clear()
            self._screen_icons_key=key
        gallery=self.screen_gallery
        scroll=gallery.verticalScrollBar()
        position=scroll.value()
        old_ids=[gallery.item(i).data(C.Qt.ItemDataRole.UserRole)
                 for i in range(gallery.count())]
        rebuild=old_ids!=ids
        gallery.setUpdatesEnabled(False)
        gallery.blockSignals(True)
        if rebuild:gallery.clear()
        for i,ident in enumerate(ids):
            version=(key,renderer.image_version(bank,'Screen',ident),self.screen_zoom)
            if ident not in self._screen_icons or self._screen_icon_versions.get(ident)!=version:
                try:
                    image=renderer.render(bank,'Screen',ident,world)
                    iw,ih=scaled_size(56,58,self.screen_zoom)
                    self._screen_icons[ident]=G.QIcon(pil_pixmap(void_thumbnail(
                        image,void_metatile_cells(idx,bank,'Screen',ident),iw,ih,
                        fractional=self.screen_zoom!=100)))
                except (IndexError,ValueError):
                    self._screen_icons[ident]=G.QIcon()
                self._screen_icon_versions[ident]=version
            if rebuild:
                item=W.QListWidgetItem(self._screen_icons[ident],f'${ident:02X}')
                item.setTextAlignment(C.Qt.AlignmentFlag.AlignCenter)
                item.setData(C.Qt.ItemDataRole.UserRole,ident)
                gallery.addItem(item)
            else:
                item=gallery.item(i)
                if item.data(C.Qt.ItemDataRole.UserRole+1)!=version:
                    item.setIcon(self._screen_icons[ident])
            item.setData(C.Qt.ItemDataRole.UserRole+1,version)
            item.setToolTip(f'Screen ${ident:02X}  ·  {count[ident]} in this level  ·  '
                            f'{idx.count(bank,"Screen",ident)} across bank ${bank:02X}')
            if self.screen_brush_selected and ident==self.screen_id.value():
                if not item.isSelected():item.setSelected(True)
        gallery.blockSignals(False)
        gallery.setUpdatesEnabled(True)
        if rebuild:scroll.setValue(min(position,scroll.maximum()))
        self.screen_gallery_hint.setText(
            f'{len(ids)} / {idx.capacity(bank,"Screen")} bank-local screen IDs  ·  '
            f'{len(count)} unique screens in this level')
        self._update_screen_hint()

    def update_screen_gallery_counts(self,old_id,new_id,model):
        """Adjust just the affected entries after a single reference change."""
        if old_id==new_id:
            return
        bank=model.bank
        counts=getattr(self,'_gallery_counts',None)
        if counts is None or getattr(self,'_gallery_counts_key',None)!=(self.level,bank):
            self.refresh_screen_gallery(model)
            return
        was_old=counts.get(old_id,0)
        was_new=counts.get(new_id,0)
        if was_old<=0:
            self.refresh_screen_gallery(model)
            return
        # Rebuild only when the filter changes which screen IDs are visible.
        if self.screen_only_present.isChecked() and (was_old==1 or was_new==0):
            self.refresh_screen_gallery(model)
            return
        if was_old==1:
            del counts[old_id]
        else:
            counts[old_id]-=1
        counts[new_id]+=1
        idx=self.host.index()
        for ident in {old_id,new_id}:
            for item in self.screen_gallery.findItems(
                    f'${ident:02X}',C.Qt.MatchFlag.MatchExactly):
                if item.data(C.Qt.ItemDataRole.UserRole)!=ident:
                    continue
                item.setToolTip(f'Screen ${ident:02X}  ·  {counts.get(ident,0)} in this level  ·  '
                                f'{idx.count(bank,"Screen",ident)} across bank ${bank:02X}')
        self.screen_gallery_hint.setText(
            f'{self.screen_gallery.count()} / {idx.capacity(bank,"Screen")} bank-local screen IDs  ·  '
            f'{len(counts)} unique screens in this level')
        self._update_screen_hint()

    def open_gallery_screen(self,item):
        """Double-click a screen thumbnail to inspect its shared definition."""
        if not self.host.document:return
        ident=item.data(C.Qt.ItemDataRole.UserRole)
        if ident is not None:
            self.host.structures_panel.open_definition(bank_for_level(self.level),'Screen',ident)

    def _apply_screen_zoom_metrics(self):
        iw,ih=scaled_size(56,58,self.screen_zoom)
        cw,ch=thumbnail_cell_size(iw,ih)
        self.screen_gallery.set_thumbnail_metrics(iw,ih,cw,ch)

    def adjust_screen_zoom(self,direction):
        zoom=step_gallery_zoom(self.screen_zoom,direction)
        if zoom==self.screen_zoom:return
        self.screen_zoom=zoom
        self.screen_zoom_label.setText(f'{zoom}%')
        self._apply_screen_zoom_metrics()
        self._screen_icons.clear()
        self._screen_icon_versions.clear()
        settings=getattr(self.host,'settings',None)
        if settings:settings.setValue('levels/screens_zoom',zoom)
        if self.host.document:self.refresh_screen_gallery()

    def _remember_screen_split(self,_pos,_handle):
        heights=self.sidebar_split.sizes()
        total=sum(heights)
        if total<=0:return
        fraction=max(20,min(80,round(100*heights[0]/total)))
        self._screens_height_percent=fraction
        settings=getattr(self.host,'settings',None)
        if settings:settings.setValue('levels/screens_height_percent',fraction)

    def appearance_enabled(self,key):
        return getattr(self.host,'appearance',APPEARANCE_DEFAULTS).get(
            key,APPEARANCE_DEFAULTS[key])

    def apply_appearance(self,key):
        if not self.host.document:
            return
        # Display-only preferences should not deselect the inspected record.
        current=((self.selected.category,self.selected.ordinal)
                 if self.selected is not None else None)
        if key=='screen_grid':
            self.render()
        elif key in ('event_sprites','aligned_egg_lines_only','event_trigger_lines'):
            self.refresh_object_markers()
            if key=='event_sprites':self._update_brush_hover()
        if current is not None:
            rec=next((r for r in self.records
                      if (r.category,r.ordinal)==current),None)
            if rec is not None:self.select_record(rec)

    def select_screen_brush(self,ident):
        if ident is None:return
        self.screen_brush_selected=True
        self.screen_id.setValue(int(ident))
        self._update_screen_hint()
        self.set_tool('Screen')

    def change_level(self,i):
        if i<0:return
        self.level=i
        self.selected=None
        self.render()
        self.select_record(None)

    def change_zoom(self,i):
        self.zoom_index=i
        self.canvas.set_zoom(self.zoom_values[i])

    def adjust_zoom(self,direction):
        i=max(0,min(len(self.zoom_values)-1,self.zoom_index+direction))
        self.zoom_box.setCurrentIndex(i)

    def _attach(self,item,record):
        item.setData(0,('record',record.category,record.ordinal))
        item.setToolTip(record.name)
        return item

    def _sprite(self,rom,category,ident,*,palette_icon=False):
        try:return self.host.sprites.sprite(rom,category,ident,palette_icon=palette_icon)
        except Exception:return None

    def render(self):
        if not self.host.document:return
        self._needs_render=False
        doc=self.host.document
        model=doc.view(self.level)
        self.current_model=model
        desc=model.descriptors[self.level]
        bank=model.bank
        idx=self.host.index()
        self.screen_id.setMaximum(idx.capacity(bank,'Screen')-1)
        self._update_screen_hint()
        self.refresh_screen_gallery(model)
        # Each screen is a separate graphics item, allowing local repainting.
        scene=self.canvas.scene()
        self._cancel_object_drag()
        scene.clear()
        self.ghost=None
        self._screen_scene_items={}
        self._screen_scene_ids={}
        width=desc.guard_start*256
        renderer=self.host.renderer()
        world='warp' if self.level>=0x15 else str(self.level//3+1)
        void_cells_by_id={}
        for section in range(desc.guard_start):
            for band,sid in enumerate(model.section(desc,section)):
                artwork=renderer.render(bank,'Screen',sid,world)
                if sid not in void_cells_by_id:
                    void_cells_by_id[sid]=void_metatile_cells(idx,bank,'Screen',sid)
                item=scene.addPixmap(pil_pixmap(mark_void_tiles(artwork,void_cells_by_id[sid])))
                item.setPos(section*256,band*224)
                item.setZValue(0)
                self._screen_scene_items[section,band]=item
                self._screen_scene_ids[section,band]=sid
        scene.setSceneRect(0,0,width,672)
        pen_grid=G.QPen(G.QColor(248,248,248,50),0)
        pen_grid.setCosmetic(True)
        if self.appearance_enabled('screen_grid'):
            for x in range(0,width+1,256):
                line=scene.addLine(x,0,x,672,pen_grid)
                line.setZValue(1)
            for y in (224,448):
                line=scene.addLine(0,y,width,y,pen_grid)
                line.setZValue(1)
        self.record_items=[]
        self._overlay_items=[]
        self._refresh_overlay_items(model)
        self.canvas.set_zoom(self.zoom_values[self.zoom_index])
        self.stage_hint.setText(f'{LEVELS[self.level][0]} · bank ${bank:02X} · '
                                f'{desc.guard_start} scenery columns')
        self.host.refresh_status()
        if self.hover_pos is not None:self.move_ghost(*self.hover_pos)

    def _refresh_overlay_items(self,model):
        """Recreate only gameplay markers, leaving terrain and grid untouched."""
        scene=self.canvas.scene()
        self._cancel_object_drag()
        for item in getattr(self,'_overlay_items',()):
            if item.scene() is scene:
                scene.removeItem(item)
        self._overlay_items=[]
        self.select_record(None)
        self.record_items=[]
        self._terrain_eggs=egg_tiles_for_level(model) if self.level<0x15 else {}
        if not self.show_objects.isChecked():
            self.records=[]
            return
        self.records=parse_level(self.host.document.build_rom(),self.level,model)
        before=set(scene.items())
        self._draw_overlays(scene,self.records,model)
        self._overlay_items=[item for item in scene.items() if item not in before]

    def refresh_object_markers(self):
        """Update placement markers without rerendering unchanged terrain."""
        if getattr(self,'_needs_render',False) or not hasattr(self,'current_model'):
            self.render()
            return
        self._refresh_overlay_items(self.current_model)
        self.host.refresh_status()
        if self.hover_pos is not None:self.move_ghost(*self.hover_pos)

    def update_painted_screen(self,section,band):
        """Fast path for Ctrl+painting one screen placement in this stage."""
        item=getattr(self,'_screen_scene_items',{}).get((section,band))
        if item is None or item.scene() is not self.canvas.scene():
            self.render()
            return
        model=self.host.document.view(self.level)
        sid=model.section(model.descriptors[self.level],section)[band]
        world='warp' if self.level>=0x15 else str(self.level//3+1)
        artwork=self.host.renderer().render(model.bank,'Screen',sid,world)
        cells=void_metatile_cells(self.host.index(),model.bank,'Screen',sid)
        item.setPixmap(pil_pixmap(mark_void_tiles(artwork,cells)))
        old_sid=self._screen_scene_ids.get((section,band))
        self._screen_scene_ids[section,band]=sid
        self.current_model=model
        self.update_screen_gallery_counts(old_sid,sid,model)
        self._refresh_overlay_items(model)
        self.host.refresh_status()
        if self.hover_pos is not None:self.move_ghost(*self.hover_pos)

    def _boss_art(self, rom, x, y, type_id):
        """Yield the body and any helper artwork at their canvas coordinates."""
        for kind in ('boss', 'boss_helper'):
            sprite=self._sprite(rom, kind, type_id)
            if sprite is not None:
                pix, _recipe=sprite
                left, top=boss_art_origin(x, y, type_id, pix.width(), pix.height(),
                                         helper=kind=='boss_helper')
                yield pix, left, top

    @staticmethod
    def _boss_guide_pen():
        return G.QPen(G.QColor(BOSS_GUIDE_COLOUR), 1, C.Qt.PenStyle.DotLine)

    def _boss_sprite_items(self, pix, left, top, lock_x, colour, parent=None):
        art=W.QGraphicsPixmapItem(pix,parent)
        art.setPos(left,top)
        border=W.QGraphicsRectItem(art.boundingRect(),art)
        border.setPen(G.QPen(colour,1.25))
        border.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)

        edge_x=max(left,min(left+pix.width(),lock_x))
        mid_y=top+pix.height()/2
        connector=W.QGraphicsLineItem(edge_x,mid_y,lock_x,mid_y,parent)
        connector.setPen(self._boss_guide_pen())
        connector.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
        return art,connector

    def _draw_boss_ghost(self, scene, x, y):
        type_id=self.boss_box.currentData()
        x, y=snap_boss_marker(x, y, type_id)
        ghost=scene.addRect(0, 0, 16, 16, G.QPen(G.QColor(BOSS_GUIDE_COLOUR), 1.6),
                            G.QBrush(G.QColor(20, 20, 20, 165)))
        ghost.setPos(x, y)
        ghost.setOpacity(.72)
        ghost.setZValue(1000)
        ghost.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
        line=W.QGraphicsLineItem(16, -y, 16, 672-y, ghost)
        line.setPen(self._boss_guide_pen())
        line.setZValue(-1)
        line.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
        for pix, left, top in self._boss_art(self.host.document.build_rom(), x, y, type_id):
            art,connector=self._boss_sprite_items(
                pix,left-x,top-y,16,G.QColor(BOSS_GUIDE_COLOUR),ghost)
            art.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
            connector.setZValue(-1)
        self.ghost=ghost

    def _draw_overlays(self,scene,records,model):
        rom=self.host.document.build_rom()
        brush_event=G.QColor(EVENT_BORDER_COLOUR)
        brush_enemy=G.QColor('#EFD18B')
        red=G.QColor('#EF6D70')
        terrain_eggs=self._terrain_eggs
        warp_pipes=warp_pipe_entrances(model) if any(
            r.category=='Warp exit' for r in records) else {}
        for rec in records:
            x=rec.x;y=rec.y
            if rec.category=='Egg':
                # Egg contents are indexed by X; every egg tile on that column matches.
                spots=terrain_eggs.get(x,[])
                show_line=draw_egg_line(
                    len(spots),self.appearance_enabled('aligned_egg_lines_only'))
                if spots:
                    for i,(_,ey) in enumerate(spots):
                        self._draw_egg_guide(scene,x,ey,rec.type_id,rec,red,rom,
                                             draw_line=show_line and i==0)
                else:
                    self._draw_egg_guide(scene,x,None,rec.type_id,rec,red,rom,
                                         draw_line=show_line)
            elif rec.category=='Enemy':
                if y is None:continue
                boss=rec.type_id in BOSS_IDS
                s=None if boss else self._sprite(rom,'enemy',rec.type_id)
                color=G.QColor('#FF56CB' if self.selected is not None and
                    self.selected.category==rec.category and self.selected.ordinal==rec.ordinal
                    else '#A776DD')
                if boss:
                    tag=('record',rec.category,rec.ordinal)
                    line=scene.addLine(x+16, 0, x+16, 672, self._boss_guide_pen())
                    line.setZValue(8)
                    line.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
                    line.setData(1,tag)
                    for pix, left, top in self._boss_art(rom, x, y, rec.type_id):
                        art,connector=self._boss_sprite_items(pix,left,top,x+16,color)
                        scene.addItem(art)
                        art.setZValue(10)
                        self._attach(art, rec)
                        scene.addItem(connector)
                        connector.setZValue(8)
                        connector.setData(1,tag)
                if s:
                    pix,recipe=s
                    left=x-recipe['anchor_x'];top=y-recipe['anchor_y']
                    it=scene.addPixmap(pix)
                    it.setPos(left,top)
                    it.setZValue(10)
                    self._attach(it,rec)
                    rect=scene.addRect(left,top,pix.width(),pix.height(),
                         G.QPen(color,2.0),G.QBrush(G.QColor(120,60,200,2)))
                    rect.setZValue(14);self._attach(rect,rec)
                else:
                    rect=scene.addRect(x,y,16,16,G.QPen(color,2.0),
                                       G.QBrush(G.QColor(20,20,20,165)))
                    rect.setZValue(14);self._attach(rect,rec)
                    it=scene_text(scene,x+1,y+1,f'{rec.type_id:02X}',color='#EFD18B',size=8)
                    self._attach(it,rec)
            elif rec.category=='Event':
                if y is None:continue
                if (self.appearance_enabled('event_trigger_lines') and
                        rec.trigger_x is not None and rec.trigger_x!=x):
                    pen=G.QPen(G.QColor(122,209,207,135),1,C.Qt.PenStyle.DotLine)
                    it=scene.addLine(rec.trigger_x,y+8,x,y+8,pen)
                    it.setZValue(8)
                    self._attach(it,rec)
                s=(self._sprite(rom,'event',rec.type_id)
                   if self.appearance_enabled('event_sprites') and
                      rec.type_id in LEVEL_ART_EVENTS else None)
                event_colour=G.QColor(EVENT_SELECTED_COLOUR if self.selected is not None and
                    self.selected.category==rec.category and self.selected.ordinal==rec.ordinal
                    else EVENT_BORDER_COLOUR)
                if s:
                    pix,recipe=s
                    positions=event_art_positions(x,y,rec.type_id,recipe)
                    for left,top in positions:
                        img=scene.addPixmap(pix)
                        img.setPos(left,top)
                        img.setZValue(14)
                        self._attach(img,rec)
                        if rec.type_id in PISTON_SPACING:
                            # Separate hit targets; don't block terrain between pistons.
                            bounds=(min(x,left),min(y,top),
                                    max(x+16,left+pix.width()),
                                    max(y+16,top+pix.height())) if (left,top)==positions[0] else (
                                        left,top,left+pix.width(),top+pix.height())
                        else:
                            bounds=event_art_bounds(x,y,rec.type_id,recipe,
                                                    (pix.width(),pix.height()))
                        bx,by,br,bb=bounds
                        border=scene.addRect(bx,by,br-bx,bb-by,
                                  G.QPen(event_colour,1.25),
                                  G.QBrush(C.Qt.BrushStyle.NoBrush))
                        border.setZValue(16)
                        border.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
                        border.setData(1,('record',rec.category,rec.ordinal))
                    if rec.type_id in PISTON_SPACING:
                        # Connect the two artwork regions, without a broad
                        # rectangular click target spanning empty level space.
                        a,b=positions
                        line=scene.addLine(a[0]+pix.width()/2,a[1]+pix.height()/2,
                              b[0]+pix.width()/2,b[1]+pix.height()/2,
                              G.QPen(event_colour,1,C.Qt.PenStyle.DashLine))
                        line.setZValue(13)
                        line.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
                        line.setData(1,('record',rec.category,rec.ordinal))
                for left,top in staircase_steps(x,y,rec.type_id,rec.raw[7]):
                    step=scene.addRect(left,top,16,16,G.QPen(event_colour,1.5),
                                       G.QBrush(G.QColor(0,0,0,1)))
                    step.setZValue(15)
                    self._attach(step,rec)
                box=scene.addRect(x,y,16,16,G.QPen(event_colour,1.5),
                     G.QBrush(G.QColor(10,35,35,65 if s else 180)))
                box.setZValue(15)
                self._attach(box,rec)
                it=scene_text(scene,x+.5,y+1,f'{rec.type_id:02X}',color='#9EE7E5',size=8)
                self._attach(it,rec)
            elif rec.category=='Void entrance':
                chosen=self.selected is not None and (self.selected.category,self.selected.ordinal)==(rec.category,rec.ordinal)
                pen=G.QPen(G.QColor(VOID_SELECTED),2) if chosen else (
                    G.QPen(G.QColor(*VOID_PURPLE),1.5) if rec.type_id==0x87 else G.QPen(C.Qt.PenStyle.NoPen))
                box=scene.addRect(x,y,32,16,pen,G.QBrush(G.QColor(0,0,0,1)))
                box.setZValue(2);self._attach(box,rec)
                box.setData(2,rec.type_id)
            elif rec.category=='Warp exit':
                chosen=self.selected is not None and (self.selected.category,self.selected.ordinal)==(rec.category,rec.ordinal)
                pen=self._warp_pen(chosen)
                l=scene.addLine(x,0,x,672,pen)
                l.setZValue(10);self._attach(l,rec)
                for top in warp_pipes.get(x,()):
                    box=scene.addRect(x,top,32,16,pen,
                                      G.QBrush(G.QColor(0,0,0,1)))
                    box.setZValue(15);self._attach(box,rec)
                t=scene_text(scene,x+3,8,f'Exit {rec.name.split("→")[-1]}',color=WARP_SELECTED_COLOUR if chosen else WARP_TEXT_COLOUR,size=8)
                self._attach(t,rec)
            elif rec.category=='Fox spawn' and y is not None:
                s=self._sprite(rom,'fox',None)
                if s:
                    pix,recipe=s
                    left=x-recipe['anchor_x'];top=y-recipe['anchor_y']
                    it=scene.addPixmap(pix)
                    it.setPos(left,top)
                    it.setZValue(13)
                    self._attach(it,rec)
                    width,height=pix.width(),pix.height()
                else:
                    # Keep a selectable outline even if no sprite recipe is available.
                    left,top=x,y
                    width,height=16,16
                selected=(self.selected is not None and self.selected.category=='Fox spawn')
                outline=scene.addRect(left,top,width,height,
                    G.QPen(G.QColor(FOX_SELECTED_COLOUR if selected else FOX_BORDER_COLOUR),
                           2.5 if selected else 2.0),
                    G.QBrush(C.Qt.BrushStyle.NoBrush))
                outline.setZValue(25)
                self._attach(outline,rec)

    def _draw_egg_guide(self,scene,x,y,egg_id,rec,red,rom,*,draw_line=True):
        if egg_id is None:
            return
        if draw_line:
            line=scene.addLine(x,0,x,672,G.QPen(red,1,C.Qt.PenStyle.DashLine))
            line.setZValue(7)
            if rec:self._attach(line,rec)
        if y is None:
            if rec:
                t=scene_text(scene,x+3,9,f'Egg (${egg_id:02X})',color='#FF9D9F',size=8)
                self._attach(t,rec)
            return
        egg_selected=(self.selected is not None and self.selected.category=='Egg'
                      and self.selected.ordinal==rec.ordinal)
        egg_outline=G.QColor(EVENT_SELECTED_COLOUR if egg_selected else '#EF6D70')
        s=self._sprite(rom,'enemy',egg_id-6) if egg_id in (6,7) else self._sprite(rom,'egg',egg_id)
        if s:
            pix,recipe=s
            px,py=egg_sprite_top_left(x,y,egg_id,recipe)
            im=scene.addPixmap(pix)
            im.setPos(px,py)
            im.setZValue(16)
            self._attach(im,rec)
            outline=scene.addRect(px,py,pix.width(),pix.height(),
                                  G.QPen(egg_outline,2.5 if egg_selected else 1.5))
            outline.setZValue(17);self._attach(outline,rec)
        else:
            rect=scene.addRect(x,y-16,16,16,
                 G.QPen(egg_outline,2.5 if egg_selected else 1.5),
                 G.QBrush(G.QColor(65,22,25,170)))
            rect.setZValue(17);self._attach(rect,rec)
            t=scene_text(scene,x+1,y-15,f'{egg_id:02X}',color='#FFA4A5',size=8)
            self._attach(t,rec)

    def _drag_record_for_meta(self,meta):
        if not isinstance(meta,tuple) or len(meta)<3 or meta[0]!='record':
            return None
        return next((r for r in getattr(self,'records',())
                     if (r.category,r.ordinal)==(meta[1],meta[2])),None)

    def _may_drag_record(self,meta,x,y):
        """Allow dragging artwork and markers without grabbing trigger guides."""
        rec=self._drag_record_for_meta(meta)
        if rec is None or rec.y is None:
            return False
        if rec.category=='Fox spawn':
            if not self.host.document:return False
            sprite=self._sprite(self.host.document.build_rom(),'fox',None)
            if sprite is None:
                return rec.x <= x < rec.x+16 and rec.y <= y < rec.y+16
            pix,recipe=sprite
            left=rec.x-recipe['anchor_x'];top=rec.y-recipe['anchor_y']
            return left-2<=x<left+pix.width()+2 and top-2<=y<top+pix.height()+2
        if not movable_record(rec.category):
            return False
        if rec.x-2 <= x <= rec.x+18 and rec.y-2 <= y <= rec.y+18:
            return True
        # Sprite artwork can extend beyond the record anchor; trigger guides cannot be grabbed.
        if not self.host.document:return False
        if rec.category=='Enemy' and rec.type_id in BOSS_IDS:
            rom=self.host.document.build_rom()
            return any(left<=x<left+pix.width() and top<=y<top+pix.height()
                       for pix,left,top in self._boss_art(rom,rec.x,rec.y,rec.type_id))
        if rec.category=='Event' and rec.type_id in STAIRCASE_IDS:
            return any(left<=x<left+16 and top<=y<top+16
                       for left,top in staircase_steps(rec.x,rec.y,rec.type_id,rec.raw[7]))
        category='enemy' if rec.category=='Enemy' else 'event'
        if category=='event' and (rec.type_id not in LEVEL_ART_EVENTS or
                                  not self.appearance_enabled('event_sprites')):
            return False
        sprite=self._sprite(self.host.document.build_rom(),category,rec.type_id)
        if sprite is None:return False
        pix,recipe=sprite
        if category=='event':
            return any(left<=x<left+pix.width() and top<=y<top+pix.height()
                       for left,top in event_art_positions(rec.x,rec.y,rec.type_id,recipe))
        left=rec.x-recipe['anchor_x']
        top=rec.y-recipe['anchor_y']
        return left<=x<left+pix.width() and top<=y<top+pix.height()

    def _start_object_drag(self,x,y,meta):
        rec=self._drag_record_for_meta(meta)
        if rec is None or not self._may_drag_record(meta,x,y):
            return
        self.hide_ghost()
        scene=self.canvas.scene()
        old_items=[item for item in getattr(self,'_overlay_items',())
                   if item.scene() is scene and (item.data(0)==meta or item.data(1)==meta)]
        for item in old_items:
            item.setOpacity(.25)
        rom=self.host.document.build_rom()
        kind=('fox' if rec.category=='Fox spawn' else
              'enemy' if rec.category=='Enemy' else 'event')
        boss_type=rec.type_id if kind=='enemy' and rec.type_id in BOSS_IDS else None
        sprite=None
        preview=[]
        guide=None
        border_colour=FOX_SELECTED_COLOUR if kind=='fox' else '#F9B34C'
        if boss_type is not None:
            # Use a snapped marker as the reference so legacy placements
            # preview at the same vertical position as the eventual drop.
            sx,sy=snap_boss_marker(rec.x,rec.y,boss_type)
            for pix,left,top in self._boss_art(rom,sx,sy,boss_type):
                dx,dy=left-sx,top-sy
                art,connector=self._boss_sprite_items(pix,dx,dy,16,G.QColor(border_colour))
                scene.addItem(art)
                art.setZValue(1000)
                art.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
                preview.append((art,dx,dy))
                scene.addItem(connector)
                connector.setZValue(999)
                preview.append((connector,0,0))
            guide=scene.addLine(16,0,16,672,self._boss_guide_pen())
            guide.setZValue(999)
            guide.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
        elif kind!='event' or rec.type_id in LEVEL_ART_EVENTS:
            sprite=self._sprite(rom,kind,None if kind=='fox' else rec.type_id)
        if sprite:
            pix,recipe=sprite
            offsets=(event_art_positions(0,0,rec.type_id,recipe)
                     if kind=='event' else ((-recipe['anchor_x'],-recipe['anchor_y']),))
            for dx,dy in offsets:
                art=scene.addPixmap(pix)
                art.setZValue(1000)
                art.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
                preview.append((art,dx,dy))
        if kind=='event':
            for dx,dy in staircase_steps(0,0,rec.type_id,rec.raw[7]):
                step=scene.addRect(0,0,16,16,G.QPen(G.QColor(border_colour),1.5))
                step.setZValue(1001)
                step.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
                preview.append((step,dx,dy))
        if kind=='fox' and sprite:
            pix,recipe=sprite
            border_rect=(-recipe['anchor_x'],-recipe['anchor_y'],
                         pix.width(),pix.height())
        else:
            border_rect=(0,0,16,16)
        border=scene.addRect(*border_rect,G.QPen(G.QColor(border_colour),2.0),
                             G.QBrush(C.Qt.BrushStyle.NoBrush))
        border.setZValue(1001)
        border.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
        preview.append((border,0,0))
        self._object_drag={'record':rec,'offset':(x-rec.x,y-rec.y),
                           'old':old_items,'preview':preview,'position':(rec.x,rec.y),
                           'boss_type':boss_type,'guide':guide}
        self._move_object_drag(x,y,meta)

    def _move_object_drag(self,x,y,meta):
        drag=self._object_drag
        if drag is None or (drag['record'].category,drag['record'].ordinal)!=meta[1:]:
            return
        rec=drag['record']
        model=self.current_model
        limit=model.descriptors[self.level].guard_start*256
        if rec.category=='Fox spawn':
            band=snapped_spawn_band(self.level,y,drag['offset'][1])
            if band is None:return
            point=(rec.x,atlas_spawn_y(self.level,band))
        else:
            point=drag_position(x,y,drag['offset'],limit,boss_type=drag['boss_type'],
                                event_type=rec.type_id if rec.category=='Event' else None)
            if point is None:return
        drag['position']=point
        if drag['guide'] is not None:
            drag['guide'].setPos(point[0],0)
        for item,dx,dy in drag['preview']:
            item.setPos(point[0]+dx,point[1]+dy)

    def _cancel_object_drag(self):
        drag=self._object_drag
        if drag is None:return
        self._object_drag=None
        scene=self.canvas.scene()
        if drag['guide'] is not None and drag['guide'].scene() is scene:
            scene.removeItem(drag['guide'])
        for item in drag['old']:
            if item.scene() is scene:
                item.setOpacity(1)
        for item,_dx,_dy in drag['preview']:
            if item.scene() is scene:
                scene.removeItem(item)

    def _finish_object_drag(self,x,y,meta):
        drag=self._object_drag
        if drag is None:return
        rec=drag['record']
        model=self.current_model
        limit=model.descriptors[self.level].guard_start*256
        if rec.category=='Fox spawn':
            band=snapped_spawn_band(self.level,y,drag['offset'][1])
            self._cancel_object_drag()
            if band is None or band==rec.type_id:return
            try:
                self.host.perform_edit('set_fox_spawn_band',self.level,band)
            except EditError as exc:
                W.QMessageBox.warning(self,'Cannot move Fox spawn',str(exc))
            return
        point=drag_position(x,y,drag['offset'],limit,boss_type=drag['boss_type'],
                                event_type=rec.type_id if rec.category=='Event' else None)
        self._cancel_object_drag()
        if point is None or point==(rec.x,rec.y):return
        kind='enemy' if rec.category=='Enemy' else 'event'
        kwargs={}
        if kind=='event' and rec.trigger_x is not None:
            trigger=shifted_event_trigger(rec.trigger_x,point[0]-rec.x)
            if trigger is None:
                W.QMessageBox.warning(self,'Cannot move event','The trigger position would leave the valid coordinate range.')
                return
            kwargs['trigger_x']=trigger
        try:
            # Commit only completed movements, once per drag.
            self.host.perform_edit('move_object',kind,self.level,rec.ordinal,
                                   point[0],point[1],**kwargs)
        except (EditError,ValueError,IndexError) as exc:
            W.QMessageBox.warning(self,'Cannot move object',str(exc))

    def click_canvas(self,x,y,meta):
        if not self.host.document:return
        if not 0<=x<self.current_model.descriptors[self.level].guard_start*256:return
        # Ctrl+painting takes precedence over object selection at overlapping positions.
        screen_paint=should_paint_screen(self.tool,self._screen_control_held())
        if not screen_paint and isinstance(meta,tuple) and meta[:1]==('record',):
            rec=next((r for r in self.records if (r.category,r.ordinal)==meta[1:]),None)
            if rec is not None and rec.category=='Egg' and self.tool=='Egg':
                try:
                    self.host.perform_edit('place_egg_spawn',self.level,rec.x,int(y),
                                           self.egg_box.currentData())
                except (EditError,ValueError,IndexError) as exc:
                    W.QMessageBox.warning(self,'Cannot edit egg spawn',str(exc))
                return
            self.select_record(rec)
            return
        if self.tool=='Select' or (self.tool=='Screen' and not screen_paint):
            self.select_record(None)
            return
        if not 0<=y<672:return
        # Ctrl+click paints; double-click without Ctrl navigates.
        if screen_paint:
            try:
                self.host.perform_edit('paint_screen',self.level,int(x)//256,
                                       int(y)//224,self.screen_id.value())
            except (EditError,ValueError,IndexError) as exc:
                W.QMessageBox.warning(self,'Cannot paint screen',str(exc))
            return
        tx,ty=snap_for_tool(self.tool,x,y, event_type=self.event_box.currentData() if self.tool=='Event' else None)
        try:
            if self.tool=='Enemy':
                self.host.perform_edit('place_enemy',self.level,tx,ty,self.enemy_box.currentData())
            elif self.tool=='Boss':
                if not self.host.boss_warning_shown:
                    self.host.boss_warning_shown=True
                    W.QMessageBox.warning(self,'Boss relocation is experimental',
                        'Horizontal boss placement moves the camera lock and battle objects. '
                        'Use terrain that gives Fox access to the fight and its helpers. '
                        'Boss behaviour and camera release still need playtesting.')
                type_id=self.boss_box.currentData()
                tx,ty=snap_boss_marker(x,y,type_id)
                self.host.perform_edit('place_enemy',self.level,tx,ty,type_id,boss=True)
            elif self.tool=='Egg':
                self.host.perform_edit('place_egg_spawn',self.level,tx,ty,self.egg_box.currentData())
            elif self.tool=='Event':
                self.host.perform_edit('place_event',self.level,tx,ty,self.event_box.currentData())
            else:return
        except (EditError,ValueError,IndexError) as exc:
            W.QMessageBox.warning(self,'Cannot apply paint operation',str(exc))

    def eventFilter(self,watched,event):
        if (event.type()==C.QEvent.Type.KeyPress
                and event.key() in (C.Qt.Key.Key_Return,C.Qt.Key.Key_Enter)
                and (watched in self._record_fields or watched in self._record_inputs)):
            if not self.edit_x.hasAcceptableInput() and self.edit_x.isEnabled():
                return True
            # Read the value being typed before applying the record edit.
            for field in self._record_fields:
                field.interpretText()
            self.apply_record()
            return True
        return super().eventFilter(watched,event)

    def _update_trigger_preview(self):
        rec=self.selected
        if rec is not None and rec.category=='Event' and rec.trigger_x is not None:
            trigger=shifted_event_trigger(rec.trigger_x,self.edit_x.value()-rec.x)
            self.edit_trigger.setValue(trigger if trigger is not None else rec.trigger_x)

    def _update_event_parameter(self):
        staircase=(self.selected is not None and self.selected.category=='Event'
                   and self.edit_type.value() in STAIRCASE_IDS)
        self.param_label.setText('Staircase length' if staircase else 'Event byte 7')
        self.edit_param.set_staircase(staircase)

    @staticmethod
    def _warp_pen(chosen):
        return G.QPen(G.QColor(WARP_SELECTED_COLOUR if chosen else WARP_BORDER_COLOUR),
                      2.5 if chosen else 2.0)

    def select_record(self,rec):
        self.selected=rec
        if rec is None:
            self.info.setPlainText('None selected')
        else:self.info.setPlainText(rec.details)
        editable=rec is not None and rec.category in ('Enemy','Egg','Event','Warp exit','Fox spawn')
        self.apply_button.setEnabled(editable)
        self.delete_button.setEnabled(editable and rec.category not in ('Warp exit','Fox spawn') if rec else False)
        self.edit_x.setEnabled(editable and rec.category!='Fox spawn' if rec else False)
        self.edit_y.setEnabled(editable and rec.category in ('Enemy','Event') if rec else False)
        self.edit_type.setEnabled(editable)
        field_name={'Fox spawn':'Spawn Y band','Enemy':'Enemy type',
                    'Egg':'Egg contents','Event':'Event type',
                    'Warp exit':'Destination level'}
        self.type_label.setText(field_name.get(rec.category,'Type / contents') if rec else 'Type / contents')
        if rec is not None and rec.category=='Fox spawn':
            self.edit_type.setRange(1,3)
        else:
            self.edit_type.setRange(0,0xFF)
        self.edit_trigger.setEnabled(editable and rec.category=='Event' if rec else False)
        self.edit_param.setEnabled(editable and rec.category=='Event' if rec else False)
        # Recolour both the event's placement box and its combined artwork
        # outline. The latter is tagged in data(1), since it must not capture
        # clicks. Reapply *normal* pens to every non-selected event as well.
        for it in self.canvas.scene().items():
            if isinstance(it,(W.QGraphicsRectItem,W.QGraphicsLineItem,W.QGraphicsSimpleTextItem)):
                tag=it.data(0)
                if isinstance(tag,tuple) and tag[:2]==('record','Warp exit'):
                    chosen=rec is not None and tag[1:]==(rec.category,rec.ordinal)
                    if isinstance(it,W.QGraphicsSimpleTextItem):
                        it.setBrush(G.QBrush(G.QColor(WARP_SELECTED_COLOUR if chosen else WARP_TEXT_COLOUR)))
                    else:
                        it.setPen(self._warp_pen(chosen))
                    continue
            if not isinstance(it,W.QGraphicsRectItem):
                continue
            parent=it.parentItem()
            is_sprite_border=isinstance(parent,W.QGraphicsPixmapItem)
            data=parent.data(0) if is_sprite_border else it.data(0)
            outline_data=it.data(1)
            is_art_border=(isinstance(outline_data,tuple) and
                           outline_data[:1]==('record',) and
                           outline_data[1]=='Event')
            if is_art_border:
                data=outline_data
            if not isinstance(data,tuple) or data[:1]!=('record',):
                continue
            chosen=(rec is not None and data[1:]==(rec.category,rec.ordinal))
            if data[1]=='Enemy':
                it.setPen(G.QPen(G.QColor('#FF56CB' if chosen else '#A776DD'),
                                 (2.0 if chosen else 1.25) if is_sprite_border
                                 else (2.5 if chosen else 2.0)))
            elif data[1]=='Void entrance':
                it.setPen(G.QPen(G.QColor(VOID_SELECTED),2) if chosen else (
                    G.QPen(G.QColor(*VOID_PURPLE),1.5) if it.data(2)==0x87 else G.QPen(C.Qt.PenStyle.NoPen)))
            elif data[1]=='Egg':
                it.setPen(G.QPen(G.QColor(EVENT_SELECTED_COLOUR if chosen else '#EF6D70'),
                                 2.5 if chosen else 1.5))
            elif data[1]=='Event':
                it.setPen(G.QPen(G.QColor(EVENT_SELECTED_COLOUR if chosen else EVENT_BORDER_COLOUR),
                                 (2.0 if chosen else 1.25) if is_art_border
                                 else (2.5 if chosen else 1.5)))
        for it in self.canvas.scene().items():
            if not isinstance(it,W.QGraphicsLineItem):
                continue
            data=it.data(1)
            if not (isinstance(data,tuple) and len(data)==3
                    and data[:2]==('record','Event')):
                continue
            chosen=(rec is not None and rec.category=='Event'
                    and rec.ordinal==data[2])
            it.setPen(G.QPen(G.QColor(EVENT_SELECTED_COLOUR if chosen
                                     else EVENT_BORDER_COLOUR),
                             1.5 if chosen else 1,C.Qt.PenStyle.DashLine))
        for it in self.canvas.scene().items():
            if isinstance(it,W.QGraphicsRectItem) and it.data(0)==('record','Fox spawn',0):
                chosen=rec is not None and rec.category=='Fox spawn'
                it.setPen(G.QPen(G.QColor(FOX_SELECTED_COLOUR if chosen else FOX_BORDER_COLOUR),
                                 2.5 if chosen else 2.0))
        if rec:
            self.edit_x.setValue(rec.x)
            self.edit_y.setValue(rec.y or 0)
            self.edit_type.setValue(rec.type_id)
            self.edit_trigger.setValue(rec.trigger_x or 0)
            self._update_event_parameter()
            value=rec.raw[7] if rec.category=='Event' else 0
            self.edit_param.setValue(value & 0xF0 if self.edit_param.staircase else value)
        else:
            self._update_event_parameter()

    def apply_record(self):
        if not self.selected:return
        rec=self.selected
        if rec.category=='Fox spawn':
            try:
                self.host.perform_edit('set_fox_spawn_band',self.level,self.edit_type.value())
            except EditError as exc:
                W.QMessageBox.warning(self,'Cannot change Fox spawn',str(exc))
            return
        kind={'Enemy':'enemy','Egg':'egg','Event':'event'}.get(rec.category)
        if self.edit_x.value() & 15:
            W.QMessageBox.warning(self,'Cannot edit record','World X must be a multiple of $10.')
            return
        if rec.category=='Warp exit':
            try:
                self.host.perform_edit('edit_warp_exit',self.level,rec.ordinal,
                        self.edit_x.value(),self.edit_type.value())
                self.selected=None
            except EditError as exc:
                W.QMessageBox.warning(self,'Cannot edit warp exit',str(exc))
            return
        if not kind:return
        x=self.edit_x.value()
        trigger=None
        if kind=='event' and rec.trigger_x is not None:
            trigger=shifted_event_trigger(rec.trigger_x,x-rec.x)
            if trigger is None:
                W.QMessageBox.warning(self,'Cannot edit record','The trigger position would leave the valid coordinate range.')
                return
        y=self.edit_y.value() if rec.category!='Egg' and rec.y is not None else None
        type_id=self.edit_type.value()
        if kind=='enemy' and type_id in BOSS_MARKER_Y:
            x,y=snap_boss_marker(x,self.edit_y.value(),type_id)
        try:
            self.host.perform_edit('move_object',kind,self.level,rec.ordinal,x,y,
                 type_id=type_id,
                 trigger_x=trigger,
                 param=(self.edit_param.value() if rec.category=='Event' else None))
            self.selected=None
        except EditError as exc:
            W.QMessageBox.warning(self,'Cannot edit record',str(exc))

    def delete_selected(self):
        rec=self.selected
        if not rec or rec.category not in ('Enemy','Egg','Event'):
            W.QMessageBox.information(self,'Select a record','Click an enemy, egg assignment or event marker first.\n'
                'Deleting egg contents leaves a visible empty egg. Remove terrain in the Structures browser.')
            return
        kind={'Enemy':'enemy','Egg':'egg','Event':'event'}[rec.category]
        try:
            self.host.perform_edit('remove_object',kind,self.level,rec.ordinal)
            self.selected=None
        except EditError as exc:W.QMessageBox.warning(self,'Cannot delete',str(exc))

