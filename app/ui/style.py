"""Qt stylesheets for BLACK AI DEV TEAM — dark and light themes."""

from __future__ import annotations

DARK_STYLE = """
QMainWindow, QWidget {
    background: #0a0e1a;
    color: #e2e8f0;
    font-family: Segoe UI;
    font-size: 10pt;
}
QFrame#Sidebar {
    background: #111827;
    border-right: 1px solid #1e293b;
}
QLabel#Logo {
    color: #3b82f6;
    font-size: 19pt;
    font-weight: 800;
}
QLabel#Subtitle {
    color: #64748b;
    font-size: 8pt;
    letter-spacing: 2px;
}
QPushButton#Nav {
    background: transparent;
    color: #94a3b8;
    border: none;
    text-align: left;
    padding: 12px 15px;
    border-radius: 10px;
}
QPushButton#Nav:hover {
    background: #1e293b;
    color: #e2e8f0;
}
QPushButton#Nav:checked {
    background: #1e3a8a;
    color: #60a5fa;
    border-left: 3px solid #3b82f6;
}
QFrame#Panel, QFrame#Card {
    background: #1e293b;
    border: 1px solid #334155;
    border-radius: 12px;
}
QLabel#PageTitle {
    font-size: 23pt;
    font-weight: 700;
    color: #f1f5f9;
}
QLabel#Muted {
    color: #64748b;
}
QPushButton#Action {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #2563eb, stop:1 #3b82f6);
    color: white;
    border: none;
    border-radius: 10px;
    padding: 10px 18px;
    font-weight: 600;
}
QPushButton#Action:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #1d4ed8, stop:1 #2563eb);
}
QLineEdit, QTextEdit {
    background: #0f172a;
    border: 1px solid #334155;
    border-radius: 10px;
    padding: 10px;
    color: #e2e8f0;
    selection-background-color: #3b82f6;
}
QScrollBar:vertical {
    background: #111827;
    width: 8px;
}
QScrollBar::handle:vertical {
    background: #334155;
    border-radius: 4px;
}
QPushButton#ThemeToggle {
    background: #1e293b;
    color: #60a5fa;
    border: 1px solid #334155;
    border-radius: 10px;
    padding: 8px 15px;
    font-weight: 600;
}
QPushButton#ThemeToggle:hover {
    background: #334155;
    color: #93c5fd;
}
"""

LIGHT_STYLE = """
QMainWindow, QWidget {
    background: #f8fafc;
    color: #1e293b;
    font-family: Segoe UI;
    font-size: 10pt;
}
QFrame#Sidebar {
    background: #f1f5f9;
    border-right: 1px solid #e2e8f0;
}
QLabel#Logo {
    color: #2563eb;
    font-size: 19pt;
    font-weight: 800;
}
QLabel#Subtitle {
    color: #94a3b8;
    font-size: 8pt;
    letter-spacing: 2px;
}
QPushButton#Nav {
    background: transparent;
    color: #64748b;
    border: none;
    text-align: left;
    padding: 12px 15px;
    border-radius: 10px;
}
QPushButton#Nav:hover {
    background: #e2e8f0;
    color: #1e293b;
}
QPushButton#Nav:checked {
    background: #dbeafe;
    color: #2563eb;
    border-left: 3px solid #2563eb;
}
QFrame#Panel, QFrame#Card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
}
QLabel#PageTitle {
    font-size: 23pt;
    font-weight: 700;
    color: #0f172a;
}
QLabel#Muted {
    color: #94a3b8;
}
QPushButton#Action {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #2563eb, stop:1 #3b82f6);
    color: white;
    border: none;
    border-radius: 10px;
    padding: 10px 18px;
    font-weight: 600;
}
QPushButton#Action:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #1d4ed8, stop:1 #2563eb);
}
QLineEdit, QTextEdit {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    padding: 10px;
    color: #1e293b;
    selection-background-color: #3b82f6;
}
QScrollBar:vertical {
    background: #f1f5f9;
    width: 8px;
}
QScrollBar::handle:vertical {
    background: #cbd5e1;
    border-radius: 4px;
}
QPushButton#ThemeToggle {
    background: #e2e8f0;
    color: #2563eb;
    border: 1px solid #cbd5e1;
    border-radius: 10px;
    padding: 8px 15px;
    font-weight: 600;
}
QPushButton#ThemeToggle:hover {
    background: #cbd5e1;
    color: #1d4ed8;
}
"""

__all__ = ["DARK_STYLE", "LIGHT_STYLE", "STYLE", "THEMES", "STYLES"]

# Default style (dark theme, original)
STYLE = DARK_STYLE

# Theme → style mapping
THEMES = {
    "dark": {
        "default": DARK_STYLE,
    },
    "light": {
        "default": LIGHT_STYLE,
    },
}

# Available style keys
STYLES = list(THEMES["dark"].keys())
