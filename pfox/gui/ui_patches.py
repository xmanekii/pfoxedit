"""Controls for optional engine modifications."""
from PyQt6 import QtWidgets as W

from pfox.gui.ui_data import GameDataPanel

from pfox.rom.editor_core import EditError
from pfox.rom.structure import LEVELS


class PatchesPanel(W.QWidget):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self._loading = False
        self.controls = {}
        outer = W.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = W.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(W.QFrame.Shape.NoFrame)
        outer.addWidget(scroll)
        content = W.QWidget()
        scroll.setWidget(content)
        layout = W.QVBoxLayout(content)
        intro = W.QLabel('Optional game modifications. Changes are included in ROM export and can be undone.')
        intro.setWordWrap(True)
        layout.addWidget(intro)
        group = W.QGroupBox('Starting conditions & cheats')
        form = W.QFormLayout(group)
        for name, label, choices in (
                ('start_level', 'Starting level', [f'[${i:02X}] {label.split(" [", 1)[0]}' for label, i in LEVELS]),
                ('character', 'Starting character', ['Fox', 'Hippo', 'Monkey', 'Tiger'])):
            box = W.QComboBox()
            box.addItems(choices)
            self.controls[name] = box
            form.addRow(label, box)
            box.currentIndexChanged.connect(lambda value, key=name: self.change(key, value))
        self.add_toggle(form, 'infinite_lives', 'Infinite lives', 'Lives are not lost on death; extra lives still work.')
        layout.addWidget(group)
        group = W.QGroupBox('Gameplay & engine modifications')
        form = W.QFormLayout(group)
        self.add_toggle(form, 'graphics_restore', 'Restore world sprite tiles after defeating a boss',
                        'Requires 128 bytes of bank $04 reserve. Adds graphics transfer time after bosses.')
        self.add_toggle(form, 'disable_round_number', 'Disable automatic round-number rendering',
                        'Preserves the original background tiles at level start and in PNG exports.')
        self.add_toggle(form, 'disable_bonus', 'Disable bonus minigame',
                        'Skips playable bonus gameplay even when money bags were collected.')
        self.add_toggle(form, 'disable_air_running', 'Disable running in air',
                        'Falls normally instead of stopping in midair and playing the running animation.')
        self.add_toggle(form, 'disable_enemy_drops', 'Disable enemy item drops',
                        'Prevents enemy defeat rewards without changing the shared reward sequence.')
        layout.addWidget(group)
        self.message = W.QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.void_rules = GameDataPanel(host)
        layout.addWidget(self.void_rules)
        layout.addStretch(1)

    def add_toggle(self, form, name, label, description):
        box = W.QCheckBox(label)
        self.controls[name] = box
        form.addRow(box)
        detail = W.QLabel(description)
        detail.setWordWrap(True)
        form.addRow(detail)
        box.toggled.connect(lambda value: self.change(name, value))

    def reload(self, *, reload_void=True):
        self._loading = True
        errors = []
        try:
            for name, box in self.controls.items():
                box.setEnabled(False)
                if self.host.document is None:
                    continue
                try:
                    value = self.host.document.patch_value(name)
                except EditError as exc:
                    errors.append(str(exc))
                    if isinstance(box, W.QComboBox):
                        box.setCurrentIndex(-1)
                    else:
                        box.setChecked(False)
                    continue
                if isinstance(box, W.QComboBox):
                    box.setCurrentIndex(value)
                else:
                    box.setChecked(value)
                box.setEnabled(True)
        finally:
            self._loading = False
        self.message.setText('\n'.join(dict.fromkeys(errors)))
        if reload_void:
            self.void_rules.reload()

    def change(self, name, value):
        if self._loading or self.host.document is None:
            return
        try:
            self.host.document.set_patch(name, value)
        except EditError as exc:
            W.QMessageBox.warning(self, 'Patch unavailable', str(exc))
            self.reload(reload_void=False)
            return
        self.host.changed(edit=('set_patch', (name, value)))
