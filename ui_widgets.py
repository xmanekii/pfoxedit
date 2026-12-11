#!/usr/bin/env python3
"""Shared Qt widgets and pixel-art presentation primitives."""
from __future__ import annotations
from math import ceil

from PyQt6 import QtWidgets as W, QtGui as G, QtCore as C

from qt_graphics import pil_pixmap
from gui_geometry import fit_nearest
from brush_gallery_logic import grid_columns, CELL_HEIGHT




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
    """Nearest-neighbour thumbnail with a visible categorical outline.

    No pixmap is ever stretched independently in X/Y: aspect is preserved.
    The thumbnail is only a preview, not a ROM graphic modification.
    """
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
    """Dense, vertically scrollable palette that reflows after every resize.

    Qt can resize a QListWidget before its *viewport* has acquired its new
    width.  Measuring the viewport once in resizeEvent left the old wide grid
    in place when a splitter was dragged back to a narrower position.  The
    viewport resize event and a queued final pass both correct that ordering.
    """
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setViewMode(W.QListView.ViewMode.IconMode)
        self.setSizePolicy(W.QSizePolicy.Policy.Ignored,
                           W.QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self.setFlow(W.QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(W.QListView.ResizeMode.Adjust)
        self.setMovement(W.QListView.Movement.Static)
        self.setLayoutMode(W.QListView.LayoutMode.Batched)
        self.setBatchSize(80)
        self.setUniformItemSizes(True)
        self.setWordWrap(False)
        self.setSpacing(1)
        self.setIconSize(C.QSize(56,58))
        self.setVerticalScrollMode(W.QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(C.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSelectionMode(W.QAbstractItemView.SelectionMode.SingleSelection)
        self.setFocusPolicy(C.Qt.FocusPolicy.StrongFocus)
        self.setMinimumHeight(160)
        self.setStyleSheet('''QListWidget::item { padding: 3px 1px; border: 2px solid transparent; border-radius: 4px; }
                              QListWidget::item:selected { background: palette(highlight);
                                color: palette(highlighted-text); border: 2px solid #D3B5EF; }
                              QListWidget::item:hover:!selected { background: palette(alternate-base); }''')
        self._last_viewport_width=None
        self._minimum_cell_width=78
        self._cell_height=CELL_HEIGHT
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
                              minimum_cell_width:int, cell_height:int):
        """Reflow at the new icon size, including after a splitter resize."""
        self._minimum_cell_width=max(1,int(minimum_cell_width))
        self._cell_height=max(1,int(cell_height))
        self.setIconSize(C.QSize(max(1,int(icon_width)), max(1,int(icon_height))))
        self._last_viewport_width=None
        self._reflow()
        self._queue_reflow()

    def _reflow(self):
        viewport_width=self.viewport().width()
        width=max(1,viewport_width-9)
        _cols,cell_width=grid_columns(width,self._minimum_cell_width)
        desired=C.QSize(max(1,cell_width-2),self._cell_height)
        if self.gridSize()!=desired:
            self.setGridSize(desired)
        if viewport_width!=self._last_viewport_width:
            self._last_viewport_width=viewport_width
            # Reposition existing items immediately; a delayed Adjust layout
            # could otherwise leave columns outside the smaller viewport.
            self.doItemsLayout()


class DefinitionGallery(W.QListWidget):
    """Structure-library icons reflow into rows at any zoom/sidebar width."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self._wanted_icon=C.QSize(76,68)
        self._wanted_cell=C.QSize(100,94)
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
        available=max(1,self.viewport().width()-8)
        cell_w=min(self._wanted_cell.width(),available)
        icon_w=min(self._wanted_icon.width(),max(1,cell_w-5))
        cell=C.QSize(cell_w,self._wanted_cell.height())
        icon=C.QSize(icon_w,self._wanted_icon.height())
        if self.gridSize()!=cell:
            self.setGridSize(cell)
        if self.iconSize()!=icon:
            self.setIconSize(icon)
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
        # The viewport can lag one event behind the outer widget during a
        # splitter drag; the queued pass above reads its final width.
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
    def __init__(self):
        super().__init__()
        self.setScene(W.QGraphicsScene(self))
        self.setDragMode(W.QGraphicsView.DragMode.ScrollHandDrag)
        self.setRenderHints(G.QPainter.RenderHint.TextAntialiasing)
        # Nearest-neighbour pixel artwork: NEVER smooth scaled pixmaps.
        self.setRenderHint(G.QPainter.RenderHint.SmoothPixmapTransform,False)
        self.setViewportUpdateMode(W.QGraphicsView.ViewportUpdateMode.BoundingRectViewportUpdate)
        self.setTransformationAnchor(W.QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setBackgroundBrush(G.QBrush(G.QColor('#151515')))
        self.setCursor(C.Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setFocusPolicy(C.Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(320,290)
        self.scale_factor=1.0
        self._pan_pos=None
        # Optional, editor-specific predicate. Structure browsing doesn't drag.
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
        # Ignore the cursor ghost and visual decorations. Find an underlying
        # tagged object even when another item sits visually above it.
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
            # Ctrl+click is paint, never navigation; the first press has
            # already applied the paint in mousePressEvent.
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
        if event.modifiers() & C.Qt.KeyboardModifier.ControlModifier:
            self.zoom_request.emit(1 if event.angleDelta().y()>0 else -1)
            event.accept()
            return
        super().wheelEvent(event)

