"""Neutral grayscale Qt Fusion palette; only Qt's built-in widgets/styles."""
from __future__ import annotations
from PyQt6 import QtGui, QtWidgets


def use_theme(app:QtWidgets.QApplication):
    app.setStyle('Fusion')
    p=QtGui.QPalette()
    R=QtGui.QPalette.ColorRole
    def rgb(value):return QtGui.QColor(value)
    roles={
        R.Window:'#242424',R.WindowText:'#EEEEEE',R.Base:'#191919',
        R.AlternateBase:'#2C2C2C',R.ToolTipBase:'#333333',
        R.ToolTipText:'#FFFFFF',R.Text:'#E6E6E6',R.Button:'#333333',
        R.ButtonText:'#EFEFEF',R.BrightText:'#FFFFFF',
        R.Highlight:'#656565',R.HighlightedText:'#FFFFFF',
        R.Link:'#D0D0D0',R.PlaceholderText:'#9C9C9C',
        R.Mid:'#555555',R.Dark:'#141414',R.Light:'#494949',
    }
    disabled_text='#777777'
    for role,value in roles.items():p.setColor(role,rgb(value))
    for role in (R.Text,R.WindowText,R.ButtonText):
        p.setColor(QtGui.QPalette.ColorGroup.Disabled,role,rgb(disabled_text))
    app.setPalette(p)
    app.setStyleSheet('''
        QMainWindow { background: palette(window); }
        QTabWidget::pane { border: 1px solid palette(mid); top: 0px; }
        QTabBar::tab { padding: 7px 15px; min-width: 73px;
                       border: none; border-radius: 0px;
                       border-bottom: 2px solid transparent;
                       background: palette(window); color: palette(window-text); }
        QTabBar::tab:hover:!selected { background: palette(button); }
        QTabBar::tab:selected { background: palette(alternate-base);
                                 border: none; border-bottom: 2px solid palette(highlight);
                                 font-weight: 600; }
        QTabBar::tab:!selected { margin-top: 2px; }
        QGroupBox { font-weight: 600; border: 1px solid palette(mid); margin-top: 10px;
                    border-radius: 5px; padding: 7px; }
        QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
        QToolButton { padding: 3px; border: 1px solid palette(mid); border-radius: 4px; }
        QToolButton:checked { border: 2px solid palette(highlight); }
        QPushButton { padding: 5px 9px; border-radius: 4px;
                      border: 1px solid palette(mid); }
        QPushButton:hover { border-color: palette(text); }
        QPushButton:checked { border: 2px solid palette(text); font-weight: 600; }
        QComboBox, QSpinBox, QLineEdit { padding: 4px; }
        QToolTip { padding: 5px; }
        QListWidget { border: 1px solid palette(mid); }
        QGraphicsView { border: 1px solid palette(mid); }
    ''')
