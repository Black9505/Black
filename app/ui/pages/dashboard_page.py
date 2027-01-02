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
        self.refresh_button = QPushButton(self.language_manager.get("dashboard.refresh", "REFRESH"))
        self.refresh_button.setObjectName("Action")
        header_layout.addWidget(self.refresh_button)
        self._main_layout.addLayout(header_layout)

        # System cards grid
        grid = QGridLayout()
        grid.setSpacing(14)

        self.card_labels = {}
        card_titles = ["LOCAL AI", "GPU", "MEMORY", "PYTHON", "WORKSPACE", "MODE"]
        card_details = {
            "LOCAL AI": self.language_manager.get("LOCAL AI", ["LOCAL AI", "Checking..."])[1],
            "GPU": self.language_manager.get("GPU", ["GPU", "Checking..."])[1],
            "MEMORY": self.language_manager.get("MEMORY", ["MEMORY", "Checking..."])[1],
            "PYTHON": self.language_manager.get("PYTHON", ["PYTHON", "PYTHON"])[1],
            "WORKSPACE": str(self.app_root),
            "MODE": self.language_manager.get("MODE", ["MODE", "LOCAL / OFFLINE READY"])[1],
        }

        for i, title in enumerate(card_titles):
            card_title = self.language_manager.get(title, [title, ""])[0]
            card_widget = _make_card(card_title, card_details[title])
            labels = card_widget.findChildren(QLabel)
            self.card_labels[title] = labels[1]
            grid.addWidget(card_widget, i // 3, i % 3)

        self._main_layout.addLayout(grid)
        self._main_layout.addSpacing(12)

        # Development status card
        status_card = _make_card(
            self.language_manager.get("DEVELOPMENT STATUS", ["DEVELOPMENT STATUS", ""])[0],
            self.language_manager.get("DEVELOPMENT STATUS", ["", "Core AI, project, sandbox and build workflows are implemented."])[1],
        )
        status_labels = status_card.findChildren(QLabel)
        self.status_card_labels = status_labels
        self._main_layout.addWidget(status_card)

        # Next milestone card
        milestone_card = _make_card(
            self.language_manager.get("NEXT MILESTONE", ["NEXT MILESTONE", ""])[0],
            self.language_manager.get("NEXT MILESTONE", ["", "Run diagnostics and validate the complete Windows desktop workflow."])[1],
        )
        milestone_labels = milestone_card.findChildren(QLabel)
        self.milestone_card_labels = milestone_labels
        self._main_layout.addWidget(milestone_card)

        self._main_layout.addStretch()

        # Project Status Indicator
        self._build_status_indicator()

        # Recent Projects section
        self._build_recent_projects()

    def _build_recent_projects(self):
        """Build the Recent Projects section with a list of recently accessed projects."""
        section_frame = QFrame()
        section_layout = QVBoxLayout(section_frame)
        section_layout.setContentsMargins(0, 0, 0, 0)
        section_layout.setSpacing(8)

        title = QLabel(self.language_manager.get("dashboard.recent_projects", "RECENT PROJECTS"))
        title.setStyleSheet("font-size: 11pt; font-weight: 700; color: #8B5CF6;")
        section_layout.addWidget(title)

        self.recent_list = QListWidget()
        self.recent_list.setObjectName("Panel")
        self.recent_list.setMaximumHeight(180)
        section_layout.addWidget(self.recent_list)

        # Bottom action bar
        bottom_layout = QHBoxLayout()
        bottom_layout.setSpacing(8)

        self.open_recent_btn = QPushButton(self.language_manager.get("dashboard.open_selected", "OPEN SELECTED"))
        self.open_recent_btn.setObjectName("Action")
        self.open_recent_btn.setEnabled(False)
        self.open_recent_btn.setMinimumHeight(32)
        bottom_layout.addWidget(self.open_recent_btn)

        self.add_recent_btn = QPushButton(self.language_manager.get("dashboard.add_project", "ADD PROJECT"))
        self.add_recent_btn.setObjectName("Action")
        self.add_recent_btn.setMinimumHeight(32)
        bottom_layout.addWidget(self.add_recent_btn)

        self.clear_recent_btn = QPushButton(self.language_manager.get("dashboard.clear", "CLEAR"))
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

    def _build_status_indicator(self):
        """Build the Project Status Indicator section."""
        from PySide6.QtWidgets import QProgressBar

        section_frame = QFrame()
        section_layout = QVBoxLayout(section_frame)
        section_layout.setContentsMargins(0, 0, 0, 0)
        section_layout.setSpacing(8)

        title = QLabel(self.language_manager.get("dashboard.project_status", "PROJECT STATUS"))
        title.setStyleSheet("font-size: 11pt; font-weight: 700; color: #8B5CF6;")
        section_layout.addWidget(title)

        # Test status
        test_layout = QHBoxLayout()
        test_label = QLabel(self.language_manager.get("dashboard.tests", "TESTS:"))
        test_label.setStyleSheet("font-weight: 600;")
        test_layout.addWidget(test_label)

        self.test_status_label = QLabel(f"● {self.language_manager.get('dashboard.not_run', 'NOT RUN')}")
        self.test_status_label.setObjectName("Muted")
        test_layout.addWidget(self.test_status_label)
        test_layout.addStretch()
        section_layout.addLayout(test_layout)

        # Coverage progress bar
        coverage_layout = QHBoxLayout()
        coverage_label = QLabel(self.language_manager.get("dashboard.coverage", "COVERAGE:"))
        coverage_label.setStyleSheet("font-weight: 600;")
        coverage_layout.addWidget(coverage_label)

        self.coverage_bar = QProgressBar()
        self.coverage_bar.setFixedWidth(150)
        self.coverage_bar.setTextVisible(True)
        self.coverage_bar.setRange(0, 100)
        self.coverage_bar.setValue(0)
        coverage_layout.addWidget(self.coverage_bar)
        coverage_layout.addStretch()
        section_layout.addLayout(coverage_layout)

        # Build status
        build_layout = QHBoxLayout()
        build_label = QLabel(self.language_manager.get("dashboard.build", "BUILD:"))
        build_label.setStyleSheet("font-weight: 600;")
        build_layout.addWidget(build_label)

        self.build_status_label = QLabel(f"● {self.language_manager.get('dashboard.not_built', 'NOT BUILT')}")
        self.build_status_label.setObjectName("Muted")
        build_layout.addWidget(self.build_status_label)
        build_layout.addStretch()
        section_layout.addLayout(build_layout)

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

    def update_test_status(self, passed: bool, total: int, failed: int = 0):
        """Update the test status indicator."""
        if failed > 0:
            self.test_status_label.setText(f"● {self.language_manager.get('dashboard.failed', 'FAILED')} ({failed}/{total})")
            self.test_status_label.setStyleSheet("color: #EF4444; font-weight: 700;")
        elif isinstance(passed, bool) and passed and failed == 0:
            self.test_status_label.setText(f"● {self.language_manager.get('dashboard.all_passed', 'ALL PASSED')} ({total})")
            self.test_status_label.setStyleSheet("color: #10B981; font-weight: 700;")
        elif isinstance(passed, int) and passed < total:
            self.test_status_label.setText(f"● {self.language_manager.get('dashboard.in_progress', 'IN PROGRESS')} ({passed}/{total})")
            self.test_status_label.setStyleSheet("color: #F59E0B; font-weight: 700;")
        elif isinstance(passed, int) and passed >= total:
            self.test_status_label.setText(f"● {self.language_manager.get('dashboard.all_passed', 'ALL PASSED')} ({total})")
            self.test_status_label.setStyleSheet("color: #10B981; font-weight: 700;")

    def update_coverage(self, percentage: int):
        """Update the coverage progress bar."""
        self.coverage_bar.setValue(max(0, min(100, percentage)))
        if percentage >= 80:
            self.coverage_bar.setStyleSheet(
                "QProgressBar { background: #2A2A2A; border-radius: 4px; text-align: center; font-size: 9pt; }"
                "QProgressBar::chunk { background: #10B981; border-radius: 3px; }"
            )
        elif percentage >= 50:
            self.coverage_bar.setStyleSheet(
                "QProgressBar { background: #2A2A2A; border-radius: 4px; text-align: center; font-size: 9pt; }"
                "QProgressBar::chunk { background: #F59E0B; border-radius: 3px; }"
            )
        else:
            self.coverage_bar.setStyleSheet(
                "QProgressBar { background: #2A2A2A; border-radius: 4px; text-align: center; font-size: 9pt; }"
                "QProgressBar::chunk { background: #EF4444; border-radius: 3px; }"
            )

    def update_build_status(self, success: bool):
        """Update the build status indicator."""
        if success:
            self.build_status_label.setText("● BUILT OK")
            self.build_status_label.setStyleSheet("color: #10B981; font-weight: 700;")
        else:
            self.build_status_label.setText("● BUILD FAILED")
            self.build_status_label.setStyleSheet("color: #EF4444; font-weight: 700;")


# Backward compatibility aliases (deprecated)
_DashboardPageSignals = None
