#!/usr/bin/env python3
"""Level painting, object palettes and map overlays."""
from __future__ import annotations

from PyQt6 import QtWidgets as W, QtGui as G, QtCore as C

from editor_core import EditError, ENEMY_TYPES, BOSS_IDS
from structure import LEVELS
from structure_library import bank_for_level
from overlays import parse_level, egg_tiles_for_level, EVENT_TYPES, EGG_TYPES
from qt_graphics import pil_pixmap
from egg_render_geometry import egg_sprite_top_left
from gui_geometry import thumbnail_letterbox, snap_for_tool
from level_screen_gallery import present_screen_counts, screen_palette_ids
from editor_interactions import should_paint_screen
from object_drag import movable_record, drag_position, shifted_event_trigger



from ui_widgets import hex_spin, qlabel, section_label, separator, scene_text, palette_icon, ResponsiveBrushGrid, CompactObjectGrid, ArtworkPreview, PixelView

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
        self._build()

    def _build(self):
        outer=W.QVBoxLayout(self)
        outer.setContentsMargins(6,6,6,6)
        toolbar=W.QHBoxLayout()
        toolbar.addWidget(qlabel('Stage'))
        self.level_box=W.QComboBox()
        self.level_box.addItems([name for name,_ in LEVELS])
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
        self.show_grid=W.QCheckBox('Section grid')
        self.show_grid.setChecked(True)
        self.show_grid.toggled.connect(self.render)
        toolbar.addWidget(self.show_grid)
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
        palettes_scroll=W.QScrollArea()
        palettes_scroll.setWidgetResizable(True)
        palettes_scroll.setMinimumWidth(185)
        palettes_scroll.setMaximumWidth(850)
        # The whole sidebar must shrink with the splitter. Previously its
        # content's implicit minimum width (from long labels / group titles /
        # the browse button) exceeded the viewport. QScrollArea then created
        # a *horizontal* scrollbar, and the galleries correctly wrapped to
        # that too-wide content rather than to the visible sidebar.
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
        heading=section_label('Draw · Click a sprite to choose')
        heading.setMinimumWidth(0)
        heading.setSizePolicy(W.QSizePolicy.Policy.Ignored,
                              W.QSizePolicy.Policy.Preferred)
        v.addWidget(heading)

        def flexible_group(title):
            # Group titles may be clipped; the actual grids must not be.
            group=W.QGroupBox(title)
            group.setMinimumWidth(0)
            group.setSizePolicy(W.QSizePolicy.Policy.Ignored,
                                W.QSizePolicy.Policy.Preferred)
            return group
        instructions=qlabel('Click an object to select  ·  Delete removes it\n'
                            'Ctrl + click paints the selected screen')
        instructions.setWordWrap(True)
        v.addWidget(instructions)

        g=flexible_group('Screens')
        h=W.QVBoxLayout(g)
        # Do not let Qt promote the child controls' preferred width into
        # an enforced group-box minimum when the splitter is narrowed.
        h.setSizeConstraint(W.QLayout.SizeConstraint.SetNoConstraint)
        h.setContentsMargins(6,7,6,6)
        h.setSpacing(2)
        # Keep an internal spin value as the selected ID. The old one-ID-at-a-
        # time spinner and single-screen preview are deliberately NOT shown.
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
        self.screen_gallery.setMinimumHeight(225)
        self.screen_gallery.setMaximumHeight(620)
        self.screen_gallery.itemClicked.connect(
            lambda item:self.select_screen_brush(item.data(C.Qt.ItemDataRole.UserRole)))
        h.addWidget(self.screen_gallery,1)
        self.screen_gallery_hint=qlabel('All screens in this bank are shown by default')
        self.screen_gallery_hint.setWordWrap(True)
        # The information is also available via each thumbnail tooltip.
        more=W.QPushButton('Open in Structures…')
        more.clicked.connect(self.browse_screens)
        more.setToolTip("Jump to the selected screen definition")
        more.setMinimumWidth(0)
        more.setSizePolicy(W.QSizePolicy.Policy.Ignored,
                           W.QSizePolicy.Policy.Fixed)
        h.addWidget(more)
        self.screen_id.valueChanged.connect(lambda _=None:self._update_screen_hint())
        self._screen_icons={}
        self._screen_icon_versions={}
        self._screen_icons_key=None
        self._gallery_counts=None
        self._gallery_counts_key=None
        v.addWidget(g)

        g=flexible_group('Enemies')
        h=W.QVBoxLayout(g)
        # Do not let Qt promote the child controls' preferred width into
        # an enforced group-box minimum when the splitter is narrowed.
        h.setSizeConstraint(W.QLayout.SizeConstraint.SetNoConstraint)
        h.setContentsMargins(6,7,6,6)
        h.setSpacing(2)
        self.enemy_box=W.QComboBox()
        for type_id in ENEMY_TYPES:
            if type_id not in BOSS_IDS:
                self.enemy_box.addItem(f'${type_id:02X} · Enemy',type_id)
        self.enemy_box.currentIndexChanged.connect(lambda _i:self._update_brush_hover())
        # The icons are the PRIMARY choice. The combobox remains available
        # for keyboard/accessibility selection of specific enemy IDs.
        self.enemy_box.setVisible(False)  # accessibility/data model; the icon grid is the UI
        self.enemy_grid=CompactObjectGrid()
        self.enemy_grid_layout=self.enemy_grid
        self.enemy_grid.itemClicked.connect(
            lambda item,k='Enemy':self.select_object_brush(k,item.data(C.Qt.ItemDataRole.UserRole)))
        h.addWidget(self.enemy_grid)
        v.addWidget(g)

        g=flexible_group('Eggs')
        h=W.QVBoxLayout(g)
        # Do not let Qt promote the child controls' preferred width into
        # an enforced group-box minimum when the splitter is narrowed.
        h.setSizeConstraint(W.QLayout.SizeConstraint.SetNoConstraint)
        h.setContentsMargins(6,7,6,6)
        h.setSpacing(2)
        self.egg_box=W.QComboBox()
        self.egg_box.addItem('Empty egg · remove reward assignment',None)
        for key,name in EGG_TYPES.items():self.egg_box.addItem(f'${key:02X} · {name}',key)
        self.egg_box.currentIndexChanged.connect(lambda _i:self._update_brush_hover())
        self.egg_box.setVisible(False)  # accessibility/data model; the icon grid is the UI
        self.egg_grid=CompactObjectGrid()
        self.egg_grid_layout=self.egg_grid
        self.egg_grid.itemClicked.connect(
            lambda item,k='Egg':self.select_object_brush(k,item.data(C.Qt.ItemDataRole.UserRole)))
        h.addWidget(self.egg_grid)
        v.addWidget(g)

        g=flexible_group('Event objects')
        h=W.QVBoxLayout(g)
        # Do not let Qt promote the child controls' preferred width into
        # an enforced group-box minimum when the splitter is narrowed.
        h.setSizeConstraint(W.QLayout.SizeConstraint.SetNoConstraint)
        h.setContentsMargins(6,7,6,6)
        h.setSpacing(2)
        self.event_box=W.QComboBox()
        for key,name in EVENT_TYPES.items():self.event_box.addItem(f'${key:02X} · {name}',key)
        self.event_box.currentIndexChanged.connect(lambda _i:self._update_brush_hover())
        self.event_box.setVisible(False)  # accessibility/data model; the icon grid is the UI
        self.event_grid=CompactObjectGrid()
        self.event_grid_layout=self.event_grid
        self.event_grid.itemClicked.connect(
            lambda item,k='Event':self.select_object_brush(k,item.data(C.Qt.ItemDataRole.UserRole)))
        h.addWidget(self.event_grid)
        v.addWidget(g)

        g=flexible_group('Bosses · experimental')
        h=W.QVBoxLayout(g)
        # Do not let Qt promote the child controls' preferred width into
        # an enforced group-box minimum when the splitter is narrowed.
        h.setSizeConstraint(W.QLayout.SizeConstraint.SetNoConstraint)
        h.setContentsMargins(6,7,6,6)
        h.setSpacing(2)
        self.boss_box=W.QComboBox()
        for ident in BOSS_IDS:self.boss_box.addItem(f'${ident:02X} · Boss archetype',ident)
        self.boss_box.currentIndexChanged.connect(lambda _i:self._update_brush_hover())
        self.boss_box.setVisible(False)  # accessibility/data model; the icon grid is the UI
        self.boss_grid=CompactObjectGrid()
        self.boss_grid_layout=self.boss_grid
        self.boss_grid.itemClicked.connect(
            lambda item,k='Boss':self.select_object_brush(k,item.data(C.Qt.ItemDataRole.UserRole)))
        h.addWidget(self.boss_grid)
        v.addWidget(g)

        self.tool_label=section_label('Click to select · drag enemies/events · Ctrl+click paints screens')
        self.tool_label.setMinimumWidth(0)
        self.tool_label.setSizePolicy(W.QSizePolicy.Policy.Ignored,
                                      W.QSizePolicy.Policy.Preferred)
        v.addWidget(separator())
        v.addWidget(self.tool_label)
        v.addStretch(1)
        palettes_scroll.setWidget(palettes)
        self.palettes_scroll=palettes_scroll
        self.palettes_content=palettes
        self.level_split=split
        split.addWidget(palettes_scroll)
        self.canvas=PixelView()
        self.canvas.clicked.connect(self.click_canvas)
        self.canvas.double_clicked.connect(self.open_screen_on_double_click)
        self.canvas.hovered.connect(self.move_ghost)
        self.canvas.control_key_changed.connect(self._canvas_control_changed)
        self.canvas.pointer_left.connect(self.hide_ghost)
        self.canvas.zoom_request.connect(self.adjust_zoom)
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
        self.selected_screen_name=qlabel('Choose a brush from the left panel')
        self.selected_screen_name.setWordWrap(True)
        iv.addWidget(self.selected_screen_name)
        self.selected_screen_preview=ArtworkPreview(integer_scale=True)
        self.selected_screen_preview.setToolTip('Click to open this screen in Structures')
        self.selected_screen_preview.activated.connect(self.browse_screens)
        iv.addWidget(self.selected_screen_preview)
        iv.addWidget(section_label('Selection / ROM record'))
        self.info=W.QPlainTextEdit()
        self.info.setReadOnly(True)
        self.info.setPlaceholderText('Click a marker to inspect or modify its record.')
        self.info.setFont(G.QFont('DejaVu Sans Mono',9))
        iv.addWidget(self.info,2)
        fields=W.QGroupBox('Edit selected placement')
        form=W.QFormLayout(fields)
        self.edit_x=hex_spin(0,0xFFFF)
        self.edit_y=W.QSpinBox();self.edit_y.setRange(0,671)
        self.edit_type=hex_spin()
        self.edit_trigger=hex_spin(0,0xFFFF)
        self.edit_param=hex_spin()
        form.addRow('World X',self.edit_x)
        form.addRow('Atlas Y',self.edit_y)
        form.addRow('Type/contents',self.edit_type)
        form.addRow('Trigger X',self.edit_trigger)
        form.addRow('Event byte 7',self.edit_param)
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
            category=('enemy' if kind in ('Enemy','Boss') or (kind=='Egg' and ident in (6,7))
                      else 'egg' if kind=='Egg' else 'event')
            actual=ident-6 if kind=='Egg' and ident in (6,7) else ident
            pair=self._sprite(rom,category,actual) if ident is not None else None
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
        # Returns (QPixmap, recipe | None), outline colour.
        if self.tool=='Screen':
            try:
                bank=bank_for_level(self.level)
                world='warp' if self.level>=0x15 else str(self.level//3+1)
                return ((pil_pixmap(self.host.renderer().render(bank,'Screen',
                         self.screen_id.value(),world)),None),'#E6E6E6')
            except (ValueError,IndexError):return None,'#E6E6E6'
        if self.tool in ('Enemy','Boss','Egg','Event'):
            typ={'Enemy':self.enemy_box,'Boss':self.boss_box,
                 'Egg':self.egg_box,'Event':self.event_box}[self.tool].currentData()
            if typ is None:return None,'#EF6D70'
            kind=('enemy' if self.tool in ('Enemy','Boss') or (self.tool=='Egg' and typ in (6,7))
                  else 'egg' if self.tool=='Egg' else 'event')
            idx=(typ-6 if self.tool=='Egg' and typ in (6,7) else typ)
            pair=self._sprite(self.host.document.build_rom(),kind,idx)
            return pair,{'Enemy':'#FF56CB','Boss':'#FF56CB',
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
        if not self.host.document or self.tool=='Select' or not 0<=y<672:
            return
        if self.tool=='Screen' and not self._screen_control_held():
            return
        snapx,snapy=snap_for_tool(self.tool,x,y)
        scene=self.canvas.scene()
        sprite_info,color=self._ghost_image()
        if sprite_info is not None:
            sprite,recipe=sprite_info
            it=scene.addPixmap(sprite)
            if self.tool=='Egg':
                ident=self.egg_box.currentData()
                px,py=egg_sprite_top_left(snapx,snapy,ident,recipe)
                it.setPos(px,py)
            elif recipe:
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
        if self.tool=='Egg':
            # Preview the complete contents guide that this click will create.
            px=self.ghost.pos().x();py=self.ghost.pos().y()
            line=W.QGraphicsLineItem(snapx-px,0-py,snapx-px,672-py,self.ghost)
            line.setPen(G.QPen(G.QColor('#EF6D70'),1,C.Qt.PenStyle.DashLine))
            line.setZValue(-1)
            line.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
        if sprite_info is not None and self.tool in ('Enemy','Boss','Egg','Event'):
            # Live pink/red/purple box even while hovering.
            rect=W.QGraphicsRectItem(self.ghost.boundingRect(),self.ghost)
            rect.setPen(G.QPen(G.QColor(color),1.6))
            rect.setBrush(G.QBrush(C.Qt.BrushStyle.NoBrush))

    def open_screen_on_double_click(self,x,y,meta):
        if not self.host.document or not 0<=y<672 or x<0:return
        model=self.host.document.view(self.level)
        sec=int(x)//256;band=int(y)//224
        if not 0<=sec<model.descriptors[self.level].sections+2:return
        screen_id=model.section(model.descriptors[self.level],sec)[band]
        bank=bank_for_level(self.level)
        self.host.structures_panel.open_definition(bank,'Screen',screen_id)

    def delete_keyboard_selection(self):
        focus=W.QApplication.focusWidget()
        if isinstance(focus,(W.QLineEdit,W.QPlainTextEdit,W.QTextEdit,W.QAbstractSpinBox)):
            return
        self.delete_selected()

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
        self.tool_label.setText('Tool: '+tool+'  ·  '+description)
        self.host.statusBar().showMessage(self.tool_label.text(),3500)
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
            self.selected_screen_name.setText('Choose something to draw')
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
                preview.set_artwork(pil_pixmap(image))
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
            name='Egg · Empty' if ident is None else f'Egg ${ident:02X} · {EGG_TYPES.get(ident, "Unknown")}'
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
        kind=('enemy' if self.tool in ('Enemy','Boss') or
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
            version=renderer.image_version(bank,'Screen',ident)
            if ident not in self._screen_icons or self._screen_icon_versions.get(ident)!=version:
                try:
                    image=renderer.render(bank,'Screen',ident,world)
                    self._screen_icons[ident]=G.QIcon(pil_pixmap(thumbnail_letterbox(image,56,58)))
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
        # A Present-only filter changes membership when an ID crosses zero.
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

    def _sprite(self,rom,category,ident):
        try:return self.host.sprites.sprite(rom,category,ident)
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
        # Keep individual 256×224 screen items. A paint changes only one pixmap,
        # avoiding a full-width PIL atlas render and graphics-scene rebuild.
        scene=self.canvas.scene()
        self._cancel_object_drag()
        scene.clear()
        self.ghost=None
        self._screen_scene_items={}
        self._screen_scene_ids={}
        width=desc.records*256
        renderer=self.host.renderer()
        world='warp' if self.level>=0x15 else str(self.level//3+1)
        for section in range(desc.records):
            for band,sid in enumerate(model.section(desc,section)):
                artwork=renderer.render(bank,'Screen',sid,world)
                item=scene.addPixmap(pil_pixmap(artwork))
                item.setPos(section*256,band*224)
                item.setZValue(0)
                self._screen_scene_items[section,band]=item
                self._screen_scene_ids[section,band]=sid
        scene.setSceneRect(0,0,width,672)
        pen_grid=G.QPen(G.QColor(248,248,248,50),0)
        pen_grid.setCosmetic(True)
        if self.show_grid.isChecked():
            for x in range(0,width+1,256):
                line=scene.addLine(x,0,x,672,pen_grid)
                line.setZValue(1)
            for y in (224,448):
                line=scene.addLine(0,y,width,y,pen_grid)
                line.setZValue(1)
        end_x=desc.end_section*256
        end_line=G.QPen(G.QColor('#8AD8A2'),2,C.Qt.PenStyle.DashLine)
        i=scene.addLine(end_x,0,end_x,672,end_line);i.setZValue(10)
        scene_text(scene,end_x+6,5,'End',color='#9CE7AE',z=10)
        guard_x=desc.guard_start*256
        guard_pen=G.QPen(G.QColor('#E2AA60'),2,C.Qt.PenStyle.DashLine)
        i=scene.addLine(guard_x,0,guard_x,672,guard_pen);i.setZValue(12)
        scene_text(scene,guard_x+4,24,'Guard',color='#E2AA60',z=12)
        self.record_items=[]
        self._overlay_items=[]
        self._refresh_overlay_items(model)
        self.canvas.set_zoom(self.zoom_values[self.zoom_index])
        self.stage_hint.setText(f'{LEVELS[self.level][0]} · bank ${bank:02X} · '
                                f'{desc.sections} sections + end + guard')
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
        item.setPixmap(pil_pixmap(artwork))
        old_sid=self._screen_scene_ids.get((section,band))
        self._screen_scene_ids[section,band]=sid
        self.current_model=model
        self.update_screen_gallery_counts(old_sid,sid,model)
        self._refresh_overlay_items(model)
        self.host.refresh_status()
        if self.hover_pos is not None:self.move_ghost(*self.hover_pos)

    def _draw_overlays(self,scene,records,model):
        rom=self.host.document.build_rom()
        brush_event=G.QColor('#7AD1CF')
        brush_enemy=G.QColor('#EFD18B')
        red=G.QColor('#EF6D70')
        assigned_eggs={rec.x for rec in records if rec.category=='Egg'}
        terrain_eggs=egg_tiles_for_level(model) if self.level<0x15 else {}
        # Empty terrain eggs remain empty; content records do not create art.
        for ex,spots in terrain_eggs.items():
            if ex not in assigned_eggs:
                for _,ey in spots:
                    self._draw_egg_guide(scene,ex,ey,None,None,red,rom)
        for rec in records:
            x=rec.x;y=rec.y
            if rec.category=='Egg':
                # One X-only record applies to ALL terrain eggs on that line.
                # Even an ambiguous multi-egg X has known separate tile Y's.
                spots=terrain_eggs.get(x,[])
                if spots:
                    for _,ey in spots:
                        self._draw_egg_guide(scene,x,ey,rec.type_id,rec,red,rom)
                else:
                    self._draw_egg_guide(scene,x,None,rec.type_id,rec,red,rom)
            elif rec.category=='Enemy':
                if y is None:continue
                s=self._sprite(rom,'enemy',rec.type_id)
                color=G.QColor('#FF56CB' if self.selected is not None and
                    self.selected.category==rec.category and self.selected.ordinal==rec.ordinal
                    else '#A776DD')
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
                if rec.trigger_x is not None and rec.trigger_x!=x:
                    pen=G.QPen(G.QColor(122,209,207,135),1,C.Qt.PenStyle.DotLine)
                    it=scene.addLine(rec.trigger_x,y+8,x,y+8,pen)
                    it.setZValue(8)
                    self._attach(it,rec)
                s=self._sprite(rom,'event',rec.type_id)
                if s:
                    pix,recipe=s
                    img=scene.addPixmap(pix)
                    img.setPos(x-recipe['anchor_x'],y-recipe['anchor_y'])
                    img.setZValue(14)
                    self._attach(img,rec)
                box=scene.addRect(x,y,16,16,G.QPen(brush_event,1.5),
                     G.QBrush(G.QColor(10,35,35,45 if s else 180)))
                box.setZValue(15)
                self._attach(box,rec)
                it=scene_text(scene,x+.5,y+1,f'{rec.type_id:02X}',color='#9EE7E5',size=8)
                self._attach(it,rec)
            elif rec.category=='Warp entrance':
                pen=G.QPen(G.QColor('#ED88E2'),2,C.Qt.PenStyle.DashLine)
                box=scene.addRect(x,y,32,16,pen,G.QBrush(G.QColor(190,70,190,45)))
                box.setZValue(20);self._attach(box,rec)
                t=scene_text(scene,x+1,y-13,'Void',color='#F5ACEE',size=8)
                self._attach(t,rec)
            elif rec.category=='Warp exit':
                pen=G.QPen(G.QColor('#BDB1F5'),2)
                l=scene.addLine(x,0,x,672,pen)
                l.setZValue(10);self._attach(l,rec)
                t=scene_text(scene,x+3,8,f'Exit {rec.name.split("→")[-1]}',color='#CFC6FC',size=8)
                self._attach(t,rec)
            elif rec.category=='Fox spawn' and y is not None:
                s=self._sprite(rom,'fox',None)
                if s:
                    pix,recipe=s
                    it=scene.addPixmap(pix)
                    it.setPos(x-recipe['anchor_x'],y-recipe['anchor_y'])
                    it.setZValue(13)
                    self._attach(it,rec)
                pen=G.QPen(G.QColor('#95E6A1'),2)
                item=scene.addPolygon(G.QPolygonF([C.QPointF(x,y),C.QPointF(x+16,y+8),C.QPointF(x,y+16)]),
                                pen,G.QBrush(G.QColor(29,73,38,150)))
                item.setZValue(25);self._attach(item,rec)
                t=scene_text(scene,x+3,y+1,'F',color='#B9FFBF',size=9)
                self._attach(t,rec)

    def _draw_egg_guide(self,scene,x,y,egg_id,rec,red,rom):
        line=scene.addLine(x,0,x,672,G.QPen(red,1,C.Qt.PenStyle.DashLine))
        line.setZValue(7)
        if rec:self._attach(line,rec)
        if y is None:
            if rec:
                t=scene_text(scene,x+3,9,f'Egg {egg_id:X} (Y?)',color='#FF9D9F',size=8)
                self._attach(t,rec)
            return
        if egg_id is None:
            t=scene_text(scene,x+2,y-12,'Empty',color='#FF9D9F',size=8)
            return
        s=self._sprite(rom,'enemy',egg_id-6) if egg_id in (6,7) else self._sprite(rom,'egg',egg_id)
        if s:
            pix,recipe=s
            px,py=egg_sprite_top_left(x,y,egg_id,recipe)
            im=scene.addPixmap(pix)
            im.setPos(px,py)
            im.setZValue(16)
            self._attach(im,rec)
            outline=scene.addRect(px,py,pix.width(),pix.height(),G.QPen(red,1.5))
            outline.setZValue(17);self._attach(outline,rec)
        else:
            rect=scene.addRect(x,y-16,16,16,G.QPen(red,1.5),G.QBrush(G.QColor(65,22,25,170)))
            rect.setZValue(17);self._attach(rect,rec)
            t=scene_text(scene,x+1,y-15,f'{egg_id:02X}',color='#FFA4A5',size=8)
            self._attach(t,rec)

    def _drag_record_for_meta(self,meta):
        if not isinstance(meta,tuple) or len(meta)<3 or meta[0]!='record':
            return None
        return next((r for r in getattr(self,'records',())
                     if (r.category,r.ordinal)==(meta[1],meta[2])),None)

    def _may_drag_record(self,meta,x,y):
        """Only allow a grab on an actual enemy/event, not a guide line.

        Dragging must not conflict with Ctrl+painting or the existing egg and
        boss interactions. Trigger lines share the event's record tag, so do
        not treat a press anywhere on the line as a draggable object.
        """
        rec=self._drag_record_for_meta(meta)
        if rec is None or rec.y is None or not movable_record(rec.category,rec.type_id,BOSS_IDS):
            return False
        # The 16×16 marker is always grabbable, even without sprite art.
        if rec.x-2 <= x <= rec.x+18 and rec.y-2 <= y <= rec.y+18:
            return True
        # Some recovered sprites extend far above/left of their record's
        # anchor. Their visible sprite area should also be draggable, whereas
        # the event's (potentially very long) trigger guide is not.
        if not self.host.document:return False
        category='enemy' if rec.category=='Enemy' else 'event'
        sprite=self._sprite(self.host.document.build_rom(),category,rec.type_id)
        if sprite is None:return False
        pix,recipe=sprite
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
                   if item.scene() is scene and item.data(0)==meta]
        for item in old_items:
            item.setOpacity(.25)
        rom=self.host.document.build_rom()
        sprite=self._sprite(rom,'enemy' if rec.category=='Enemy' else 'event',rec.type_id)
        preview=[]
        if sprite:
            pix,recipe=sprite
            art=scene.addPixmap(pix)
            art.setZValue(1000)
            art.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
            preview.append((art,-recipe['anchor_x'],-recipe['anchor_y']))
        border=scene.addRect(0,0,16,16,G.QPen(G.QColor('#F9B34C'),2.0),
                             G.QBrush(C.Qt.BrushStyle.NoBrush))
        border.setZValue(1001)
        border.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
        preview.append((border,0,0))
        self._object_drag={'record':rec,'offset':(x-rec.x,y-rec.y),
                           'old':old_items,'preview':preview,'position':(rec.x,rec.y)}
        self._move_object_drag(x,y,meta)

    def _move_object_drag(self,x,y,meta):
        drag=self._object_drag
        if drag is None or (drag['record'].category,drag['record'].ordinal)!=meta[1:]:
            return
        rec=drag['record']
        model=self.current_model
        limit=model.descriptors[self.level].guard_start*256
        point=drag_position(x,y,drag['offset'],limit)
        # Keep the last valid preview position, but never commit an invalid drop.
        if point is None:return
        drag['position']=point
        for item,dx,dy in drag['preview']:
            item.setPos(point[0]+dx,point[1]+dy)

    def _cancel_object_drag(self):
        drag=self._object_drag
        if drag is None:return
        self._object_drag=None
        scene=self.canvas.scene()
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
        point=drag_position(x,y,drag['offset'],limit)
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
            # One transaction per completed drag. Releasing without moving
            # cannot create an undo entry or relocate a ROM record list.
            self.host.perform_edit('move_object',kind,self.level,rec.ordinal,
                                   point[0],point[1],**kwargs)
        except (EditError,ValueError,IndexError) as exc:
            W.QMessageBox.warning(self,'Cannot move object',str(exc))

    def click_canvas(self,x,y,meta):
        if not self.host.document:return
        # Ctrl+click with the screen brush edits the underlying screen,
        # including when an object marker happens to overlap the click.
        screen_paint=should_paint_screen(self.tool,self._screen_control_held())
        # Without Ctrl, a screen brush behaves as a selection tool.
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
        # Ctrl+click paints immediately. Only an unmodified double-click
        # navigates to a screen definition (see PixelView.mouseDoubleClickEvent).
        if screen_paint:
            try:
                self.host.perform_edit('paint_screen',self.level,int(x)//256,
                                       int(y)//224,self.screen_id.value())
            except (EditError,ValueError,IndexError) as exc:
                W.QMessageBox.warning(self,'Cannot paint screen',str(exc))
            return
        tx,ty=snap_for_tool(self.tool,x,y)
        try:
            if self.tool=='Enemy':
                self.host.perform_edit('place_enemy',self.level,tx,ty,self.enemy_box.currentData())
            elif self.tool=='Boss':
                if not self.host.boss_warning_shown:
                    self.host.boss_warning_shown=True
                    W.QMessageBox.warning(self,'Boss relocation is experimental',
                        'Boss placement can move the arena camera lock, but battle '
                        'objects or exit conditions may remain fixed. You may softlock.')
                self.host.perform_edit('place_enemy',self.level,tx,ty,
                                       self.boss_box.currentData(),boss=True)
            elif self.tool=='Egg':
                self.host.perform_edit('place_egg_spawn',self.level,tx,ty,self.egg_box.currentData())
            elif self.tool=='Event':
                self.host.perform_edit('place_event',self.level,tx,ty,self.event_box.currentData())
            else:return
        except (EditError,ValueError,IndexError) as exc:
            W.QMessageBox.warning(self,'Cannot apply paint operation',str(exc))

    def select_record(self,rec):
        self.selected=rec
        if rec is None:
            self.info.setPlainText('Select a gameplay marker to inspect its ROM record.\n\n'
                                   'Screen editing changes one selected section/band.\n'
                                   'Structural edits are in the Structures tab.')
        else:self.info.setPlainText(rec.details)
        editable=rec is not None and rec.category in ('Enemy','Egg','Event','Warp exit')
        self.apply_button.setEnabled(editable)
        self.delete_button.setEnabled(editable and rec.category!='Warp exit' if rec else False)
        self.edit_x.setEnabled(editable)
        self.edit_y.setEnabled(editable and rec.category in ('Enemy','Event') if rec else False)
        self.edit_type.setEnabled(editable)
        self.edit_trigger.setEnabled(editable and rec.category=='Event' if rec else False)
        self.edit_param.setEnabled(editable and rec.category=='Event' if rec else False)
        # Selection overlay is visually indicated by a pink bounding box.
        # Update only outlines, avoiding full ROM re-render per click.
        for it in self.canvas.scene().items():
            data=it.data(0)
            if isinstance(data,tuple) and data[:1]==('record',) and isinstance(it,W.QGraphicsRectItem):
                if rec and data[1:]==(rec.category,rec.ordinal):
                    it.setPen(G.QPen(G.QColor('#FF56CB'),2.5))
                elif data[1]=='Enemy':
                    it.setPen(G.QPen(G.QColor('#A776DD'),2))
        if rec:
            self.edit_x.setValue(rec.x)
            self.edit_y.setValue(rec.y or 0)
            self.edit_type.setValue(rec.type_id)
            self.edit_trigger.setValue(rec.trigger_x or 0)
            self.edit_param.setValue(rec.raw[7] if rec.category=='Event' else 0)

    def apply_record(self):
        if not self.selected:return
        rec=self.selected
        kind={'Enemy':'enemy','Egg':'egg','Event':'event'}.get(rec.category)
        if rec.category=='Warp exit':
            try:
                self.host.perform_edit('edit_warp_exit',self.level,rec.ordinal,
                        self.edit_x.value(),self.edit_type.value())
                self.selected=None
            except EditError as exc:
                W.QMessageBox.warning(self,'Cannot edit warp exit',str(exc))
            return
        if not kind:return
        try:
            self.host.perform_edit('move_object',kind,self.level,rec.ordinal,self.edit_x.value(),
                 (self.edit_y.value() if rec.category!='Egg' and rec.y is not None else None),
                 type_id=self.edit_type.value(),
                 trigger_x=(self.edit_trigger.value() if rec.category=='Event' else None),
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

