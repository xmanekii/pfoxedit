"""Void destination rules and ROM-space inspection panels."""
from __future__ import annotations

from PyQt6 import QtWidgets as W, QtGui as G, QtCore as C

from pfox.rom.editor_core import EditError, REPACK_REGIONS
from pfox.rom.structure import LEVELS
from pfox.rom.warp_logic import (validate_settings, format_ranges, format_ranges_aligned,
                                undefined_destinations, WarpLogicError, MAX_THRESHOLDS, DEFAULT_THRESHOLDS)



from pfox.gui.ui_widgets import CompactFlowLayout, hex_spin, qlabel, section_label

class GameDataPanel(W.QWidget):
    """ROM-backed rules for selecting each level's void destination."""
    def __init__(self,host):
        super().__init__()
        self.host=host
        self._loading=False
        layout=W.QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        group=W.QGroupBox('Void rules')
        group_layout=W.QVBoxLayout(group)
        layout.addWidget(group)
        self.mode=W.QComboBox()
        self.mode.addItems(['Threshold-based mapping (original)', 'Direct level mapping'])
        group_layout.addWidget(self.mode)
        self.mode.currentIndexChanged.connect(self.change_mode)
        self.threshold_panel=W.QWidget()
        group_layout.addWidget(self.threshold_panel)
        group_layout=W.QVBoxLayout(self.threshold_panel)
        group_layout.setContentsMargins(0,0,0,0)
        explanation=qlabel('The void destination is calculated by counting how many '
                           'thresholds the <b>current level index</b> meets, '
                           'then adding this to the <b>destination offset</b>.')
        explanation.setWordWrap(True)
        group_layout.addWidget(explanation)

        self.grid=CompactFlowLayout()
        self.offset=hex_spin(0,0xFF,0x15)
        self.threshold_boxes=[]
        self.cell_width=max(75,qlabel('Destination offset').sizeHint().width())
        self._add_cell('Destination offset',self.offset)
        for value in DEFAULT_THRESHOLDS:
            self._append_threshold(value)
        group_layout.addLayout(self.grid)

        actions=W.QHBoxLayout()
        self.add_button=W.QPushButton('Add threshold')
        self.remove_button=W.QPushButton('Remove threshold')
        self.add_button.clicked.connect(self.add_threshold)
        self.remove_button.clicked.connect(self.remove_threshold)
        actions.addWidget(self.add_button)
        actions.addWidget(self.remove_button)
        self.reset_button=W.QPushButton('Reload current values')
        self.reset_button.clicked.connect(self.reload)
        self.write_button=W.QPushButton('Apply void rules')
        self.write_button.clicked.connect(self.write)
        for button in (self.add_button,self.remove_button,self.reset_button,self.write_button):
            button.setFixedHeight(34)
        actions.addWidget(self.reset_button)
        actions.addWidget(self.write_button)
        actions.addStretch(1)
        group_layout.addLayout(actions)

        self.preview=W.QLabel()
        self.preview.setObjectName('warp_destinations_preview')
        self.preview.setTextInteractionFlags(C.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.preview.setAlignment(C.Qt.AlignmentFlag.AlignTop|C.Qt.AlignmentFlag.AlignLeft)
        font=G.QFont(self.preview.font())
        font.setFamily('DejaVu Sans Mono')
        self.preview.setFont(font)
        self.preview.setSizePolicy(W.QSizePolicy.Policy.Preferred,W.QSizePolicy.Policy.Fixed)
        self.preview.setMargin(10)
        self.preview.setStyleSheet('border: 1px solid palette(mid); border-radius: 4px; '
                                   'background: palette(base);')
        # A label expands only to the height of the destination summary.
        group_layout.addWidget(self.preview)
        self.message=qlabel('')
        self.message.setWordWrap(True)
        self.message.setVisible(False)
        group_layout.addWidget(self.message)
        self.direct_panel=W.QWidget()
        group.layout().addWidget(self.direct_panel)
        direct_layout=W.QVBoxLayout(self.direct_panel)
        direct_layout.setContentsMargins(0,0,0,0)
        flow=CompactFlowLayout()
        direct_layout.addLayout(flow)
        self.direct_boxes=[]
        for name,index in LEVELS:
            cell=W.QWidget()
            layout=W.QVBoxLayout(cell)
            layout.setContentsMargins(0,0,0,0)
            layout.addWidget(qlabel(f'[${index:02X}] {name.split(" [",1)[0]}'))
            box=W.QComboBox()
            for target_name,target in LEVELS:
                box.addItem(f'[${target:02X}] {target_name.split(" [",1)[0]}',target)
            layout.addWidget(box)
            cell.setFixedWidth(max(130,box.sizeHint().width()))
            flow.addWidget(cell)
            self.direct_boxes.append(box)
        actions=W.QHBoxLayout()
        reload_button=W.QPushButton('Reload current values')
        reload_button.clicked.connect(self.reload)
        apply_button=W.QPushButton('Apply void rules')
        apply_button.clicked.connect(self.write_direct)
        actions.addWidget(reload_button)
        actions.addWidget(apply_button)
        actions.addStretch()
        direct_layout.addLayout(actions)
        self.direct_panel.hide()
        self.mode.setEnabled(False)
        self._recompute()

    def change_mode(self,index):
        if self._loading or self.host.document is None:return
        message=('Reverting this change will cause void rules to be reset to default. Continue?'
                 if index else 'This will reset void rules to default. Continue?')
        if W.QMessageBox.question(self,'Change void mapping mode',message,
                W.QMessageBox.StandardButton.Yes|W.QMessageBox.StandardButton.No,
                W.QMessageBox.StandardButton.No)==W.QMessageBox.StandardButton.Yes:
            try:
                self.host.document.set_void_mode('direct' if index else 'threshold')
                self.host.changed()
            except EditError as exc:
                W.QMessageBox.warning(self,'Cannot change void rules',str(exc))
        self.reload()

    def write_direct(self):
        targets=tuple(box.currentData() for box in self.direct_boxes)
        if targets==self.host.document.void_destinations():return
        message=('Some destinations are undefined and may cause glitchy behaviour. Continue?'
                 if any(t>28 for t in targets) else 'Apply direct void destinations? (Undo is available.)')
        if W.QMessageBox.question(self,'Confirm void rules edit',message,
                W.QMessageBox.StandardButton.Yes|W.QMessageBox.StandardButton.No,
                W.QMessageBox.StandardButton.No)!=W.QMessageBox.StandardButton.Yes:return
        try:
            self.host.document.update_direct_void_mapping(targets)
            self.host.changed()
        except EditError as exc:
            W.QMessageBox.warning(self,'Cannot change void rules',str(exc))

    def _add_cell(self,name,box):
        cell=W.QWidget()
        layout=W.QVBoxLayout(cell)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(3)
        layout.addWidget(qlabel(name))
        layout.addWidget(box)
        cell.setFixedWidth(self.cell_width)
        box.valueChanged.connect(self._recompute)
        self.grid.addWidget(cell)

    def _append_threshold(self,value):
        box=hex_spin(1,0xFF,value)
        box.setToolTip('First level index entering the next void destination group. '
                       'Thresholds must be sorted; repeated values are allowed.')
        self.threshold_boxes.append(box)
        self._add_cell(f'Threshold {len(self.threshold_boxes)}',box)

    def _pop_threshold(self):
        self.threshold_boxes.pop()
        item=self.grid.takeAt(self.grid.count()-1)
        cell=item.widget()
        cell.hide()
        cell.setParent(None)
        cell.deleteLater()
        self.grid.invalidate()

    def add_threshold(self):
        if len(self.threshold_boxes)<MAX_THRESHOLDS:
            self._append_threshold(0xFF)
            self._recompute()

    def remove_threshold(self):
        if len(self.threshold_boxes)>1:
            self._pop_threshold()
            self._recompute()

    def reload(self,*args):
        self.mode.setEnabled(False)
        if self.host.document is None:
            self.direct_panel.setEnabled(False)
            self.write_button.setEnabled(False)
            return
        try:
            direct=self.host.document.void_mode()=='direct'
            self._loading=True
            try:
                self.mode.setCurrentIndex(int(direct))
                self.threshold_panel.setVisible(not direct)
                self.direct_panel.setVisible(direct)
                self.direct_panel.setEnabled(True)
                if direct:
                    for box,target in zip(self.direct_boxes,self.host.document.void_destinations()):
                        while box.count()>29:box.removeItem(29)
                        if target>28:box.addItem(f'[${target:02X}] Undefined level',target)
                        box.setCurrentIndex(box.findData(target))
            finally:
                self._loading=False
            self.mode.setEnabled(True)
            if direct:return
            thresholds,base=self.host.document.warp_settings()
            if 0 in thresholds:
                raise EditError('ROM contains a zero-valued void threshold')
        except EditError as exc:
            self.message.setText(str(exc))
            self.message.setVisible(True)
            self.write_button.setEnabled(False)
            return
        self._loading=True
        try:
            while len(self.threshold_boxes)>len(thresholds):
                self._pop_threshold()
            while len(self.threshold_boxes)<len(thresholds):
                self._append_threshold(thresholds[len(self.threshold_boxes)])
            for box,value in zip(self.threshold_boxes,thresholds):
                box.setValue(value)
            self.offset.setValue(base)
        finally:
            self._loading=False
        self._recompute()

    def _recompute(self,*args):
        if self._loading:return
        self.add_button.setEnabled(len(self.threshold_boxes)<MAX_THRESHOLDS)
        self.remove_button.setEnabled(len(self.threshold_boxes)>1)
        thresholds=tuple(box.value() for box in self.threshold_boxes)
        base=self.offset.value()
        lines=format_ranges_aligned(thresholds,base,[name for name,_ in LEVELS])
        self.preview.setText('\n'.join(lines))
        self.message.setVisible(False)
        try:
            validate_settings(thresholds,base,allow_undefined=True)
        except WarpLogicError:
            self.write_button.setEnabled(False)
            return
        try:
            if self.host.document is not None:
                current,_=self.host.document.warp_settings()  # Validate the target ROM instructions.
                if 0 in current:
                    raise EditError('ROM contains a zero-valued void threshold')
        except EditError as exc:
            self.message.setText('Void-rule editing unavailable: '+str(exc))
            self.message.setVisible(True)
            self.write_button.setEnabled(False)
            return
        self.write_button.setEnabled(self.host.document is not None)

    def write(self):
        if self.host.document is None or not self.write_button.isEnabled():return
        thresholds=tuple(box.value() for box in self.threshold_boxes)
        base=self.offset.value()
        try:
            validate_settings(thresholds,base,allow_undefined=True)
            current=self.host.document.warp_settings()
            if current==(thresholds,base):
                W.QMessageBox.information(self,'No changes','These rules already match the current ROM edit.')
                return
            undefined=undefined_destinations(thresholds,base)
            if undefined:
                title='Confirm undefined void destinations'
                message=('These void rules will cause some voids to point to undefined '
                         'level data, resulting in unpredictable and glitchy behaviour. '
                         'Continue anyway?')
            else:
                title='Confirm void rules edit'
                description='\n'.join(format_ranges(thresholds,base,[name for name,_ in LEVELS]))
                message=('This will update the void thresholds and destination offset.\n\n'
                         +description+'\n\nContinue? (Undo is available.)')
            reply=W.QMessageBox.question(self,title,message,
                W.QMessageBox.StandardButton.Yes|W.QMessageBox.StandardButton.No,
                W.QMessageBox.StandardButton.No)
            if reply!=W.QMessageBox.StandardButton.Yes:return
            if self.host.perform_edit('update_warp_logic',thresholds,base):
                self.reload()
        except (WarpLogicError,EditError) as exc:
            W.QMessageBox.warning(self,'Cannot change void rules',str(exc))


class AllocationPanel(W.QWidget):
    """Inspect current list assignments and conservatively compact egg/event data."""
    def __init__(self,host):
        super().__init__()
        self.host=host
        layout=W.QVBoxLayout(self)
        layout.setContentsMargins(12,10,12,10)
        head=W.QHBoxLayout()
        headline=section_label('Placement tables · ROM allocation')
        head.addWidget(headline)
        head.addStretch()
        self.refresh_button=W.QPushButton('Refresh')
        self.refresh_button.clicked.connect(self.reload)
        head.addWidget(self.refresh_button)
        layout.addLayout(head)
        explanation=qlabel('Eggs and events share the bank-1 reserve; enemies use bank 4. '
                           'Free-space counts below include only the verified editor reserves, '
                           'not every $FF byte in the ROM. Addresses are ROM file offsets.')
        explanation.setWordWrap(True)
        layout.addWidget(explanation)
        self.usage_summary=qlabel('')
        self.usage_summary.setWordWrap(True)
        layout.addWidget(self.usage_summary)
        self.pool_labels=[]
        self.pool_bars=[]
        for name in ('Bank 1  ·  egg/event allocations','Bank 4  ·  enemy allocations'):
            box=W.QGroupBox(name)
            row=W.QHBoxLayout(box)
            bar=W.QProgressBar()
            bar.setFormat('%v of %m bytes occupied')
            bar.setMinimumWidth(220)
            row.addWidget(bar,1)
            label=qlabel('')
            label.setMinimumWidth(290)
            row.addWidget(label)
            self.pool_labels.append(label)
            self.pool_bars.append(bar)
            layout.addWidget(box)
        tools=W.QHBoxLayout()
        tools.addWidget(qlabel('Show:'))
        self.kind_filter=W.QComboBox()
        for label,value in [('Egg tables','egg'),('Event tables','event'),
                            ('Enemy tables','enemy'),('All tables','all')]:
            self.kind_filter.addItem(label,value)
        self.kind_filter.currentIndexChanged.connect(self.reload)
        tools.addWidget(self.kind_filter)
        tools.addStretch()
        self.repack_button=W.QPushButton('Repack selected tables…')
        self.repack_button.clicked.connect(self.repack)
        tools.addWidget(self.repack_button)
        layout.addLayout(tools)
        self.list_table=W.QTableWidget(0,7)
        self.list_table.setHorizontalHeaderLabels(
            ['Type','Stage','ROM start','ROM end','Bytes','Records','Location'])
        self.list_table.setEditTriggers(W.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.list_table.setSelectionBehavior(W.QAbstractItemView.SelectionBehavior.SelectRows)
        self.list_table.setAlternatingRowColors(True)
        self.list_table.verticalHeader().setVisible(False)
        hdr=self.list_table.horizontalHeader()
        hdr.setSectionResizeMode(W.QHeaderView.ResizeMode.ResizeToContents)
        hdr.setStretchLastSection(True)
        layout.addWidget(self.list_table,1)
        note=qlabel('Repack is available only for egg and event lists: their original ROM '
                    'regions are contiguous. It compacts all 21 lists together, using the '
                    'original region if it fits. Otherwise, individual list relocation '
                    'is more space-efficient. Confirmation and undo apply.')
        note.setWordWrap(True)
        layout.addWidget(note)
        self.footer=qlabel('')
        layout.addWidget(self.footer)

    def reload(self,*args):
        doc=self.host.document
        if doc is None:return
        try:report=doc.allocation_report()
        except (ValueError,EditError) as exc:
            self.footer.setText('Unable to calculate allocation: '+str(exc))
            self.repack_button.setEnabled(False)
            return
        totals={kind:(sum(r['length'] for r in report['rows'] if r['kind']==kind),
                      sum(r['count'] for r in report['rows'] if r['kind']==kind))
                for kind in ('egg','event','enemy')}
        self.usage_summary.setText(
            'Active list data (including terminators): '
            + '   ·   '.join(f'{name.title()} {totals[name][0]:,} B '
                           f'/ {totals[name][1]:,} records'
                           for name in ('egg','event','enemy')) +
            f'   ·   Boss code reserve: {report["boss_patch_bytes"]} B')
        for bar,label,pool in zip(self.pool_bars,self.pool_labels,report['pools']):
            used=pool['total']-pool['available']
            bar.setRange(0,pool['total'])
            bar.setValue(used)
            label.setText(f"{pool['available']:,} free · largest contiguous "
                          f"{pool['largest']:,} · ${pool['start']:05X}–${pool['end']-1:05X}")
            bar.setToolTip(f"Reserved area: ${pool['start']:05X}–${pool['end']-1:05X} "
                           f"({pool['total']:,} bytes). Occupied includes allocations "
                           'in the currently assembled ROM.')
        kind=self.kind_filter.currentData()
        rows=[r for r in report['rows'] if kind=='all' or r['kind']==kind]
        t=self.list_table
        t.setUpdatesEnabled(False)
        t.setRowCount(len(rows))
        for i,row in enumerate(rows):
            src=(f'${row["start"]:05X}',f'${row["end"]-1:05X}',
                 str(row['length']),str(row['count']))
            location=({'bank1':'Bank 1 reserve','bank4':'Bank 4 reserve'}.get(row['reserve'])
                      if row['reserve'] else
                      ('Pointer changed' if row['moved'] else 'Original block'))
            vals=[row['kind'].title(),row['label'],*src,location]
            for col,value in enumerate(vals):
                item=W.QTableWidgetItem(value)
                if col in (2,3,4,5):item.setTextAlignment(
                     C.Qt.AlignmentFlag.AlignRight|C.Qt.AlignmentFlag.AlignVCenter)
                if row['moved']:
                    item.setToolTip(f'Original: ${row["original"]:05X}, '
                                    f'{row["original_capacity"]} bytes')
                t.setItem(i,col,item)
        t.setUpdatesEnabled(True)
        eligible=False
        if kind in ('egg','event') and kind not in doc.repack_kinds:
            lo,hi=REPACK_REGIONS[kind]
            eligible=any(k==kind for (k,_level) in doc.list_edits) or any(
                r['kind']==kind and not(lo<=r['start'] and r['end']<=hi)
                for r in report['rows'])
        self.repack_button.setEnabled(eligible)
        relocated=sum(bool(r['moved'] or r['reserve']) for r in report['rows'])
        self.footer.setText(f'{len(report["rows"])} placement lists · '
                            f'{relocated} in reserve or repointed · '
                            f'{len(doc.repack_kinds)} groups explicitly repacked')

    def repack(self):
        kind=self.kind_filter.currentData()
        if kind not in ('egg','event'):return
        doc=self.host.document
        try:
            plan=doc.plan_operation('repack_lists',kind)
            changes=plan['relocations']
            # Describe both relocated and compacted record lists.
            old=doc.allocation_report()['rows']
            before={r['level']:r for r in old if r['kind']==kind}
            from copy import copy
            preview=copy(doc)
            preview.struct_edits,preview.list_edits,preview.repack_kinds=doc._snapshot()
            preview.undo_stack=[];preview.redo_stack=[]
            preview.repack_lists(kind)
            after={r['level']:r for r in preview.allocation_report()['rows']
                   if r['kind']==kind}
            lines=[]
            for level in range(21):
                a,b=before[level],after[level]
                if (a['start'],a['length'])!=(b['start'],b['length']):
                    lines.append(f"{a['label']}: ${a['start']:05X} ({a['length']} B) → "
                                 f"${b['start']:05X} ({b['length']} B)")
            detail='\n'.join(lines[:15])
            if len(lines)>15:detail+=f'\n… and {len(lines)-15} more changes'
            if not detail:detail='No list address or length will change.'
            question=(f'Repack all 21 {kind} lists?\n\n'
                      'This rewrites placement data and updates pointers where necessary. '
                      'Repacking only proceeds when the complete group fits in '
                      'its original ROM block.\n\n'
                      f'{detail}\n\nProceed? (Undo is available.)')
            answer=W.QMessageBox.question(self,'Confirm placement repacking',question,
                      W.QMessageBox.StandardButton.Yes|W.QMessageBox.StandardButton.No,
                      W.QMessageBox.StandardButton.No)
            if answer!=W.QMessageBox.StandardButton.Yes:return
            doc.repack_lists(kind)
            self.host.changed()
            self.reload()
        except (ValueError,EditError) as exc:
            W.QMessageBox.warning(self,'Cannot repack placement lists',str(exc))

