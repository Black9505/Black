import sys
from pathlib import Path, PurePosixPath
from app.core._path_utils import _is_link
import html
import logging
from PySide6.QtCore import Qt, QUrl, Signal, QThread
from PySide6.QtGui import QFont, QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QStackedWidget, QTextEdit, QLineEdit,
    QFrame, QGridLayout, QTabWidget, QListWidget, QMessageBox
, QComboBox, QCheckBox, QFileDialog, QDialog, QScrollArea, QSizePolicy)

if getattr(sys, "frozen", False):
    APP_ROOT = Path(sys.executable).resolve().parent
else:
    APP_ROOT = Path(__file__).resolve().parent.parent

try:
    from app.worker.ollama import OllamaWorker, OllamaHealthWorker
    from app.worker.team import TeamWorker
    from app.worker.export import ProjectExportWorker
    from app.worker.test_runner import TestRunnerWorker
    from app.worker.exe_builder import EXEBuilderWorker
    from app.worker.repair import RepairPrepareWorker, RepairApplyWorker
    from app.core.language_manager import LanguageManager
    from app.core.ollama_config import (
        get_api_url,
        get_model,
        get_tags_url,
        load_config,
    )
    from app.ui.__init__ import __version__
    from app.ui.style import STYLE, LIGHT_STYLE
except ImportError:
    _ui_dir = Path(__file__).resolve().parent
    if str(_ui_dir) not in sys.path:
        sys.path.insert(0, str(_ui_dir))
    from worker.ollama import OllamaWorker, OllamaHealthWorker
    from worker.team import TeamWorker
    from worker.export import ProjectExportWorker
    from worker.test_runner import TestRunnerWorker
    from worker.exe_builder import EXEBuilderWorker
    from worker.repair import RepairPrepareWorker, RepairApplyWorker
    from core.language_manager import LanguageManager
    from core.ollama_config import (
        get_api_url,
        get_model,
        get_tags_url,
        load_config,
    )
    __version__ = "0.1.0"
    from style import STYLE

logger = logging.getLogger(__name__)


class DiagnosticWorker(QThread):
    """Runs diagnostics off the main thread."""
    completed = Signal(dict)

    def run(self):
        try:
            from core.diagnostics import collect_all
            data = collect_all()
        except Exception as error:
            data = {"error": str(error)}
        self.completed.emit(data)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.language_manager = LanguageManager()
        self.setWindowTitle(f"BLACK AI DEV TEAM v{__version__}")
        self.resize(1450, 900)
        self.setMinimumSize(1100, 700)

        root = QWidget()
        self.setCentralWidget(root)
        main = QHBoxLayout(root)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFixedWidth(235)
        side = QVBoxLayout(self.sidebar)
        side.setContentsMargins(16, 25, 16, 18)
        side.setSpacing(8)

        logo = QLabel("BLACK AI")
        logo.setObjectName("Logo")
        side.addWidget(logo)

        self.subtitle = QLabel(self.language_manager.get("app.subtitle"))
        self.subtitle.setObjectName("Subtitle")
        side.addWidget(self.subtitle)
        side.addSpacing(28)

        self.stack = QStackedWidget()
        self.pages = {}
        self.page_labels = {}
        self.nav_buttons = []
        self.exe_build_worker = None
        self.exe_build_button = None
        self.build_output_path = None
        self.repair_manager = None
        self.repair_worker = None
        self.repair_project_name = None
        self.repair_blocked_projects = set()
        self.team_status = None
        self.team_test_project = None
        self.team_outputs = {}
        self.settings_status = None
        self.ollama_worker = None
        self.ollama_label = QLabel("● Checking Ollama...")
        self.ollama_label.setObjectName("Muted")
        self.ollama_detail = None
        self.dashboard_worker = None

        # Navigation buttons
        from PySide6.QtWidgets import QPushButton
        from PySide6.QtCore import Qt

        nav_items = [
            ("Dashboard", "Dashboard"),
            ("AI Chat", "AI Chat"),
            ("AI Team", "AI Team"),
            ("Code Studio", "Code Studio"),
            ("Projects", "Projects"),
            ("UI Designer", "UI Designer"),
            ("Image Lab", "Image Lab"),
            ("3D Lab", "3D Lab"),
            ("Build Center", "Build Center"),
            ("File Manager", "File Manager"),
            ("Diagnostics", "Diagnostics"),
            ("Settings", "Settings"),
            ("Changelog", "Changelog"),
            ("Logs", "Logs"),
        ]

        for name, page_name in nav_items:
            btn = QPushButton(name)
            btn.setObjectName("Nav")
            btn.setCheckable(True)
            btn.clicked.connect(
                lambda checked, name=page_name: self.open_page(name)
            )
            side.addWidget(btn)
            self.nav_buttons.append((page_name, btn))

        side.addStretch()

        # Bottom label
        bottom_label = QLabel("DEVELOPMENT TEAM")
        bottom_label.setObjectName("Muted")
        bottom_label.setAlignment(Qt.AlignCenter)
        side.addWidget(bottom_label)
        self.dashboard_worker = None

        # Add sidebar and stack to main layout
        main.addWidget(self.sidebar)
        main.addWidget(self.stack, 1)

        # Chat session manager
        self.chat_session_manager = None
        self._init_chat_session_manager()
        self.create_pages()
        self.retranslate_ui()
        self.open_page("Dashboard")
        self.check_ollama()

    def _init_chat_session_manager(self):
        """Initialize the chat session manager."""
        try:
            from app.core.chat_session_manager import ChatSessionManager
            data_dir = APP_ROOT / "data"
            self.chat_session_manager = ChatSessionManager(data_dir)
        except Exception:
            self.chat_session_manager = None

    def make_page(self, title, description):
        page = QWidget()
        outer_layout = QVBoxLayout(page)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        # Set page to expand to fill available space
        page.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        scroll = QScrollArea(page)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        content = QWidget()
        content.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(30, 26, 30, 25)
        layout.setSpacing(18)

        heading = QLabel(title)
        heading.setObjectName("PageTitle")
        layout.addWidget(heading)

        info = QLabel(description)
        info.setObjectName("Muted")
        layout.addWidget(info)
        self.page_labels[title] = (heading, info)

        scroll.setWidget(content)
        outer_layout.addWidget(scroll)

        self.pages[title] = page
        self.stack.addWidget(page)
        return layout

    def card(self, title, description):
        frame = QFrame()
        frame.setObjectName("Card")
        box = QVBoxLayout(frame)
        box.setContentsMargins(18, 16, 18, 16)

        name = QLabel(title)
        name.setStyleSheet("font-size: 13pt; font-weight: 700;")
        detail = QLabel(description)
        detail.setObjectName("Muted")
        detail.setWordWrap(True)

        box.addWidget(name)
        box.addWidget(detail)
        return frame

    def create_pages(self):
        layout = self.make_page(
            "Dashboard",
            "Локальная AI-среда разработки | Windows workstation"
        )

        # Header with refresh button
        header_layout = QHBoxLayout()
        header_layout.addStretch()
        self.dashboard_refresh_button = QPushButton("REFRESH")
        self.dashboard_refresh_button.setObjectName("Action")
        self.dashboard_refresh_button.clicked.connect(self.run_dashboard_diagnostics)
        header_layout.addWidget(self.dashboard_refresh_button)
        layout.addLayout(header_layout)

        grid = QGridLayout()
        grid.setSpacing(14)

        # Placeholder cards — will be filled by diagnostics
        self.dashboard_card_labels = {}
        card_titles = ["LOCAL AI", "GPU", "MEMORY", "PYTHON", "WORKSPACE", "MODE"]
        card_details = {
            "LOCAL AI": "Checking...",
            "GPU": "Checking...",
            "MEMORY": "Checking...",
            "PYTHON": "Checking...",
            "WORKSPACE": str(APP_ROOT),
            "MODE": "LOCAL / OFFLINE READY",
        }

        for i, title in enumerate(card_titles):
            card_widget = self.card(title, card_details[title])
            labels = card_widget.findChildren(QLabel)
            self.dashboard_card_labels[title] = labels[1]
            grid.addWidget(card_widget, i // 3, i % 3)

        layout.addLayout(grid)
        layout.addSpacing(12)

        # Store status/milestone card labels for retranslation
        self._status_card_labels = None
        self._milestone_card_labels = None

        status_card = self.card(
            "DEVELOPMENT STATUS",
            self.language_manager.get("page.development_status", "Core AI, project, sandbox and build workflows are implemented.")
        )
        status_labels = status_card.findChildren(QLabel)
        self._status_card_labels = status_labels
        layout.addWidget(status_card)

        milestone_card = self.card(
            "NEXT MILESTONE",
            self.language_manager.get("page.next_milestone", "Run diagnostics and validate the complete Windows desktop workflow.")
        )
        milestone_labels = milestone_card.findChildren(QLabel)
        self._milestone_card_labels = milestone_labels
        layout.addWidget(milestone_card)
        layout.addStretch()

        chat = self.make_page(
            "AI Chat",
            "Рабочее пространство общения с локальными моделями"
        )
        
        # Session management section
        session_layout = QVBoxLayout()
        session_label = QLabel(self.language_manager.get("chat.sessions", "CHAT SESSIONS"))
        session_label.setObjectName("Muted")
        session_layout.addWidget(session_label)
        
        self.chat_sessions_list = QListWidget()
        self.chat_sessions_list.setMinimumHeight(100)
        self.chat_sessions_list.itemSelectionChanged.connect(self.on_session_selected)
        session_layout.addWidget(self.chat_sessions_list)
        
        session_buttons = QHBoxLayout()
        self.chat_save_session_button = QPushButton(self.language_manager.get("chat.save_session", "SAVE SESSION"))
        self.chat_save_session_button.setObjectName("Action")
        self.chat_save_session_button.clicked.connect(self.save_chat_session)
        session_buttons.addWidget(self.chat_save_session_button)
        
        self.chat_load_session_button = QPushButton(self.language_manager.get("chat.load_session", "LOAD SESSION"))
        self.chat_load_session_button.setObjectName("Action")
        self.chat_load_session_button.clicked.connect(self.load_selected_session)
        session_buttons.addWidget(self.chat_load_session_button)
        
        self.chat_delete_session_button = QPushButton(self.language_manager.get("chat.delete_session", "DELETE SESSION"))
        self.chat_delete_session_button.setObjectName("Action")
        self.chat_delete_session_button.clicked.connect(self.delete_selected_session)
        session_buttons.addWidget(self.chat_delete_session_button)
        
        session_layout.addLayout(session_buttons)
        chat.addLayout(session_layout)
        
        self.chat_history = QTextEdit()
        self.chat_history.setReadOnly(True)
        chat.addWidget(self.chat_history, 1)

        row = QHBoxLayout()
        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText(
            self.language_manager.get("chat.input_placeholder")
        )
        self.chat_input.returnPressed.connect(self.send_message)
        self.chat_send = QPushButton(self.language_manager.get("chat.send"))
        self.chat_send.setObjectName("Action")
        self.chat_send.clicked.connect(self.send_message)
        row.addWidget(self.chat_input, 1)
        row.addWidget(self.chat_send)
        chat.addLayout(row)

        note = QLabel(
            self.language_manager.get("chat.note")
        )
        note.setObjectName("Muted")
        chat.addWidget(note)
        self.chat_note = note

        descriptions = {
            "AI Team": "Управление ролями и задачами AI-агентов.",
            "Code Studio": "Редактор исходного кода и инструменты разработки.",
            "Projects": "Создание и управление проектами.",
            "UI Designer": "Проектирование интерфейсов приложений.",
            "Image Lab": "Рабочее пространство генерации изображений.",
            "3D Lab": "Инструменты 3D-моделирования.",
            "Build Center": "Сборка Windows EXE и установщиков.",
            "File Manager": "Файлы, папки и рабочие пространства.",
            "Diagnostics": "Проверка Python, Ollama, GPU и окружения.",
            "Settings": "Настройки приложения и локальных моделей.",
            "Changelog": "История изменений и обновлений.",
            "Logs": "Журнал событий и работы агентов.",
        }

        self.module_placeholder_labels = []

        for name, description in descriptions.items():
            page_layout = self.make_page(name, description)

            if name == "AI Team":
                from .pages.team_page import TeamPage
                team_widget = QWidget()
                page_layout.addWidget(team_widget, 1)
                team_page = TeamPage(parent=team_widget, language_manager=self.language_manager)
                continue

            if name == "Build Center":
                from .pages.build_page import BuildPage
                build_widget = QWidget()
                page_layout.addWidget(build_widget, 1)
                build_page = BuildPage(parent=build_widget, language_manager=self.language_manager, app_root=APP_ROOT)
                continue

            if name == "Projects":
                self.create_projects_page(page_layout)
                continue

            if name == "Settings":
                from .pages.settings_page import SettingsPage
                settings_widget = QWidget()
                page_layout.addWidget(settings_widget, 1)
                settings_page = SettingsPage(
                    parent=settings_widget,
                    language_manager=self.language_manager,
                    workspace_root=str(APP_ROOT),
                    apply_stylesheet=self.apply_theme,
                )
                continue

            if name == "Diagnostics":
                from .pages.diagnostics_page import DiagnosticsPage
                diag_widget = QWidget()
                page_layout.addWidget(diag_widget, 1)
                diag_page = DiagnosticsPage(parent=diag_widget, language_manager=self.language_manager)
                continue

            if name == "Changelog":
                from .pages.changelog_page import ChangelogPage
                changelog_widget = QWidget()
                page_layout.addWidget(changelog_widget, 1)
                changelog_page = ChangelogPage(
                    parent=changelog_widget,
                    language_manager=self.language_manager,
                    app_root=APP_ROOT,
                )
                continue

            if name == "Build Center":
                from .pages.build_page import BuildPage
                build_widget = QWidget()
                page_layout.addWidget(build_widget, 1)
                build_page = BuildPage(parent=build_widget, language_manager=self.language_manager, app_root=APP_ROOT)
                continue

            if name == "Projects":
                self.create_projects_page(page_layout)
                continue

            if name == "Settings":
                from .pages.settings_page import SettingsPage
                settings_widget = QWidget()
                page_layout.addWidget(settings_widget, 1)
                settings_page = SettingsPage(
                    parent=settings_widget,
                    language_manager=self.language_manager,
                    workspace_root=str(APP_ROOT),
                    apply_stylesheet=self.apply_theme,
                )
                continue

            if name == "Diagnostics":
                from .pages.diagnostics_page import DiagnosticsPage
                diag_widget = QWidget()
                page_layout.addWidget(diag_widget, 1)
                diag_page = DiagnosticsPage(parent=diag_widget, language_manager=self.language_manager)
                continue

            if name == "Changelog":
                from .pages.changelog_page import ChangelogPage
                changelog_widget = QWidget()
                page_layout.addWidget(changelog_widget, 1)
                changelog_page = ChangelogPage(
                    parent=changelog_widget,
                    language_manager=self.language_manager,
                    app_root=APP_ROOT,
                )
                continue

            module_card = self.card(
                name.upper(),
                self.language_manager.get("module.placeholder")
            )
            module_labels = module_card.findChildren(QLabel)
            self.module_placeholder_labels.append(
                (module_labels[0], module_labels[1], name)
            )
            page_layout.addWidget(module_card)
            page_layout.addStretch()



    def create_projects_page(self, layout):
        try:
            from .core.project_builder import ProjectBuilder
        except ImportError:
            from core.project_builder import ProjectBuilder

        self.projects_root = APP_ROOT / "projects"
        self.project_builder = ProjectBuilder(
            workspace_root=self.projects_root
        )
        self.staged_project_files = {}

        self.projects_intro = QLabel(
            self.language_manager.get("projects.intro", "Create projects, add source files and validate Python syntax.")
        )
        self.projects_intro.setObjectName("Muted")
        layout.addWidget(self.projects_intro)

        self.project_name_label = QLabel(self.language_manager.get("projects.name", "PROJECT NAME"))
        layout.addWidget(self.project_name_label)
        self.project_name_input = QLineEdit()
        self.project_name_input.setPlaceholderText("Example: MY_NEW_APP")
        layout.addWidget(self.project_name_input)

        self.project_filename_label = QLabel(self.language_manager.get("projects.filename", "FILE NAME"))
        layout.addWidget(self.project_filename_label)
        self.project_file_input = QLineEdit("main.py")
        self.project_file_input.setPlaceholderText("main.py")
        layout.addWidget(self.project_file_input)

        self.project_content_label = QLabel(self.language_manager.get("projects.content", "FILE CONTENT"))
        layout.addWidget(self.project_content_label)
        self.project_file_content = QTextEdit()
        self.project_file_content.setPlaceholderText(
            self.language_manager.get("projects.content_placeholder", "Write or paste the source code for this file...")
        )
        self.project_file_content.setMinimumHeight(150)
        layout.addWidget(self.project_file_content)

        staged_row = QHBoxLayout()
        self.staged_files_label = QLabel(self.language_manager.get("projects.files_to_create", "FILES TO CREATE"))
        staged_row.addWidget(self.staged_files_label)
        staged_row.addStretch()

        self.add_project_file_button = QPushButton(self.language_manager.get("projects.add_file", "ADD FILE"))
        self.add_project_file_button.setObjectName("Action")
        self.add_project_file_button.clicked.connect(self.add_project_file)
        staged_row.addWidget(self.add_project_file_button)
        layout.addLayout(staged_row)

        self.staged_files_list = QListWidget()
        self.staged_files_list.setMaximumHeight(100)
        layout.addWidget(self.staged_files_list)

        self.create_project_button = QPushButton(self.language_manager.get("projects.create", "CREATE PROJECT"))
        self.create_project_button.setObjectName("Action")
        self.create_project_button.clicked.connect(self.create_project_from_ui)
        layout.addWidget(self.create_project_button)

        self.existing_projects_label = QLabel(self.language_manager.get("projects.existing", "EXISTING PROJECTS"))
        layout.addWidget(self.existing_projects_label)

        projects_row = QHBoxLayout()

        self.projects_list = QListWidget()
        self.projects_list.setMinimumHeight(180)
        self.projects_list.setMinimumWidth(250)
        self.projects_list.itemSelectionChanged.connect(
            self.show_selected_project
        )
        projects_row.addWidget(self.projects_list, 1)

        self.project_details = QTextEdit()
        self.project_details.setMinimumHeight(180)
        self.project_details.setReadOnly(True)
        self.project_details.setPlaceholderText(
            self.language_manager.get("projects.select_project", "Select a project to inspect its files.")
        )
        projects_row.addWidget(self.project_details, 2)

        layout.addLayout(projects_row, 1)

        actions = QHBoxLayout()

        self.projects_refresh_button = QPushButton(self.language_manager.get("projects.refresh", "REFRESH"))
        self.projects_refresh_button.clicked.connect(self.refresh_projects)

        self.projects_validate_button = QPushButton(self.language_manager.get("projects.validate", "VALIDATE SELECTED"))
        self.projects_validate_button.setObjectName("Action")
        self.projects_validate_button.clicked.connect(self.validate_selected_project)

        self.projects_quality_button = QPushButton(self.language_manager.get("projects.quality", "CODE QUALITY CHECK"))
        self.projects_quality_button.setObjectName("Action")
        self.projects_quality_button.clicked.connect(self.run_code_quality_check)

        self.run_tests_button = QPushButton(self.language_manager.get("projects.run_tests", "RUN TESTS"))
        self.run_tests_button.setObjectName("Action")
        self.run_tests_button.clicked.connect(self.run_project_tests)

        self.prepare_repair_button = QPushButton(self.language_manager.get("projects.prepare_repair", "PREPARE REPAIR"))
        self.prepare_repair_button.setObjectName("Action")
        self.prepare_repair_button.clicked.connect(self.prepare_project_repair)

        self.cancel_repair_button = QPushButton(self.language_manager.get("projects.cancel_patch", "CANCEL PATCH"))
        self.cancel_repair_button.setObjectName("Action")
        self.cancel_repair_button.clicked.connect(self.cancel_project_repair)
        self.cancel_repair_button.setEnabled(False)

        self.apply_repair_button = QPushButton(self.language_manager.get("projects.apply_patch", "APPLY PATCH"))
        self.apply_repair_button.setObjectName("Action")
        self.apply_repair_button.clicked.connect(self.apply_project_repair)
        self.apply_repair_button.setEnabled(False)

        # Git actions
        self.git_commit_button = QPushButton(self.language_manager.get("projects.git_commit", "GIT COMMIT"))
        self.git_commit_button.setObjectName("Action")
        self.git_commit_button.clicked.connect(self.git_commit_project)
        self.git_commit_button.setEnabled(False)

        self.git_status_button = QPushButton(self.language_manager.get("projects.git_status", "GIT STATUS"))
        self.git_status_button.setObjectName("Action")
        self.git_status_button.clicked.connect(self.git_status_project)
        self.git_status_button.setEnabled(False)

        self.git_log_button = QPushButton(self.language_manager.get("projects.git_log", "GIT LOG"))
        self.git_log_button.setObjectName("Action")
        self.git_log_button.clicked.connect(self.git_log_project)
        self.git_log_button.setEnabled(False)

        self.git_diff_button = QPushButton(self.language_manager.get("projects.git_diff", "GIT DIFF"))
        self.git_diff_button.setObjectName("Action")
        self.git_diff_button.clicked.connect(self.git_diff_project)
        self.git_diff_button.setEnabled(False)

        self.git_rollback_button = QPushButton(self.language_manager.get("projects.git_rollback", "GIT ROLLBACK"))
        self.git_rollback_button.setObjectName("Action")
        self.git_rollback_button.clicked.connect(self.git_rollback_project)
        self.git_rollback_button.setEnabled(False)

        # Coverage & Quality actions
        self.coverage_button = QPushButton("COVERAGE ANALYSIS")
        self.coverage_button.setObjectName("Action")
        self.coverage_button.clicked.connect(self.run_coverage_analysis)
        self.coverage_button.setEnabled(False)

        self.quality_report_button = QPushButton("QUALITY REPORT")
        self.quality_report_button.setObjectName("Action")
        self.quality_report_button.clicked.connect(self.generate_quality_report)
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

        self.projects_status = QLabel("Ready.")
        self.projects_status.setObjectName("Muted")
        layout.addWidget(self.projects_status)

        self.refresh_projects()

    def add_project_file(self):
        filename = self.project_file_input.text().strip()
        content = self.project_file_content.toPlainText()

        if not filename:
            QMessageBox.warning(
                self,
                self.language_manager.get("projects.missing_filename_title"),
                self.language_manager.get("projects.missing_filename_body")
            )
            return

        if not content.strip():
            QMessageBox.warning(
                self,
                self.language_manager.get("projects.empty_file_title"),
                self.language_manager.get("projects.empty_file_body")
            )
            return

        if filename in self.staged_project_files:
            QMessageBox.warning(
                self,
                self.language_manager.get("projects.duplicate_title"),
                self.language_manager.get("projects.duplicate_body")
            )
            return

        self.staged_project_files[filename] = content
        self.staged_files_list.addItem(filename)
        self.project_file_input.clear()
        self.project_file_content.clear()
        self.projects_status.setText(
            f"Staged files: {len(self.staged_project_files)}"
        )

    def create_project_from_ui(self):
        name = self.project_name_input.text().strip()

        if not name:
            QMessageBox.warning(
                self,
                self.language_manager.get("projects.missing_name_title"),
                self.language_manager.get("projects.missing_name_body")
            )
            return

        if not self.staged_project_files:
            QMessageBox.warning(
                self,
                self.language_manager.get("projects.no_files_title"),
                self.language_manager.get("projects.no_files_body")
            )
            return

        try:
            result = self.project_builder.create_project(
                name, dict(self.staged_project_files)
            )

            if not result.get("success"):
                QMessageBox.warning(
                    self,
                    self.language_manager.get("projects.creation_failed"),
                    str(result)
                )
                return

            QMessageBox.information(
                self,
                self.language_manager.get("projects.created_title"),
                self.language_manager.get("projects.created_body").format(
                    name=name,
                    path=result.get("path")
                )
            )

            self.staged_project_files.clear()
            self.staged_files_list.clear()
            self.project_name_input.clear()
            self.refresh_projects()
            self.projects_status.setText(
                self.language_manager.get("projects.created_status").format(
                    name=name
                )
            )

        except Exception as error:
            QMessageBox.critical(
                self,
                self.language_manager.get("projects.creation_error"),
                str(error)
            )

    def _iter_project_files_safe(self, root):
        """List project files without following symlinks or junctions."""
        from pathlib import Path

        pending = [Path(root)]

        while pending:
            directory = pending.pop()

            if _is_link(directory):
                continue

            try:
                entries = list(directory.iterdir())
            except OSError:
                continue

            for entry in entries:
                try:
                    if _is_link(entry):
                        continue

                    if entry.is_dir():
                        pending.append(entry)
                    elif entry.is_file():
                        yield entry
                except OSError:
                    continue

    def refresh_projects(self):
        self.projects_list.clear()

        try:
            if _is_link(APP_ROOT):
                raise OSError("Application root is a link or junction.")

            root = self.projects_root
            if _is_link(root):
                raise OSError("Projects root is a link or junction.")

            root.mkdir(parents=True, exist_ok=True)

            if _is_link(root):
                raise OSError("Projects root changed into a link or junction.")

            folders = []
            for folder in root.iterdir():
                if _is_link(folder):
                    continue
                if folder.is_dir():
                    folders.append(folder)

            for folder in sorted(folders, key=lambda item: item.name.casefold()):
                self.projects_list.addItem(folder.name)

            self.projects_status.setText(
                self.language_manager.get("projects.found_count").format(
                    count=self.projects_list.count()
                )
            )
        except (OSError, RuntimeError, PermissionError) as error:
            self.projects_list.clear()
            self.projects_status.setText(
                "Unable to read projects: " + str(error)
            )

    def _refresh_repair_controls(self):
        selected = self.projects_list.selectedItems()
        selected_name = selected[0].text() if selected else None

        repair_worker = getattr(self, 'repair_worker', None)
        if repair_worker is not None and repair_worker.isRunning():
            self.run_tests_button.setEnabled(False)
            self.prepare_repair_button.setEnabled(False)
            self.cancel_repair_button.setEnabled(False)
            self.apply_repair_button.setEnabled(False)
            self.git_commit_button.setEnabled(False)
            self.git_status_button.setEnabled(False)
            self.git_log_button.setEnabled(False)
            self.git_diff_button.setEnabled(False)
            self.git_rollback_button.setEnabled(False)
            self.coverage_button.setEnabled(False)
            self.quality_report_button.setEnabled(False)
            return

        pending = (
            self.repair_manager is not None
            and getattr(self.repair_manager, 'pending', None) is not None
        )
        if pending:
            self.run_tests_button.setEnabled(False)
            self.prepare_repair_button.setEnabled(False)
            self.cancel_repair_button.setEnabled(True)
            self.apply_repair_button.setEnabled(True)
            self.git_commit_button.setEnabled(False)
            self.git_status_button.setEnabled(False)
            self.git_log_button.setEnabled(False)
            self.git_diff_button.setEnabled(False)
            self.git_rollback_button.setEnabled(False)
            self.coverage_button.setEnabled(False)
            self.quality_report_button.setEnabled(False)
            return

        test_worker = getattr(self, 'test_worker', None)
        test_running = test_worker is not None and test_worker.isRunning()
        blocked = selected_name is None or selected_name in self.repair_blocked_projects
        available = not blocked and not test_running

        self.run_tests_button.setEnabled(available)
        self.prepare_repair_button.setEnabled(available)
        self.cancel_repair_button.setEnabled(False)
        self.apply_repair_button.setEnabled(False)
        
        # Enable Git controls when a project is selected
        self.git_commit_button.setEnabled(available)
        self.git_status_button.setEnabled(available)
        self.git_log_button.setEnabled(available)
        self.git_diff_button.setEnabled(available)
        self.git_rollback_button.setEnabled(available)
        
        # Enable Coverage controls when a project is selected
        self.coverage_button.setEnabled(available)
        self.quality_report_button.setEnabled(available)

    def show_selected_project(self):
        self._refresh_repair_controls()
        selected = self.projects_list.selectedItems()

        if not selected:
            self.project_details.clear()
            return

        name = selected[0].text()
        folder = self.projects_root / name

        lines = [f"PROJECT: {name}", "", "FILES:"]

        try:
            if _is_link(folder):
                raise OSError("Project root cannot be a symlink or junction")

            if not folder.is_dir():
                raise OSError("Project directory does not exist")

            for file_path in sorted(
                self._iter_project_files_safe(folder)
            ):
                relative = file_path.relative_to(folder)
                lines.append(f"  {relative}")
        except OSError as error:
            lines.append(f"Cannot read project: {error}")

        self.project_details.setPlainText("\n".join(lines))



    def run_project_tests(self):
        selected = self.projects_list.selectedItems()
        if not selected:
            QMessageBox.warning(
                self,
                self.language_manager.get("projects.no_selection_title"),
                self.language_manager.get("projects.no_selection_body")
            )
            return

        self._start_project_tests(selected[0].text())

    @staticmethod
    def _package_contains_tests(files):
        for filename in files:
            path = PurePosixPath(filename)
            if (
                len(path.parts) >= 2
                and path.parts[0].casefold() == "tests"
                and path.name.casefold().startswith("test")
                and path.suffix.casefold() == ".py"
            ):
                return True
        return False

    def _start_project_tests(self, name, generated=False):
        if name in self.repair_blocked_projects:
            QMessageBox.critical(
                self,
                self.language_manager.get("repair.critical_title"),
                self.language_manager.get("repair.blocked_body"),
            )
            return
        if self.repair_manager is not None and getattr(self.repair_manager, "pending", None) is not None:
            QMessageBox.information(
                self,
                self.language_manager.get("repair.pending_title"),
                self.language_manager.get("repair.pending_body"),
            )
            return
        if self.repair_worker is not None and self.repair_worker.isRunning():
            return

        if hasattr(self, "test_worker") and self.test_worker is not None:
            if self.test_worker.isRunning():
                QMessageBox.information(
                    self,
                    self.language_manager.get("tests.running_title"),
                    self.language_manager.get("tests.running_body")
                )
                return

        try:
            from .core.project_environment import (
                ProjectEnvironmentError,
                ProjectTestEnvironment,
            )
            from .core.test_runner import TestRunner
        except ImportError:
            from core.project_environment import (
                ProjectEnvironmentError,
                ProjectTestEnvironment,
            )
            from core.test_runner import TestRunner

        try:
            if not TestRunner(self.projects_root).has_test_files(name):
                message = self.language_manager.get(
                    "tests.no_tests"
                ).format(name=name)
                self.projects_status.setText(message)
                if generated:
                    self.team_status.setText(message)
                else:
                    QMessageBox.information(
                        self,
                        self.language_manager.get("tests.no_tests_title"),
                        message,
                    )
                return

            environment = ProjectTestEnvironment(self.projects_root)
            requirements_digest = environment.requirements_signature(name)
            install_dependencies = environment.dependencies_need_install(name)
        except (
            OSError,
            ValueError,
            ProjectEnvironmentError,
        ) as error:
            QMessageBox.critical(
                self,
                self.language_manager.get("tests.error_title"),
                str(error),
            )
            return

        answer = QMessageBox.question(
            self,
            self.language_manager.get("tests.confirm_title"),
            self.language_manager.get("tests.confirm_body").format(name=name),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if answer != QMessageBox.Yes:
            if generated:
                self.team_status.setText(
                    self.language_manager.get("tests.skipped_status").format(
                        name=name
                    )
                )
            return

        if install_dependencies:
            install_answer = QMessageBox.question(
                self,
                self.language_manager.get(
                    "tests.dependencies_confirm_title"
                ),
                self.language_manager.get(
                    "tests.dependencies_confirm_body"
                ).format(name=name),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if install_answer != QMessageBox.Yes:
                self.projects_status.setText(
                    self.language_manager.get(
                        "tests.dependencies_skipped"
                    ).format(name=name)
                )
                if generated:
                    self.team_status.setText(
                        self.language_manager.get(
                            "tests.dependencies_skipped"
                        ).format(name=name)
                    )
                return

        self.run_tests_button.setEnabled(False)
        self.projects_status.setText(
            self.language_manager.get("tests.running_status").format(
                name=name
            )
        )
        if generated:
            self.team_test_project = name
            self.team_status.setText(
                self.language_manager.get("tests.running_status").format(
                    name=name
                )
            )

        self.test_worker = TestRunnerWorker(
            name,
            self.projects_root,
            install_dependencies=install_dependencies,
            approved_requirements_digest=(
                requirements_digest if install_dependencies else None
            ),
        )
        self.test_worker.completed.connect(
            self._on_project_tests_completed
        )
        self.test_worker.failed.connect(
            self._on_project_tests_error
        )
        self.test_worker.finished.connect(
            self._on_project_tests_worker_finished
        )
        self.test_worker.start()

    def _on_project_tests_completed(self, name, result, report_path):
        message = (
            f"{self.language_manager.get('tests.project')}: {name}\n"
            f"{self.language_manager.get('tests.status')}: {result['status']}\n"
            f"{self.language_manager.get('tests.success')}: {result['success']}\n"
            f"{self.language_manager.get('tests.environment')}: "
            f"{result.get('execution_environment', '')}\n"
            f"{self.language_manager.get('tests.report')}: {report_path}\n\n"
            f"{self.language_manager.get('tests.output')}:\n"
            f"{result.get('output', '')}"
        )

        if len(message) > 10000:
            message = (
                message[:10000]
                + "\n\n["
                + self.language_manager.get("tests.output_truncated")
                + "]"
            )

        if result["success"]:
            QMessageBox.information(
                self,
                self.language_manager.get("tests.passed_title"),
                message
            )
        else:
            QMessageBox.warning(
                self,
                self.language_manager.get(
                    "tests.sandbox_unavailable"
                    if result["status"] == "SANDBOX_UNAVAILABLE"
                    else "tests.failed_title"
                ),
                message
            )

        self.projects_status.setText(
            self.language_manager.get("tests.finished_status").format(
                name=name,
                status=result["status"]
            )
        )
        if getattr(self, "team_test_project", None) == name:
            self.team_status.setText(
                self.language_manager.get("tests.finished_status").format(
                    name=name,
                    status=result["status"],
                )
            )
            self.team_test_project = None

    def _on_project_tests_error(self, name, error):
        self.projects_status.setText(
            self.language_manager.get("tests.failed_status").format(
                name=name
            )
        )
        if getattr(self, "team_test_project", None) == name:
            self.team_status.setText(
                self.language_manager.get("tests.failed_status").format(
                    name=name
                )
            )
            self.team_test_project = None
        QMessageBox.critical(
            self,
            self.language_manager.get("tests.error_title"),
            error
        )

    def _on_project_tests_worker_finished(self):
        self.test_worker = None
        self._refresh_repair_controls()


    def prepare_project_repair(self):
        selected = self.projects_list.selectedItems()
        if not selected:
            QMessageBox.warning(
                self,
                self.language_manager.get("projects.no_selection_title"),
                self.language_manager.get("projects.no_selection_body"),
            )
            return

        name = selected[0].text()
        self.repair_project_name = name

        if name in self.repair_blocked_projects:
            QMessageBox.critical(
                self,
                self.language_manager.get("repair.critical_title"),
                self.language_manager.get("repair.blocked_body"),
            )
            return

        if self.repair_worker is not None and self.repair_worker.isRunning():
            return

        if self.repair_manager is not None and getattr(self.repair_manager, "pending", None) is not None:
            QMessageBox.information(
                self,
                self.language_manager.get("repair.pending_title"),
                self.language_manager.get("repair.pending_body"),
            )
            return

        active_test_worker = getattr(self, "test_worker", None)
        if active_test_worker is not None and active_test_worker.isRunning():
            QMessageBox.information(
                self,
                self.language_manager.get("repair.active_test_title"),
                self.language_manager.get("repair.active_test_body"),
            )
            return

        answer = QMessageBox.question(
            self,
            self.language_manager.get("repair.prepare_confirm_title"),
            self.language_manager.get("repair.prepare_confirm_body").format(name=name),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return

        self.run_tests_button.setEnabled(False)
        self.prepare_repair_button.setEnabled(False)
        self.cancel_repair_button.setEnabled(False)
        self.apply_repair_button.setEnabled(False)

        self.projects_status.setText(
            self.language_manager.get("repair.preparing_status").format(name=name)
        )

        self.repair_worker = RepairPrepareWorker(
            name,
            self.projects_root,
            APP_ROOT / "data" / "backups",
        )
        self.repair_worker.completed.connect(self._on_repair_prepare_completed)
        self.repair_worker.failed.connect(self._on_repair_prepare_error)
        self.repair_worker.finished.connect(self._on_repair_worker_finished)
        self.repair_worker.start()

    def _on_repair_prepare_completed(self, manager, result):
        status = result.get("status", "UNKNOWN")
        name = self.repair_project_name

        if status == "PATCH_READY" and manager is not None:
            self.repair_manager = manager

            preview = result.get("preview") or {}
            changes = preview.get("changes") or []
            details = []

            for change in changes:
                details.append(
                    "FILE: " + str(change.get("path", "")) + "\n"
                    "ACTION: " + str(change.get("action", "")) + "\n"
                    "EXPECTED SHA256: " + str(change.get("expected_sha256", "")) + "\n"
                    "NEW SHA256: " + str(change.get("new_sha256", "")) + "\n"
                    + str(change.get("diff", "")) + "\n"
                )

            diff_text = "\n".join(details)
            if len(diff_text) > 30000:
                diff_text = diff_text[:30000] + "\n[Preview truncated]"

            dialog = QMessageBox(self)
            dialog.setIcon(QMessageBox.Information)
            dialog.setWindowTitle(
                self.language_manager.get("repair.preview_title")
            )
            dialog.setText(
                self.language_manager.get("repair.preview_ready").format(
                    count=len(changes)
                )
            )
            dialog.setDetailedText(
                diff_text or self.language_manager.get("repair.empty_preview")
            )
            dialog.setStandardButtons(QMessageBox.Ok)
            dialog.exec()

            self.projects_status.setText(
                self.language_manager.get("repair.patch_ready_status").format(
                    name=name or ""
                )
            )
            self.prepare_repair_button.setEnabled(False)
            self.cancel_repair_button.setEnabled(True)
            self.apply_repair_button.setEnabled(True)
            self.run_tests_button.setEnabled(False)
            return

        self.repair_manager = None
        self.repair_project_name = None
        self.prepare_repair_button.setEnabled(True)
        self.cancel_repair_button.setEnabled(False)
        self.apply_repair_button.setEnabled(False)
        self.run_tests_button.setEnabled(True)

        self.projects_status.setText(
            self.language_manager.get("repair.result_status").format(status=status)
        )
        QMessageBox.information(
            self,
            self.language_manager.get("repair.result_title"),
            str(result),
        )

    def _on_repair_prepare_error(self, manager, error):
        self.repair_manager = None
        self.repair_project_name = None
        self.prepare_repair_button.setEnabled(True)
        self.cancel_repair_button.setEnabled(False)
        self.apply_repair_button.setEnabled(False)
        self.run_tests_button.setEnabled(True)

        self.projects_status.setText(
            self.language_manager.get("repair.error_status")
        )
        QMessageBox.critical(
            self,
            self.language_manager.get("repair.error_title"),
            str(error),
        )

    def _on_repair_worker_finished(self):
        self.repair_worker = None

        pending = (
            self.repair_manager is not None
            and getattr(self.repair_manager, "pending", None) is not None
        )

        if pending:
            self._refresh_repair_controls()
            return

        selected = self.projects_list.selectedItems()
        selected_name = selected[0].text() if selected else None
        blocked = selected_name in self.repair_blocked_projects

        self.run_tests_button.setEnabled(not blocked)
        self.prepare_repair_button.setEnabled(not blocked)
        self.cancel_repair_button.setEnabled(False)
        self.apply_repair_button.setEnabled(False)

    def cancel_project_repair(self):
        manager = self.repair_manager

        if manager is None or getattr(manager, "pending", None) is None:
            return

        try:
            cancelled = manager.cancel_pending()
            if not cancelled:
                self.projects_status.setText(
                    "Операция выполняется. Отмена сейчас недоступна."
                )
                return
        except Exception as error:
            QMessageBox.critical(
                self,
                self.language_manager.get("repair.error_title"),
                str(error),
            )
            return

        self.repair_manager = None
        self.repair_project_name = None

        self.prepare_repair_button.setEnabled(True)
        self.cancel_repair_button.setEnabled(False)
        self.apply_repair_button.setEnabled(False)
        self.run_tests_button.setEnabled(True)

        self.projects_status.setText(
            self.language_manager.get("repair.cancelled_status")
        )

    def apply_project_repair(self):
        manager = self.repair_manager
        name = self.repair_project_name

        if manager is None or not name or getattr(manager, "pending", None) is None:
            QMessageBox.information(
                self,
                self.language_manager.get("repair.pending_title"),
                self.language_manager.get("repair.no_pending_body"),
            )
            return

        if self.repair_worker is not None and self.repair_worker.isRunning():
            return

        answer = QMessageBox.question(
            self,
            self.language_manager.get("repair.apply_confirm_title"),
            self.language_manager.get("repair.apply_confirm_body").format(name=name),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return

        self.run_tests_button.setEnabled(False)
        self.prepare_repair_button.setEnabled(False)
        self.cancel_repair_button.setEnabled(False)
        self.apply_repair_button.setEnabled(False)

        self.projects_status.setText(
            self.language_manager.get("repair.applying_status").format(name=name)
        )

        self.repair_worker = RepairApplyWorker(manager, name)
        self.repair_worker.completed.connect(self._on_repair_apply_completed)
        self.repair_worker.failed.connect(self._on_repair_apply_error)
        self.repair_worker.finished.connect(self._on_repair_worker_finished)
        self.repair_worker.start()

    def _on_repair_apply_completed(self, result):
        status = result.get("status", "UNKNOWN")
        name = self.repair_project_name or ""

        if status in ("CRITICAL_ROLLBACK_FAILURE", "CRITICAL_STATE_CHECK_FAILURE"):
            if name:
                self.repair_blocked_projects.add(name)

            self.repair_manager = None
            self.repair_project_name = None

            self.run_tests_button.setEnabled(False)
            self.prepare_repair_button.setEnabled(False)
            self.cancel_repair_button.setEnabled(False)
            self.apply_repair_button.setEnabled(False)

            self.projects_status.setText(
                self.language_manager.get("repair.critical_status").format(name=name)
            )

            QMessageBox.critical(
                self,
                self.language_manager.get("repair.critical_title"),
                str(result) + "\n\n" + self.language_manager.get("repair.blocked_body"),
            )
            return

        if status in ("REPAIRED", "ROLLED_BACK"):
            self.repair_manager = None
            self.repair_project_name = None
        elif self.repair_manager is not None and getattr(self.repair_manager, "pending", None) is None:
            self.repair_manager = None
            self.repair_project_name = None

        pending = (
            self.repair_manager is not None
            and getattr(self.repair_manager, "pending", None) is not None
        )

        self.prepare_repair_button.setEnabled(not pending)
        self.cancel_repair_button.setEnabled(pending)
        self.apply_repair_button.setEnabled(pending)
        self.run_tests_button.setEnabled(not pending)

        self.projects_status.setText(
            self.language_manager.get("repair.result_status").format(status=status)
        )

        QMessageBox.information(
            self,
            self.language_manager.get("repair.result_title"),
            str(result),
        )

    def _on_repair_apply_error(self, error):
        name = self.repair_project_name

        if name:
            self.repair_blocked_projects.add(name)

        self.repair_manager = None
        self.repair_project_name = None

        self.run_tests_button.setEnabled(False)
        self.prepare_repair_button.setEnabled(False)
        self.cancel_repair_button.setEnabled(False)
        self.apply_repair_button.setEnabled(False)

        self.projects_status.setText(
            self.language_manager.get("repair.critical_status").format(name=name or "")
        )

        QMessageBox.critical(
            self,
            self.language_manager.get("repair.critical_title"),
            str(error) + "\n\n" + self.language_manager.get("repair.blocked_body"),
        )

    def run_code_quality_check(self):
        selected = self.projects_list.selectedItems()

        if not selected:
            QMessageBox.warning(
                self,
                self.language_manager.get("projects.no_selection_title"),
                self.language_manager.get("projects.no_selection_body")
            )
            return

        name = selected[0].text()

        try:
            from .core.code_validator import CodeValidator
        except ImportError:
            from core.code_validator import CodeValidator

        try:
            validator = CodeValidator(self.projects_root)
            result = validator.validate_project(name)
            report_path = validator.save_report(result)

            issues = result.get("issues", [])
            lines = [
                f"{self.language_manager.get('quality.project')}: {name}",
                f"{self.language_manager.get('quality.files_checked')}: {result['checked_files']}",
                f"{self.language_manager.get('quality.errors')}: {result['errors']}",
                f"{self.language_manager.get('quality.warnings')}: {result['warnings']}",
                f"{self.language_manager.get('quality.info')}: {result['info']}",
                "",
                f"{self.language_manager.get('quality.report')}:",
                report_path,
                "",
                f"{self.language_manager.get('quality.findings')}:"
            ]

            for item in issues[:12]:
                lines.append(
                    f"[{item['severity'].upper()}] "
                    f"{item['file']}:{item['line']} "
                    f"{item['code']}"
                )
                lines.append(f"  {item['message']}")
                lines.append(
                    f"  {self.language_manager.get('quality.fix')}: "
                    f"{item['recommendation']}"
                )

            if len(issues) > 12:
                count = len(issues) - 12
                if self.language_manager.get_language() == "ru":
                    lines.append(f"... и ещё {count} находок.")
                else:
                    lines.append(f"... and {count} more findings.")

            if not issues:
                lines.append(self.language_manager.get("quality.no_issues"))

            message = "\n".join(lines)

            if result["errors"] or result["warnings"]:
                QMessageBox.warning(
                    self,
                    self.language_manager.get("quality.title"),
                    message
                )
            else:
                QMessageBox.information(
                    self,
                    self.language_manager.get("quality.title"),
                    message
                )

            self.projects_status.setText(
                self.language_manager.get("quality.finished").format(
                    name=name
                )
            )

        except Exception as error:
            QMessageBox.critical(
                self,
                self.language_manager.get("quality.error"),
                str(error)
            )

    def validate_selected_project(self):
        selected = self.projects_list.selectedItems()

        if not selected:
            QMessageBox.warning(
                self,
                self.language_manager.get("projects.no_selection_title"),
                self.language_manager.get("projects.no_selection_body")
            )
            return

        name = selected[0].text()

        try:
            result = self.project_builder.validate_project(name)
            report_path = self.project_builder.save_report(name, result)

            errors = result.get("errors", [])
            if errors:
                message = "\n".join(str(item) for item in errors)
                QMessageBox.warning(
                    self,
                    self.language_manager.get("projects.validation_errors"),
                    self.language_manager.get("projects.checked_files").format(
                        count=result.get("checked_files", 0)
                    ) + "\n\n" + message + "\n\n" +
                    self.language_manager.get("projects.report").format(
                        path=report_path
                    )
                )
            else:
                QMessageBox.information(
                    self,
                    self.language_manager.get("projects.validation_success"),
                    self.language_manager.get("projects.validation_finished").format(
                        name=name
                    ) + "\n" +
                    self.language_manager.get("projects.checked_files").format(
                        count=result.get("checked_files", 0)
                    ) + "\n" +
                    self.language_manager.get("projects.no_syntax_errors") +
                    "\n\n" +
                    self.language_manager.get("projects.report").format(
                        path=report_path
                    )
                )

            self.projects_status.setText(
                self.language_manager.get("projects.validation_finished").format(
                    name=name
                )
            )

        except Exception as error:
            QMessageBox.critical(
                self,
                self.language_manager.get("projects.validation_error"),
                str(error)
            )

    def retranslate_ui(self, show_saved=False):
        manager = self.language_manager

        if hasattr(self, "subtitle"):
            self.subtitle.setText(manager.get("app.subtitle"))
        if hasattr(self, "ollama_check_button"):
            self.ollama_check_button.setText(manager.get("ollama.check"))
            self.render_ollama_status()

        self.setWindowTitle(manager.get("app.title"))

        nav_keys = {
            "Dashboard": "nav.dashboard",
            "AI Chat": "nav.ai_chat",
            "AI Team": "nav.ai_team",
            "Code Studio": "nav.code_studio",
            "Projects": "nav.projects",
            "UI Designer": "nav.ui_designer",
            "Image Lab": "nav.image_lab",
            "3D Lab": "nav.3d_lab",
            "Build Center": "nav.build_center",
            "File Manager": "nav.file_manager",
            "Diagnostics": "nav.diagnostics",
            "Settings": "nav.settings",
            "Changelog": "nav.changelog",
            "Logs": "nav.logs",
        }

        for page_name, button in self.nav_buttons:
            key = nav_keys.get(page_name)
            if key:
                button.setText(manager.get(key))

        description_keys = {
            "Dashboard": "page.dashboard.description",
            "AI Chat": "page.ai_chat.description",
            "AI Team": "page.ai_team.description",
            "Code Studio": "page.code_studio.description",
            "Projects": "page.projects.description",
            "UI Designer": "page.ui_designer.description",
            "Image Lab": "page.image_lab.description",
            "3D Lab": "page.3d_lab.description",
            "Build Center": "page.build_center.description",
            "File Manager": "page.file_manager.description",
            "Diagnostics": "page.diagnostics.description",
            "Settings": "page.settings.description",
            "Changelog": "page.changelog.description",
            "Logs": "page.logs.description",
        }

        for page_name, labels in self.page_labels.items():
            heading, description = labels
            key = nav_keys.get(page_name)
            if key:
                heading.setText(manager.get(key))
            description_key = description_keys.get(page_name)
            if description_key:
                description.setText(manager.get(description_key))

        for title_label, detail_label, page_name in getattr(
            self, "module_placeholder_labels", []
        ):
            key = nav_keys.get(page_name)
            if key:
                title_label.setText(manager.get(key))
            detail_label.setText(manager.get("module.placeholder"))

        if show_saved:
            self.settings_status.setText(
                manager.get("settings.language_saved")
            )

        for role, output in getattr(self, "team_outputs", {}).items():
            if not output.toPlainText():
                output.setPlaceholderText(manager.get("team.output_placeholder"))

    def open_page(self, name):
        self.stack.setCurrentWidget(self.pages[name])
        for page_name, button in self.nav_buttons:
            button.setChecked(page_name == name)

    def send_message(self):
        worker = getattr(self, "chat_worker", None)
        if worker is not None and worker.isRunning():
            return

        message = self.chat_input.text().strip()
        if not message:
            return

        self.chat_history.append(
            f"<b style='color:#65d8ff'>YOU:</b> {html.escape(message)}"
        )
        self.chat_history.append(
            "<span style='color:#e8bd63'>BLACK AI:</span> " + self.language_manager.get("chat.generating")
        )
        self.chat_input.clear()
        self.chat_input.setEnabled(False)

        self.chat_worker = OllamaWorker(message)
        self.chat_worker.result.connect(self.handle_chat_result)
        self.chat_worker.finished.connect(self.chat_finished)
        self.chat_worker.start()

    def handle_chat_result(self, answer):
        safe_answer = html.escape(answer).replace("\n", "<br>")
        self.chat_history.append(
            f"<b style='color:#65df9a'>QWEN CODER:</b><br>{safe_answer}"
        )

    def chat_finished(self):
        self.chat_worker = None
        self.chat_input.setEnabled(True)
        self.chat_input.setFocus()

    def run_dashboard_diagnostics(self):
        """Run diagnostics and update dashboard cards."""
        if self.dashboard_worker is not None and self.dashboard_worker.isRunning():
            return

        self.dashboard_refresh_button.setEnabled(False)
        self.dashboard_refresh_button.setText("CHECKING...")

        # Reset cards
        for title in self.dashboard_card_labels:
            self.dashboard_card_labels[title].setText("Checking...")
            self.dashboard_card_labels[title].setStyleSheet("")

        self.dashboard_worker = DiagnosticWorker()
        self.dashboard_worker.completed.connect(self._on_dashboard_diagnostics_completed)
        self.dashboard_worker.start()

    def _on_dashboard_diagnostics_completed(self, data):
        """Update dashboard cards after diagnostics complete."""
        self.dashboard_refresh_button.setEnabled(True)
        self.dashboard_refresh_button.setText("REFRESH")

        try:
            # Update LOCAL AI (Ollama)
            ol = data.get("ollama", {})
            ol_status = ol.get("status", "unknown")
            if ol_status == "online":
                model_name = ol.get("models", ["?"])[0] if ol.get("models") else "?"
                self.dashboard_card_labels["LOCAL AI"].setText(
                    f"{model_name} ({ol.get('model_count', 0)} models)"
                )
                self.dashboard_card_labels["LOCAL AI"].setStyleSheet("color: #4ade80;")
            else:
                self.dashboard_card_labels["LOCAL AI"].setText(
                    ol.get("message", "Offline")
                )
                self.dashboard_card_labels["LOCAL AI"].setStyleSheet("color: #f87171;")

            # Update GPU
            gpu = data.get("gpu", {})
            if gpu.get("detected"):
                self.dashboard_card_labels["GPU"].setText(
                    f"{gpu.get('name', 'GPU')} — {gpu.get('vram', '')}"
                )
                self.dashboard_card_labels["GPU"].setStyleSheet("color: #4ade80;")
            else:
                self.dashboard_card_labels["GPU"].setText("CPU Only")
                self.dashboard_card_labels["GPU"].setStyleSheet("color: #fbbf24;")

            # Update MEMORY
            mem = data.get("memory", {})
            if mem.get("total_gb"):
                self.dashboard_card_labels["MEMORY"].setText(
                    f"{mem['total_gb']} GB — {mem.get('used_percent', '?')}% used"
                )
                self.dashboard_card_labels["MEMORY"].setStyleSheet("color: #4ade80;")
            else:
                self.dashboard_card_labels["MEMORY"].setText("Unavailable")
                self.dashboard_card_labels["MEMORY"].setStyleSheet("color: #f87171;")

            # Update PYTHON
            py = data.get("python", {})
            self.dashboard_card_labels["PYTHON"].setText(
                f"{py.get('version', '?')} — {py.get('platform', '?')}"
            )
            self.dashboard_card_labels["PYTHON"].setStyleSheet("color: #4ade80;")

            # Update DEVELOPMENT STATUS
            if self._status_card_labels:
                features = []
                if ol.get("status") == "online":
                    features.append("Ollama")
                if gpu.get("detected"):
                    features.append("GPU")
                if self._status_card_labels[1].text():
                    self._status_card_labels[1].setText(
                        f"AI ({', '.join(features) or 'CPU'}), project, sandbox and build workflows ready."
                    )

        except Exception:
            for title in self.dashboard_card_labels:
                self.dashboard_card_labels[title].setText("Error")
                self.dashboard_card_labels[title].setStyleSheet("color: #f87171;")

    def check_ollama(self):
        if self.ollama_worker is not None and self.ollama_worker.isRunning():
            return

        self.ollama_status = "checking"
        self.ollama_detail = ""
        self.render_ollama_status()
        self.ollama_worker = OllamaHealthWorker(self)
        self.ollama_worker.result.connect(self.handle_ollama_health_result)
        self.ollama_worker.finished.connect(self.ollama_health_finished)
        self.ollama_worker.start()

    def handle_ollama_health_result(self, status, detail):
        self.ollama_status = status
        self.ollama_detail = detail
        self.render_ollama_status()
        # Обновим карточку LOCAL AI на dashboard
        if status == "online":
            self.dashboard_card_labels["LOCAL AI"].setText(
                f"{detail} (Online)"
            )
            self.dashboard_card_labels["LOCAL AI"].setStyleSheet("color: #4ade80;")

    def ollama_health_finished(self):
        self.ollama_worker = None

    def render_ollama_status(self):
        status_keys = {
            "checking": "ollama.status_checking",
            "online": "ollama.status_online",
            "missing": "ollama.status_missing",
            "offline": "ollama.status_offline",
            "error": "ollama.status_error",
        }
        colors = {
            "checking": "#e8bd63",
            "online": "#65df9a",
            "missing": "#e8bd63",
            "offline": "#ff7272",
            "error": "#ff7272",
        }
        text = self.language_manager.get(
            status_keys.get(self.ollama_status, "ollama.status_error")
        )
        # Если онлайн и есть модель — показываем её имя
        if self.ollama_status == "online" and self.ollama_detail:
            text = text.format(model=self.ollama_detail)
        tooltip_keys = {
            "online": "ollama.tip.online",
            "missing": "ollama.tip.missing",
            "offline": "ollama.tip.offline",
            "error": "ollama.tip.error",
        }
        tooltip = (
            self.language_manager.get(tooltip_keys[self.ollama_status])
            if self.ollama_status in tooltip_keys
            else ""
        )
        if self.ollama_status in {"offline", "error"} and self.ollama_detail:
            tooltip += "\n" + self.ollama_detail
        self.ollama_label.setText("● " + text)
        self.ollama_label.setStyleSheet(
            f"color: {colors.get(self.ollama_status, '#ff7272')}; padding: 8px;"
        )
        self.ollama_label.setToolTip(tooltip)

    def apply_theme(self, theme: str) -> None:
        """Apply a theme to the entire application."""
        if theme == "light":
            self.setStyleSheet(LIGHT_STYLE)
        else:
            self.setStyleSheet(STYLE)

    def git_commit_project(self):
        """Commit changes in the selected project."""
        selected = self.projects_list.selectedItems()
        if not selected:
            return
        
        name = selected[0].text()
        
        # Ask for commit message
        from PySide6.QtWidgets import QInputDialog
        message, ok = QInputDialog.getText(
            self,
            "Git Commit Message",
            "Enter commit message:"
        )
        
        if not ok or not message.strip():
            return
        
        try:
            result = self.project_builder.commit_changes(name, message.strip())
            if result.get("success"):
                self.projects_status.setText(f"Committed: {message.strip()}")
                QMessageBox.information(
                    self,
                    "Git Commit",
                    f"Changes committed successfully.\nStatus: {result.get('status', 'unknown')}"
                )
            else:
                QMessageBox.warning(
                    self,
                    "Git Commit Failed",
                    f"Failed to commit:\n{result.get('error', 'Unknown error')}"
                )
        except Exception as error:
            QMessageBox.critical(
                self,
                "Git Error",
                str(error)
            )
    
    def git_status_project(self):
        """Show git status of the selected project."""
        selected = self.projects_list.selectedItems()
        if not selected:
            return
        
        name = selected[0].text()
        
        try:
            result = self.project_builder.get_project_status(name)
            
            if not result.get("is_repo", False):
                QMessageBox.information(
                    self,
                    "Git Status",
                    "Project is not a git repository."
                )
                return
            
            branch = result.get("branch", "unknown")
            change_count = result.get("change_count", 0)
            has_changes = result.get("has_changes", False)
            
            status_text = f"Branch: {branch}\n"
            status_text += f"Changes: {change_count}\n\n"
            
            if has_changes:
                status_text += "Changed files:\n"
                for file_info in result.get("changed_files", []):
                    status_text += f"  [{file_info['status']}] {file_info['file']}\n"
            else:
                status_text += "Working tree is clean."
            
            QMessageBox.information(
                self,
                "Git Status",
                status_text
            )
        except Exception as error:
            QMessageBox.critical(
                self,
                "Git Error",
                str(error)
            )
    
    def git_log_project(self):
        """Show git log of the selected project."""
        selected = self.projects_list.selectedItems()
        if not selected:
            return
        
        name = selected[0].text()
        
        try:
            result = self.project_builder.get_project_log(name, max_count=20)
            
            if not result.get("is_repo", False):
                QMessageBox.information(
                    self,
                    "Git Log",
                    "Project is not a git repository."
                )
                return
            
            commits = result.get("commits", [])
            if not commits:
                QMessageBox.information(
                    self,
                    "Git Log",
                    "No commits found."
                )
                return
            
            log_text = f"Last {len(commits)} commits:\n\n"
            for commit in commits:
                log_text += f"Commit: {commit['hash'][:8]}\n"
                log_text += f"Author: {commit['author']}\n"
                log_text += f"Date: {commit['date']}\n"
                log_text += f"Message: {commit['message']}\n\n"
            
            QMessageBox.information(
                self,
                "Git Log",
                log_text
            )
        except Exception as error:
            QMessageBox.critical(
                self,
                "Git Error",
                str(error)
            )
    
    def git_diff_project(self):
        """Show git diff of the selected project."""
        selected = self.projects_list.selectedItems()
        if not selected:
            return
        
        name = selected[0].text()
        
        try:
            result = self.project_builder.get_project_diff(name, "HEAD")
            
            if not result.get("is_repo", False):
                QMessageBox.information(
                    self,
                    "Git Diff",
                    "Project is not a git repository."
                )
                return
            
            if not result.get("has_diff", False):
                QMessageBox.information(
                    self,
                    "Git Diff",
                    "No differences from HEAD."
                )
                return
            
            diff_text = result.get("diff", "")
            if len(diff_text) > 30000:
                diff_text = diff_text[:30000] + "\n\n[Diff truncated...]"
            
            QMessageBox.information(
                self,
                "Git Diff",
                diff_text
            )
        except Exception as error:
            QMessageBox.critical(
                self,
                "Git Error",
                str(error)
            )
    
    def git_rollback_project(self):
        """Rollback the selected project to a specific commit."""
        selected = self.projects_list.selectedItems()
        if not selected:
            return
        
        name = selected[0].text()
        
        # Get commit history
        try:
            log_result = self.project_builder.get_project_log(name, max_count=10)
            
            if not log_result.get("is_repo", False):
                QMessageBox.information(
                    self,
                    "Git Rollback",
                    "Project is not a git repository."
                )
                return
            
            commits = log_result.get("commits", [])
            if not commits:
                QMessageBox.information(
                    self,
                    "Git Rollback",
                    "No commits found to rollback to."
                )
                return
            
            # Show commit list for selection
            commit_list = []
            for commit in commits:
                commit_list.append(f"{commit['hash'][:8]} - {commit['message']}")
            
            item, ok = QInputDialog.getItem(
                self,
                "Git Rollback",
                "Select commit to rollback to:",
                commit_list,
                0,
                False
            )
            
            if not ok or not item:
                return
            
            # Extract commit hash
            commit_hash = item.split(" - ")[0]
            
            # Confirm rollback
            confirm = QMessageBox.question(
                self,
                "Confirm Rollback",
                f"Rollback project '{name}' to commit {commit_hash}?\n\nThis will discard all uncommitted changes!",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            
            if confirm != QMessageBox.Yes:
                return
            
            result = self.project_builder.rollback_project(name, commit_hash)
            
            if result.get("success"):
                QMessageBox.information(
                    self,
                    "Git Rollback",
                    f"Successfully rolled back to {commit_hash}."
                )
                self.projects_status.setText(f"Rolled back to {commit_hash}")
                self.refresh_projects()
            else:
                QMessageBox.critical(
                    self,
                    "Git Rollback Failed",
                    f"Failed to rollback:\n{result.get('error', 'Unknown error')}"
                )
                
        except Exception as error:
            QMessageBox.critical(
                self,
                "Git Error",
                str(error)
            )

    def run_coverage_analysis(self):
        """Run coverage analysis on the selected project."""
        selected = self.projects_list.selectedItems()
        if not selected:
            return
        
        name = selected[0].text()
        
        self.projects_status.setText(f"Running coverage analysis for {name}...")
        
        try:
            from app.core.coverage_analyzer import CoverageAnalyzer
            
            analyzer = CoverageAnalyzer(self.projects_root)
            result = analyzer.run_coverage(name)
            
            if not result.get("success"):
                QMessageBox.warning(
                    self,
                    "Coverage Analysis Failed",
                    f"Failed to run coverage:\n{result.get('error', 'Unknown error')}\n\n"
                    f"Message: {result.get('message', '')}"
                )
                return
            
            coverage_data = result.get("coverage_data", {})
            overall_pct = coverage_data.get("overall_percentage", 0)
            
            # Build report
            report = f"Coverage Analysis for {name}\n"
            report += "=" * 50 + "\n\n"
            report += f"Overall Coverage: {overall_pct}%\n\n"
            
            if coverage_data.get("files"):
                report += "Files:\n"
                report += "-" * 50 + "\n"
                for file_stat in coverage_data["files"][:20]:
                    report += (
                        f"  {file_stat['file']}: "
                        f"{file_stat['percentage']}% "
                        f"({file_stat['covered']}/{file_stat['statements']} statements)\n"
                    )
                
                if len(coverage_data["files"]) > 20:
                    report += f"\n  ... and {len(coverage_data['files']) - 20} more files\n"
            
            if result.get("html_report_path"):
                report += f"\nHTML Report: {result['html_report_path']}\n"
            
            QMessageBox.information(
                self,
                "Coverage Analysis",
                report
            )
            
            self.projects_status.setText(f"Coverage analysis complete: {overall_pct}%")
            
        except FileNotFoundError:
            QMessageBox.warning(
                self,
                "Coverage Not Available",
                "Coverage module not installed.\n\n"
                "Install with: pip install coverage"
            )
        except Exception as error:
            QMessageBox.critical(
                self,
                "Coverage Error",
                str(error)
            )

    def generate_quality_report(self):
        """Generate comprehensive quality report for the selected project."""
        selected = self.projects_list.selectedItems()
        if not selected:
            return
        
        name = selected[0].text()
        
        self.projects_status.setText(f"Generating quality report for {name}...")
        
        try:
            from app.core.coverage_analyzer import CoverageAnalyzer
            
            analyzer = CoverageAnalyzer(self.projects_root)
            result = analyzer.generate_quality_report(name)
            
            # Build comprehensive report
            report = f"Quality Report for {name}\n"
            report += "=" * 60 + "\n\n"
            
            # Coverage section
            coverage = result.get("coverage", {})
            if coverage.get("success"):
                coverage_data = coverage.get("coverage_data", {})
                overall_pct = coverage_data.get("overall_percentage", 0)
                report += f"COVERAGE: {overall_pct}%\n"
                report += f"  Statements: {coverage_data.get('total_statements', 0)}\n"
                report += f"  Covered: {coverage_data.get('covered_statements', 0)}\n"
                report += f"  Missing: {coverage_data.get('missing_statements', 0)}\n\n"
            else:
                report += "COVERAGE: Not available\n\n"
            
            # Ruff section
            ruff = result.get("ruff", {})
            if ruff.get("success"):
                report += f"RUFF ANALYSIS: {ruff.get('issues_count', 0)} issues found\n"
                if ruff.get("issues"):
                    report += "Top issues:\n"
                    for issue in ruff["issues"][:5]:
                        report += f"  - {issue.get('code', '')}: {issue.get('message', '')}\n"
                report += "\n"
            else:
                report += "RUFF: Not available (install with: pip install ruff)\n\n"
            
            # Pylint section
            pylint = result.get("pylint", {})
            if pylint.get("success"):
                score = pylint.get("score", 0)
                report += f"PYLINT SCORE: {score}/10\n"
                report += f"Issues: {pylint.get('issues_count', 0)}\n\n"
            else:
                report += "PYLINT: Not available (install with: pip install pylint)\n\n"
            
            QMessageBox.information(
                self,
                "Quality Report",
                report
            )
            
            self.projects_status.setText("Quality report generated")
            
        except FileNotFoundError:
            QMessageBox.warning(
                self,
                "Quality Tools Not Available",
                "Required tools not installed.\n\n"
                "Install with:\n"
                "  pip install coverage ruff pylint"
            )
        except Exception as error:
            QMessageBox.critical(
                self,
                "Quality Report Error",
                str(error)
            )

    def _refresh_session_list(self):
        """Refresh the session list in the UI."""
        if self.chat_session_manager is None:
            return
        
        self.chat_sessions_list.clear()
        sessions = self.chat_session_manager.list_sessions()
        
        for session in sessions:
            name = session.get("name", "Unknown")
            created = session.get("created", "")
            msg_count = session.get("message_count", 0)
            self.chat_sessions_list.addItem(f"{name} ({msg_count} msgs, {created})")

    def on_session_selected(self):
        """Handle session selection."""
        pass

    def save_chat_session(self):
        """Save the current chat history as a session."""
        if self.chat_session_manager is None:
            QMessageBox.warning(
                self,
                "Session Manager Not Available",
                "Chat session manager is not initialized."
            )
            return
        
        # Get current chat history
        history_text = self.chat_history.toPlainText()
        if not history_text.strip():
            QMessageBox.information(
                self,
                "No Chat History",
                "Chat history is empty. Nothing to save."
            )
            return
        
        # Ask for session name
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(
            self,
            "Save Session",
            "Enter session name:"
        )
        
        if not ok or not name.strip():
            return
        
        # Parse messages from history
        messages = []
        lines = history_text.split('\n')
        current_role = None
        current_content = []
        
        for line in lines:
            if line.startswith('User:') or line.startswith('Пользователь:'):
                if current_role and current_content:
                    messages.append({
                        "role": current_role,
                        "content": '\n'.join(current_content).strip(),
                    })
                current_role = "user"
                current_content = [line.split(':', 1)[1].strip() if ':' in line else '']
            elif line.startswith('AI:') or line.startswith('AI:') or line.startswith('Assistant:'):
                if current_role and current_content:
                    messages.append({
                        "role": current_role,
                        "content": '\n'.join(current_content).strip(),
                    })
                current_role = "assistant"
                current_content = [line.split(':', 1)[1].strip() if ':' in line else '']
            elif current_role:
                current_content.append(line)
        
        if current_role and current_content:
            messages.append({
                "role": current_role,
                "content": '\n'.join(current_content).strip(),
            })
        
        if not messages:
            messages = [
                {"role": "user", "content": history_text[:1000]},
            ]
        
        result = self.chat_session_manager.save_session(name.strip(), messages)
        
        if result.get("success"):
            QMessageBox.information(
                self,
                "Session Saved",
                f"Session '{name.strip()}' saved with {len(messages)} messages."
            )
            self._refresh_session_list()
        else:
            QMessageBox.critical(
                self,
                "Save Failed",
                f"Failed to save session:\n{result.get('error', 'Unknown error')}"
            )

    def load_selected_session(self):
        """Load the selected session into chat history."""
        if self.chat_session_manager is None:
            QMessageBox.warning(
                self,
                "Session Manager Not Available",
                "Chat session manager is not initialized."
            )
            return
        
        selected = self.chat_sessions_list.selectedItems()
        if not selected:
            QMessageBox.information(
                self,
                "No Session Selected",
                "Please select a session to load."
            )
            return
        
        session_text = selected[0].text()
        sessions = self.chat_session_manager.list_sessions()
        
        for session in sessions:
            if session.get("name") in session_text:
                result = self.chat_session_manager.load_session(Path(session["path"]))
                
                if result.get("success"):
                    session_data = result.get("session", {})
                    messages = session_data.get("messages", [])
                    
                    # Build history text
                    history = f"SESSION: {session_data.get('name', 'Unknown')}\n"
                    history += f"MESSAGES: {len(messages)}\n"
                    history += "=" * 50 + "\n\n"
                    
                    for msg in messages:
                        role = msg.get("role", "unknown").upper()
                        content = msg.get("content", "")
                        history += f"{role}:\n{content}\n\n"
                    
                    self.chat_history.setPlainText(history)
                    
                    QMessageBox.information(
                        self,
                        "Session Loaded",
                        f"Loaded session '{session_data.get('name', '')}' with {len(messages)} messages."
                    )
                else:
                    QMessageBox.critical(
                        self,
                        "Load Failed",
                        f"Failed to load session:\n{result.get('error', 'Unknown error')}"
                    )
                break

    def delete_selected_session(self):
        """Delete the selected session."""
        if self.chat_session_manager is None:
            QMessageBox.warning(
                self,
                "Session Manager Not Available",
                "Chat session manager is not initialized."
            )
            return
        
        selected = self.chat_sessions_list.selectedItems()
        if not selected:
            QMessageBox.information(
                self,
                "No Session Selected",
                "Please select a session to delete."
            )
            return
        
        session_text = selected[0].text()
        sessions = self.chat_session_manager.list_sessions()
        
        for session in sessions:
            if session.get("name") in session_text:
                confirm = QMessageBox.question(
                    self,
                    "Confirm Delete",
                    f"Delete session '{session.get('name', '')}'?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No
                )
                
                if confirm == QMessageBox.Yes:
                    result = self.chat_session_manager.delete_session(Path(session["path"]))
                    
                    if result.get("success"):
                        self._refresh_session_list()
                        QMessageBox.information(
                            self,
                            "Session Deleted",
                            "Session deleted successfully."
                        )
                    else:
                        QMessageBox.critical(
                            self,
                            "Delete Failed",
                            f"Failed to delete session:\n{result.get('error', 'Unknown error')}"
                        )
                break

    def closeEvent(self, event):
        active_tasks = []

        workers = (
            ("EXE build", "exe_build_worker"),
            ("Project tests", "test_worker"),
            ("Project auto-repair", "repair_worker"),
            ("AI Team", "team_worker"),
            ("Project export", "team_export_worker"),
            ("AI Chat", "chat_worker"),
            ("Ollama health check", "ollama_worker"),
        )

        for label, attribute in workers:
            worker = getattr(self, attribute, None)
            if worker is None:
                continue
            try:
                if worker.isRunning():
                    active_tasks.append(label)
            except RuntimeError:
                continue

        if active_tasks:
            QMessageBox.warning(
                self,
                self.language_manager.get("close.tasks_title"),
                self.language_manager.get("close.tasks_body") + chr(10) * 2
                + chr(10).join(active_tasks),
            )
            event.ignore()
            return

        event.accept()

