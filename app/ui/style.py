"""Qt stylesheet for BLACK AI DEV TEAM."""

STYLE = """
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
"""
