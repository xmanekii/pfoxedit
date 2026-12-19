"""Reusable Qt controls and pixel-art presentation widgets."""
from __future__ import annotations
from math import ceil

from PyQt6 import QtWidgets as W, QtGui as G, QtCore as C

from pfox.gui.qt_graphics import pil_pixmap
from pfox.support.gui_geometry import fit_nearest
from pfox.support.gallery_zoom import thumbnail_cell_size




class EventParameterSpin(W.QSpinBox):
    def __init__(self):
        super().__init__()
        self.staircase = False
        self.setDisplayIntegerBase(16)
        self.setPrefix('$')
        self.setMinimumWidth(75)
        self.setRange(0, 255)

    def set_staircase(self, enabled):
        self.staircase = enabled
        self.setRange(0, 0xF0 if enabled else 0xFF)
        self.setSingleStep(0x10 if enabled else 1)
        if enabled and self.value() & 0x0F:
            self.setValue(self.value() & 0xF0)

    def validate(self, text, pos):
        state, text, pos = super().validate(text, pos)
        if self.staircase and state == G.QValidator.State.Acceptable:
            if self.valueFromText(text) & 0x0F:
                state = G.QValidator.State.Intermediate if len(text.removeprefix('$')) == 1 else G.QValidator.State.Invalid
        return state, text, pos

    def fixup(self, text):
        if self.staircase:
            return self.prefix() + self.textFromValue(self.value())
        return super().fixup(text)


class AlignedXSpin(W.QSpinBox):
    def __init__(self):
        super().__init__()
        self.setRange(0, 0xFFF0)
        self.setDisplayIntegerBase(16)
        self.setPrefix('$')
        self.setSingleStep(16)
        self.setMinimumWidth(75)

    def validate(self, text, pos):
        state, text, pos = super().validate(text, pos)
        if state == G.QValidator.State.Acceptable and self.valueFromText(text) & 15:
            state = G.QValidator.State.Intermediate
        return state, text, pos

    def fixup(self, text):
        return self.prefix() + self.textFromValue(self.value())

    def stepBy(self, steps):
        self.setValue((self.value() // 16 + steps) * 16)


def hex_spin(low=0,high=255,value=0):
    box=W.QSpinBox()
    box.setRange(low,high)
    box.setDisplayIntegerBase(16)
    box.setPrefix('$')
    box.setValue(value)
    box.setMinimumWidth(75)
    return box


def qlabel(text,*,muted=False):
    l=W.QLabel(text)
    if muted:l.setStyleSheet('opacity: 0.85;')
    return l


def section_label(text):
    """Consistent sentence-case, bold headings for editor sections."""
    label=qlabel(text)
    font=label.font()
    font.setWeight(G.QFont.Weight.DemiBold)
    label.setFont(font)
    return label


def separator():
    line=W.QFrame()
    line.setFrameShape(W.QFrame.Shape.HLine)
    line.setFrameShadow(W.QFrame.Shadow.Sunken)
    return line


def scene_text(scene,x,y,text,color='#F5F5F5',size=10,weight=True,z=25):
    item=scene.addSimpleText(text,G.QFont('DejaVu Sans Mono',size,G.QFont.Weight.Bold if weight else G.QFont.Weight.Normal))
    item.setBrush(G.QBrush(G.QColor(color)))
    item.setPos(x,y)
    item.setZValue(z)
    return item


def palette_icon(pixmap,*,border='#A276DF',size=52):
    """Draw an aspect-preserving icon with a contrasting selection outline."""
    image=G.QPixmap(size,size)
    image.fill(G.QColor('#222222'))
    painter=G.QPainter(image)
    painter.setRenderHint(G.QPainter.RenderHint.SmoothPixmapTransform,False)
    if pixmap is not None and not pixmap.isNull():
        scaled=pixmap.scaled(size-8,size-8,
               C.Qt.AspectRatioMode.KeepAspectRatio,
               C.Qt.TransformationMode.FastTransformation)
        x=(size-scaled.width())//2;y=(size-scaled.height())//2
        painter.drawPixmap(x,y,scaled)
        painter.setPen(G.QPen(G.QColor(border),2))
        painter.drawRect(x,y,max(1,scaled.width()-1),max(1,scaled.height()-1))
    else:
        painter.setPen(G.QPen(G.QColor(border),2))
        painter.drawRect(4,4,size-9,size-9)
    painter.end()
    return G.QIcon(image)


def resized_tile_preview(image,box=(72,72)):
    """Preserve geometry and use nearest-neighbour for every palette preview."""
    if image.mode not in ('RGB','RGBA'):image=image.convert('RGBA')
    return pil_pixmap(fit_nearest(image,*box))


class ResponsiveBrushGrid(W.QListWidget):
    """Wrap fixed-size thumbnail cells without distributing spare row width."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setViewMode(W.QListView.ViewMode.IconMode)
        self.setSizePolicy(W.QSizePolicy.Policy.Ignored,
                           W.QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self.setFlow(W.QListView.Flow.LeftToRight)
        self.setLayoutDirection(C.Qt.LayoutDirection.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(W.QListView.ResizeMode.Adjust)
        self.setMovement(W.QListView.Movement.Static)
        self.setLayoutMode(W.QListView.LayoutMode.Batched)
        self.setBatchSize(80)
        self.setUniformItemSizes(True)
        self.setWordWrap(False)
        self.setSpacing(2)
        self.setIconSize(C.QSize(56,58))
        self.setVerticalScrollMode(W.QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(C.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSelectionMode(W.QAbstractItemView.SelectionMode.SingleSelection)
        self.setFocusPolicy(C.Qt.FocusPolicy.StrongFocus)
        self.setMinimumHeight(160)
        self.setStyleSheet('''QListWidget::item { padding: 0; border: 1px solid transparent; border-radius: 3px; }
                              QListWidget::item:selected { background: palette(highlight);
                                color: palette(highlighted-text); border: 1px solid #D3B5EF; }
                              QListWidget::item:hover:!selected { background: palette(alternate-base); }''')
        self._last_viewport_width=None
        self._cell_width,self._cell_height=thumbnail_cell_size(56,58)
        self._reflow_queued=False
        self.viewport().installEventFilter(self)
        self._reflow()

    def eventFilter(self,watched,event):
        if watched is self.viewport() and event.type()==C.QEvent.Type.Resize:
            self._queue_reflow()
        return super().eventFilter(watched,event)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self._reflow()
        self._queue_reflow()

    def _queue_reflow(self):
        if not self._reflow_queued:
            self._reflow_queued=True
            C.QTimer.singleShot(0,self._finish_reflow)

    def _finish_reflow(self):
        self._reflow_queued=False
        self._reflow()

    def set_thumbnail_metrics(self, icon_width:int, icon_height:int,
                              cell_width:int, cell_height:int):
        """Set fixed cell dimensions; a resize changes columns, not gaps."""
        self._cell_width=max(1,int(cell_width))
        self._cell_height=max(1,int(cell_height))
        self.setIconSize(C.QSize(max(1,int(icon_width)), max(1,int(icon_height))))
        self._last_viewport_width=None
        self._reflow()
        self._queue_reflow()

    def _reflow(self):
        viewport_width=self.viewport().width()
        desired=C.QSize(self._cell_width,self._cell_height)
        if self.gridSize()!=desired:
            self.setGridSize(desired)
        if viewport_width!=self._last_viewport_width:
            self._last_viewport_width=viewport_width
            # Relayout against the current viewport rather than a cached width.
            self.doItemsLayout()


class DefinitionGallery(W.QListWidget):
    """Structure-library icons wrap with fixed gaps at every zoom level."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self._wanted_icon=C.QSize(76,68)
        self._wanted_cell=C.QSize(*thumbnail_cell_size(76,68))
        self.setFlow(W.QListView.Flow.LeftToRight)
        self.setLayoutDirection(C.Qt.LayoutDirection.LeftToRight)
        self.setWrapping(True)
        self.setUniformItemSizes(True)
        self.setTextElideMode(C.Qt.TextElideMode.ElideRight)
        self.setSpacing(2)
        self._reflow_queued=False
        self.viewport().installEventFilter(self)
        self.setHorizontalScrollBarPolicy(C.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def set_zoom_metrics(self,icon_width:int,icon_height:int,
                         cell_width:int,cell_height:int):
        self._wanted_icon=C.QSize(icon_width,icon_height)
        self._wanted_cell=C.QSize(cell_width,cell_height)
        self._reflow()
        self._queue_reflow()

    def eventFilter(self,watched,event):
        if watched is self.viewport() and event.type()==C.QEvent.Type.Resize:
            self._queue_reflow()
        return super().eventFilter(watched,event)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self._reflow()
        self._queue_reflow()

    def _queue_reflow(self):
        if not self._reflow_queued:
            self._reflow_queued=True
            C.QTimer.singleShot(0,self._finish_reflow)

    def _finish_reflow(self):
        self._reflow_queued=False
        self._reflow()

    def _reflow(self):
        if self.gridSize()!=self._wanted_cell:
            self.setGridSize(self._wanted_cell)
        if self.iconSize()!=self._wanted_icon:
            self.setIconSize(self._wanted_icon)
        # Qt wraps whole cells; any unused space stays at the right edge.
        self.doItemsLayout()


class CompactObjectGrid(W.QListWidget):
    """Small sprite grid; all rows expand into the outer palette scroll area.

    Cells have a constant width so Qt itself can wrap at the viewport edge.
    Only the *number* of columns and therefore the widget height varies.
    """
    CELL_WIDTH=54
    CELL_HEIGHT=57

    def __init__(self,parent=None):
        super().__init__(parent)
        self.setViewMode(W.QListView.ViewMode.IconMode)
        self.setSizePolicy(W.QSizePolicy.Policy.Ignored,
                           W.QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(0)
        self.setFlow(W.QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(W.QListView.ResizeMode.Adjust)
        self.setMovement(W.QListView.Movement.Static)
        self.setLayoutMode(W.QListView.LayoutMode.SinglePass)
        self.setUniformItemSizes(True)
        self.setSpacing(0)
        self.setIconSize(C.QSize(38,38))
        self.setGridSize(C.QSize(self.CELL_WIDTH,self.CELL_HEIGHT))
        self.setVerticalScrollBarPolicy(C.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(C.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(W.QFrame.Shape.NoFrame)
        self.setStyleSheet("""QListWidget::item {padding:1px; border: 1px solid transparent;}
            QListWidget::item:selected {border: 1px solid #D7A9ED;
                background: palette(highlight); color: palette(highlighted-text);}""")
        self._last_layout=None
        self._reflow_queued=False
        self.viewport().installEventFilter(self)
        self._resize_grid()

    def eventFilter(self,watched,event):
        if watched is self.viewport() and event.type()==C.QEvent.Type.Resize:
            self._queue_reflow()
        return super().eventFilter(watched,event)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self._resize_grid()
        self._queue_reflow()

    def _queue_reflow(self):
        if not self._reflow_queued:
            self._reflow_queued=True
            C.QTimer.singleShot(0,self._finish_reflow)

    def _finish_reflow(self):
        self._reflow_queued=False
        self._resize_grid()

    def _resize_grid(self):
        # Repeat after resize events to use the viewport's settled width.
        width=max(1,self.viewport().width())
        columns=max(1,width//self.CELL_WIDTH)
        count=self.count()
        rows=max(1,ceil(count/columns))
        height=rows*self.CELL_HEIGHT+3
        if self.height()!=height:
            self.setFixedHeight(height)
        state=(width,columns,count)
        if state!=self._last_layout:
            self._last_layout=state
            self.doItemsLayout()


class ArtworkPreview(W.QLabel):
    activated=C.pyqtSignal()
    """Nearest-neighbour, aspect-preserving larger preview of active brush."""
    def __init__(self,minimum=140,parent=None,integer_scale=False):
        super().__init__(parent)
        self.source=None
        self.integer_scale=integer_scale
        self.interactive=True
        self.setMinimumHeight(minimum)
        self.setMaximumHeight(210)
        self.setMinimumWidth(130)
        self.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet('border: 1px solid palette(mid); border-radius: 3px; '
                           'background: palette(base);')
        self.setText('No brush selected')
        self.setToolTip('')

    def mousePressEvent(self,event):
        if (event.button()==C.Qt.MouseButton.LeftButton and self.interactive
                and self.source is not None):
            self.activated.emit()
            event.accept()
            return
        super().mousePressEvent(event)

    def set_interactive(self,enabled):
        self.interactive=bool(enabled)
        self.setCursor(C.Qt.CursorShape.PointingHandCursor if self.interactive and self.source
                       else C.Qt.CursorShape.ArrowCursor)

    def set_artwork(self,pixmap):
        self.source=pixmap if pixmap is not None and not pixmap.isNull() else None
        self.set_interactive(self.interactive)
        self._fit()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        if self.source is None:
            self.setPixmap(G.QPixmap())
            self.setText('No brush selected')
            return
        self.setText('')
        width=max(1,self.width()-14)
        height=max(1,self.height()-14)
        if self.integer_scale and self.source.width()<=width and self.source.height()<=height:
            scale=max(1,min(width//self.source.width(),height//self.source.height()))
            pixmap=self.source.scaled(self.source.width()*scale,self.source.height()*scale,
                                      C.Qt.AspectRatioMode.IgnoreAspectRatio,
                                      C.Qt.TransformationMode.FastTransformation)
        else:
            pixmap=self.source.scaled(width,height,
                                      C.Qt.AspectRatioMode.KeepAspectRatio,
                                      C.Qt.TransformationMode.FastTransformation)
        self.setPixmap(pixmap)

class PixelView(W.QGraphicsView):
    clicked=C.pyqtSignal(float,float,object)
    zoom_request=C.pyqtSignal(int)
    hovered=C.pyqtSignal(float,float)
    double_clicked=C.pyqtSignal(float,float,object)
    pointer_left=C.pyqtSignal()
    control_key_changed=C.pyqtSignal(bool)
    resized=C.pyqtSignal()
    drag_started=C.pyqtSignal(float,float,object)
    drag_moved=C.pyqtSignal(float,float,object)
    drag_finished=C.pyqtSignal(float,float,object)
    drag_cancelled=C.pyqtSignal()
    def __init__(self, *, wheel_zoom=True):
        super().__init__()
        self.wheel_zoom=wheel_zoom
        self.setScene(W.QGraphicsScene(self))
        self.setDragMode(W.QGraphicsView.DragMode.ScrollHandDrag)
        self.setRenderHints(G.QPainter.RenderHint.TextAntialiasing)
        # Keep the scaled pixel grid sharp.
        self.setRenderHint(G.QPainter.RenderHint.SmoothPixmapTransform,False)
        self.setViewportUpdateMode(W.QGraphicsView.ViewportUpdateMode.BoundingRectViewportUpdate)
        self.setTransformationAnchor(W.QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setBackgroundBrush(G.QBrush(G.QColor('#151515')))
        self.setCursor(C.Qt.CursorShape.CrossCursor)
        # Scrollbars need a normal cursor, not the canvas crosshair.
        for bar in (self.horizontalScrollBar(),self.verticalScrollBar()):
            bar.setCursor(C.Qt.CursorShape.ArrowCursor)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setFocusPolicy(C.Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(320,290)
        self.scale_factor=1.0
        self._pan_pos=None
        self.drag_predicate=None
        self._drag_candidate=None
        self._drag_active=False

    def set_zoom(self,value:float):
        self.scale_factor=float(value)
        self.resetTransform()
        self.scale(value,value)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.resized.emit()

    def mousePressEvent(self,event):
        if event.button() in (C.Qt.MouseButton.RightButton, C.Qt.MouseButton.MiddleButton):
            self._drag_candidate=None
            self._pan_pos=event.position().toPoint()
            self.setCursor(C.Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if event.button()==C.Qt.MouseButton.LeftButton:
            self.setFocus(C.Qt.FocusReason.MouseFocusReason)
            p=self.mapToScene(event.position().toPoint())
            data=self._click_data(p)
            self._drag_candidate=None
            self._drag_active=False
            if (self.drag_predicate is not None
                    and not (event.modifiers() & C.Qt.KeyboardModifier.ControlModifier)
                    and self.drag_predicate(data,p.x(),p.y())):
                self._drag_candidate=(event.position(),data)
            self.clicked.emit(p.x(),p.y(),data)
            event.accept()
            return
        super().mousePressEvent(event)

    def _click_data(self,point):
        # Pick tagged objects underneath cursor decorations and guides.
        for item in self.scene().items(point):
            node=item
            while node is not None:
                value=node.data(0)
                if value is not None:
                    return value
                node=node.parentItem()
        return None

    def mouseDoubleClickEvent(self,event):
        if event.button()==C.Qt.MouseButton.LeftButton:
            # Suppress navigation for a paint gesture.
            if not event.modifiers() & C.Qt.KeyboardModifier.ControlModifier:
                p=self.mapToScene(event.position().toPoint())
                self.double_clicked.emit(p.x(),p.y(),self._click_data(p))
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self,event):
        if self._drag_candidate is not None and self._pan_pos is None:
            start,meta=self._drag_candidate
            if event.buttons() & C.Qt.MouseButton.LeftButton:
                if (not self._drag_active and
                        (event.position()-start).manhattanLength()
                        >= W.QApplication.startDragDistance()):
                    self._drag_active=True
                    self.setCursor(C.Qt.CursorShape.ClosedHandCursor)
                    origin=self.mapToScene(start.toPoint())
                    self.drag_started.emit(origin.x(),origin.y(),meta)
                if self._drag_active:
                    p=self.mapToScene(event.position().toPoint())
                    self.drag_moved.emit(p.x(),p.y(),meta)
                    event.accept()
                    return
        if self._pan_pos is None:
            p=self.mapToScene(event.position().toPoint())
            self.hovered.emit(p.x(),p.y())
        if self._pan_pos is not None:
            point=event.position().toPoint()
            delta=point-self._pan_pos
            self._pan_pos=point
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value()-delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value()-delta.y())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def leaveEvent(self,event):
        self.pointer_left.emit()
        super().leaveEvent(event)

    def mouseReleaseEvent(self,event):
        if event.button()==C.Qt.MouseButton.LeftButton and self._drag_candidate is not None:
            _start,meta=self._drag_candidate
            was_dragging=self._drag_active
            self._drag_candidate=None
            self._drag_active=False
            if was_dragging:
                self.setCursor(C.Qt.CursorShape.CrossCursor)
                p=self.mapToScene(event.position().toPoint())
                self.drag_finished.emit(p.x(),p.y(),meta)
                event.accept()
                return
        if self._pan_pos is not None:
            self._pan_pos=None
            self.setCursor(C.Qt.CursorShape.CrossCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self,event):
        if event.key()==C.Qt.Key.Key_Escape and self._drag_active:
            self._drag_candidate=None
            self._drag_active=False
            self.setCursor(C.Qt.CursorShape.CrossCursor)
            self.drag_cancelled.emit()
            event.accept()
            return
        if event.key()==C.Qt.Key.Key_Control and not event.isAutoRepeat():
            self.control_key_changed.emit(True)
        super().keyPressEvent(event)

    def keyReleaseEvent(self,event):
        if event.key()==C.Qt.Key.Key_Control and not event.isAutoRepeat():
            self.control_key_changed.emit(False)
        super().keyReleaseEvent(event)

    def wheelEvent(self,event):
        if self.wheel_zoom and event.modifiers() & C.Qt.KeyboardModifier.ControlModifier:
            self.zoom_request.emit(1 if event.angleDelta().y()>0 else -1)
            event.accept()
            return
        super().wheelEvent(event)



class CompactFlowLayout(W.QLayout):
    """Left-aligned fixed-size cells, wrapping to the available width."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._items=[]
        self.setContentsMargins(0,0,0,0)
        self.setSpacing(8)

    def addItem(self,item):
        self._items.append(item)
        self.invalidate()

    def count(self):
        return len(self._items)

    def itemAt(self,index):
        return self._items[index] if 0 <= index < self.count() else None

    def takeAt(self,index):
        return self._items.pop(index) if 0 <= index < self.count() else None

    def expandingDirections(self):
        return C.Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self,width):
        return self._arrange(C.QRect(0,0,width,0),False)

    def minimumSize(self):
        size=C.QSize(0,0)
        for item in self._items:
            size=size.expandedTo(item.minimumSize())
        return size

    def sizeHint(self):
        return self.minimumSize()

    def setGeometry(self,rect):
        super().setGeometry(rect)
        self._arrange(rect,True)

    def _arrange(self,rect,apply):
        x,y=rect.x(),rect.y()
        row_height=0
        for item in self._items:
            size=item.sizeHint()
            if x>rect.x() and x+size.width()>rect.x()+rect.width():
                x=rect.x()
                y+=row_height+self.spacing()
                row_height=0
            if apply:
                item.setGeometry(C.QRect(C.QPoint(x,y),size))
            x+=size.width()+self.spacing()
            row_height=max(row_height,size.height())
        return y-rect.y()+row_height
