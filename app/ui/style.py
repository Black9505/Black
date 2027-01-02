"""Qt stylesheets for BLACK AI DEV TEAM — dark and light themes."""

from __future__ import annotations

# ==================== DARK THEME STYLES ====================

# Glassmorphism dark style - frosted glass effect with transparency
GLASSMORPHISM_STYLE = """
QMainWindow, QWidget {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #0f0c29, stop:0.5 #302b63, stop:1 #24243e);
    color: #e2e8f0;
    font-family: Segoe UI;
    font-size: 10pt;
}
QFrame#Sidebar {
    background: rgba(17, 24, 39, 0.7);
    backdrop-filter: blur(20px);
    border-right: 1px solid rgba(59, 130, 246, 0.3);
}
QLabel#Logo {
    color: #60a5fa;
    font-size: 19pt;
    font-weight: 800;
    text-shadow: 0 0 10px rgba(96, 165, 250, 0.5);
}
QLabel#Subtitle {
    color: rgba(148, 163, 184, 0.8);
    font-size: 8pt;
    letter-spacing: 2px;
}
QPushButton#Nav {
    background: rgba(30, 41, 59, 0.5);
    backdrop-filter: blur(10px);
    color: #94a3b8;
    border: 1px solid rgba(51, 65, 85, 0.5);
    border-radius: 10px;
    text-align: left;
    padding: 12px 15px;
}
QPushButton#Nav:hover {
    background: rgba(51, 65, 85, 0.7);
    color: #e2e8f0;
    border-color: rgba(96, 165, 250, 0.5);
}
QPushButton#Nav:checked {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(30, 58, 138, 0.8), stop:1 rgba(23, 47, 112, 0.7));
    color: #bfdbfe;
    border: 2px solid #3b82f6;
    border-left: 4px solid #60a5fa;
    box-shadow: 0 0 15px rgba(59, 130, 246, 0.4), inset 0 0 8px rgba(96, 165, 250, 0.2);
    font-weight: 700;
}
QFrame#Panel, QFrame#Card {
    background: rgba(30, 41, 59, 0.6);
    backdrop-filter: blur(15px);
    border: 1px solid rgba(51, 65, 85, 0.5);
    border-radius: 12px;
}
QLabel#PageTitle {
    font-size: 23pt;
    font-weight: 700;
    color: #f1f5f9;
    text-shadow: 0 0 15px rgba(241, 245, 249, 0.3);
}
QLabel#Muted {
    color: rgba(100, 116, 139, 0.8);
}
QPushButton#Action {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #2563eb, stop:1 #3b82f6);
    color: white;
    border: 1px solid rgba(59, 130, 246, 0.5);
    border-radius: 10px;
    padding: 10px 18px;
    font-weight: 600;
    box-shadow: 0 0 15px rgba(37, 99, 235, 0.3);
}
QPushButton#Action:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #1d4ed8, stop:1 #2563eb);
    box-shadow: 0 0 20px rgba(37, 99, 235, 0.5);
}
QLineEdit, QTextEdit {
    background: rgba(15, 23, 42, 0.6);
    backdrop-filter: blur(10px);
    border: 1px solid rgba(51, 65, 85, 0.5);
    border-radius: 10px;
    padding: 10px;
    color: #e2e8f0;
    selection-background-color: #3b82f6;
}
QScrollBar:vertical {
    background: rgba(17, 24, 39, 0.5);
    width: 8px;
}
QScrollBar::handle:vertical {
    background: rgba(51, 65, 85, 0.7);
    border-radius: 4px;
}
QPushButton#ThemeToggle {
    background: rgba(30, 41, 59, 0.6);
    backdrop-filter: blur(10px);
    color: #60a5fa;
    border: 1px solid rgba(51, 65, 85, 0.5);
    border-radius: 10px;
    padding: 8px 15px;
    font-weight: 600;
}
QPushButton#ThemeToggle:hover {
    background: rgba(51, 65, 85, 0.7);
    color: #93c5fd;
}
"""

# Monokai dark style - vibrant colors on dark background
MONOKAI_STYLE = """
QMainWindow, QWidget {
    background: #272822;
    color: #f8f8f2;
    font-family: 'Courier New', Consolas, monospace;
    font-size: 10pt;
}
QFrame#Sidebar {
    background: #1e1f1c;
    border-right: 2px solid #49483e;
}
QLabel#Logo {
    color: #a6e22e;
    font-size: 19pt;
    font-weight: 800;
}
QLabel#Subtitle {
    color: #75715e;
    font-size: 8pt;
    letter-spacing: 2px;
}
QPushButton#Nav {
    background: transparent;
    color: #75715e;
    border: none;
    text-align: left;
    padding: 12px 15px;
    border-radius: 5px;
}
QPushButton#Nav:hover {
    background: #3e3d32;
    color: #f8f8f2;
}
QPushButton#Nav:checked {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #5c5b4e, stop:1 #49483e);
    color: #e6db74;
    border-left: 4px solid #a6e22e;
    box-shadow: 0 0 12px rgba(166, 226, 46, 0.3);
    font-weight: 700;
}
QFrame#Panel, QFrame#Card {
    background: #3e3d32;
    border: 1px solid #49483e;
    border-radius: 5px;
}
QLabel#PageTitle {
    font-size: 23pt;
    font-weight: 700;
    color: #f8f8f2;
}
QLabel#Muted {
    color: #75715e;
}
QPushButton#Action {
    background: #a6e22e;
    color: #272822;
    border: none;
    border-radius: 5px;
    padding: 10px 18px;
    font-weight: 700;
}
QPushButton#Action:hover {
    background: #93cc0b;
}
QLineEdit, QTextEdit {
    background: #272822;
    border: 1px solid #49483e;
    border-radius: 5px;
    padding: 10px;
    color: #f8f8f2;
    selection-background-color: #49483e;
}
QScrollBar:vertical {
    background: #1e1f1c;
    width: 8px;
}
QScrollBar::handle:vertical {
    background: #49483e;
    border-radius: 4px;
}
QPushButton#ThemeToggle {
    background: #3e3d32;
    color: #a6e22e;
    border: 1px solid #49483e;
    border-radius: 5px;
    padding: 8px 15px;
    font-weight: 700;
}
QPushButton#ThemeToggle:hover {
    background: #49483e;
    color: #e6db74;
}
"""

# Neon Cyber style - glowing neon effects
NEON_CYBER_STYLE = """
QMainWindow, QWidget {
    background: #0a0e1a;
    color: #e2e8f0;
    font-family: Segoe UI;
    font-size: 10pt;
}
QFrame#Sidebar {
    background: #0d1117;
    border-right: 2px solid #00ffff;
    box-shadow: 2px 0 20px rgba(0, 255, 255, 0.2);
}
QLabel#Logo {
    color: #00ffff;
    font-size: 19pt;
    font-weight: 800;
    text-shadow: 0 0 10px #00ffff, 0 0 20px #00ffff;
}
QLabel#Subtitle {
    color: #00ffff;
    font-size: 8pt;
    letter-spacing: 3px;
    text-transform: uppercase;
}
QPushButton#Nav {
    background: transparent;
    color: #00ffff;
    border: 1px solid rgba(0, 255, 255, 0.3);
    border-radius: 8px;
    text-align: left;
    padding: 12px 15px;
}
QPushButton#Nav:hover {
    background: rgba(0, 255, 255, 0.1);
    border-color: #00ffff;
    box-shadow: 0 0 15px rgba(0, 255, 255, 0.4);
}
QPushButton#Nav:checked {
    background: rgba(0, 255, 255, 0.25);
    color: #ffffff;
    border: 2px solid #00ffff;
    border-left: 4px solid #00ffff;
    box-shadow: 0 0 25px rgba(0, 255, 255, 0.8), inset 0 0 10px rgba(0, 255, 255, 0.3);
    font-weight: 700;
}
QFrame#Panel, QFrame#Card {
    background: #0d1117;
    border: 1px solid rgba(0, 255, 255, 0.3);
    border-radius: 10px;
    box-shadow: 0 0 10px rgba(0, 255, 255, 0.1);
}
QLabel#PageTitle {
    font-size: 23pt;
    font-weight: 700;
    color: #ffffff;
    text-shadow: 0 0 15px #00ffff;
}
QLabel#Muted {
    color: #00ffff;
    opacity: 0.7;
}
QPushButton#Action {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #00ffff, stop:1 #00bfff);
    color: #0a0e1a;
    border: none;
    border-radius: 8px;
    padding: 10px 18px;
    font-weight: 700;
    box-shadow: 0 0 20px rgba(0, 255, 255, 0.5);
}
QPushButton#Action:hover {
    box-shadow: 0 0 30px rgba(0, 255, 255, 0.8);
}
QLineEdit, QTextEdit {
    background: #0d1117;
    border: 1px solid rgba(0, 255, 255, 0.3);
    border-radius: 8px;
    padding: 10px;
    color: #ffffff;
    selection-background-color: #00ffff;
}
QLineEdit:focus, QTextEdit:focus {
    border-color: #00ffff;
    box-shadow: 0 0 10px rgba(0, 255, 255, 0.3);
}
QScrollBar:vertical {
    background: #0d1117;
    width: 8px;
}
QScrollBar::handle:vertical {
    background: #00ffff;
    border-radius: 4px;
    box-shadow: 0 0 10px #00ffff;
}
QPushButton#ThemeToggle {
    background: transparent;
    color: #00ffff;
    border: 1px solid #00ffff;
    border-radius: 8px;
    padding: 8px 15px;
    font-weight: 700;
}
QPushButton#ThemeToggle:hover {
    background: rgba(0, 255, 255, 0.1);
    box-shadow: 0 0 15px rgba(0, 255, 255, 0.5);
}
"""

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
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #1e3a8a, stop:1 #1e293b);
    color: #93c5fd;
    border: 2px solid #3b82f6;
    border-left: 4px solid #60a5fa;
    box-shadow: 0 0 15px rgba(59, 130, 246, 0.4);
    font-weight: 700;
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
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #dbeafe, stop:1 #bfdbfe);
    color: #1e40af;
    border: 2px solid #2563eb;
    border-left: 4px solid #3b82f6;
    box-shadow: 0 0 12px rgba(37, 99, 235, 0.25);
    font-weight: 700;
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

# Default style (dark theme, current)
STYLE = DARK_STYLE

# Theme → style mapping — each theme has dark and light variants
THEMES = {
    "dark": {
        "default": DARK_STYLE,
        "glassmorphism": GLASSMORPHISM_STYLE,
        "monokai": MONOKAI_STYLE,
        "neon_cyber": NEON_CYBER_STYLE,
    },
    "light": {
        "default": LIGHT_STYLE,
        "glassmorphism": LIGHT_STYLE,
        "monokai": LIGHT_STYLE,
        "neon_cyber": LIGHT_STYLE,
    },
}

# Available style keys
STYLES = ["default", "glassmorphism", "monokai", "neon_cyber"]
