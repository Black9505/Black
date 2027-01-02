"""Qt stylesheets for BLACK AI DEV TEAM — dark and light themes."""

from __future__ import annotations

DARK_STYLE = """
QMainWindow, QWidget {
    background: #0b0e14;
    color: #e8edf7;
    font-family: Segoe UI;
    font-size: 10pt;
}
QFrame#Sidebar {
    background: #101520;
    border-right: 1px solid #202a3a;
}
QLabel#Logo {
    color: #62d6ff;
    font-size: 19pt;
    font-weight: 800;
}
QLabel#Subtitle {
    color: #75849b;
    font-size: 8pt;
    letter-spacing: 2px;
}
QPushButton#Nav {
    background: transparent;
    color: #9ba9bd;
    border: none;
    text-align: left;
    padding: 12px 15px;
    border-radius: 8px;
}
QPushButton#Nav:hover {
    background: #1a2637;
    color: white;
}
QPushButton#Nav:checked {
    background: #17344a;
    color: #65d8ff;
    border-left: 3px solid #36c8ff;
}
QFrame#Panel, QFrame#Card {
    background: #111925;
    border: 1px solid #253246;
    border-radius: 12px;
}
QLabel#PageTitle {
    font-size: 23pt;
    font-weight: 700;
    color: #f2f6ff;
}
QLabel#Muted {
    color: #8190a6;
}
QPushButton#Action {
    background: #087eaa;
    color: white;
    border: none;
    border-radius: 8px;
    padding: 10px 18px;
    font-weight: 700;
}
QPushButton#Action:hover {
    background: #109dcc;
}
QLineEdit, QTextEdit {
    background: #0b111b;
    border: 1px solid #2a3a50;
    border-radius: 8px;
    padding: 10px;
    color: #edf5ff;
    selection-background-color: #087eaa;
}
QScrollBar:vertical {
    background: #101520;
    width: 8px;
}
QScrollBar::handle:vertical {
    background: #34445b;
    border-radius: 4px;
}
QPushButton#ThemeToggle {
    background: #1a2637;
    color: #65d8ff;
    border: 1px solid #2a3a50;
    border-radius: 8px;
    padding: 8px 15px;
    font-weight: 600;
}
QPushButton#ThemeToggle:hover {
    background: #253547;
    color: #62d6ff;
}
"""

LIGHT_STYLE = """
QMainWindow, QWidget {
    background: #f5f7fa;
    color: #1a1d23;
    font-family: Segoe UI;
    font-size: 10pt;
}
QFrame#Sidebar {
    background: #e8ecf2;
    border-right: 1px solid #c8d0dc;
}
QLabel#Logo {
    color: #087eaa;
    font-size: 19pt;
    font-weight: 800;
}
QLabel#Subtitle {
    color: #6b7a90;
    font-size: 8pt;
    letter-spacing: 2px;
}
QPushButton#Nav {
    background: transparent;
    color: #4a5568;
    border: none;
    text-align: left;
    padding: 12px 15px;
    border-radius: 8px;
}
QPushButton#Nav:hover {
    background: #d0d7e2;
    color: #1a1d23;
}
QPushButton#Nav:checked {
    background: #c8ddf0;
    color: #087eaa;
    border-left: 3px solid #087eaa;
}
QFrame#Panel, QFrame#Card {
    background: #ffffff;
    border: 1px solid #d0d7e2;
    border-radius: 12px;
}
QLabel#PageTitle {
    font-size: 23pt;
    font-weight: 700;
    color: #1a1d23;
}
QLabel#Muted {
    color: #6b7a90;
}
QPushButton#Action {
    background: #087eaa;
    color: white;
    border: none;
    border-radius: 8px;
    padding: 10px 18px;
    font-weight: 700;
}
QPushButton#Action:hover {
    background: #0a9fd4;
}
QLineEdit, QTextEdit {
    background: #ffffff;
    border: 1px solid #c8d0dc;
    border-radius: 8px;
    padding: 10px;
    color: #1a1d23;
    selection-background-color: #087eaa;
}
QScrollBar:vertical {
    background: #e8ecf2;
    width: 8px;
}
QScrollBar::handle:vertical {
    background: #b0b8c8;
    border-radius: 4px;
}
QPushButton#ThemeToggle {
    background: #d0d7e2;
    color: #087eaa;
    border: 1px solid #c8d0dc;
    border-radius: 8px;
    padding: 8px 15px;
    font-weight: 600;
}
QPushButton#ThemeToggle:hover {
    background: #c0c8d8;
    color: #0a6a94;
}
"""

__all__ = ["DARK_STYLE", "LIGHT_STYLE", "STYLE"]

# Default style (dark theme)
STYLE = DARK_STYLE
