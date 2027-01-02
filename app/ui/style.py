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
QScrollBar:vertical:corner {
    background: transparent;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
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
QScrollBar:vertical:corner {
    background: transparent;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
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

# ---------------------------------------------------------------------------
# Glassmorphism Dark — frosted glass with blur-like gradients
# ---------------------------------------------------------------------------

GLASSMORPHISM_STYLE = """
QMainWindow, QWidget {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #0f0c29, stop:0.5 #302b63, stop:1 #24243e);
    color: #e0e6f0;
    font-family: Segoe UI;
    font-size: 10pt;
}
QFrame#Sidebar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(255,255,255,0.08), stop:1 rgba(255,255,255,0.03));
    border-right: 1px solid rgba(255,255,255,0.12);
    backdrop-filter: blur(10px);
}
QLabel#Logo {
    color: #a78bfa;
    font-size: 19pt;
    font-weight: 800;
    text-shadow: 0 0 12px rgba(167,139,250,0.5);
}
QLabel#Subtitle {
    color: rgba(200,200,230,0.6);
    font-size: 8pt;
    letter-spacing: 2px;
}
QPushButton#Nav {
    background: rgba(255,255,255,0.04);
    color: #b0b8d0;
    border: 1px solid transparent;
    border-radius: 14px;
    text-align: left;
    padding: 12px 15px;
}
QPushButton#Nav:hover {
    background: rgba(255,255,255,0.10);
    color: white;
    border: 1px solid rgba(167,139,250,0.3);
}
QPushButton#Nav:checked {
    background: rgba(167,139,250,0.18);
    color: #c4b5fd;
    border: 1px solid rgba(167,139,250,0.4);
}
QFrame#Panel, QFrame#Card {
    background: rgba(255,255,255,0.05);
    border: 1px solid rgba(255,255,255,0.10);
    border-radius: 18px;
    backdrop-filter: blur(6px);
}
QLabel#PageTitle {
    font-size: 23pt;
    font-weight: 700;
    color: #f0f0ff;
    text-shadow: 0 0 8px rgba(167,139,250,0.3);
}
QLabel#Muted {
    color: rgba(180,190,220,0.7);
}
QPushButton#Action {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #7c3aed, stop:1 #a78bfa);
    color: white;
    border: none;
    border-radius: 14px;
    padding: 10px 18px;
    font-weight: 700;
}
QPushButton#Action:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #6d28d9, stop:1 #8b5cf6);
}
QLineEdit, QTextEdit {
    background: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 14px;
    padding: 10px;
    color: #e8e8f4;
    selection-background-color: rgba(167,139,250,0.45);
}
QScrollBar:vertical {
    background: transparent;
    width: 8px;
}
QScrollBar::handle:vertical {
    background: rgba(255,255,255,0.15);
    border-radius: 4px;
    min-height: 20px;
}
QPushButton#ThemeToggle {
    background: rgba(255,255,255,0.07);
    color: #c4b5fd;
    border: 1px solid rgba(167,139,250,0.25);
    border-radius: 14px;
    padding: 8px 15px;
    font-weight: 600;
}
QPushButton#ThemeToggle:hover {
    background: rgba(167,139,250,0.15);
    color: #ddd6fe;
}
"""

# ---------------------------------------------------------------------------
# Monokai — classic arcade-inspired palette on dark charcoal
# ---------------------------------------------------------------------------

MONOKAI_STYLE = """
QMainWindow, QWidget {
    background: #272822;
    color: #f8f8f2;
    font-family: Segoe UI;
    font-size: 10pt;
}
QFrame#Sidebar {
    background: #1e1f1c;
    border-right: 2px solid #3e3d32;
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
    color: #90908a;
    border: none;
    border-left: 3px solid transparent;
    text-align: left;
    padding: 12px 15px;
    border-radius: 2px;
}
QPushButton#Nav:hover {
    background: #3e3d32;
    color: #f8f8f2;
}
QPushButton#Nav:checked {
    background: #3e3d32;
    color: #a6e22e;
    border-left: 3px solid #a6e22e;
}
QFrame#Panel, QFrame#Card {
    background: #2e2f28;
    border: 1px solid #3e3d32;
    border-radius: 2px;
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
    border-radius: 2px;
    padding: 10px 18px;
    font-weight: 700;
}
QPushButton#Action:hover {
    background: #aee020;
}
QLineEdit, QTextEdit {
    background: #1e1f1c;
    border: 1px solid #3e3d32;
    border-radius: 2px;
    padding: 10px;
    color: #f8f8f2;
    selection-background-color: #49483e;
}
QScrollBar:vertical {
    background: #272822;
    width: 8px;
}
QScrollBar::handle:vertical {
    background: #49483e;
    border-radius: 0;
}
QPushButton#ThemeToggle {
    background: #3e3d32;
    color: #a6e22e;
    border: 1px solid #49483e;
    border-radius: 2px;
    padding: 8px 15px;
    font-weight: 600;
}
QPushButton#ThemeToggle:hover {
    background: #49483e;
    color: #cfc861;
}
"""

# ---------------------------------------------------------------------------
# Neon Cyber — futuristic cyberpunk with glowing neon accents
# ---------------------------------------------------------------------------

NEON_CYBER_STYLE = """
QMainWindow, QWidget {
    background: #0a0a0f;
    color: #e0e0ff;
    font-family: Segoe UI;
    font-size: 10pt;
}
QFrame#Sidebar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #0f0f1a, stop:1 #08080f);
    border-right: 1px solid #1a1a2e;
}
QLabel#Logo {
    color: #00ff88;
    font-size: 19pt;
    font-weight: 800;
    text-shadow: 0 0 15px rgba(0,255,136,0.6), 0 0 30px rgba(0,255,136,0.3);
}
QLabel#Subtitle {
    color: #4a4a6a;
    font-size: 8pt;
    letter-spacing: 3px;
}
QPushButton#Nav {
    background: transparent;
    color: #5a5a7a;
    border: none;
    border-left: 2px solid transparent;
    text-align: left;
    padding: 12px 15px;
    border-radius: 4px;
}
QPushButton#Nav:hover {
    background: rgba(0,255,136,0.06);
    color: #00ff88;
    border-left: 2px solid #00ff88;
    text-shadow: 0 0 8px rgba(0,255,136,0.4);
}
QPushButton#Nav:checked {
    background: rgba(0,255,136,0.10);
    color: #00ff88;
    border-left: 2px solid #00ff88;
    text-shadow: 0 0 10px rgba(0,255,136,0.5);
}
QFrame#Panel, QFrame#Card {
    background: #0d0d18;
    border: 1px solid #1a1a2e;
    border-radius: 6px;
}
QLabel#PageTitle {
    font-size: 23pt;
    font-weight: 700;
    color: #f0f0ff;
    text-shadow: 0 0 10px rgba(0,255,136,0.2);
}
QLabel#Muted {
    color: #4a4a6a;
}
QPushButton#Action {
    background: #00ff88;
    color: #0a0a0f;
    border: none;
    border-radius: 6px;
    padding: 10px 18px;
    font-weight: 700;
    text-shadow: none;
}
QPushButton#Action:hover {
    background: #00ffaa;
    box-shadow: 0 0 12px rgba(0,255,136,0.5);
}
QLineEdit, QTextEdit {
    background: #08080f;
    border: 1px solid #1a1a2e;
    border-radius: 6px;
    padding: 10px;
    color: #d0d0ff;
    selection-background-color: rgba(0,255,136,0.3);
}
QLineEdit:focus, QTextEdit:focus {
    border: 1px solid #00ff88;
    box-shadow: 0 0 6px rgba(0,255,136,0.25);
}
QScrollBar:vertical {
    background: #0a0a0f;
    width: 8px;
}
QScrollBar::handle:vertical {
    background: #1a1a2e;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #00ff88;
}
QPushButton#ThemeToggle {
    background: #0d0d18;
    color: #00ff88;
    border: 1px solid #1a1a2e;
    border-radius: 6px;
    padding: 8px 15px;
    font-weight: 600;
}
QPushButton#ThemeToggle:hover {
    background: rgba(0,255,136,0.08);
    border: 1px solid #00ff88;
    box-shadow: 0 0 8px rgba(0,255,136,0.3);
}
"""

# ---------------------------------------------------------------------------
# Glassmorphism Light — frosted glass with blur-like gradients (light variant)
# ---------------------------------------------------------------------------

GLASSMORPHISM_LIGHT_STYLE = """
QMainWindow, QWidget {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #f8f7ff, stop:0.5 #ede8ff, stop:1 #f0eeff);
    color: #2d2b55;
    font-family: Segoe UI;
    font-size: 10pt;
}
QFrame#Sidebar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(100,80,180,0.06), stop:1 rgba(100,80,180,0.02));
    border-right: 1px solid rgba(100,80,180,0.15);
    backdrop-filter: blur(10px);
}
QLabel#Logo {
    color: #7c3aed;
    font-size: 19pt;
    font-weight: 800;
    text-shadow: 0 0 12px rgba(124,58,237,0.2);
}
QLabel#Subtitle {
    color: rgba(80,70,120,0.7);
    font-size: 8pt;
    letter-spacing: 2px;
}
QPushButton#Nav {
    background: rgba(100,80,180,0.04);
    color: #5b5790;
    border: 1px solid transparent;
    border-radius: 14px;
    text-align: left;
    padding: 12px 15px;
}
QPushButton#Nav:hover {
    background: rgba(124,58,237,0.08);
    color: #2d2b55;
    border: 1px solid rgba(124,58,237,0.2);
}
QPushButton#Nav:checked {
    background: rgba(124,58,237,0.12);
    color: #6d28d9;
    border: 1px solid rgba(124,58,237,0.3);
}
QFrame#Panel, QFrame#Card {
    background: rgba(255,255,255,0.7);
    border: 1px solid rgba(100,80,180,0.12);
    border-radius: 18px;
    backdrop-filter: blur(6px);
}
QLabel#PageTitle {
    font-size: 23pt;
    font-weight: 700;
    color: #1a1833;
    text-shadow: 0 0 8px rgba(124,58,237,0.1);
}
QLabel#Muted {
    color: rgba(80,70,120,0.7);
}
QPushButton#Action {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #7c3aed, stop:1 #8b5cf6);
    color: white;
    border: none;
    border-radius: 14px;
    padding: 10px 18px;
    font-weight: 700;
}
QPushButton#Action:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #6d28d9, stop:1 #7c3aed);
}
QLineEdit, QTextEdit {
    background: rgba(255,255,255,0.8);
    border: 1px solid rgba(100,80,180,0.15);
    border-radius: 14px;
    padding: 10px;
    color: #2d2b55;
    selection-background-color: rgba(124,58,237,0.3);
}
QScrollBar:vertical {
    background: transparent;
    width: 8px;
}
QScrollBar::handle:vertical {
    background: rgba(100,80,180,0.2);
    border-radius: 4px;
    min-height: 20px;
}
QPushButton#ThemeToggle {
    background: rgba(100,80,180,0.06);
    color: #7c3aed;
    border: 1px solid rgba(124,58,237,0.2);
    border-radius: 14px;
    padding: 8px 15px;
    font-weight: 600;
}
QPushButton#ThemeToggle:hover {
    background: rgba(124,58,237,0.1);
    color: #6d28d9;
}
"""

# ---------------------------------------------------------------------------
# Monokai Light — classic arcade-inspired palette on light background
# ---------------------------------------------------------------------------

MONOKAI_LIGHT_STYLE = """
QMainWindow, QWidget {
    background: #f5f5f0;
    color: #2d2d28;
    font-family: Segoe UI;
    font-size: 10pt;
}
QFrame#Sidebar {
    background: #e8e8e0;
    border-right: 2px solid #d0d0c8;
}
QLabel#Logo {
    color: #4a8c00;
    font-size: 19pt;
    font-weight: 800;
}
QLabel#Subtitle {
    color: #8a8a7a;
    font-size: 8pt;
    letter-spacing: 2px;
}
QPushButton#Nav {
    background: transparent;
    color: #6a6a60;
    border: none;
    border-left: 3px solid transparent;
    text-align: left;
    padding: 12px 15px;
    border-radius: 2px;
}
QPushButton#Nav:hover {
    background: #d8d8d0;
    color: #2d2d28;
}
QPushButton#Nav:checked {
    background: #d8d8d0;
    color: #4a8c00;
    border-left: 3px solid #4a8c00;
}
QFrame#Panel, QFrame#Card {
    background: #eeeee8;
    border: 1px solid #d0d0c8;
    border-radius: 2px;
}
QLabel#PageTitle {
    font-size: 23pt;
    font-weight: 700;
    color: #2d2d28;
}
QLabel#Muted {
    color: #8a8a7a;
}
QPushButton#Action {
    background: #4a8c00;
    color: white;
    border: none;
    border-radius: 2px;
    padding: 10px 18px;
    font-weight: 700;
}
QPushButton#Action:hover {
    background: #55a000;
}
QLineEdit, QTextEdit {
    background: #eeeee8;
    border: 1px solid #d0d0c8;
    border-radius: 2px;
    padding: 10px;
    color: #2d2d28;
    selection-background-color: #d8d8d0;
}
QScrollBar:vertical {
    background: #f5f5f0;
    width: 8px;
}
QScrollBar::handle:vertical {
    background: #c0c0b8;
    border-radius: 0;
}
QPushButton#ThemeToggle {
    background: #d8d8d0;
    color: #4a8c00;
    border: 1px solid #d0d0c8;
    border-radius: 2px;
    padding: 8px 15px;
    font-weight: 600;
}
QPushButton#ThemeToggle:hover {
    background: #c8c8c0;
    color: #3a7000;
}
"""

# ---------------------------------------------------------------------------
# Neon Cyber Light — futuristic cyberpunk with glowing neon accents (light variant)
# ---------------------------------------------------------------------------

NEON_CYBER_LIGHT_STYLE = """
QMainWindow, QWidget {
    background: #f2f4f8;
    color: #1a1a2e;
    font-family: Segoe UI;
    font-size: 10pt;
}
QFrame#Sidebar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #e8eaf0, stop:1 #dde0e8);
    border-right: 1px solid #c8ccd8;
}
QLabel#Logo {
    color: #00aa55;
    font-size: 19pt;
    font-weight: 800;
    text-shadow: 0 0 10px rgba(0,170,85,0.2);
}
QLabel#Subtitle {
    color: #6a6e80;
    font-size: 8pt;
    letter-spacing: 3px;
}
QPushButton#Nav {
    background: transparent;
    color: #5a5e70;
    border: none;
    border-left: 2px solid transparent;
    text-align: left;
    padding: 12px 15px;
    border-radius: 4px;
}
QPushButton#Nav:hover {
    background: rgba(0,170,85,0.06);
    color: #00aa55;
    border-left: 2px solid #00aa55;
}
QPushButton#Nav:checked {
    background: rgba(0,170,85,0.10);
    color: #00aa55;
    border-left: 2px solid #00aa55;
}
QFrame#Panel, QFrame#Card {
    background: #ffffff;
    border: 1px solid #c8ccd8;
    border-radius: 6px;
}
QLabel#PageTitle {
    font-size: 23pt;
    font-weight: 700;
    color: #0f0f1a;
    text-shadow: 0 0 8px rgba(0,170,85,0.1);
}
QLabel#Muted {
    color: #6a6e80;
}
QPushButton#Action {
    background: #00aa55;
    color: white;
    border: none;
    border-radius: 6px;
    padding: 10px 18px;
    font-weight: 700;
}
QPushButton#Action:hover {
    background: #00cc66;
    box-shadow: 0 0 10px rgba(0,170,85,0.3);
}
QLineEdit, QTextEdit {
    background: #ffffff;
    border: 1px solid #c8ccd8;
    border-radius: 6px;
    padding: 10px;
    color: #1a1a2e;
    selection-background-color: rgba(0,170,85,0.2);
}
QLineEdit:focus, QTextEdit:focus {
    border: 1px solid #00aa55;
    box-shadow: 0 0 5px rgba(0,170,85,0.2);
}
QScrollBar:vertical {
    background: #f2f4f8;
    width: 8px;
}
QScrollBar::handle:vertical {
    background: #c8ccd8;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #00aa55;
}
QPushButton#ThemeToggle {
    background: #ffffff;
    color: #00aa55;
    border: 1px solid #c8ccd8;
    border-radius: 6px;
    padding: 8px 15px;
    font-weight: 600;
}
QPushButton#ThemeToggle:hover {
    background: rgba(0,170,85,0.06);
    border: 1px solid #00aa55;
    box-shadow: 0 0 6px rgba(0,170,85,0.2);
}
"""

__all__ = [
    "DARK_STYLE", "LIGHT_STYLE",
    "GLASSMORPHISM_STYLE", "GLASSMORPHISM_LIGHT_STYLE",
    "MONOKAI_STYLE", "MONOKAI_LIGHT_STYLE",
    "NEON_CYBER_STYLE", "NEON_CYBER_LIGHT_STYLE",
    "STYLE", "THEMES", "STYLES",
]

# Default style (dark theme, original)
STYLE = DARK_STYLE

# Theme → style mapping: each theme has a dark and light variant
THEMES = {
    "dark": {
        "default": DARK_STYLE,
        "glassmorphism": GLASSMORPHISM_STYLE,
        "monokai": MONOKAI_STYLE,
        "neon_cyber": NEON_CYBER_STYLE,
    },
    "light": {
        "default": LIGHT_STYLE,
        "glassmorphism": GLASSMORPHISM_LIGHT_STYLE,
        "monokai": MONOKAI_LIGHT_STYLE,
        "neon_cyber": NEON_CYBER_LIGHT_STYLE,
    },
}

# Available style keys
STYLES = list(THEMES["dark"].keys())
