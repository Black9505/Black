"""AI Chat page widget."""

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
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
        self._messages: list[dict] = []
        self._auto_save_timer = QTimer()
        self._auto_save_timer.setInterval(30000)  # 30 seconds
        self._auto_save_timer.timeout.connect(self._auto_save)
        self._auto_save_enabled = True
        self._build_ui()
        self._auto_save_timer.start()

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

    def track_message(self, role: str, content: str) -> None:
        """Track a message for auto-save."""
        self._messages.append({"role": role, "content": content})

    def clear_messages(self) -> None:
        """Clear tracked messages (e.g., on new session)."""
        self._messages.clear()

    def _auto_save(self) -> None:
        """Auto-save current conversation to session manager."""
        if not self._auto_save_enabled or not self._messages:
            return
        try:
            session_manager = None
            parent = self.parent()
            while parent:
                if hasattr(parent, "chat_session_manager"):
                    session_manager = parent.chat_session_manager
                    break
                parent = parent.parent()
            if session_manager:
                session_manager.save_session("autosave", self._messages)
        except Exception as exc:
            pass  # Silent fail — don't disrupt user
