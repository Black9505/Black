"""AI Chat page widget."""

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class ChatPage(QWidget):
    """AI Chat page — conversation with local models."""

    def __init__(self, parent=None, language_manager=None):
        super().__init__(parent)
        self.language_manager = language_manager
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # Session management section
        session_layout = QVBoxLayout()
        session_label = QLabel(self.language_manager.get("chat.sessions", "CHAT SESSIONS"))
        session_label.setObjectName("Muted")
        session_layout.addWidget(session_label)

        self.sessions_list = QListWidget()
        self.sessions_list.setMinimumHeight(100)
        session_layout.addWidget(self.sessions_list)

        session_buttons = QHBoxLayout()
        self.save_session_button = QPushButton(self.language_manager.get("chat.save_session", "SAVE SESSION"))
        self.save_session_button.setObjectName("Action")
        session_buttons.addWidget(self.save_session_button)

        self.load_session_button = QPushButton(self.language_manager.get("chat.load_session", "LOAD SESSION"))
        self.load_session_button.setObjectName("Action")
        session_buttons.addWidget(self.load_session_button)

        self.delete_session_button = QPushButton(
            self.language_manager.get("chat.delete_session", "DELETE SESSION")
        )
        self.delete_session_button.setObjectName("Action")
        session_buttons.addWidget(self.delete_session_button)

        session_layout.addLayout(session_buttons)
        layout.addLayout(session_layout)

        # Chat history
        self.history = QTextEdit()
        self.history.setReadOnly(True)
        layout.addWidget(self.history, 1)

        # Input row
        row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText(self.language_manager.get("chat.input_placeholder"))
        self.send_button = QPushButton(self.language_manager.get("chat.send"))
        self.send_button.setObjectName("Action")
        row.addWidget(self.input, 1)
        row.addWidget(self.send_button)
        layout.addLayout(row)

        # Note
        note = QLabel(self.language_manager.get("chat.note"))
        note.setObjectName("Muted")
        layout.addWidget(note)
