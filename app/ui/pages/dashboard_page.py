"""Dashboard page widget."""

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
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

    # Qt signals
    recent_project_opened = Signal(str)
    recent_project_added = Signal(str)
    recent_projects_cleared = Signal()

    def __init__(self, parent=None, language_manager=None, app_root=None):
        super().__init__(parent)
        self.language_manager = language_manager
        self.app_root = app_root
        self._build_ui()

    def _build_ui(self):
        self._main_layout = QVBoxLayout(self)
        self._main_layout.setContentsMargins(0, 0, 0, 0)
        self._main_layout.setSpacing(12)

        # Header with refresh button
        header_layout = QHBoxLayout()
        header_layout.addStretch()
        self.refresh_button = QPushButton("REFRESH")
        self.refresh_button.setObjectName("Action")
        header_layout.addWidget(self.refresh_button)
        self._main_layout.addLayout(header_layout)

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

        self._main_layout.addLayout(grid)
        self._main_layout.addSpacing(12)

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
        self._main_layout.addWidget(status_card)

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
        self._main_layout.addWidget(milestone_card)

        self._main_layout.addStretch()

        # Recent Projects section
        self._build_recent_projects()

    def _build_recent_projects(self):
        """Build the Recent Projects section with a list of recently accessed projects."""
        section_frame = QFrame()
        section_layout = QVBoxLayout(section_frame)
        section_layout.setContentsMargins(0, 0, 0, 0)
        section_layout.setSpacing(8)

        title = QLabel("RECENT PROJECTS")
        title.setStyleSheet("font-size: 11pt; font-weight: 700; color: #8B5CF6;")
        section_layout.addWidget(title)

        self.recent_list = QListWidget()
        self.recent_list.setObjectName("Panel")
        self.recent_list.setMaximumHeight(180)
        section_layout.addWidget(self.recent_list)

        # Bottom action bar
        bottom_layout = QHBoxLayout()
        bottom_layout.setSpacing(8)

        self.open_recent_btn = QPushButton("OPEN SELECTED")
        self.open_recent_btn.setObjectName("Action")
        self.open_recent_btn.setEnabled(False)
        self.open_recent_btn.setMinimumHeight(32)
        bottom_layout.addWidget(self.open_recent_btn)

        self.add_recent_btn = QPushButton("ADD PROJECT")
        self.add_recent_btn.setObjectName("Action")
        self.add_recent_btn.setMinimumHeight(32)
        bottom_layout.addWidget(self.add_recent_btn)

        self.clear_recent_btn = QPushButton("CLEAR")
        self.clear_recent_btn.setObjectName("Secondary")
        self.clear_recent_btn.setMinimumHeight(32)
        bottom_layout.addWidget(self.clear_recent_btn)

        bottom_layout.addStretch()
        section_layout.addLayout(bottom_layout)

        # Connect signals
        self.recent_list.currentItemChanged.connect(self._on_recent_selection_changed)
        self.open_recent_btn.clicked.connect(self._open_selected_recent)
        self.add_recent_btn.clicked.connect(self._add_recent_project)
        self.clear_recent_btn.clicked.connect(self._clear_recent_projects)

        self._main_layout.addWidget(section_frame)

    def _on_recent_selection_changed(self, current, previous):
        """Enable/disable open button based on selection."""
        self.open_recent_btn.setEnabled(current is not None)

    def _open_selected_recent(self):
        """Open the selected recent project."""
        item = self.recent_list.currentItem()
        if item:
            project_path = item.data(Qt.UserRole)
            self.recent_project_opened.emit(project_path)

    def _add_recent_project(self):
        """Add a new project to recent list."""
        from PySide6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getExistingDirectory(
            self, self.language_manager.get("dialog.select_project", "Select Project Folder")
        )
        if path:
            self.recent_project_added.emit(path)

    def _clear_recent_projects(self):
        """Clear all recent projects."""
        self.recent_list.clear()
        self.open_recent_btn.setEnabled(False)
        self.recent_projects_cleared.emit()

    def add_recent_project(self, path):
        """Add a project to the recent list (called from main window)."""
        from datetime import datetime

        # Check if already exists, remove it first to move to top
        for i in range(self.recent_list.count()):
            if self.recent_list.item(i).data(Qt.UserRole) == path:
                self.recent_list.takeItem(i)
                break

        # Add to top with timestamp
        item = QListWidgetItem(f"📁 {path}")
        item.setData(Qt.UserRole, path)
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        item.setStatusTip(timestamp)  # Store timestamp
        self.recent_list.insertItem(0, item)

        # Limit to 10 projects
        while self.recent_list.count() > 10:
            self.recent_list.takeItem(self.recent_list.count() - 1)

    def get_recent_projects(self):
        """Return list of (path, timestamp) tuples."""
        projects = []
        for i in range(self.recent_list.count()):
            item = self.recent_list.item(i)
            path = item.data(Qt.UserRole)
            timestamp = item.statusTip()
            projects.append((path, timestamp))
        return projects

    def clear_recent_projects(self):
        """Clear all recent projects."""
        self.recent_list.clear()
        self.open_recent_btn.setEnabled(False)


# Backward compatibility aliases (deprecated)
_DashboardPageSignals = None
