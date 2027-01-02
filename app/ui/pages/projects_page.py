"""Projects page widget."""

import logging
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

logger = logging.getLogger(__name__)


class ProjectsPage(QWidget):
    """Projects page — project creation, listing, and management."""

    def __init__(self, parent=None, language_manager=None, project_service=None, app_root=None):
        super().__init__(parent)
        self.language_manager = language_manager
        self.project_service = project_service
        self.app_root = app_root
        self.staged_project_files = {}
        self._project_tags_cache = {}
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # Intro
        self.projects_intro = QLabel(
            self.language_manager.get(
                "projects.intro", "Create projects, add source files and validate Python syntax."
            )
        )
        self.projects_intro.setObjectName("Muted")
        layout.addWidget(self.projects_intro)

        # Project name
        self.project_name_label = QLabel(self.language_manager.get("projects.name", "PROJECT NAME"))
        layout.addWidget(self.project_name_label)
        self.project_name_input = QLineEdit()
        self.project_name_input.setPlaceholderText("Example: MY_NEW_APP")
        layout.addWidget(self.project_name_input)

        # File name
        self.project_filename_label = QLabel(self.language_manager.get("projects.filename", "FILE NAME"))
        layout.addWidget(self.project_filename_label)
        self.project_file_input = QLineEdit("main.py")
        self.project_file_input.setPlaceholderText("main.py")
        layout.addWidget(self.project_file_input)

        # File content
        self.project_content_label = QLabel(self.language_manager.get("projects.content", "FILE CONTENT"))
        layout.addWidget(self.project_content_label)
        self.project_file_content = QTextEdit()
        self.project_file_content.setPlaceholderText(
            self.language_manager.get(
                "projects.content_placeholder", "Write or paste the source code for this file..."
            )
        )
        self.project_file_content.setMinimumHeight(150)
        layout.addWidget(self.project_file_content)

        # Staged files row
        staged_row = QHBoxLayout()
        self.staged_files_label = QLabel(self.language_manager.get("projects.files_to_create", "FILES TO CREATE"))
        staged_row.addWidget(self.staged_files_label)
        staged_row.addStretch()

        self.add_project_file_button = QPushButton(self.language_manager.get("projects.add_file", "ADD FILE"))
        self.add_project_file_button.setObjectName("Action")
        staged_row.addWidget(self.add_project_file_button)
        layout.addLayout(staged_row)

        self.staged_files_list = QListWidget()
        self.staged_files_list.setMaximumHeight(100)
        layout.addWidget(self.staged_files_list)

        # Create button
        self.create_project_button = QPushButton(self.language_manager.get("projects.create", "CREATE PROJECT"))
        self.create_project_button.setObjectName("Action")
        layout.addWidget(self.create_project_button)

        # Existing projects
        self.existing_projects_label = QLabel(self.language_manager.get("projects.existing", "EXISTING PROJECTS"))
        layout.addWidget(self.existing_projects_label)

        projects_row = QHBoxLayout()
        self.projects_list = QListWidget()
        self.projects_list.setMinimumHeight(180)
        self.projects_list.setMinimumWidth(250)
        projects_row.addWidget(self.projects_list, 1)

        self.project_details = QTextEdit()
        self.project_details.setMinimumHeight(180)
        self.project_details.setReadOnly(True)
        self.project_details.setPlaceholderText(
            self.language_manager.get("projects.select_project", "Select a project to inspect its files.")
        )
        projects_row.addWidget(self.project_details, 2)
        layout.addLayout(projects_row, 1)

        # Search row
        search_row = QHBoxLayout()
        self.project_search_input = QLineEdit()
        placeholder = self.language_manager.get("projects.search_placeholder", "ПОИСК ПРОЕКТОВ…")
        self.project_search_input.setPlaceholderText(placeholder)
        search_row.addWidget(QLabel(self.language_manager.get("projects.search", "ПОИСК:")))
        search_row.addWidget(self.project_search_input, 1)
        layout.addLayout(search_row)

        # Filter row
        filter_row = QHBoxLayout()
        self.project_tag_filter = QComboBox()
        self.project_tag_filter.addItem(self.language_manager.get("projects.all_tags", "ВСЕ ТЕГИ"))
        filter_row.addWidget(QLabel(self.language_manager.get("projects.tag", "ТЕГ:")))
        filter_row.addWidget(self.project_tag_filter, 1)

        self.project_has_tests_filter = QCheckBox(self.language_manager.get("projects.has_tests", "ЕСТЬ ТЕСТЫ"))
        filter_row.addWidget(self.project_has_tests_filter)
        filter_row.addStretch()
        layout.addLayout(filter_row)

        # Action buttons
        actions = QHBoxLayout()
        self.projects_refresh_button = QPushButton(self.language_manager.get("projects.refresh", "REFRESH"))
        self.projects_validate_button = QPushButton(self.language_manager.get("projects.validate", "VALIDATE SELECTED"))
        self.projects_validate_button.setObjectName("Action")
        self.projects_quality_button = QPushButton(self.language_manager.get("projects.quality", "CODE QUALITY CHECK"))
        self.projects_quality_button.setObjectName("Action")
        self.run_tests_button = QPushButton(self.language_manager.get("projects.run_tests", "RUN TESTS"))
        self.run_tests_button.setObjectName("Action")
        self.prepare_repair_button = QPushButton(self.language_manager.get("projects.prepare_repair", "PREPARE REPAIR"))
        self.prepare_repair_button.setObjectName("Action")
        self.cancel_repair_button = QPushButton(self.language_manager.get("projects.cancel_patch", "CANCEL PATCH"))
        self.cancel_repair_button.setObjectName("Action")
        self.cancel_repair_button.setEnabled(False)
        self.apply_repair_button = QPushButton(self.language_manager.get("projects.apply_patch", "APPLY PATCH"))
        self.apply_repair_button.setObjectName("Action")
        self.apply_repair_button.setEnabled(False)

        # Git actions
        self.git_commit_button = QPushButton(self.language_manager.get("projects.git_commit", "GIT COMMIT"))
        self.git_commit_button.setObjectName("Action")
        self.git_commit_button.setEnabled(False)
        self.git_status_button = QPushButton(self.language_manager.get("projects.git_status", "GIT STATUS"))
        self.git_status_button.setObjectName("Action")
        self.git_status_button.setEnabled(False)
        self.git_log_button = QPushButton(self.language_manager.get("projects.git_log", "GIT LOG"))
        self.git_log_button.setObjectName("Action")
        self.git_log_button.setEnabled(False)
        self.git_diff_button = QPushButton(self.language_manager.get("projects.git_diff", "GIT DIFF"))
        self.git_diff_button.setObjectName("Action")
        self.git_diff_button.setEnabled(False)
        self.git_rollback_button = QPushButton(self.language_manager.get("projects.git_rollback", "GIT ROLLBACK"))
        self.git_rollback_button.setObjectName("Action")
        self.git_rollback_button.setEnabled(False)

        # Coverage & Quality
        self.coverage_button = QPushButton("COVERAGE ANALYSIS")
        self.coverage_button.setObjectName("Action")
        self.coverage_button.setEnabled(False)
        self.quality_report_button = QPushButton("QUALITY REPORT")
        self.quality_report_button.setObjectName("Action")
        self.quality_report_button.setEnabled(False)

        actions.addWidget(self.projects_refresh_button)
        actions.addWidget(self.projects_validate_button)
        actions.addWidget(self.projects_quality_button)
        actions.addWidget(self.run_tests_button)
        actions.addWidget(self.prepare_repair_button)
        actions.addWidget(self.cancel_repair_button)
        actions.addWidget(self.apply_repair_button)
        actions.addWidget(self.git_commit_button)
        actions.addWidget(self.git_status_button)
        actions.addWidget(self.git_log_button)
        actions.addWidget(self.git_diff_button)
        actions.addWidget(self.git_rollback_button)
        actions.addWidget(self.coverage_button)
        actions.addWidget(self.quality_report_button)
        layout.addLayout(actions)

        # Status
        self.projects_status = QLabel("Ready.")
        self.projects_status.setObjectName("Muted")
        layout.addWidget(self.projects_status)

    # ------------------------------------------------------------------
    # Public API for MainWindow to connect signals
    # ------------------------------------------------------------------

    def get_staged_files(self):
        return self.staged_project_files

    def clear_staged_files(self):
        self.staged_project_files.clear()
        self.staged_files_list.clear()

    def refresh_projects_list(self):
        """Clear and refresh the projects list (called by MainWindow)."""
        pass

    def get_selected_project_name(self):
        selected = self.projects_list.selectedItems()
        if not selected:
            return None
        return selected[0].text()
