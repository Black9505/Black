"""Dashboard page widget."""

from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


def _make_card(title, description):
    """Create a styled card widget with title and description labels."""
    frame = QWidget()
    box = QVBoxLayout(frame)
    box.setContentsMargins(18, 16, 18, 16)
    box.setSpacing(6)

    name = QLabel(title)
    name.setStyleSheet("font-size: 13pt; font-weight: 700;")
    detail = QLabel(description)
    detail.setObjectName("Muted")
    detail.setWordWrap(True)

    box.addWidget(name)
    box.addWidget(detail)
    return frame


class DashboardPage(QWidget):
    """Dashboard page — system overview cards."""

    def __init__(self, parent=None, language_manager=None, app_root=None):
        super().__init__(parent)
        self.language_manager = language_manager
        self.app_root = app_root
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # Header with refresh button
        header_layout = QHBoxLayout()
        header_layout.addStretch()
        self.refresh_button = QPushButton("REFRESH")
        self.refresh_button.setObjectName("Action")
        header_layout.addWidget(self.refresh_button)
        layout.addLayout(header_layout)

        # System cards grid
        grid = QGridLayout()
        grid.setSpacing(14)

        self.card_labels = {}
        card_titles = ["LOCAL AI", "GPU", "MEMORY", "PYTHON", "WORKSPACE", "MODE"]
        card_details = {
            "LOCAL AI": "Checking...",
            "GPU": "Checking...",
            "MEMORY": "Checking...",
            "PYTHON": "Checking...",
            "WORKSPACE": str(self.app_root),
            "MODE": "LOCAL / OFFLINE READY",
        }

        for i, title in enumerate(card_titles):
            card_widget = _make_card(title, card_details[title])
            labels = card_widget.findChildren(QLabel)
            self.card_labels[title] = labels[1]
            grid.addWidget(card_widget, i // 3, i % 3)

        layout.addLayout(grid)
        layout.addSpacing(12)

        # Development status card
        status_card = _make_card(
            "DEVELOPMENT STATUS",
            self.language_manager.get(
                "page.development_status",
                "Core AI, project, sandbox and build workflows are implemented.",
            ),
        )
        status_labels = status_card.findChildren(QLabel)
        self.status_card_labels = status_labels
        layout.addWidget(status_card)

        # Next milestone card
        milestone_card = _make_card(
            "NEXT MILESTONE",
            self.language_manager.get(
                "page.next_milestone",
                "Run diagnostics and validate the complete Windows desktop workflow.",
            ),
        )
        milestone_labels = milestone_card.findChildren(QLabel)
        self.milestone_card_labels = milestone_labels
        layout.addWidget(milestone_card)

        layout.addStretch()
