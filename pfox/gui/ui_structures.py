"""Structure definition browser and child-reference painting."""
from __future__ import annotations
from collections import Counter

from PyQt6 import QtWidgets as W, QtGui as G, QtCore as C

from pfox.rom.editor_core import EditError
from pfox.rom.structure import LEVELS
from pfox.rom.structure_library import LAYERS, BANK_WORLDS, child_boxes
from pfox.support.void_geometry import (
    void_metatile_cells, void_thumbnail, fitted_void_thumbnail, mark_void_tiles,
)
from pfox.gui.qt_graphics import pil_pixmap
from pfox.support.brush_gallery_logic import palette_ids
from pfox.support.preview_geometry import auto_fit_zoom
from pfox.support.gallery_zoom import (
    change_zoom as step_gallery_zoom, scaled_size, thumbnail_cell_size,
    fitted_structure_icon_size, structure_thumbnail_cell_size, MIN_ZOOM, MAX_ZOOM,
)
from pfox.support.editor_interactions import wrap_page, subdivision_at
from pfox.support.structure_history import StructureHistory
from pfox.support.structure_view_preferences import StructureViewPreferences, DEFAULT_VERTICAL_SPLIT_SIZES



from pfox.gui.ui_widgets import hex_spin, qlabel, section_label, scene_text, ResponsiveBrushGrid, DefinitionGallery, ArtworkPreview, PixelView

class StructureEditor(W.QWidget):
    """Paint one bank-local definition from its immediate child definitions."""
    PAGE_SIZE=36
    def __init__(self,host,owner,bank,kind):
        super().__init__()
        self.host=host
        self.owner=owner
        self.bank=bank
        self.kind=kind
        self.id=0
        self.brush=0
        self.page=0
        self._updating=False
        self.preview_image_size=None
        self._fit_pending=False
        self._hover_coords=None
        self._hover_item=None
        self._ctrl_in_preview=False
        # Zoom and geometry are type-wide; IDs and tilesheet choices are bank-local.
        self._applied_definition_zoom=None
        self._applied_child_zoom=None
        self._build()
        self.apply_shared_gallery_zooms()

    @property
    def definition_gallery_zoom(self):
        return self.owner.parent_panel.view_preferences[self.kind].definition_zoom

    @property
    def child_gallery_zoom(self):
        return self.owner.parent_panel.view_preferences[self.kind].child_zoom

    @property
    def preview_preferred(self):
        return self.owner.parent_panel.view_preferences[self.kind].preview_zoom

    @preview_preferred.setter
    def preview_preferred(self,value):
        self.owner.parent_panel.view_preferences[self.kind].preview_zoom=value

    def _build(self):
        lay=W.QVBoxLayout(self)
        lay.setContentsMargins(5,6,5,5)
        title=W.QHBoxLayout()
        library_name=qlabel(f'{self.kind} library')
        # The library name may shrink without shifting history controls.
        library_name.setMinimumWidth(0)
        library_name.setSizePolicy(W.QSizePolicy.Policy.Preferred,
                                   W.QSizePolicy.Policy.Preferred)
        title.addWidget(library_name)
        title.addWidget(qlabel('Definition ID'))
        self.id_spin=hex_spin()
        self.id_spin.valueChanged.connect(self.choose_id)
        title.addWidget(self.id_spin)
        btn=W.QToolButton();btn.setText('−');btn.setToolTip('Previous definition ID');btn.clicked.connect(lambda:self.id_spin.stepDown());title.addWidget(btn)
        btn=W.QToolButton();btn.setText('+');btn.setToolTip('Next definition ID');btn.clicked.connect(lambda:self.id_spin.stepUp());title.addWidget(btn)
        title.addSpacing(20)
        title.addWidget(qlabel('View with tilesheet:'))
        self.world_box=W.QComboBox()
        for world in BANK_WORLDS[self.bank]:
            self.world_box.addItem('Warp' if world=='warp' else 'World '+world,world)
        current_world=self.owner.parent_panel.tilesheet_worlds[self.bank]
        self.world_box.setCurrentIndex(self.world_box.findData(current_world))
        self.world_box.currentIndexChanged.connect(self.change_tilesheet)
        title.addWidget(self.world_box)
        title.addStretch(1)
        self.history_back=W.QToolButton()
        self.history_back.setText('◀ Back')
        self.history_back.setToolTip('Previously viewed structure (Alt+Left)')
        self.history_back.setEnabled(False)
        self.history_back.setSizePolicy(W.QSizePolicy.Policy.Fixed,
                                        W.QSizePolicy.Policy.Fixed)
        self.history_back.setFixedWidth(76)
        self.history_back.clicked.connect(self.owner.parent_panel.go_back)
        title.addWidget(self.history_back)
        self.history_forward=W.QToolButton()
        self.history_forward.setText('Forward ▶')
        self.history_forward.setToolTip('Next structure in history (Alt+Right)')
        self.history_forward.setEnabled(False)
        self.history_forward.setSizePolicy(W.QSizePolicy.Policy.Fixed,
                                           W.QSizePolicy.Policy.Fixed)
        self.history_forward.setFixedWidth(91)
        self.history_forward.clicked.connect(self.owner.parent_panel.go_forward)
        title.addWidget(self.history_forward)
        lay.addLayout(title)

        split=W.QSplitter(C.Qt.Orientation.Horizontal)
        self.main_split=split
        lay.addWidget(split,1)
        gallery_wrap=W.QWidget()
        self.gallery_wrap=gallery_wrap
        gallery_wrap.setMinimumWidth(230)
        gallery_wrap.setMaximumWidth(850)  # Same resizable range as Levels.
        gl=W.QVBoxLayout(gallery_wrap)
        gl.setContentsMargins(5,9,5,9)
        gl.addWidget(section_label('Definitions · Existing bank IDs'))
        findrow=W.QHBoxLayout()
        self.search=W.QLineEdit();self.search.setPlaceholderText('ID in hex · e.g. 19')
        self.search.returnPressed.connect(self.search_id)
        findrow.addWidget(self.search)
        go=W.QPushButton('Go');go.clicked.connect(self.search_id);findrow.addWidget(go)
        gl.addLayout(findrow)
        self.only_unused=W.QCheckBox('Not referenced in any level')
        self.only_unused.stateChanged.connect(self.reset_gallery)
        gl.addWidget(self.only_unused)
        self.gallery=DefinitionGallery()
        self.gallery.setVerticalScrollMode(W.QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.gallery.verticalScrollBar().setSingleStep(13)
        self.gallery.setViewMode(W.QListView.ViewMode.IconMode)
        self.gallery.setResizeMode(W.QListView.ResizeMode.Adjust)
        self.gallery.setMovement(W.QListView.Movement.Static)
        self.gallery.setIconSize(C.QSize(76,68))
        self.gallery.setGridSize(C.QSize(*thumbnail_cell_size(76,68)))
        self.gallery.itemClicked.connect(lambda item:self.id_spin.setValue(item.data(C.Qt.ItemDataRole.UserRole)))
        gl.addWidget(self.gallery,1)
        self.definition_zoom_label=self._gallery_zoom_row(gl,'definition')
        page_row=W.QHBoxLayout()
        prev=W.QPushButton('◀ Prev');prev.clicked.connect(lambda:self.change_page(-1));page_row.addWidget(prev)
        self.page_label=qlabel('')
        page_row.addWidget(self.page_label)
        nxt=W.QPushButton('Next ▶');nxt.clicked.connect(lambda:self.change_page(1));page_row.addWidget(nxt)
        gl.addLayout(page_row)
        split.addWidget(gallery_wrap)

        center=W.QWidget()
        center.setMinimumWidth(280)
        cl=W.QVBoxLayout(center)
        self.definition_title=section_label('')
        cl.addWidget(self.definition_title)

        self.editor_split=W.QSplitter(C.Qt.Orientation.Vertical)
        self.editor_split.splitterMoved.connect(lambda _pos,_idx:self._queue_preview_fit())
        preview_area=W.QWidget()
        upper=W.QVBoxLayout(preview_area)
        upper.setContentsMargins(0,0,0,0)
        self.preview=PixelView()
        self.preview.verticalScrollBar().setSingleStep(13)
        self.preview.setMinimumSize(230,104)
        self.preview.resized.connect(self._queue_preview_fit)
        self.preview.clicked.connect(self.preview_clicked)
        self.preview.double_clicked.connect(self.preview_double_clicked)
        self.preview.hovered.connect(self.preview_hovered)
        self.preview.pointer_left.connect(self.clear_preview_hover)
        self.preview.control_key_changed.connect(self._control_key_changed)
        self.preview.zoom_request.connect(self.preview_zoom)
        self.preview_zoom_factor=2
        upper.addWidget(self.preview,1)
        self.preview_help=qlabel('Double-click: inspect child  ·  Ctrl+click: paint selected brush')
        self.preview_help.setWordWrap(True)
        upper.addWidget(self.preview_help)
        self.editor_split.addWidget(preview_area)

        if self.kind!='VDP tile':
            tools=W.QGroupBox('Child structures · Paint brushes')
            form=W.QVBoxLayout(tools)
            # Keep the child thumbnails close to the left edge, like Definitions.
            form.setContentsMargins(3,9,3,4)
            form.setSpacing(3)
            filters=W.QHBoxLayout()
            self.brush_filter=W.QLineEdit()
            self.brush_filter.setPlaceholderText('Filter hex IDs  ·  e.g. 1A')
            self.brush_filter.setClearButtonEnabled(True)
            self.brush_filter.textChanged.connect(lambda _text:self.populate_brush_gallery(reset_scroll=True))
            filters.addWidget(self.brush_filter,2)
            self.only_here=W.QCheckBox('Already in this structure')
            self.only_here.toggled.connect(lambda _checked:self.populate_brush_gallery(reset_scroll=True))
            filters.addWidget(self.only_here)
            form.addLayout(filters)
            self.brush_gallery=ResponsiveBrushGrid()
            self.brush_gallery.verticalScrollBar().setSingleStep(13)
            # The parent group already provides a border; avoid an extra inset.
            self.brush_gallery.setFrameShape(W.QFrame.Shape.NoFrame)
            self.brush_gallery.itemClicked.connect(
                lambda item:self.choose_brush(item.data(C.Qt.ItemDataRole.UserRole)))
            form.addWidget(self.brush_gallery,1)
            self.child_zoom_label=self._gallery_zoom_row(form,'child')
            self.editor_split.addWidget(tools)
            self.editor_split.setChildrenCollapsible(False)
            self.editor_split.setStretchFactor(0,5)
            self.editor_split.setStretchFactor(1,4)
            self.editor_split.setSizes(list(DEFAULT_VERTICAL_SPLIT_SIZES))
            self._brush_thumb_cache_key=None
            self._brush_thumb_cache={}
        else:
            self.brush_gallery=None
            self.brush_filter=None
            self.only_here=None
        cl.addWidget(self.editor_split,1)
        split.addWidget(center)

        details=W.QWidget()
        self.details=details
        details.setMinimumWidth(240)
        details.setMaximumWidth(450)
        dl=W.QVBoxLayout(details)
        dl.addWidget(section_label('Raw definition & references'))
        self.raw_info=W.QPlainTextEdit()
        self.raw_info.verticalScrollBar().setSingleStep(13)
        self.raw_info.setReadOnly(True)
        self.raw_info.setFont(G.QFont('DejaVu Sans Mono',9))
        self.raw_info.setMinimumHeight(115)
        dl.addWidget(self.raw_info,3)

        selected_area=W.QWidget()
        self.selected_area=selected_area
        selected_layout=W.QVBoxLayout(selected_area)
        selected_layout.setContentsMargins(0,0,0,0)
        selected_layout.setSpacing(4)
        # Keep the child ID adjacent to the preview heading.
        selected_heading=W.QHBoxLayout()
        selected_heading.setContentsMargins(0,0,0,0)
        selected_heading.setSpacing(8)
        selected_title=section_label('Selected substructure to draw')
        selected_title.setMinimumWidth(0)
        selected_title.setSizePolicy(W.QSizePolicy.Policy.Ignored,
                                     W.QSizePolicy.Policy.Fixed)
        selected_heading.addWidget(selected_title,1)
        self.selected_child_name=qlabel('No brush selected')
        self.selected_child_name.setSizePolicy(W.QSizePolicy.Policy.Preferred,
                                               W.QSizePolicy.Policy.Fixed)
        selected_heading.addWidget(self.selected_child_name)
        selected_layout.addLayout(selected_heading)
        self.selected_child_preview=ArtworkPreview(minimum=100)
        # Let the artwork fill the space allocated to the selected-brush pane.
        self.selected_child_preview.setMaximumHeight(16777215)
        self.selected_child_preview.setSizePolicy(W.QSizePolicy.Policy.Preferred,
                                                  W.QSizePolicy.Policy.Expanding)
        self.selected_child_preview.setToolTip('Click to open this substructure')
        self.selected_child_preview.activated.connect(self.open_selected_child)
        selected_layout.addWidget(self.selected_child_preview,1)
        dl.addWidget(selected_area,2)
        split.addWidget(details)
        split.setSizes([325,640,320])
        # Programmatic splitter restoration must not overwrite the saved proportions.
        split.splitterMoved.connect(lambda _pos,_index:self._remember_split('horizontal'))
        self.editor_split.splitterMoved.connect(
            lambda _pos,_index:self._remember_split('vertical'))

    def _gallery_zoom_row(self,layout,which):
        """Compact zoom-in / percentage / zoom-out controls on one row."""
        row=W.QHBoxLayout()
        row.setContentsMargins(0,0,0,0)
        row.setSpacing(5)
        row.addStretch(1)
        inc=W.QToolButton()
        inc.setText('+')
        inc.setToolTip('Zoom in gallery thumbnails')
        inc.clicked.connect(lambda _checked=False,k=which:self.adjust_gallery_zoom(k,1))
        row.addWidget(inc)
        label=qlabel('100%')
        label.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
        label.setMinimumWidth(48)
        label.setToolTip('Thumbnail zoom; shared across banks for this structure type')
        row.addWidget(label)
        dec=W.QToolButton()
        dec.setText('−')
        dec.setToolTip('Zoom out gallery thumbnails')
        dec.clicked.connect(lambda _checked=False,k=which:self.adjust_gallery_zoom(k,-1))
        row.addWidget(dec)
        row.addStretch(1)
        layout.addLayout(row)
        return label

    def adjust_gallery_zoom(self,which,direction):
        """Only thumbnails change; their bank-local definitions are untouched."""
        prefs=self.owner.parent_panel.view_preferences[self.kind]
        if which=='definition':
            new=step_gallery_zoom(prefs.definition_zoom,direction)
            if new==prefs.definition_zoom:return
            prefs.definition_zoom=new
        elif which=='child' and self.brush_gallery is not None:
            new=step_gallery_zoom(prefs.child_zoom,direction)
            if new==prefs.child_zoom:return
            prefs.child_zoom=new
        else:
            raise ValueError(f'Unknown gallery: {which}')
        # Hidden bank pages apply the shared zoom when next shown.
        self.apply_shared_gallery_zooms(repopulate=True)

    def apply_shared_gallery_zooms(self,*,repopulate=False):
        """Synchronise widget geometry with type-wide zoom preferences."""
        definition=self.definition_gallery_zoom
        if self._applied_definition_zoom!=definition:
            self._applied_definition_zoom=definition
            self.definition_zoom_label.setText(f'{definition}%')
            box_w,box_h=scaled_size(76,68,definition)
            iw,ih=fitted_structure_icon_size(self.kind,box_w,box_h,
                                             fractional=definition!=100)
            cw,ch=structure_thumbnail_cell_size(self.kind,iw,ih)
            self.gallery.set_zoom_metrics(iw,ih,cw,ch)
            # At 300%, one full thumbnail must still fit when the user
            # drags the sidebar as narrow as possible.
            self.gallery_wrap.setMinimumWidth(max(230,cw+20))
            if repopulate and self.host.document:
                self.populate_gallery()
                self.gallery.doItemsLayout()
        child=self.child_gallery_zoom
        if self.brush_gallery is not None and self._applied_child_zoom!=child:
            self._applied_child_zoom=child
            self.child_zoom_label.setText(f'{child}%')
            childkind=LAYERS[LAYERS.index(self.kind)+1]
            box_w,box_h=scaled_size(56,58,child)
            iw,ih=fitted_structure_icon_size(childkind,box_w,box_h,
                                             fractional=child!=100)
            self.brush_gallery.set_thumbnail_metrics(
                iw,ih,*structure_thumbnail_cell_size(childkind,iw,ih))
            self._brush_thumb_cache.clear()
            if repopulate and self.host.document:
                self.populate_brush_gallery()

    def _remember_split(self,which):
        if not self.isVisible():
            return
        splitter=self.main_split if which=='horizontal' else self.editor_split
        self.owner.parent_panel.view_preferences[self.kind].remember_split(
            which,splitter.sizes())

    def apply_shared_splitters(self):
        """Restore the structure type's splits after the destination is shown."""
        if not self.isVisible():
            return
        prefs=self.owner.parent_panel.view_preferences[self.kind]
        for which,splitter in (('horizontal',self.main_split),
                               ('vertical',self.editor_split)):
            if splitter.count()<2:
                continue
            sizes=prefs.split_sizes(which,sum(splitter.sizes()))
            if sizes is not None:
                with C.QSignalBlocker(splitter):
                    splitter.setSizes(sizes)
        self._queue_preview_fit()

    def _index(self):
        return self.host.index()

    def _renderer(self):
        return self.host.renderer()

    def change_tilesheet(self,*args):
        """Apply the bank's tilesheet to every structure type in that bank."""
        self.owner.parent_panel.set_tilesheet(self.bank,self.world_box.currentData())

    def reload(self,*,gallery=True):
        if not self.host.document:return
        idx=self._index()
        cap=idx.capacity(self.bank,self.kind)
        self.id_spin.blockSignals(True)
        self.id_spin.setMaximum(cap-1)
        self.id=min(self.id,cap-1)
        self.id_spin.setValue(self.id)
        self.id_spin.blockSignals(False)
        if self.brush_gallery is not None:
            child=LAYERS[LAYERS.index(self.kind)+1]
            self.brush=min(self.brush,idx.capacity(self.bank,child)-1)
        if gallery:self.populate_gallery()
        self.draw_current()

    def choose_id(self,new_id):
        self.id=new_id
        if self.host.document:
            self.draw_current()
            self.owner.parent_panel.record_if_active(self)

    def _brush_icon(self,ident,already,world,childkind):
        """Original-aspect pixel-art tile thumbnail, not a stretched square."""
        key=(ident,already)
        version=self._renderer().image_version(self.bank,childkind,ident)
        cached=self._brush_thumb_cache.get(key)
        if cached is not None and cached[0]==version:
            return cached[1]
        try:
            pic=self._renderer().render(self.bank,childkind,ident,world)
            voids=void_metatile_cells(self._index(),self.bank,childkind,ident)
            box_w,box_h=scaled_size(56,58,self.child_gallery_zoom)
            pix=pil_pixmap(fitted_void_thumbnail(
                pic,voids,box_w,box_h,fractional=self.child_gallery_zoom!=100))
            iw,ih=pix.width(),pix.height()
            if already and iw>=16:
                painter=G.QPainter(pix)
                painter.setRenderHint(G.QPainter.RenderHint.Antialiasing,True)
                painter.setPen(G.QPen(G.QColor('#211B13'),1))
                painter.setBrush(G.QBrush(G.QColor('#F0C266')))
                painter.drawEllipse(max(0,iw-10),1,9,9)
                painter.end()
            icon=G.QIcon(pix)
        except (ValueError,IndexError):
            icon=G.QIcon()
        self._brush_thumb_cache[key]=(version,icon)
        return icon

    def populate_brush_gallery(self,*args,reset_scroll=False):
        """Reuse child-gallery items to preserve selection and scroll position."""
        if self.brush_gallery is None or not self.host.document:return
        idx=self._index()
        childkind=LAYERS[LAYERS.index(self.kind)+1]
        world=self.world_box.currentData()
        key=(id(self.host.document),self.bank,world,childkind)
        if key != self._brush_thumb_cache_key:
            self._brush_thumb_cache.clear()
            self._brush_thumb_cache_key=key
        already=Counter(idx.children(self.bank,self.kind,self.id))
        ids=palette_ids(idx.capacity(self.bank,childkind),already,
                        self.brush_filter.text(),self.only_here.isChecked())
        gallery=self.brush_gallery
        scroll=gallery.verticalScrollBar()
        old_scroll=scroll.value()
        old_ids=[gallery.item(i).data(C.Qt.ItemDataRole.UserRole)
                 for i in range(gallery.count())]
        rebuild=old_ids!=ids
        gallery.setUpdatesEnabled(False)
        gallery.blockSignals(True)
        if rebuild:gallery.clear()
        digits=3 if childkind=='VDP tile' else 2
        for i,ident in enumerate(ids):
            icon=self._brush_icon(ident,ident in already,world,childkind)
            if rebuild:
                item=W.QListWidgetItem(icon,f'${ident:0{digits}X}')
                item.setTextAlignment(C.Qt.AlignmentFlag.AlignCenter)
                item.setData(C.Qt.ItemDataRole.UserRole,ident)
                gallery.addItem(item)
            else:
                item=gallery.item(i)
                version=self._renderer().image_version(self.bank,childkind,ident)
                icon_key=(world,version,ident in already,self.child_gallery_zoom)
                if item.data(C.Qt.ItemDataRole.UserRole+1)!=icon_key:
                    item.setIcon(icon)
            item.setData(C.Qt.ItemDataRole.UserRole+1,
                         (world,self._renderer().image_version(self.bank,childkind,ident),
                          ident in already,self.child_gallery_zoom))
            item.setToolTip(f'{childkind} ${ident:0{digits}X} · '
                            f'{already[ident]} placement(s) in this structure · '
                            f'{idx.count(self.bank,childkind,ident):,} in stored levels')
            # A strip is too narrow for the usual gold "already used" dot.
            # Highlight its ID instead, without covering the tiny artwork.
            if childkind=='Strip':
                item.setForeground(G.QBrush(G.QColor('#F0C266'))
                                   if ident in already else G.QBrush())
            if item.isSelected() != (ident==self.brush):
                item.setSelected(ident==self.brush)
        gallery.blockSignals(False)
        gallery.setUpdatesEnabled(True)
        if reset_scroll:
            scroll.setValue(0)
        elif rebuild:
            # Preserve scroll position across filtered-list rebuilds.
            scroll.setValue(min(old_scroll,scroll.maximum()))
            C.QTimer.singleShot(0,lambda val=old_scroll,sb=scroll:
                                sb.setValue(min(val,sb.maximum())))

    def search_id(self):
        text=self.search.text().strip().lower().removeprefix('$').removeprefix('0x')
        try:value=int(text,16)
        except ValueError:
            W.QMessageBox.warning(self,'Invalid ID','Enter a hexadecimal definition ID, such as 0A or 19.')
            return
        if value>self.id_spin.maximum():
            W.QMessageBox.warning(self,'Invalid ID','ID exceeds this bank’s existing table capacity.')
            return
        self.id_spin.setValue(value)
        ids=self._visible_ids()
        if value in ids:
            self.page=ids.index(value)//self.PAGE_SIZE
            self.populate_gallery()

    def _visible_ids(self):
        idx=self._index()
        ids=list(idx.ids(self.bank,self.kind))
        if self.only_unused.isChecked():
            ids=[v for v in ids if idx.count(self.bank,self.kind,v)==0]
        return ids

    def reset_gallery(self,*args):
        self.page=0
        self.populate_gallery()

    def change_page(self,delta):
        pages=max(1,(len(self._visible_ids())+self.PAGE_SIZE-1)//self.PAGE_SIZE)
        self.page=wrap_page(self.page,delta,pages)
        self.populate_gallery()

    def populate_gallery(self):
        if not self.host.document:return
        idx=self._index()
        renderer=self._renderer()
        ids=self._visible_ids()
        pages=max(1,(len(ids)+self.PAGE_SIZE-1)//self.PAGE_SIZE)
        self.page=min(self.page,pages-1)
        start=self.page*self.PAGE_SIZE
        page_ids=ids[start:start+self.PAGE_SIZE]
        gallery=self.gallery
        previous=[gallery.item(i).data(C.Qt.ItemDataRole.UserRole)
                  for i in range(gallery.count())]
        rebuild=previous!=page_ids
        world=self.world_box.currentData()
        gallery.setUpdatesEnabled(False)
        gallery.blockSignals(True)
        if rebuild:gallery.clear()
        for i,ident in enumerate(page_ids):
            version=(id(self.host.document),world,self.definition_gallery_zoom,
                     renderer.image_version(self.bank,self.kind,ident))
            item=gallery.item(i) if not rebuild else None
            if item is None or item.data(C.Qt.ItemDataRole.UserRole+1)!=version:
                try:
                    pic=renderer.render(self.bank,self.kind,ident,world)
                    purple=void_metatile_cells(idx,self.bank,self.kind,ident)
                    box_w,box_h=scaled_size(76,68,self.definition_gallery_zoom)
                    icon=G.QIcon(pil_pixmap(fitted_void_thumbnail(
                        pic,purple,box_w,box_h,
                        fractional=self.definition_gallery_zoom!=100)))
                except (ValueError,IndexError):
                    icon=G.QIcon()
                if item is None:
                    item=W.QListWidgetItem(icon,f'${ident:02X}')
                    item.setTextAlignment(C.Qt.AlignmentFlag.AlignCenter)
                    item.setData(C.Qt.ItemDataRole.UserRole,ident)
                    gallery.addItem(item)
                else:
                    item.setIcon(icon)
                item.setData(C.Qt.ItemDataRole.UserRole+1,version)
            count=idx.count(self.bank,self.kind,ident)
            # Narrow definitions should not have wide cells just to fit counts.
            # The reference count remains available on hover.
            item.setText(f'${ident:02X}' if self.kind in ('Halfscreen','Strip')
                         else f'${ident:02X} ({count})')
            item.setToolTip(f'{self.kind} ${ident:02X} · {count} total references')
            if item.isSelected()!=(ident==self.id):
                item.setSelected(ident==self.id)
        gallery.blockSignals(False)
        gallery.setUpdatesEnabled(True)
        self.page_label.setText(f'{self.page+1}/{pages}')

    def draw_current(self,*args):
        if not self.host.document or self._updating:return
        idx=self._index()
        renderer=self._renderer()
        kind=self.kind
        ident=self.id
        bank=self.bank
        self.definition_title.setText(f'Bank ${bank:02X}  /  {kind} ${ident:02X} '
                                      f'     ·  {idx.count(bank,kind,ident)} total references')
        scene=self.preview.scene()
        self._hover_item=None  # scene.clear() destroys every graphic item
        scene.clear()
        world=self.world_box.currentData()
        try:image=renderer.render(bank,kind,ident,world)
        except Exception as exc:
            self.raw_info.setPlainText('Cannot render: '+str(exc))
            return
        cells=void_metatile_cells(idx,bank,kind,ident)
        p=scene.addPixmap(pil_pixmap(mark_void_tiles(image,cells)))
        p.setZValue(0)
        scene.setSceneRect(0,0,image.width,image.height)
        if kind!='VDP tile':
            boxes=child_boxes(kind)
            childkind=LAYERS[LAYERS.index(kind)+1]
            kids=idx.children(bank,kind,ident)
            for i,(x,y,w,h) in enumerate(boxes):
                pen=G.QPen(G.QColor(255,255,255,170),.6)
                pen.setCosmetic(True)
                rect=scene.addRect(x+.2,y+.2,w-.4,h-.4,pen,G.QBrush(G.QColor(0,0,0,15)))
                rect.setZValue(5)
                rect.setData(0,('child',i,kids[i]))
                rect.setToolTip(f'{childkind} ${kids[i]:02X} · double-click to inspect, Ctrl+click to paint')
                if w>=32 and h>=24:
                    lab=scene_text(scene,x+3,y+2,f'${kids[i]:02X}',color='#FFFFFF',size=8,z=6)
                    lab.setData(0,('child',i,kids[i]))
            self.populate_brush_gallery()
        self.preview_image_size=image.size
        if self.preview_preferred is None:
            self.preview_preferred=(2 if image.width>=128 else 4 if image.width>=16 else 8)
        self._queue_preview_fit()
        if self._hover_coords is not None:
            self.preview_hovered(*self._hover_coords)
        if idx.count(bank,kind,ident)>0:
            count_label=f'Used in {idx.count(bank,kind,ident):,} placements.'
        else:count_label='Currently unreferenced.'
        data=idx.raw(bank,kind,ident)
        info=(f'Bank ${bank:02X}  ·  {kind} ${ident:02X}\n'
              f'CPU table address: ${idx.cpu(bank,kind,ident):04X}\n' if kind!='VDP tile' else
              f'Bank ${bank:02X} · Graphical tile ${ident:03X} (VRAM ${ident*32:04X})\n')
        if data is not None:
            info+='Bytes: '+data.hex(' ').upper()+'\n'
        info+=f'\n{count_label}\n'
        if kind!='VDP tile':
            ck=LAYERS[LAYERS.index(kind)+1]
            info+='\nDirect child references:\n'
            for i,c in enumerate(idx.children(bank,kind,ident)):
                info+=f'  slot {i}: {ck} ${c:03X}\n'
        # List unique stages from the reference index, without placement coordinates.
        levels=idx.usages(bank,kind,ident)
        info+='\nLevels containing this definition:\n'
        info+=''.join(f'  {LEVELS[level][0]}\n' for level in sorted(levels)) if levels else '  None\n'
        self.raw_info.setPlainText(info)

    def choose_brush(self,value):
        """A gallery click only selects the brush; painting still needs Ctrl."""
        if self.brush_gallery is None or value is None:return
        value=int(value)
        childkind=LAYERS[LAYERS.index(self.kind)+1]
        if not 0<=value<self._index().capacity(self.bank,childkind):return
        self.brush=value
        for i in range(self.brush_gallery.count()):
            item=self.brush_gallery.item(i)
            if item.data(C.Qt.ItemDataRole.UserRole)==value:
                self.brush_gallery.setCurrentItem(item)
                break
        self._update_selected_child_preview()

    def open_selected_child(self):
        """The selected-child artwork is another way to drill into that ID."""
        if self.host.document and self.brush_gallery is not None:
            self.owner.navigate(self.kind,self.brush)

    def _update_selected_child_preview(self):
        if self.brush_gallery is None or not self.host.document:
            self.selected_child_name.setText('No drawable child for graphical tiles')
            self.selected_child_preview.set_artwork(None)
            return
        childkind=LAYERS[LAYERS.index(self.kind)+1]
        ident=self.brush
        self.selected_child_name.setText(f'{childkind} ${ident:03X}'
                    if childkind=='VDP tile' else f'{childkind} ${ident:02X}')
        try:
            pic=self._renderer().render(self.bank,childkind,ident,self.world_box.currentData())
            marked=void_thumbnail(pic,void_metatile_cells(self._index(),self.bank,childkind,ident),
                                  pic.width,pic.height)
            self.selected_child_preview.set_artwork(pil_pixmap(marked))
        except (IndexError,ValueError):
            self.selected_child_preview.set_artwork(None)

    def _queue_preview_fit(self):
        """Debounce splitter/viewport changes until Qt has sized the pane."""
        if self._fit_pending:return
        self._fit_pending=True
        C.QTimer.singleShot(0,self._fit_structure_preview)

    def _fit_structure_preview(self):
        self._fit_pending=False
        if self.preview_image_size is None:return
        viewport=self.preview.viewport()
        if viewport.width()<2 or viewport.height()<2:return
        target=auto_fit_zoom(self.preview_image_size,
                             (viewport.width(),viewport.height()),
                             self.preview_preferred or 2)
        if abs(target-self.preview.scale_factor)>1e-8:
            self.preview.set_zoom(target)
            if self.preview.scene() is not None:
                self.preview.centerOn(self.preview.scene().sceneRect().center())

    def preview_zoom(self,direction):
        """Manual zoom changes the preferred upper limit, but auto-fit wins."""
        old=self.preview_preferred or 2
        self.preview_preferred=max(0.125,min(32,old*(2 if direction>0 else .5)))
        self._queue_preview_fit()

    def _control_key_changed(self,pressed):
        self._ctrl_in_preview=bool(pressed)
        if self._hover_coords is not None:
            self.preview_hovered(*self._hover_coords)
        if self.brush_gallery is None:return
        self.preview_help.setText(
            'Ctrl held · click to paint selected child.' if pressed else
            'Double-click: inspect child  ·  Ctrl+click: paint selected brush')

    def _preview_control_held(self):
        return self._ctrl_in_preview or bool(
            W.QApplication.keyboardModifiers() & C.Qt.KeyboardModifier.ControlModifier)

    def clear_preview_hover(self):
        self._hover_coords=None
        if self._hover_item is not None:
            try:self.preview.scene().removeItem(self._hover_item)
            except RuntimeError:pass  # scene.clear() may already have run
            self._hover_item=None

    def preview_hovered(self,x,y):
        """Outline (do not fill) the cell that a Ctrl+click would replace."""
        self._hover_coords=(x,y)
        scene=self.preview.scene()
        if self._hover_item is not None:
            try:scene.removeItem(self._hover_item)
            except RuntimeError:pass
            self._hover_item=None
        if not self.host.document or self.kind=='VDP tile' or not self._preview_control_held():
            return
        boxes=child_boxes(self.kind)
        slot=subdivision_at(boxes,x,y)
        if slot is None:return
        left,top,width,height=boxes[slot]
        pen=G.QPen(G.QColor('#FF9C24'),2.5)
        pen.setCosmetic(True)
        outline=scene.addRect(left,top,width,height,pen,
            G.QBrush(C.Qt.BrushStyle.NoBrush))
        outline.setZValue(100)
        outline.setAcceptedMouseButtons(C.Qt.MouseButton.NoButton)
        self._hover_item=outline

    def preview_clicked(self,x,y,data):
        if not isinstance(data,tuple) or data[0]!='child':return
        _,slot,child_id=data
        if self.kind=='VDP tile':return
        if not self._preview_control_held():
            return  # Unmodified click only selects; double-click opens a child.
        try:
            self.host.perform_edit('paint_structure',self.bank,self.kind,self.id,slot,self.brush)
        except EditError as exc:
            W.QMessageBox.warning(self,'Cannot edit definition',str(exc))

    def preview_double_clicked(self,x,y,data):
        """Browse on a normal double-click, never on Ctrl+click painting."""
        if self.kind=='VDP tile' or not isinstance(data,tuple) or data[0]!='child':
            return
        self.owner.navigate(self.kind,data[2])



class StructureBank(W.QWidget):
    def __init__(self,host,bank,parent_panel):
        super().__init__()
        self.bank=bank
        self.host=host
        self.parent_panel=parent_panel
        lay=W.QVBoxLayout(self)
        lay.setContentsMargins(0,0,0,0)
        self.tabs=W.QTabWidget()
        self.panes=[]
        for kind in LAYERS:
            pane=StructureEditor(host,self,bank,kind)
            self.panes.append(pane)
            self.tabs.addTab(pane,kind+'s' if kind not in ('VDP tile',) else '8×8 tiles')
        self.bank_selector=W.QComboBox()
        self.bank_selector.setObjectName('structureBankSelector')
        self.bank_selector.setToolTip('Select terrain definition bank')
        for bank_id,worlds in BANK_WORLDS.items():
            description=', '.join('warp' if world=='warp' else world for world in worlds)
            self.bank_selector.addItem(f'Bank {bank_id} (worlds {description})',bank_id)
        self.bank_selector.setCurrentIndex(self.bank_selector.findData(self.bank))
        self.bank_selector.currentIndexChanged.connect(self.change_bank)
        self.tabs.setCornerWidget(self.bank_selector,C.Qt.Corner.TopLeftCorner)
        self.tabs.currentChanged.connect(self.refresh_current)
        lay.addWidget(self.tabs)

    def change_bank(self,index):
        bank=self.bank_selector.itemData(index)
        if bank is not None:
            self.parent_panel.select_bank(bank)

    def refresh_current(self,index=None):
        if index is None:index=self.tabs.currentIndex()
        if index>=0:
            pane=self.panes[index]
            pane.apply_shared_gallery_zooms()
            # Restore split sizes after the tab receives its final geometry.
            C.QTimer.singleShot(0,pane.apply_shared_splitters)
            if self.host.document:
                pane.reload()
                self.parent_panel.record_if_active(pane)

    def navigate(self,kind,child_id):
        pos=LAYERS.index(kind)+1
        if pos>=len(LAYERS):return
        self.parent_panel.open_definition(self.bank,LAYERS[pos],child_id)


class StructuresPanel(W.QWidget):
    """Own a single browser history shared by all structure banks/layers."""
    def __init__(self,host):
        super().__init__()
        self.host=host
        self.history=StructureHistory(max_depth=128)
        self._suppress_history=False
        self.view_preferences={kind:StructureViewPreferences.for_kind(kind) for kind in LAYERS}
        self.tilesheet_worlds={bank:worlds[0] for bank,worlds in BANK_WORLDS.items()}
        lay=W.QVBoxLayout(self)
        lay.setContentsMargins(6,6,6,6)
        self.tabs=W.QStackedWidget()
        self.bank_panels=[]
        for bank in (5,6,7):
            panel=StructureBank(host,bank,self)
            self.bank_panels.append(panel)
            self.tabs.addWidget(panel)
        self.tabs.currentChanged.connect(self.refresh_current)
        lay.addWidget(self.tabs,1)
        # Each bank page owns a dropdown; all must track the active bank.
        self._sync_bank_selectors(5)
        self.back_shortcut=G.QShortcut(G.QKeySequence('Alt+Left'),self)
        self.back_shortcut.setContext(C.Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.back_shortcut.activated.connect(self.go_back)
        self.forward_shortcut=G.QShortcut(G.QKeySequence('Alt+Right'),self)
        self.forward_shortcut.setContext(C.Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.forward_shortcut.activated.connect(self.go_forward)

    def set_tilesheet(self,bank,world):
        """Synchronise the preview palette across a bank's structure editors."""
        if bank not in self.tilesheet_worlds or world not in BANK_WORLDS[bank]:
            return
        if self.tilesheet_worlds[bank]==world:
            return
        self.tilesheet_worlds[bank]=world
        bank_panel=self.bank_panels[(5,6,7).index(bank)]
        for pane in bank_panel.panes:
            selector=pane.world_box
            new_index=selector.findData(world)
            if new_index>=0 and new_index!=selector.currentIndex():
                with C.QSignalBlocker(selector):
                    selector.setCurrentIndex(new_index)
            if hasattr(pane,'_brush_thumb_cache'):
                pane._brush_thumb_cache_key=None
                pane._brush_thumb_cache.clear()
        # Inactive structure types redraw with this tilesheet when shown.
        if self.host.document and self.tabs.currentWidget() is bank_panel:
            active=bank_panel.tabs.currentWidget()
            if active is not None:
                active.populate_gallery()
                active.draw_current()
                active._update_selected_child_preview()

    def _sync_bank_selectors(self, bank):
        """Update each bank-selector widget without triggering another switch."""
        for bank_panel in self.bank_panels:
            selector=bank_panel.bank_selector
            index=selector.findData(bank)
            if index>=0 and selector.currentIndex()!=index:
                with C.QSignalBlocker(selector):
                    selector.setCurrentIndex(index)

    def select_bank(self,bank):
        """Change bank from the selector or history, keeping every copy current."""
        if bank not in (5,6,7):return
        self._sync_bank_selectors(bank)
        panel=self.bank_panels[(5,6,7).index(bank)]
        if self.tabs.currentWidget() is not panel:
            self.tabs.setCurrentWidget(panel)

    def current_location(self):
        bank_panel=self.tabs.currentWidget()
        if bank_panel is None:return None
        pane=bank_panel.tabs.currentWidget()
        if pane is None:return None
        return (pane.bank,pane.kind,pane.id)

    def reset_history(self):
        """Never keep navigation into a previously opened ROM."""
        self.history.reset(self.current_location())
        self.update_history_buttons()

    def record_if_active(self,pane=None):
        if self._suppress_history or not self.host.document:
            return
        if self.host.tabs.currentWidget() is not self:
            return
        if pane is not None and self.tabs.currentWidget().tabs.currentWidget() is not pane:
            return
        location=self.current_location()
        if location is not None and self.history.visit(location):
            self.update_history_buttons()

    def update_history_buttons(self):
        for bank_panel in self.bank_panels:
            for pane in bank_panel.panes:
                pane.history_back.setEnabled(self.history.can_back)
                pane.history_forward.setEnabled(self.history.can_forward)

    def open_definition(self,bank,kind,ident,*,record=True):
        """Navigate atomically: tab-switch signals must not add intermediate IDs."""
        if self.host.document is None or bank not in (5,6,7) or kind not in LAYERS:
            return False
        ident=int(ident)
        if not 0<=ident<self.host.index().capacity(bank,kind):
            return False
        bank_panel=self.bank_panels[(5,6,7).index(bank)]
        pane=bank_panel.panes[LAYERS.index(kind)]
        was_suppressed=self._suppress_history
        self._suppress_history=True
        try:
            self.select_bank(bank)
            bank_panel.tabs.setCurrentWidget(pane)
            if pane.id_spin.maximum()<ident:
                pane.reload()
            pane.id_spin.setValue(ident)
            self.host.tabs.setCurrentWidget(self)
        finally:
            self._suppress_history=was_suppressed
        if record:
            self.history.visit((bank,kind,ident))
        self.update_history_buttons()
        return True

    def go_back(self):
        location=self.history.back()
        if location is not None:
            self.open_definition(*location,record=False)

    def go_forward(self):
        location=self.history.forward()
        if location is not None:
            self.open_definition(*location,record=False)

    def refresh_current(self,index=None):
        if index is None:index=self.tabs.currentIndex()
        if index>=0:
            self._sync_bank_selectors(self.bank_panels[index].bank)
            if self.host.document:
                self.bank_panels[index].refresh_current()
                self.record_if_active()

