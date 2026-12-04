"""Workspace-local native Qt styling; subtitle rendering stays independent."""
from PyQt6.QtGui import QFont

FONT_FAMILIES = ['Segoe UI', 'Microsoft YaHei UI', 'Yu Gothic UI', 'Malgun Gothic']


def workspace_font():
    font = QFont()
    font.setFamilies(FONT_FAMILIES)
    font.setPointSize(10)
    return font


def colors(dark):
    return ({'bg': '#191c21', 'surface': '#24282f', 'rail': '#1e2228',
             'text': '#f1f3f7', 'muted': '#aeb8c8', 'border': '#3b424d',
             'accent': '#1669c5', 'hover': '#337fcc', 'tint': '#2c3e55',
             'selected': '#dcecff', 'disabled': '#8895a7'} if dark else
            {'bg': '#f5f5f4', 'surface': '#ffffff', 'rail': '#efefee',
             'text': '#20252d', 'muted': '#596575', 'border': '#dedfe3',
             'accent': '#0866bf', 'hover': '#07579f', 'tint': '#e5effb',
             'selected': '#164d86', 'disabled': '#627084'})


def stylesheet(dark):
    c = colors(dark)
    return f'''
    QMainWindow#workspace {{ background: {c['bg']}; color: {c['text']}; }}
    QMainWindow#workspace QMenu {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 4px; }}
    QMainWindow#workspace QMenu::item {{ padding: 7px 20px; }}
    QMainWindow#workspace QMenu::item:selected {{ background: {c['tint']}; color: {c['selected']}; }}
    QWidget#workspaceRoot {{ background: {c['bg']}; }}
    QWidget#workspaceRoot QWidget {{ background: {c['bg']}; color: {c['text']}; font-family: "Segoe UI", "Microsoft YaHei UI", "Yu Gothic UI", "Malgun Gothic"; font-size: 13px; }}
    QWidget#workspaceRoot QWidget:disabled {{ color: {c['disabled']}; }}
    QWidget#workspaceRoot QScrollArea, QWidget#workspaceRoot QStackedWidget,
    QWidget#workspaceRoot QTabWidget::pane {{ background: {c['bg']}; border: none; }}
    QWidget#workspaceRoot QWidget#navigationRail {{ background: {c['rail']}; border-right: 1px solid {c['border']}; }}
    QWidget#workspaceRoot QLabel {{ background: transparent; }}
    QWidget#workspaceRoot QLabel[role="title"] {{ font-size: 24px; font-weight: 600; }}
    QWidget#workspaceRoot QLabel[role="section"] {{ font-size: 18px; font-weight: 600; }}
    QWidget#workspaceRoot QLabel[role="muted"], QWidget#workspaceRoot QLabel[role="caption"] {{ color: {c['muted']}; }}
    QWidget#workspaceRoot QLabel[role="caption"] {{ font-size: 11px; }}
    QWidget#workspaceRoot QLabel#brandMark {{ background: {c['accent']}; color: #ffffff; border-radius: 6px; font-size: 15px; font-weight: 700; }}
    QWidget#workspaceRoot QLabel#brandName {{ font-size: 15px; font-weight: 600; }}
    QWidget#workspaceRoot QListWidget {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 5px; outline: none; }}
    QWidget#workspaceRoot QListWidget#navigation {{ background: transparent; border: none; padding: 4px; }}
    QWidget#workspaceRoot QListWidget::item {{ padding: 10px 8px; border-radius: 4px; margin: 2px; }}
    QWidget#workspaceRoot QListWidget::item:selected {{ background: {c['tint']}; color: {c['selected']}; }}
    QWidget#workspaceRoot QListWidget::item:hover {{ background: {c['tint']}; }}
    QWidget#workspaceRoot QListWidget::item:focus {{ border: 1px solid {c['accent']}; }}
    QWidget#workspaceRoot QPushButton {{ padding: 6px 12px; min-height: 18px; border-radius: 4px; }}
    QWidget#workspaceRoot QPushButton[role="primary"] {{ background: {c['accent']}; color: #ffffff; border: 1px solid {c['accent']}; font-weight: 600; }}
    QWidget#workspaceRoot QPushButton[role="primary"]:hover {{ background: {c['hover']}; }}
    QWidget#workspaceRoot QPushButton[role="primary"]:pressed {{ background: {c['selected']}; }}
    QWidget#workspaceRoot QPushButton[role="primary"]:disabled {{ background: {c['border']}; color: {c['disabled']}; border-color: {c['border']}; }}
    QWidget#workspaceRoot QPushButton[role="secondary"] {{ background: {c['surface']}; border: 1px solid {c['border']}; }}
    QWidget#workspaceRoot QPushButton[role="secondary"]:hover {{ background: {c['tint']}; }}
    QWidget#workspaceRoot QPushButton:focus, QWidget#workspaceRoot QComboBox:focus,
    QWidget#workspaceRoot QLineEdit:focus, QWidget#workspaceRoot QAbstractSpinBox:focus {{ border: 1px solid {c['accent']}; }}
    QWidget#workspaceRoot QComboBox, QWidget#workspaceRoot QLineEdit,
    QWidget#workspaceRoot QAbstractSpinBox {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 4px; min-height: 26px; padding: 2px 6px; selection-background-color: {c['accent']}; selection-color: #ffffff; }}
    QWidget#workspaceRoot QComboBox QAbstractItemView {{ background: {c['surface']}; color: {c['text']}; selection-background-color: {c['tint']}; selection-color: {c['selected']}; }}
    QWidget#workspaceRoot QTextBrowser, QWidget#workspaceRoot QTextEdit {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 5px; selection-background-color: {c['accent']}; selection-color: #ffffff; padding: 12px; }}
    QWidget#workspaceRoot QGroupBox {{ border: 1px solid {c['border']}; border-radius: 5px; margin-top: 20px; padding: 12px; font-weight: 600; }}
    QWidget#workspaceRoot QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top left; left: 12px; padding: 0 4px; }}
    QWidget#workspaceRoot QTabBar::tab {{ background: {c['rail']}; padding: 9px 14px; border: 1px solid transparent; }}
    QWidget#workspaceRoot QTabBar::tab:selected {{ background: {c['surface']}; border-color: {c['border']}; }}
    QWidget#workspaceRoot QTabBar::tab:focus {{ border-color: {c['accent']}; }}
    QWidget#workspaceRoot QCheckBox {{ spacing: 6px; }}
    QWidget#workspaceRoot WorkspaceCheckBox::indicator {{ width: 14px; height: 14px; border-radius: 3px; }}
    QWidget#workspaceRoot WorkspaceCheckBox::indicator:unchecked {{ border: 1px solid {c['muted']}; background: {c['surface']}; }}
    QWidget#workspaceRoot WorkspaceCheckBox::indicator:unchecked:hover {{ border: 1px solid {c['selected']}; background: {c['tint']}; }}
    QWidget#workspaceRoot WorkspaceCheckBox::indicator:checked {{ border: 1px solid {c['accent']}; background: {c['accent']}; }}
    QWidget#workspaceRoot WorkspaceCheckBox::indicator:disabled {{ border: 1px solid {c['disabled']}; background: {c['bg']}; }}
    QWidget#workspaceRoot WorkspaceCheckBox::indicator:checked:disabled {{ background: {c['disabled']}; }}
    QWidget#workspaceRoot QFrame#statusSection {{ border-bottom: 1px solid {c['border']}; padding-bottom: 8px; }}
    QWidget#workspaceRoot QLabel[role="title"] {{ font-size: 28px; font-weight: 600; }}
    QWidget#workspaceRoot QLabel[role="section"] {{ font-size: 16px; }}
    QWidget#workspaceRoot QLabel#brandMark {{ border-radius: 10px; }}
    QWidget#workspaceRoot QListWidget#navigation::item {{ padding: 12px 8px; border-radius: 7px; margin: 2px 0; }}
    QWidget#workspaceRoot QListWidget#navigation::item:selected {{ border-left: 3px solid {c['accent']}; padding-left: 5px; font-weight: 600; }}
    QWidget#workspaceRoot QFrame#commandSurface, QWidget#workspaceRoot QFrame#readingSurface {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 10px; }}
    QWidget#workspaceRoot QFrame#commandSurface QLabel, QWidget#workspaceRoot QFrame#commandSurface QCheckBox, QWidget#workspaceRoot QFrame#readingSurface QWidget#emptySurface {{ background: transparent; }}
    QWidget#workspaceRoot QLabel#readingHeading {{ padding: 16px 20px 12px 20px; border-bottom: 1px solid {c['border']}; }}
    QWidget#workspaceRoot QLabel#runState {{ color: {c['selected']}; padding: 4px 8px; background: {c['tint']}; border-radius: 5px; }}
    QWidget#workspaceRoot QPushButton {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 6px; padding: 7px 12px; }}
    QWidget#workspaceRoot QPushButton:hover {{ background: {c['tint']}; border-color: {c['muted']}; }}
    QWidget#workspaceRoot QPushButton:pressed {{ background: {c['rail']}; }}
    QWidget#workspaceRoot QPushButton:disabled {{ color: {c['disabled']}; }}
    QWidget#workspaceRoot QPushButton[role="primary"] {{ background: {c['accent']}; border-color: {c['accent']}; color: #ffffff; min-height: 22px; }}
    QWidget#workspaceRoot QPushButton[role="primary"]:hover {{ background: {c['hover']}; }}
    QWidget#workspaceRoot QPushButton[role="primary"]:disabled {{ background: {c['border']}; color: {c['disabled']}; }}
    QWidget#workspaceRoot QComboBox, QWidget#workspaceRoot QLineEdit, QWidget#workspaceRoot QAbstractSpinBox {{ border-radius: 6px; min-height: 28px; padding: 3px 8px; }}
    QWidget#workspaceRoot QComboBox::drop-down {{ border: none; width: 22px; }}
    QWidget#workspaceRoot QTextBrowser, QWidget#workspaceRoot QTextEdit {{ border-radius: 8px; padding: 16px; }}
    QWidget#workspaceRoot QFrame#readingSurface QTextBrowser {{ background: transparent; border: none; padding: 8px 20px 12px 20px; }}
    QWidget#workspaceRoot QGroupBox {{ background: {c['surface']}; border-radius: 8px; padding: 16px; margin-top: 22px; }}
    QWidget#workspaceRoot QTabWidget::pane {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 8px; top: -1px; }}
    QWidget#workspaceRoot QTabBar::tab {{ background: transparent; padding: 10px 16px; margin-right: 4px; border: none; border-bottom: 2px solid transparent; }}
    QWidget#workspaceRoot QTabBar::tab:selected {{ background: transparent; border-bottom: 2px solid {c['accent']}; color: {c['selected']}; }}
    QWidget#workspaceRoot QTabBar::tab:hover {{ background: {c['tint']}; }}
    QWidget#workspaceRoot QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 1px; }}
    QWidget#workspaceRoot QScrollBar::handle:vertical {{ background: {c['border']}; min-height: 32px; border-radius: 4px; }}
    QWidget#workspaceRoot QScrollBar::handle:vertical:hover {{ background: {c['muted']}; }}
    QWidget#workspaceRoot QScrollBar::add-line:vertical, QWidget#workspaceRoot QScrollBar::sub-line:vertical {{ height: 0; }}
    QWidget#workspaceRoot QScrollBar::add-page:vertical, QWidget#workspaceRoot QScrollBar::sub-page:vertical {{ background: transparent; }}
    '''


def transcript_css(dark):
    c = colors(dark)
    return f'''body {{ font-family: "Microsoft YaHei UI"; color: {c['text']}; }}
    p {{ font-family: "Microsoft YaHei UI"; }}
    p.translation {{ font-size: 20px; font-weight: 600; margin-top: 18px; margin-bottom: 5px; }}
    p.original {{ font-size: 14px; color: {c['muted']}; margin-top: 0; margin-bottom: 6px; }}
    p.metadata {{ font-size: 11px; color: {c['muted']}; margin-top: 0; margin-bottom: 24px; }}'''
