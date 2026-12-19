"""Main window, document lifecycle, and application startup."""
from __future__ import annotations
import sys
from pathlib import Path

from PyQt6 import QtWidgets as W, QtGui as G, QtCore as C

from pfox.rom.editor_core import EditorDocument, EditError
from pfox.rom.structure import LEVELS
from pfox.rom.structure_library import LibraryRenderer
from pfox.gui.qt_graphics import ObjectSprites
from pfox.gui.qt_theme import use_theme
from pfox.rom.level_screenshot import compose_level_screenshot
from pfox.support.appearance_preferences import APPEARANCE_DEFAULTS, APPEARANCE_LABELS

APP_DIR=Path(__file__).resolve().parents[2]
APP_VERSION='1.2.0'
REPOSITORY_URL='https://github.com/xmanekii/pfoxedit/'
TUTORIAL_URL='https://manekii.net/psychofox'


def application_icon():
    """Load application icons at their native pixel sizes."""
    icon=G.QIcon()
    for size in (16,32,48,64,96,128,256,512):
        icon.addFile(str(APP_DIR/'assets'/f'icon_{size}.png'),C.QSize(size,size))
    return icon



from pfox.gui.ui_levels import LevelPanel
from pfox.gui.ui_structures import StructuresPanel
from pfox.gui.ui_data import AllocationPanel
from pfox.gui.ui_patches import PatchesPanel

class MainWindow(W.QMainWindow):
    def __init__(self,rom_path:Path):
        super().__init__()
        self.setWindowTitle('pfoxedit')
        self.setWindowIcon(application_icon())
        self.resize(1600,920)
        self.setMinimumSize(1120,690)
        self.document=None
        self._index_cache=None
        self._index_revision=-1
        self._renderer_cache=None
        self._renderer_revision=-1
        self.boss_warning_shown=False
        self.settings=C.QSettings('manekii','pfoxedit')
        self.appearance={
            key:self.settings.value('appearance/'+key,default,type=bool)
            for key,default in APPEARANCE_DEFAULTS.items()
        }
        self.sprites=ObjectSprites(APP_DIR/'object_sprites.json')
        self._menus()
        self.tabs=W.QTabWidget()
        self.setCentralWidget(self.tabs)
        self.level_panel=LevelPanel(self)
        self.structures_panel=StructuresPanel(self)
        self.tabs.addTab(self.level_panel,'Levels')
        self.tabs.addTab(self.structures_panel,'Structures')
        self.patches_panel=PatchesPanel(self)
        self.game_data_panel=self.patches_panel.void_rules
        self.tabs.addTab(self.patches_panel,'Patches')
        self.allocation_panel=AllocationPanel(self)
        self.tabs.addTab(self.allocation_panel,'Data allocation')
        self.level_shortcut=G.QShortcut(G.QKeySequence('Alt+A'),self)
        self.level_shortcut.activated.connect(lambda:self.tabs.setCurrentWidget(self.level_panel))
        self.structures_shortcut=G.QShortcut(G.QKeySequence('Alt+S'),self)
        self.structures_shortcut.activated.connect(lambda:self.tabs.setCurrentWidget(self.structures_panel))
        self.tabs.currentChanged.connect(self.on_tab_change)
        self.statusBar().showMessage('Read-only until an edit is made. Source ROM will not be overwritten.')
        self.open_rom(rom_path)

    def _menus(self):
        menu=self.menuBar().addMenu('&File')
        op=menu.addAction('Open ROM…')
        op.setShortcut(G.QKeySequence.StandardKey.Open)
        op.triggered.connect(self.choose_rom)
        sav=menu.addAction('Export edited ROM…')
        sav.setShortcut('Ctrl+Shift+S')
        sav.triggered.connect(self.export_rom)
        screenshot=menu.addAction('Export level screenshot…')
        screenshot.triggered.connect(self.export_level_screenshot)
        menu.addSeparator()
        menu.addAction('Exit',self.close)
        edit=self.menuBar().addMenu('&Edit')
        undo=edit.addAction('Undo')
        undo.setShortcut(G.QKeySequence.StandardKey.Undo)
        undo.triggered.connect(self.undo)
        redo=edit.addAction('Redo')
        redo.setShortcut(G.QKeySequence.StandardKey.Redo)
        redo.triggered.connect(self.redo)
        preferences=self.menuBar().addMenu('&Preferences')
        preferences.addAction('Appearance…',self.show_appearance)
        helpmenu=self.menuBar().addMenu('&Help')
        about=helpmenu.addAction('About',self.show_about)
        about.setShortcut('F1')

    def index(self):
        if self.document is None:raise RuntimeError('No ROM loaded')
        if self._index_cache is None or self._index_revision!=self.document.revision:
            self._index_cache=self.document.library()
            self._index_revision=self.document.revision
        return self._index_cache

    def renderer(self):
        if self._renderer_cache is None or self._renderer_revision!=self.document.revision:
            idx=self.index()
            self._renderer_cache=LibraryRenderer(None,idx,rom_bytes=self.document.build_rom())
            self._renderer_revision=self.document.revision
        return self._renderer_cache

    def open_rom(self,path):
        try:doc=EditorDocument.open(path)
        except (OSError,ValueError,EditError) as exc:
            W.QMessageBox.critical(self,'Unable to load ROM',str(exc))
            return
        if self.document is not None and self.document.dirty:
            resp=W.QMessageBox.question(self,'Discard unsaved edits?',
                'Opening another ROM discards unsaved edits to the current ROM. Continue?',
                W.QMessageBox.StandardButton.Yes|W.QMessageBox.StandardButton.No)
            if resp!=W.QMessageBox.StandardButton.Yes:return
        self.document=doc
        self._index_cache=None
        self._index_revision=-1
        self._renderer_cache=None
        self._renderer_revision=-1
        # Thumbnail caches belong to the loaded ROM, not the main window.
        self.level_panel._screen_icons.clear()
        self.level_panel._screen_icon_versions.clear()
        self.level_panel._screen_icons_key=None
        self.level_panel._gallery_counts=None
        self.level_panel._gallery_counts_key=None
        for bank_panel in self.structures_panel.bank_panels:
            for pane in bank_panel.panes:
                if hasattr(pane,'_brush_thumb_cache'):
                    pane._brush_thumb_cache.clear()
                    pane._brush_thumb_cache_key=None
        self.sprites.clear()
        self.level_panel.level_box.setCurrentIndex(0)
        self.level_panel.refresh_palettes()
        self.patches_panel.reload()
        self.allocation_panel.reload()
        self.changed()
        self.structures_panel.reset_history()
        self.setWindowTitle('pfoxedit')

    def choose_rom(self):
        name,_=W.QFileDialog.getOpenFileName(self,'Open original Psycho Fox ROM',
             str(APP_DIR),'SMS ROM (*.sms *.bin);;All files (*)')
        if name:self.open_rom(Path(name))

    def perform_edit(self,method_name,*args,**kwargs):
        """Confirm edits that alter ROM allocation before applying them."""
        doc=self.document
        if doc is None:return False
        plan=doc.plan_operation(method_name,*args,**kwargs)
        if plan['warnings']:
            msg=('This change requires additional ROM storage or new '
                 'structure references:\n\n'+'\n'.join('• '+x for x in plan['warnings'])+
                 '\n\nProceed with the edit? You can undo it afterward.')
            resp=W.QMessageBox.question(self,'ROM allocation confirmation',msg,
                    W.QMessageBox.StandardButton.Yes|W.QMessageBox.StandardButton.No,
                    W.QMessageBox.StandardButton.No)
            if resp!=W.QMessageBox.StandardButton.Yes:return False
        previous_revision=doc.revision
        getattr(doc,method_name)(*args,**kwargs)
        if doc.revision!=previous_revision:
            self.changed(edit=(method_name,args))
        return True

    def export_rom(self):
        if self.document is None:return
        original=self.document.source_path
        suggested=(original.with_name(original.stem+'_edited.sms') if original else APP_DIR/'psycho_fox_edited.sms')
        name,_=W.QFileDialog.getSaveFileName(self,'Export patched ROM',str(suggested),
                                             'SMS ROM (*.sms);;All files (*)')
        if not name:return
        relocations=self.document.export_relocations()
        if relocations:
            lines=[f'{kind.capitalize()} {LEVELS[level][0]}: ${old:04X} → ${new:04X}'
                   for kind,level,old,new in relocations]
            reply=W.QMessageBox.question(self,'Confirm relocated ROM tables',
                'Exporting this ROM will write the following moved record lists '
                'and update their pointers:\n\n'+'\n'.join(lines)+
                '\n\nThe original ROM will not be overwritten. Continue?',
                W.QMessageBox.StandardButton.Yes|W.QMessageBox.StandardButton.No,
                W.QMessageBox.StandardButton.No)
            if reply!=W.QMessageBox.StandardButton.Yes:return
        try:
            info=self.document.save_rom(name)
        except (OSError,ValueError,EditError) as exc:
            W.QMessageBox.critical(self,'ROM export failed',str(exc));return
        W.QMessageBox.information(self,'ROM exported',
                                  f'Exported ROM to: {info["path"]}')

    def export_level_screenshot(self):
        """Save the selected level at native ROM atlas resolution, without guides."""
        if self.document is None:return
        level=self.level_panel.level
        stage_name=LEVELS[level][0].replace(' ','_').replace('/','_')
        original=self.document.source_path
        base=Path(original).stem if original else 'Psycho_Fox'
        suggested=(Path(original).parent if original else APP_DIR) / f'{base}_{stage_name}.png'
        name,_=W.QFileDialog.getSaveFileName(
            self,'Export level screenshot',str(suggested),'PNG image (*.png)')
        if not name:return
        path=Path(name)
        if path.suffix.lower()!='.png':
            path=path.with_suffix('.png') if path.suffix else Path(str(path)+'.png')
        try:
            rom=self.document.build_rom()
            model=self.document.view(level)
            image=compose_level_screenshot(
                model,level,rom,
                lambda kind,ident:self.sprites.sprite_image(rom,kind,ident),
                show_void_destination_text=self.appearance['void_destination_text'])
            image.save(path,format='PNG')
        except (OSError,ValueError,IndexError,RuntimeError) as exc:
            W.QMessageBox.critical(self,'Screenshot export failed',str(exc))
            return
        self.statusBar().showMessage(
            f'Exported {LEVELS[level][0]} screenshot · '
            f'{image.width}×{image.height} PNG · {path}',10000)

    def changed(self,*,refresh_structure=True,edit=None):
        if self.document is None:return
        # Placement edits preserve terrain artwork; definition edits invalidate it.
        previous_renderer=self._renderer_cache
        edit_kind=edit[0] if edit is not None else None
        object_only=edit_kind in ('place_enemy','place_event','place_egg_spawn',
                                  'move_object','remove_object','edit_warp_exit','set_fox_spawn_band')
        if object_only:
            # Gameplay-object records do not affect terrain reference counts.
            self._index_revision=self.document.revision
            if previous_renderer is not None:
                self._renderer_revision=self.document.revision
        else:
            self._index_cache=None
            self._index_revision=-1
            if previous_renderer is not None:
                previous_renderer.update_index(
                    self.index(),definitions_changed=edit_kind!='paint_screen')
                self._renderer_revision=self.document.revision
            else:
                self._renderer_revision=-1
        if edit is None or (edit_kind=='set_patch' and edit[1][0]=='character'):
            self.level_panel.refresh_palettes()
            self.level_panel._update_draw_preview()
        self.level_panel.select_record(None)
        if self.tabs.currentWidget() is not self.level_panel:
            self.level_panel._needs_render=True
        elif (edit is not None and edit[0]=='paint_screen'
                and edit[1][0]==self.level_panel.level):
            self.level_panel.update_painted_screen(edit[1][1],edit[1][2])
        elif (edit is not None and edit[0] in
              ('place_enemy','place_event','place_egg_spawn',
               'move_object','remove_object','edit_warp_exit','set_fox_spawn_band')
                and (edit[1][1] if edit[0] in ('move_object','remove_object')
                     else edit[1][0])==self.level_panel.level):
            self.level_panel.refresh_object_markers()
        else:
            self.level_panel.render()
        if refresh_structure and self.tabs.currentWidget()==self.structures_panel:
            self.structures_panel.refresh_current()
        if hasattr(self,'patches_panel') and self.tabs.currentWidget()==self.patches_panel:
            self.patches_panel.reload(reload_void=edit is None or edit[0]!='set_patch')
        if hasattr(self,'allocation_panel') and self.tabs.currentWidget()==self.allocation_panel:
            self.allocation_panel.reload()
        self.refresh_status()

    def refresh_status(self):
        if self.document is None:return
        self.statusBar().showMessage('ROM unchanged on disk · '+self.document.edit_summary())

    def on_tab_change(self,idx):
        if idx==0 and self.document and self.level_panel._needs_render:
            self.level_panel.render()
        elif idx==1 and self.document:self.structures_panel.refresh_current()
        elif self.document and self.tabs.currentWidget()==self.patches_panel:self.patches_panel.reload()
        elif self.document and self.tabs.currentWidget()==self.allocation_panel:self.allocation_panel.reload()

    def undo(self):
        if self.document and self.document.undo():self.changed()

    def redo(self):
        if self.document and self.document.redo():self.changed()

    def create_about_dialog(self):
        """Build the application information dialog."""
        dialog=W.QDialog(self)
        dialog.setWindowTitle('About')
        dialog.setWindowIcon(application_icon())
        dialog.setMinimumWidth(365)
        layout=W.QVBoxLayout(dialog)
        layout.setContentsMargins(24,20,24,16)
        layout.setSpacing(10)
        icon= W.QLabel()
        # Enlarge the pixel-art logo by an integer factor.
        src=G.QPixmap(str(APP_DIR/'assets'/'icon_16.png'))
        icon.setPixmap(src.scaled(96,96,C.Qt.AspectRatioMode.IgnoreAspectRatio,
                                  C.Qt.TransformationMode.FastTransformation))
        icon.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon)
        title=W.QLabel('pfoxedit')
        title.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
        font=title.font()
        font.setPointSize(font.pointSize()+3)
        font.setBold(True)
        title.setFont(font)
        layout.addWidget(title)
        details=W.QLabel(f'Version: {APP_VERSION}\nAuthor: manekii\nFramework: PyQt6 (Qt 6)')
        details.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(details)
        link=W.QLabel(f'Tutorial: <a href="{TUTORIAL_URL}">{TUTORIAL_URL}</a>')
        link.setTextFormat(C.Qt.TextFormat.RichText)
        link.setTextInteractionFlags(C.Qt.TextInteractionFlag.TextBrowserInteraction)
        link.setOpenExternalLinks(True)
        link.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(link)
        repo=W.QLabel(f'Git repository: <a href="{REPOSITORY_URL}">{REPOSITORY_URL}</a>')
        repo.setTextFormat(C.Qt.TextFormat.RichText)
        repo.setTextInteractionFlags(C.Qt.TextInteractionFlag.TextBrowserInteraction)
        repo.setOpenExternalLinks(True)
        repo.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(repo)
        buttons=W.QDialogButtonBox(W.QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)
        return dialog

    def set_appearance(self,key,value):
        """Apply appearance changes immediately without touching the ROM."""
        if key not in APPEARANCE_DEFAULTS:
            raise KeyError(key)
        value=bool(value)
        if self.appearance[key]==value:
            return
        self.appearance[key]=value
        self.settings.setValue('appearance/'+key,value)
        if key!='void_destination_text':
            self.level_panel.apply_appearance(key)

    def create_appearance_dialog(self):
        """Build the dialog; checkbox changes take effect immediately."""
        dialog=W.QDialog(self)
        dialog.setWindowTitle('Appearance')
        dialog.setMinimumWidth(415)
        layout=W.QVBoxLayout(dialog)
        checkboxes={}
        for key,label in APPEARANCE_LABELS.items():
            check=W.QCheckBox(label)
            check.setChecked(self.appearance[key])
            check.toggled.connect(lambda enabled,k=key:self.set_appearance(k,enabled))
            layout.addWidget(check)
            checkboxes[key]=check
        layout.addSpacing(8)
        buttons=W.QDialogButtonBox(W.QDialogButtonBox.StandardButton.Close)
        reset=W.QPushButton('Restore defaults')
        buttons.addButton(reset,W.QDialogButtonBox.ButtonRole.ResetRole)
        reset.clicked.connect(lambda _checked=False:[
            checkboxes[k].setChecked(default)
            for k,default in APPEARANCE_DEFAULTS.items()])
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        return dialog

    def show_appearance(self):
        self.create_appearance_dialog().exec()

    def show_about(self):
        self.create_about_dialog().exec()

    def closeEvent(self,event):
        if self.document and self.document.dirty:
            answer=W.QMessageBox.question(self,'Unsaved edits',
                  'You have changes that have not been exported. Exit anyway?',
                  W.QMessageBox.StandardButton.Yes|W.QMessageBox.StandardButton.No)
            if answer!=W.QMessageBox.StandardButton.Yes:
                event.ignore();return
        event.accept()


def main(argv=None):
    import argparse
    parser=argparse.ArgumentParser(description='pfoxedit: Psycho Fox ROM level editor')
    parser.add_argument('rom',nargs='?',type=Path,help='Your 256 KiB headerless Psycho Fox ROM')
    args=parser.parse_args(argv)
    app=W.QApplication(sys.argv[:1])
    app.setApplicationName('pfoxedit')
    app.setApplicationDisplayName('pfoxedit')
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName('manekii')
    app.setWindowIcon(application_icon())
    use_theme(app)
    rom=args.rom
    if rom is None:
        name,_=W.QFileDialog.getOpenFileName(None,'Select a Psycho Fox ROM',str(Path.home()),
                                             'SMS ROM (*.sms *.bin);;All files (*)')
        if not name:return 0
        rom=Path(name)
    win=MainWindow(rom)
    win.show()
    return app.exec()


if __name__=='__main__':
    raise SystemExit(main())
