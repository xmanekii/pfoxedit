#!/usr/bin/env python3
"""Warp-data and ROM-space inspection panels."""
from __future__ import annotations

from PyQt6 import QtWidgets as W, QtGui as G, QtCore as C

from editor_core import EditError, REPACK_REGIONS
from structure import LEVELS
from warp_logic import validate_settings, format_ranges, format_ranges_aligned, WarpLogicError



from ui_widgets import hex_spin, qlabel, section_label

class GameDataPanel(W.QWidget):
    """ROM-backed global rules, currently the void/warp stage-selection code."""
    def __init__(self,host):
        super().__init__()
        self.host=host
        self._loading=False
        layout=W.QVBoxLayout(self)
        layout.setContentsMargins(18,16,18,16)
        layout.setSpacing(12)

        title=section_label('Warp destination rules')
        font=title.font()
        font.setPointSize(13)
        title.setFont(font)
        layout.addWidget(title)

        # Use separate labels because Qt rich text collapses literal newlines.
        entrance=qlabel('The warp void entrance consists of two horizontally adjacent '
                        'void tiles (metatile $19).')
        entrance.setWordWrap(True)
        layout.addWidget(entrance)
        explanation=qlabel('The void destination is calculated by counting how many '
                           'thresholds the <b>current level index</b> meets, '
                           'then adding this to the <b>destination offset</b>.')
        explanation.setWordWrap(True)
        layout.addWidget(explanation)

        # All eight byte parameters belong to the same rules group, while the
        # offset is visually separated from the seven threshold comparisons.
        group=W.QGroupBox('Warp thresholds')
        group_layout=W.QVBoxLayout(group)
        group_layout.setSpacing(12)
        grid=W.QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(5)
        self.threshold_boxes=[]
        for i in range(7):
            box=hex_spin(0,0xFF)
            box.setToolTip('First level index entering the next warp group. '
                           'Thresholds must be sorted; repeated values are allowed.')
            col=i if i<4 else i-4
            row=0 if i<4 else 2
            grid.addWidget(qlabel(f'Threshold {i+1}'),row,col)
            grid.addWidget(box,row+1,col)
            box.valueChanged.connect(self._recompute)
            self.threshold_boxes.append(box)
        group_layout.addLayout(grid)
        offset_row=W.QHBoxLayout()
        offset_row.addWidget(qlabel('Destination offset'))
        self.offset=hex_spin(0,0xFF,0x15)
        self.offset.valueChanged.connect(self._recompute)
        offset_row.addWidget(self.offset)
        offset_row.addStretch(1)
        group_layout.addLayout(offset_row)
        layout.addWidget(group)

        actions=W.QHBoxLayout()
        self.reset_button=W.QPushButton('Reload current values')
        self.reset_button.clicked.connect(self.reload)
        self.write_button=W.QPushButton('Write warp rules to ROM edit')
        self.write_button.clicked.connect(self.write)
        for button in (self.reset_button,self.write_button):
            button.setFixedHeight(34)
        actions.addWidget(self.reset_button)
        actions.addWidget(self.write_button)
        actions.addStretch(1)
        layout.addLayout(actions)

        layout.addWidget(section_label('Resulting void destinations'))
        self.preview=W.QLabel()
        self.preview.setObjectName('warp_destinations_preview')
        self.preview.setTextInteractionFlags(C.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.preview.setAlignment(C.Qt.AlignmentFlag.AlignTop|C.Qt.AlignmentFlag.AlignLeft)
        self.preview.setFont(G.QFont('DejaVu Sans Mono',11))
        self.preview.setSizePolicy(W.QSizePolicy.Policy.Preferred,W.QSizePolicy.Policy.Fixed)
        self.preview.setMargin(10)
        self.preview.setStyleSheet('border: 1px solid palette(mid); border-radius: 4px; '
                                   'background: palette(base);')
        # A QLabel's sizeHint tracks its lines exactly. Unlike a text editor,
        # it doesn't reserve empty space or create a second scrollbar.
        layout.addWidget(self.preview)
        self.message=qlabel('')
        self.message.setWordWrap(True)
        self.message.setVisible(False)
        layout.addWidget(self.message)
        layout.addStretch(1)
        self._recompute()

    def reload(self,*args):
        if self.host.document is None:
            self.write_button.setEnabled(False)
            return
        try:
            thresholds,base=self.host.document.warp_settings()
        except EditError as exc:
            self.message.setText(str(exc))
            self.message.setVisible(True)
            self.write_button.setEnabled(False)
            return
        self._loading=True
        try:
            for box,value in zip(self.threshold_boxes,thresholds):
                box.setValue(value)
            self.offset.setValue(base)
        finally:
            self._loading=False
        self._recompute()

    def _recompute(self,*args):
        if self._loading:return
        thresholds=tuple(box.value() for box in self.threshold_boxes)
        base=self.offset.value()
        lines=format_ranges_aligned(thresholds,base,[name for name,_ in LEVELS[:21]])
        self.preview.setText('\n'.join(lines))
        self.message.setVisible(False)
        try:
            validate_settings(thresholds,base)
        except WarpLogicError:
            # Undefined destinations are explicitly shown in the preview.
            self.write_button.setEnabled(False)
            return
        try:
            if self.host.document is not None:
                self.host.document.warp_settings()  # Verify ROM-site compatibility.
        except EditError as exc:
            self.message.setText('Warp editing unavailable: '+str(exc))
            self.message.setVisible(True)
            self.write_button.setEnabled(False)
            return
        self.write_button.setEnabled(self.host.document is not None)

    def write(self):
        if self.host.document is None or not self.write_button.isEnabled():return
        thresholds=tuple(box.value() for box in self.threshold_boxes)
        base=self.offset.value()
        try:
            validate_settings(thresholds,base)
            current=self.host.document.warp_settings()
            if current==(thresholds,base):
                W.QMessageBox.information(self,'No changes','These rules already match the current ROM edit.')
                return
            description='\n'.join(format_ranges(thresholds,base,[name for name,_ in LEVELS[:21]]))
            reply=W.QMessageBox.question(self,'Confirm warp rules edit',
                'This will update the seven warp thresholds and destination offset.\n\n'
                +description+'\n\nContinue? (Undo is available.)',
                W.QMessageBox.StandardButton.Yes|W.QMessageBox.StandardButton.No,
                W.QMessageBox.StandardButton.No)
            if reply!=W.QMessageBox.StandardButton.Yes:return
            if self.host.perform_edit('update_warp_logic',thresholds,base):
                self.reload()
        except (WarpLogicError,EditError) as exc:
            W.QMessageBox.warning(self,'Cannot change warp rules',str(exc))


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
                           for name in ('egg','event','enemy')))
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
            # Show the user exactly what will be rewritten, including the
            # case where original positions stay but payloads are re-packed.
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
            doc.repack_lists(kind)  # already explicitly confirmed above
            self.host.changed()
            self.reload()
        except (ValueError,EditError) as exc:
            W.QMessageBox.warning(self,'Cannot repack placement lists',str(exc))

