import html
import logging
import sys
import threading
from pathlib import Path

from app.core._path_utils import APP_ROOT  # noqa: F401
from app.core._path_utils import _is_link  # noqa: F401
from PySide6.QtCore import Qt, QThread, QUrl, QTimer, Signal  # noqa: F401
from PySide6.QtGui import QDesktopServices, QFont  # noqa: F401
from PySide6.QtWidgets import (  # noqa: F401
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QMainWindow, QMessageBox, QPushButton,
    QScrollArea, QSizePolicy, QStackedWidget, QTabWidget, QTextEdit, QVBoxLayout, QWidget)
from PySide6.QtWidgets import QInputDialog  # noqa: F401

try:
    from app.core.chat_service import ChatService
    from app.core.git_manager import GitManager
    from app.core.language_manager import LanguageManager
    from app.core.ollama_config import get_api_url, get_model, get_tags_url, load_config  # noqa: F401
    from app.core.project_service import ProjectService
    from app.ui.__init__ import __version__
    from app.ui.style import LIGHT_STYLE, STYLE, THEMES
    from app.worker.exe_builder import EXEBuilderWorker  # noqa: F401
    from app.worker.export import ProjectExportWorker  # noqa: F401
    from app.worker.ollama import OllamaHealthWorker, OllamaWorker
    from app.worker.repair import RepairApplyWorker, RepairPrepareWorker  # noqa: F401
    from app.worker.team import TeamWorker  # noqa: F401
    from app.worker.test_runner import TestRunnerWorker  # noqa: F401
except ImportError:
    _ui_dir = Path(__file__).resolve().parent
    if str(_ui_dir) not in sys.path:
        sys.path.insert(0, str(_ui_dir))
    from core.language_manager import LanguageManager
    from core.ollama_config import get_api_url, get_model, get_tags_url, load_config  # noqa: F401
    from worker.exe_builder import EXEBuilderWorker  # noqa: F401
    from worker.export import ProjectExportWorker  # noqa: F401
    from worker.ollama import OllamaHealthWorker, OllamaWorker
    from worker.repair import RepairApplyWorker, RepairPrepareWorker  # noqa: F401
    from worker.team import TeamWorker  # noqa: F401
    from worker.test_runner import TestRunnerWorker  # noqa: F401

    __version__ = "1.7.1"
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

        # Enable global shortcut interception (skip if not available in this PySide6 build).
        try:
            self.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        except AttributeError:
            pass

        # --- Hotkeys ---
        save_action = self.addAction(
            self.language_manager.get("hotkey.save_session", "Сохранить сессию")
        )
        save_action.setShortcut(Qt.Key.Key_S | Qt.KeyboardModifier.ControlModifier)
        save_action.triggered.connect(self._on_hotkey_save)

        test_action = self.addAction(
            self.language_manager.get("hotkey.run_tests", "Запустить тесты")
        )
        test_action.setShortcut(Qt.Key.Key_R | Qt.KeyboardModifier.ControlModifier)
        test_action.triggered.connect(self._on_hotkey_tests)

        build_action = self.addAction(
            self.language_manager.get("hotkey.build_exe", "Собрать EXE")
        )
        build_action.setShortcut(Qt.Key.Key_B | Qt.KeyboardModifier.ControlModifier)
        build_action.triggered.connect(self._on_hotkey_build)

        root = QWidget()
        self.setCentralWidget(root)
        main = QHBoxLayout(root)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFixedWidth(235)
        sidebar_outer = QVBoxLayout(self.sidebar)
        sidebar_outer.setContentsMargins(0, 0, 0, 0)
        sidebar_outer.setSpacing(0)

        # Scrollable sidebar content area
        self.sidebar_scroll = QScrollArea()
        self.sidebar_scroll.setWidgetResizable(True)
        self.sidebar_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.sidebar_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.sidebar_scroll.setFrameShape(QFrame.NoFrame)

        self.sidebar_content = QWidget()
        side = QVBoxLayout(self.sidebar_content)
        side.setContentsMargins(16, 25, 16, 18)
        side.setSpacing(8)

        logo = QLabel("BLACK AI")
        logo.setObjectName("Logo")
        side.addWidget(logo)

        # Version badge
        self.version_badge = QLabel(f"v{__version__}")
        self.version_badge.setObjectName("Subtitle")
        self.version_badge.setAlignment(Qt.AlignCenter)
        self.version_badge.setStyleSheet("font-size: 7pt; color: #75849b;")
        side.addWidget(self.version_badge)

        self.subtitle = QLabel(self.language_manager.get("app.subtitle"))
        self.subtitle.setObjectName("Subtitle")
        side.addWidget(self.subtitle)
        side.addSpacing(10)

        # Notifications bell
        self.notifications_btn = QPushButton("🔔")
        self.notifications_btn.setObjectName("NotificationsBtn")
        self.notifications_btn.setFixedSize(32, 32)
        self.notifications_btn.setToolTip("Notifications")
        self.notifications_btn.clicked.connect(self._show_notifications)
        side.addWidget(self.notifications_btn)
        self.notification_count = 0
        self._notification_history: list[dict] = []
        # Thread locks for shared state
        self._notification_lock = threading.Lock()
        self._repair_lock = threading.Lock()
        self._worker_lock = threading.Lock()
        self._project_lock = threading.Lock()

        # Search box
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍 Search pages...")
        self.search_input.setObjectName("SearchBox")
        self.search_input.setMinimumHeight(32)
        self.search_input.textChanged.connect(self._filter_nav_buttons)
        side.addWidget(self.search_input)
        side.addSpacing(8)

        self.stack = QStackedWidget()
        self.pages = {}
        self.page_labels = {}
        self.nav_buttons = []

        # Buttons from ProjectsPage (used by test/repair methods)
        self.run_tests_button = None
        self.prepare_repair_button = None
        self.cancel_repair_button = None
        self.apply_repair_button = None
        self.ollama_check_button = None

        # Initialize project service (used by Projects page)
        self.projects_root = APP_ROOT / "projects"
        self.project_service = ProjectService(
            projects_root=self.projects_root,
            backups_dir=APP_ROOT / "data" / "backups",
            language_manager=self.language_manager,
        )
        self.staged_project_files = {}
        self._project_tags_cache: dict[str, list[str]] = {}
        self._project_filter_timer = QTimer()
        self._project_filter_timer.setSingleShot(True)
        self._project_filter_timer.setInterval(300)
        self._project_filter_timer.timeout.connect(self._filter_projects)

        # Project backup service
        self._backup_service = None
        self._init_backup_service()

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
        nav_items = [
            ("Dashboard", "Dashboard"),
            ("AI Chat", "AI Chat"),
            ("AI Team", "AI Team"),
            ("Projects", "Projects"),
            ("Build Center", "Build Center"),
            ("File Manager", "File Manager"),
            ("Terminal", "Terminal"),
            ("Templates", "Templates"),
            ("Environments", "Environments"),
            ("Dependency Scanner", "Dependency Scanner"),
            ("Git Branches", "Git Branches"),
            ("Tasks", "Tasks"),
            ("Diagnostics", "Diagnostics"),
            ("Settings", "Settings"),
            ("Changelog", "Changelog"),
        ]

        for name, page_name in nav_items:
            btn = QPushButton(name)
            btn.setObjectName("Nav")
            btn.setCheckable(True)
            btn.clicked.connect(lambda checked, name=page_name: self.open_page(name))
            side.addWidget(btn)
            self.nav_buttons.append((page_name, btn))

        side.addStretch()

        # Theme toggle button
        self.theme_toggle_btn = QPushButton("🌙 Тёмная тема")
        self.theme_toggle_btn.setObjectName("ThemeToggle")
        self.theme_toggle_btn.setFixedHeight(36)
        self.theme_toggle_btn.clicked.connect(self._toggle_theme)
        side.addWidget(self.theme_toggle_btn)

        # Bottom label
        bottom_label = QLabel("DEVELOPMENT TEAM")
        bottom_label.setObjectName("Muted")
        bottom_label.setAlignment(Qt.AlignCenter)
        side.addWidget(bottom_label)

        # Initialize theme toggle button text
        self._init_theme_toggle()

        # Register F1 shortcut for shortcuts dialog
        self._register_shortcuts()

        # Add sidebar content to scroll area, then to sidebar frame
        self.sidebar_scroll.setWidget(self.sidebar_content)
        sidebar_outer.addWidget(self.sidebar_scroll)

        # Add sidebar and stack to main layout
        main.addWidget(self.sidebar)
        main.addWidget(self.stack, 1)

        # Status Bar
        self.status_bar = self.statusBar()
        self.status_bar.setObjectName("StatusBar")
        self.status_bar.setStyleSheet("""
            QStatusBar {
                background: #101520;
                color: #8190a6;
                border-top: 1px solid #202a3a;
                font-size: 9pt;
            }
            QStatusBar QLabel {
                color: #8190a6;
                padding: 2px 8px;
            }
        """)
        self.status_page_label = QLabel("Dashboard")
        self.status_page_label.setObjectName("StatusPage")
        self.status_version_label = QLabel(f"v{__version__}")
        self.status_version_label.setObjectName("StatusVersion")
        self.status_ollama_label = QLabel("● Ollama: Checking...")
        self.status_ollama_label.setObjectName("StatusOllama")
        self.status_bar.addWidget(self.status_page_label, 1)
        self.status_bar.addPermanentWidget(self.status_version_label)
        self.status_bar.addPermanentWidget(self.status_ollama_label)

        # Check for updates on startup (async — don't block UI)
        QTimer.singleShot(1000, self._check_updates_on_startup)

        # Chat session manager
        self.chat_session_manager = None
        self._init_chat_session_manager()

        # Detect Windows theme and apply automatically
        self._detect_windows_theme()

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
        except Exception as exc:
            logger.warning("Chat session manager failed: %s", exc)
            self.chat_session_manager = None

        # Initialize chat service
        self.chat_service = ChatService(
            session_manager=self.chat_session_manager,
            language_manager=self.language_manager,
        )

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

        scroll.setWidget(content)
        outer_layout.addWidget(scroll)

        self.pages[title] = page
        self.stack.addWidget(page)
        return layout

    def _quick_commit(self):
        """Quick commit of current project."""
        selected = self._projects_page.projects_list.selectedItems()
        if not selected:
            QMessageBox.information(self, "Info", "No project selected for commit.")
            return
        name = self._get_selected_project_name()
        if not name:
            return
        message, ok = QInputDialog.getText(
            self, "Quick Commit", "Commit message:"
        )
        if not ok or not message.strip():
            return
        try:
            git = GitManager(self.projects_root / name)
            git.add_all()
            git.commit(message.strip())
            QMessageBox.information(self, "Success", f"Committed: {name}")
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Commit failed:\n{e}")

    def _open_recent_project(self, path):
        """Open a selected recent project from Dashboard."""
        from pathlib import Path

        project_path = Path(path)
        if not project_path.exists():
            QMessageBox.warning(self, "Error", f"Project not found:\n{path}")
            return

        # Navigate to Projects page and select the project
        self.open_page("Projects")
        # Update the projects list filter to show this project
        for i in range(self._projects_page.projects_list.count()):
            item = self._projects_page.projects_list.item(i)
            if item.text() == path.name:
                self._projects_page.projects_list.setCurrentItem(item)
                break

    def _add_recent_project_from_dialog(self, path):
        """Add a project selected via file dialog to recent list."""
        from pathlib import Path

        project_path = Path(path)
        if project_path.exists() and project_path.is_dir():
            self._dashboard_page.add_recent_project(str(project_path))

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
        # Dashboard page — replaced by DashboardPage widget
        from .pages.dashboard_page import DashboardPage

        dashboard_page = DashboardPage(
            parent=self,
            language_manager=self.language_manager,
            app_root=APP_ROOT,
        )
        self._dashboard_page = dashboard_page
        self.dashboard_refresh_button = dashboard_page.refresh_button
        self.dashboard_card_labels = dashboard_page.card_labels
        self._status_card_labels = dashboard_page.status_card_labels
        self._milestone_card_labels = dashboard_page.milestone_card_labels
        self.dashboard_refresh_button.clicked.connect(self.run_dashboard_diagnostics)

        # Connect Recent Projects signals
        dashboard_page.recent_project_opened.connect(self._open_recent_project)
        dashboard_page.recent_project_added.connect(self._add_recent_project_from_dialog)
        dashboard_page.recent_projects_cleared.connect(dashboard_page.clear_recent_projects)

        layout = self.make_page("Dashboard", "Локальная AI-среда разработки | Windows workstation")
        layout.addWidget(dashboard_page)

        # Quick Actions bar — only on Dashboard
        actions_layout = QHBoxLayout()
        actions_layout.setSpacing(10)

        run_tests_btn = QPushButton("🧪 Run Tests")
        run_tests_btn.setObjectName("Action")
        run_tests_btn.clicked.connect(self._on_hotkey_tests)
        actions_layout.addWidget(run_tests_btn)

        build_btn = QPushButton("📦 Build EXE")
        build_btn.setObjectName("Action")
        build_btn.clicked.connect(self._on_hotkey_build)
        actions_layout.addWidget(build_btn)

        commit_btn = QPushButton("💾 Commit")
        commit_btn.setObjectName("Action")
        commit_btn.clicked.connect(self._quick_commit)
        actions_layout.addWidget(commit_btn)

        actions_layout.addStretch()
        layout.addLayout(actions_layout)

        # AI Chat page — replaced by ChatPage widget
        from .pages.chat_page import ChatPage

        chat_page = ChatPage(
            parent=self,
            language_manager=self.language_manager,
            session_manager=self.chat_session_manager,
        )
        self._chat_page = chat_page
        self.chat_sessions_list = chat_page.sessions_list
        self.chat_save_session_button = chat_page.save_session_button
        self.chat_load_session_button = chat_page.load_session_button
        self.chat_delete_session_button = chat_page.delete_session_button
        self.chat_history = chat_page.history
        self.chat_input = chat_page.input
        self.chat_send = chat_page.send_button
        self.chat_note = None  # Note label is inside ChatPage
        self.chat_save_session_button.clicked.connect(self.save_chat_session)
        self.chat_load_session_button.clicked.connect(self.load_selected_session)
        self.chat_delete_session_button.clicked.connect(self.delete_selected_session)
        self.chat_input.returnPressed.connect(self.send_message)
        self.chat_send.clicked.connect(self.send_message)
        self.chat_sessions_list.itemSelectionChanged.connect(self.on_session_selected)
        layout = self.make_page("AI Chat", "Рабочее пространство общения с локальными моделями")
        layout.addWidget(chat_page)

        descriptions = {
            "AI Team": "Управление ролями и задачами AI-агентов.",
            "Projects": "Создание и управление проектами.",
            "Build Center": "Сборка Windows EXE и установщиков.",
            "File Manager": "Файлы, папки и рабочие пространства.",
            "Terminal": "Консоль для выполнения команд.",
            "Templates": "Шаблоны проектов для быстрого старта.",
            "Environments": "Управление виртуальными окружениями.",
            "Dependency Scanner": "Проверка уязвимостей зависимостей.",
            "Git Branches": "Управление ветками Git.",
            "Tasks": "Планирование и отслеживание задач.",
            "Diagnostics": "Проверка Python, Ollama, GPU и окружения.",
            "Settings": "Настройки приложения и локальных моделей.",
            "Changelog": "История изменений и обновлений.",
        }

        self.module_placeholder_labels = []

        for name, description in descriptions.items():
            page_layout = self.make_page(name, description)

            if name == "AI Team":
                from .pages.team_page import TeamPage

                team_widget = QWidget()
                page_layout.addWidget(team_widget, 1)
                self._team_page = TeamPage(
                    parent=team_widget,
                    language_manager=self.language_manager,
                )
                continue

            if name == "Build Center":
                from .pages.build_page import BuildPage

                build_widget = QWidget()
                page_layout.addWidget(build_widget, 1)
                self._build_page = BuildPage(
                    parent=build_widget,
                    language_manager=self.language_manager,
                    app_root=APP_ROOT,
                )
                continue

            if name == "Projects":
                from .pages.projects_page import ProjectsPage

                projects_widget = QWidget()
                page_layout.addWidget(projects_widget, 1)
                self._projects_page = ProjectsPage(
                    parent=projects_widget,
                    language_manager=self.language_manager,
                    project_service=self.project_service,
                    app_root=APP_ROOT,
                )
                # Wire up buttons from ProjectsPage to MainWindow
                self.run_tests_button = self._projects_page.run_tests_button
                self.prepare_repair_button = self._projects_page.prepare_repair_button
                self.cancel_repair_button = self._projects_page.cancel_repair_button
                self.apply_repair_button = self._projects_page.apply_repair_button
                # Connect debounce-filter to search, tag filter, and has-tests checkbox
                self._projects_page.project_search_input.textChanged.connect(self._project_filter_timer.start)
                self._projects_page.project_tag_filter.currentIndexChanged.connect(self._project_filter_timer.start)
                self._projects_page.project_has_tests_filter.toggled.connect(self._project_filter_timer.start)
                # Connect page buttons to MainWindow methods
                self._projects_page.run_tests_button.clicked.connect(self.run_project_tests)
                self._projects_page.projects_validate_button.clicked.connect(self.validate_selected_project)
                self._projects_page.projects_quality_button.clicked.connect(self.run_code_quality_check)
                continue

            if name == "Settings":
                from .pages.settings_page import SettingsPage

                settings_widget = QWidget()
                page_layout.addWidget(settings_widget, 1)
                self._settings_page = SettingsPage(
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
                self._diag_page = DiagnosticsPage(
                    parent=diag_widget,
                    language_manager=self.language_manager,
                )
                continue

            if name == "Changelog":
                from .pages.changelog_page import ChangelogPage

                changelog_widget = QWidget()
                page_layout.addWidget(changelog_widget, 1)
                self._changelog_page = ChangelogPage(
                    parent=changelog_widget,
                    language_manager=self.language_manager,
                    app_root=APP_ROOT,
                )
                continue

            if name == "File Manager":
                from .pages.file_explorer_page import FileExplorerPage

                fm_widget = QWidget()
                page_layout.addWidget(fm_widget, 1)
                self._file_manager_page = FileExplorerPage(
                    parent=fm_widget,
                    language_manager=self.language_manager,
                    project_service=self.project_service,
                )
                continue

            if name == "Terminal":
                from .pages.terminal_panel_page import TerminalPanel

                term_widget = QWidget()
                page_layout.addWidget(term_widget, 1)
                self._terminal_page = TerminalPanel(
                    parent=term_widget,
                    working_dir=str(APP_ROOT),
                    language_manager=self.language_manager,
                )
                continue

            if name == "Templates":
                from .pages.template_library_page import TemplateLibrary

                tmpl_widget = QWidget()
                page_layout.addWidget(tmpl_widget, 1)
                self._template_page = TemplateLibrary(
                    parent=tmpl_widget,
                    language_manager=self.language_manager,
                )
                # Connect template project creation to projects refresh
                self._template_page.project_created.connect(self._on_template_project_created)
                continue

            if name == "Environments":
                from .pages.environment_manager_page import EnvironmentManager

                env_widget = QWidget()
                page_layout.addWidget(env_widget, 1)
                self._env_manager_page = EnvironmentManager(
                    parent=env_widget,
                    language_manager=self.language_manager,
                )
                continue

            if name == "Dependency Scanner":
                from .pages.dependency_scanner_page import DependencyScanner

                dep_widget = QWidget()
                page_layout.addWidget(dep_widget, 1)
                self._dep_scanner_page = DependencyScanner(
                    parent=dep_widget,
                    language_manager=self.language_manager,
                )
                continue

            if name == "Git Branches":
                from .pages.git_branch_manager_page import GitBranchManager

                git_widget = QWidget()
                page_layout.addWidget(git_widget, 1)
                self._git_branch_page = GitBranchManager(
                    parent=git_widget,
                    language_manager=self.language_manager,
                )
                continue

            if name == "Tasks":
                from .pages.tasks_page import TasksPage

                tasks_widget = QWidget()
                page_layout.addWidget(tasks_widget, 1)
                self._tasks_page = TasksPage(
                    parent=tasks_widget,
                    language_manager=self.language_manager,
                )
                continue

            module_card = self.card(name.upper(), self.language_manager.get("module.placeholder"))
            module_labels = module_card.findChildren(QLabel)
            self.module_placeholder_labels.append((module_labels[0], module_labels[1], name))
            page_layout.addWidget(module_card)
            page_layout.addStretch()

        # Populate page_labels for navigation translation
        self.page_labels = {
            "Dashboard": ("Dashboard", "Dashboard"),
            "AI Chat": ("AI Chat", "AI Чат"),
            "AI Team": ("AI Team", "AI Команда"),
            "Projects": ("Projects", "Проекты"),
            "Build Center": ("Build Center", "Центр сборки"),
            "File Manager": ("File Manager", "Файловый менеджер"),
            "Terminal": ("Terminal", "Терминал"),
            "Templates": ("Templates", "Шаблоны"),
            "Environments": ("Environments", "Окружения"),
            "Dependency Scanner": ("Dependency Scanner", "Сканер зависимостей"),
            "Git Branches": ("Git Branches", "Ветки Git"),
            "Tasks": ("Tasks", "Задачи"),
            "Diagnostics": ("Diagnostics", "Диагностика"),
            "Settings": ("Settings", "Настройки"),
            "Changelog": ("Changelog", "История изменений"),
        }

        # Translation map for page labels (separate from QLabel objects)
        self._page_translations = {
            "Dashboard": {"title": "Dashboard", "description": "page.dashboard.description"},
            "AI Chat": {"title": "AI Chat", "description": "page.ai_chat.description"},
            "AI Team": {"title": "AI Team", "description": "page.ai_team.description"},
            "Projects": {"title": "Projects", "description": "page.projects.description"},
            "Build Center": {"title": "Build Center", "description": "page.build_center.description"},
            "File Manager": {"title": "File Manager", "description": "page.file_manager.description"},
            "Terminal": {"title": "Terminal", "description": "page.terminal.description"},
            "Templates": {"title": "Templates", "description": "page.templates.description"},
            "Environments": {"title": "Environments", "description": "page.environments.description"},
            "Dependency Scanner": {"title": "Dependency Scanner", "description": "page.dependency_scanner.description"},
            "Git Branches": {"title": "Git Branches", "description": "page.git_branches.description"},
            "Tasks": {"title": "Tasks", "description": "page.tasks.description"},
            "Diagnostics": {"title": "Diagnostics", "description": "page.diagnostics.description"},
            "Settings": {"title": "Settings", "description": "page.settings.description"},
            "Changelog": {"title": "Changelog", "description": "page.changelog.description"},
        }

    def show_selected_project(self):
        with self._project_lock:
            self._refresh_repair_controls()
            name = self._get_selected_project_name()
            if self._projects_page is not None:
                self._projects_page.project_details.setPlainText(
                    self.project_service.show_project_details(name)
                )

    def _on_template_project_created(self, project_path: str):
        """Handle project created from template — refresh projects list."""
        try:
            self.refresh_projects()
            if self._projects_page is not None:
                from PySide6.QtWidgets import QListWidgetItem

                projects = self.project_service.refresh_projects()
                if project_path:
                    proj_name = Path(project_path).name
                    if proj_name in projects:
                        # Switch to Projects page and select the new project
                        self.open_page("Projects")
                        for i in range(self._projects_page.projects_list.count()):
                            item = self._projects_page.projects_list.item(i)
                            if item.text() == proj_name:
                                self._projects_page.projects_list.setCurrentItem(item)
                                self.show_selected_project()
                                break
        except Exception as exc:
            logger.warning("Failed to refresh projects after template creation: %s", exc)

    def refresh_projects(self):
        """Refresh the projects list from disk."""
        with self._project_lock:
            try:
                projects = self.project_service.refresh_projects()
            except Exception:
                projects = []

            if self._projects_page is not None:
                self._projects_page.projects_list.clear()

                for folder in projects:
                    self._projects_page.projects_list.addItem(folder)

                # Populate tag filter from project profiles
                self._populate_tags(projects)

                self._projects_page.projects_status.setText(
                    self.language_manager.get("projects.found_count").format(count=len(projects))
                )
        except (OSError, RuntimeError, PermissionError) as error:
            logger.error("Failed to refresh projects: %s", error)
            if self._projects_page is not None:
                self._projects_page.projects_list.clear()
                self._projects_page.projects_status.setText("Unable to read projects: " + str(error))

    def _populate_tags(self, project_names: list[str]) -> None:
        """Populate the tag filter dropdown from project profiles and cache tags.

        Uses in-memory cache to avoid repeated disk reads on every filter change.
        Cache is invalidated when projects list changes.
        """
        from app.core.project_profile import ProjectProfile

        self._project_tags_cache = {}
        all_tags: set[str] = set()
        for name in project_names:
            proj_path = self.projects_root / name
            try:
                profile = ProjectProfile.load(proj_path)
                tags = profile.tags
                self._project_tags_cache[name] = tags
                all_tags.update(tags)
            except Exception:
                self._project_tags_cache[name] = []

        if self._projects_page is None:
            return

        current = self._projects_page.project_tag_filter.currentText()
        self._projects_page.project_tag_filter.clear()
        self._projects_page.project_tag_filter.addItem(
            self.language_manager.get("projects.all_tags", "ВСЕ ТЕГИ")
        )
        for tag in sorted(all_tags):
            self._projects_page.project_tag_filter.addItem(tag)
        idx = self._projects_page.project_tag_filter.findText(current)
        if idx >= 0:
            self._projects_page.project_tag_filter.setCurrentIndex(idx)

    def _filter_projects(self) -> None:
        """Filter the projects list by name, tags, and test presence."""
        if self._projects_page is None:
            return

        search_text = self._projects_page.project_search_input.text().strip().lower()
        selected_tag = self._projects_page.project_tag_filter.currentText()
        all_tags_label = self.language_manager.get("projects.all_tags", "ВСЕ ТЕГИ")
        if selected_tag == all_tags_label:
            selected_tag = ""
        has_tests_only = self._projects_page.project_has_tests_filter.isChecked()

        # Save current selection
        selected_name = self._get_selected_project_name()

        # Re-populate from full list
        with self._project_lock:
            try:
                all_projects = self.project_service.refresh_projects()
            except Exception:
                return

            self._projects_page.projects_list.clear()
            filtered: list[str] = []

            for name in all_projects:
                # Name filter
                if search_text and search_text not in name.lower():
                    continue

                # Tag filter (use cache)
                if selected_tag:
                    project_tags = self._project_tags_cache.get(name, [])
                    if selected_tag not in project_tags:
                        continue

                # Has tests filter
                if has_tests_only:
                    try:
                        details = self.project_service.show_project_details(name)
                        if "No files found" in details or not details.strip():
                            continue
                        # Check for test files
                        proj_path = self.projects_root / name
                        test_dir = proj_path / "tests"
                        if not test_dir.is_dir():
                            continue
                        if not any(f.name.startswith("test_") and f.suffix == ".py" for f in test_dir.iterdir()):
                            continue
                    except Exception:
                        continue

                filtered.append(name)
                self._projects_page.projects_list.addItem(name)

            # Restore selection if still visible
            if selected_name and selected_name in filtered:
                self._projects_page.projects_list.setCurrentRow(filtered.index(selected_name))

            self._projects_page.projects_status.setText(
                self.language_manager.get("projects.filtered_count").format(count=len(filtered), total=len(all_projects))
        )

    def _get_selected_project_name(self) -> str | None:
        """Safely get the selected project name from the projects list."""
        if self._projects_page is None:
            return None
        selected = self._projects_page.projects_list.selectedItems()
        if not selected:
            return None
        return selected[0].text()

    def run_project_tests(self):
        name = self._get_selected_project_name()
        if name is None:
            QMessageBox.warning(
                self,
                self.language_manager.get("projects.no_selection_title"),
                self.language_manager.get("projects.no_selection_body"),
            )
            return

        self._start_project_tests(name)

    @staticmethod
    def _package_contains_tests(files):
        for filename in files:
            path = Path(filename)
            if (
                len(path.parts) >= 2
                and path.parts[0].casefold() == "tests"
                and path.name.casefold().startswith("test")
                and path.suffix.casefold() == ".py"
            ):
                return True
        return False

    def _start_project_tests(self, name, generated=False):
        with self._worker_lock:
            result = self.project_service.start_project_tests(name)

            if not result.get("success"):
                error = result.get("error", "Unknown error")
                if "blocked" in error.lower():
                    QMessageBox.critical(
                        self,
                        self.language_manager.get("repair.critical_title"),
                        self.language_manager.get("repair.blocked_body"),
                    )
                elif "pending" in error.lower():
                    QMessageBox.information(
                        self,
                        self.language_manager.get("repair.pending_title"),
                        self.language_manager.get("repair.pending_body"),
                    )
                elif "running" in error.lower():
                    QMessageBox.information(
                        self,
                        self.language_manager.get("tests.running_title"),
                        self.language_manager.get("tests.running_body"),
                    )
                elif "no_tests" in error.lower():
                    self._projects_page.projects_status.setText(error)
                    if generated:
                        self.team_status.setText(error)
                    else:
                        QMessageBox.information(
                            self,
                            self.language_manager.get("tests.no_tests_title"),
                            error,
                        )
                return

            worker = result["worker"]
            needs_install = result.get("needs_install", False)

        with self._worker_lock:
            answer = QMessageBox.question(
                self,
                self.language_manager.get("tests.confirm_title"),
                self.language_manager.get("tests.confirm_body").format(name=name),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )

            if answer != QMessageBox.Yes:
                if generated:
                    self.team_status.setText(self.language_manager.get("tests.skipped_status").format(name=name))
                return

            if needs_install:
                install_answer = QMessageBox.question(
                    self,
                    self.language_manager.get("tests.dependencies_confirm_title"),
                    self.language_manager.get("tests.dependencies_confirm_body").format(name=name),
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                if install_answer != QMessageBox.Yes:
                    self._projects_page.projects_status.setText(self.language_manager.get("tests.dependencies_skipped").format(name=name))
                    if generated:
                        self.team_status.setText(self.language_manager.get("tests.dependencies_skipped").format(name=name))
                    return

            self.run_tests_button.setEnabled(False)
            self._projects_page.projects_status.setText(self.language_manager.get("tests.running_status").format(name=name))
            if generated:
                self.team_test_project = name
                self.team_status.setText(self.language_manager.get("tests.running_status").format(name=name))

            worker.completed.connect(self._on_project_tests_completed)
            worker.failed.connect(self._on_project_tests_error)
            worker.finished.connect(self._on_project_tests_worker_finished)
            worker.start()

    def _on_project_tests_completed(self, name, result, report_path):
        with self._worker_lock:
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
                message = message[:10000] + "\n\n[" + self.language_manager.get("tests.output_truncated") + "]"

            if result["success"]:
                QMessageBox.information(self, self.language_manager.get("tests.passed_title"), message)
            else:
                QMessageBox.warning(
                    self,
                    self.language_manager.get(
                        "tests.sandbox_unavailable" if result["status"] == "SANDBOX_UNAVAILABLE" else "tests.failed_title"
                    ),
                    message,
                )

            self._projects_page.projects_status.setText(
                self.language_manager.get("tests.finished_status").format(name=name, status=result["status"])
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
        with self._worker_lock:
            self._projects_page.projects_status.setText(self.language_manager.get("tests.failed_status").format(name=name))
            if getattr(self, "team_test_project", None) == name:
                self.team_status.setText(self.language_manager.get("tests.failed_status").format(name=name))
                self.team_test_project = None
            QMessageBox.critical(self, self.language_manager.get("tests.error_title"), error)

    def _on_project_tests_worker_finished(self):
        with self._worker_lock:
            self.project_service.reset_state()
            self._refresh_repair_controls()

    def prepare_project_repair(self):
        with self._repair_lock:
            selected = self._projects_page.projects_list.selectedItems()
            if not selected:
                QMessageBox.warning(
                    self,
                    self.language_manager.get("projects.no_selection_title"),
                    self.language_manager.get("projects.no_selection_body"),
                )
                return

            name = self._get_selected_project_name()

            # Auto-backup before repair
            if hasattr(self, "_backup_service") and self._backup_service:
                projects_root = self.projects_root
                project_path = projects_root / name
                if project_path.exists():
                    self._backup_service.auto_backup_before_repair(project_path, name)

            result = self.project_service.prepare_repair(name)

            if not result.get("success"):
                error = result.get("error", "Unknown error")
                if "blocked" in error.lower():
                    QMessageBox.critical(
                        self,
                        self.language_manager.get("repair.critical_title"),
                        self.language_manager.get("repair.blocked_body"),
                    )
                elif "pending" in error.lower():
                    QMessageBox.information(
                        self,
                        self.language_manager.get("repair.pending_title"),
                        self.language_manager.get("repair.pending_body"),
                    )
                elif "active_test" in error.lower():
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

            self._projects_page.projects_status.setText(self.language_manager.get("repair.preparing_status").format(name=name))

            worker = result["worker"]
            worker.completed.connect(self._on_repair_prepare_completed)
            worker.failed.connect(self._on_repair_prepare_error)
            worker.finished.connect(self._on_repair_worker_finished)
            worker.start()

    def _on_repair_prepare_completed(self, manager, result):
        with self._repair_lock:
            status = result.get("status", "UNKNOWN")
            name = self.project_service.repair_project_name

            if status == "PATCH_READY" and manager is not None:
                self.project_service.repair_manager = manager

                preview = result.get("preview") or {}
                changes = preview.get("changes") or []
                details = []

                for change in changes:
                    details.append(
                        "FILE: " + str(change.get("path", "")) + "\n"
                        "ACTION: " + str(change.get("action", "")) + "\n"
                        "EXPECTED SHA256: " + str(change.get("expected_sha256", "")) + "\n"
                        "NEW SHA256: " + str(change.get("new_sha256", "")) + "\n" + str(change.get("diff", "")) + "\n"
                    )

                diff_text = "\n".join(details)
                if len(diff_text) > 30000:
                    diff_text = diff_text[:30000] + "\n[Preview truncated]"

                dialog = QMessageBox(self)
                dialog.setIcon(QMessageBox.Information)
                dialog.setWindowTitle(self.language_manager.get("repair.preview_title"))
                dialog.setText(self.language_manager.get("repair.preview_ready").format(count=len(changes)))
                dialog.setDetailedText(diff_text or self.language_manager.get("repair.empty_preview"))
                dialog.setStandardButtons(QMessageBox.Ok)
                dialog.exec()

                self._projects_page.projects_status.setText(self.language_manager.get("repair.patch_ready_status").format(name=name or ""))
                self.prepare_repair_button.setEnabled(False)
                self.cancel_repair_button.setEnabled(True)
                self.apply_repair_button.setEnabled(True)
                self.run_tests_button.setEnabled(False)
                return

            self.project_service.repair_manager = None
            self.project_service.repair_project_name = None
            self.prepare_repair_button.setEnabled(True)
            self.cancel_repair_button.setEnabled(False)
            self.apply_repair_button.setEnabled(False)
            self.run_tests_button.setEnabled(True)

            self._projects_page.projects_status.setText(self.language_manager.get("repair.result_status").format(status=status))
            QMessageBox.information(
                self,
                self.language_manager.get("repair.result_title"),
                str(result),
            )

    def _on_repair_prepare_error(self, manager, error):
        with self._repair_lock:
            self.project_service.repair_manager = None
            self.project_service.repair_project_name = None
            self.prepare_repair_button.setEnabled(True)
            self.cancel_repair_button.setEnabled(False)
            self.apply_repair_button.setEnabled(False)
            self.run_tests_button.setEnabled(True)

            self._projects_page.projects_status.setText(self.language_manager.get("repair.error_status"))
            QMessageBox.critical(
                self,
                self.language_manager.get("repair.error_title"),
                str(error),
            )

    def _on_repair_worker_finished(self):
        with self._repair_lock:
            self.project_service.reset_state()

            pending = self.project_service.is_repair_pending()

            if pending:
                self._refresh_repair_controls()
                return

            selected_name = self._get_selected_project_name()
            blocked = selected_name in self.project_service.repair_blocked_projects

            self.run_tests_button.setEnabled(not blocked)
            self.prepare_repair_button.setEnabled(not blocked)
            self.cancel_repair_button.setEnabled(False)
            self.apply_repair_button.setEnabled(False)

    def cancel_project_repair(self):
        with self._repair_lock:
            result = self.project_service.cancel_repair()

            if not result.get("success"):
                QMessageBox.critical(
                    self,
                    self.language_manager.get("repair.error_title"),
                    result.get("error", "Unknown error"),
                )
                return

            self.prepare_repair_button.setEnabled(True)
            self.cancel_repair_button.setEnabled(False)
            self.apply_repair_button.setEnabled(False)
            self.run_tests_button.setEnabled(True)

            self._projects_page.projects_status.setText(self.language_manager.get("repair.cancelled_status"))

    def apply_project_repair(self):
        with self._repair_lock:
            result = self.project_service.apply_repair()

            if not result.get("success"):
                QMessageBox.information(
                    self,
                    self.language_manager.get("repair.pending_title"),
                    self.language_manager.get("repair.no_pending_body"),
                )
                return

            answer = QMessageBox.question(
                self,
                self.language_manager.get("repair.apply_confirm_title"),
                self.language_manager.get("repair.apply_confirm_body").format(
                    name=self.project_service.repair_project_name
                ),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return

            self.run_tests_button.setEnabled(False)
            self.prepare_repair_button.setEnabled(False)
            self.cancel_repair_button.setEnabled(False)
            self.apply_repair_button.setEnabled(False)

            self._projects_page.projects_status.setText(
                self.language_manager.get("repair.applying_status").format(name=self.project_service.repair_project_name)
            )

            worker = result["worker"]
            worker.completed.connect(self._on_repair_apply_completed)
            worker.failed.connect(self._on_repair_apply_error)
            worker.finished.connect(self._on_repair_worker_finished)
            worker.start()

    def _on_repair_apply_completed(self, result):
        with self._repair_lock:
            status = result.get("status", "UNKNOWN")
            name = self.project_service.repair_project_name or ""

            if status in ("CRITICAL_ROLLBACK_FAILURE", "CRITICAL_STATE_CHECK_FAILURE"):
                if name:
                    self.project_service.repair_blocked_projects.add(name)

                self.project_service.repair_manager = None
                self.project_service.repair_project_name = None

                self.run_tests_button.setEnabled(False)
                self.prepare_repair_button.setEnabled(False)
                self.cancel_repair_button.setEnabled(False)
                self.apply_repair_button.setEnabled(False)

                self._projects_page.projects_status.setText(self.language_manager.get("repair.critical_status").format(name=name))

                QMessageBox.critical(
                    self,
                    self.language_manager.get("repair.critical_title"),
                    str(result) + "\n\n" + self.language_manager.get("repair.blocked_body"),
                )
                return

            if status in ("REPAIRED", "ROLLED_BACK"):
                self.project_service.repair_manager = None
                self.project_service.repair_project_name = None
            elif (
                self.project_service.repair_manager is not None
                and getattr(self.project_service.repair_manager, "pending", None) is None
            ):
                self.project_service.repair_manager = None
                self.project_service.repair_project_name = None

            pending = self.project_service.is_repair_pending()

            self.prepare_repair_button.setEnabled(not pending)
            self.cancel_repair_button.setEnabled(pending)
            self.apply_repair_button.setEnabled(pending)
            self.run_tests_button.setEnabled(not pending)

            self._projects_page.projects_status.setText(self.language_manager.get("repair.result_status").format(status=status))

            QMessageBox.information(
                self,
                self.language_manager.get("repair.result_title"),
                str(result),
            )

    def _on_repair_apply_error(self, error):
        with self._repair_lock:
            name = self.project_service.repair_project_name

            if name:
                self.project_service.repair_blocked_projects.add(name)

            self.project_service.repair_manager = None
            self.project_service.repair_project_name = None

            self.run_tests_button.setEnabled(False)
            self.prepare_repair_button.setEnabled(False)
            self.cancel_repair_button.setEnabled(False)
            self.apply_repair_button.setEnabled(False)

            self._projects_page.projects_status.setText(self.language_manager.get("repair.critical_status").format(name=name or ""))

            QMessageBox.critical(
                self,
                self.language_manager.get("repair.critical_title"),
                str(error) + "\n\n" + self.language_manager.get("repair.blocked_body"),
            )

    def run_code_quality_check(self):
        selected = self._projects_page.projects_list.selectedItems()

        if not selected:
            QMessageBox.warning(
                self,
                self.language_manager.get("projects.no_selection_title"),
                self.language_manager.get("projects.no_selection_body"),
            )
            return

        name = self._get_selected_project_name()
        result = self.project_service.run_code_quality_check(name)

        if not result.get("success"):
            QMessageBox.critical(self, self.language_manager.get("quality.error"), result.get("error", "Unknown error"))
            return

        result_data = result["result"]
        report_path = result["report_path"]
        issues = result_data.get("issues", [])
        lines = [
            f"{self.language_manager.get('quality.project')}: {name}",
            f"{self.language_manager.get('quality.files_checked')}: {result_data['checked_files']}",
            f"{self.language_manager.get('quality.errors')}: {result_data['errors']}",
            f"{self.language_manager.get('quality.warnings')}: {result_data['warnings']}",
            f"{self.language_manager.get('quality.info')}: {result_data['info']}",
            "",
            f"{self.language_manager.get('quality.report')}:",
            report_path,
            "",
            f"{self.language_manager.get('quality.findings')}:",
        ]

        for item in issues[:12]:
            lines.append(f"[{item['severity'].upper()}] " f"{item['file']}:{item['line']} " f"{item['code']}")
            lines.append(f"  {item['message']}")
            lines.append(f"  {self.language_manager.get('quality.fix')}: " f"{item['recommendation']}")

        if len(issues) > 12:
            count = len(issues) - 12
            if self.language_manager.get_language() == "ru":
                lines.append(f"... и ещё {count} находок.")
            else:
                lines.append(f"... and {count} more findings.")

        if not issues:
            lines.append(self.language_manager.get("quality.no_issues"))

        message = "\n".join(lines)

        if result_data["errors"] or result_data["warnings"]:
            QMessageBox.warning(self, self.language_manager.get("quality.title"), message)
        else:
            QMessageBox.information(self, self.language_manager.get("quality.title"), message)

        self._projects_page.projects_status.setText(self.language_manager.get("quality.finished").format(name=name))

    def validate_selected_project(self):
        selected = self._projects_page.projects_list.selectedItems()

        if not selected:
            QMessageBox.warning(
                self,
                self.language_manager.get("projects.no_selection_title"),
                self.language_manager.get("projects.no_selection_body"),
            )
            return

        name = self._get_selected_project_name()
        result = self.project_service.validate_project(name)

        if not result.get("success"):
            QMessageBox.critical(
                self, self.language_manager.get("projects.validation_error"), result.get("error", "Unknown error")
            )
            return

        result_data = result["result"]
        report_path = result["report_path"]
        errors = result_data.get("errors", [])
        if errors:
            message = "\n".join(str(item) for item in errors)
            QMessageBox.warning(
                self,
                self.language_manager.get("projects.validation_errors"),
                self.language_manager.get("projects.checked_files").format(count=result_data.get("checked_files", 0))
                + "\n\n"
                + message
                + "\n\n"
                + self.language_manager.get("projects.report").format(path=report_path),
            )
        else:
            QMessageBox.information(
                self,
                self.language_manager.get("projects.validation_success"),
                self.language_manager.get("projects.validation_finished").format(name=name)
                + "\n"
                + self.language_manager.get("projects.checked_files").format(count=result_data.get("checked_files", 0))
                + "\n"
                + self.language_manager.get("projects.no_syntax_errors")
                + "\n\n"
                + self.language_manager.get("projects.report").format(path=report_path),
            )

        self._projects_page.projects_status.setText(self.language_manager.get("projects.validation_finished").format(name=name))

    def retranslate_ui(self, show_saved=False):
        manager = self.language_manager

        if hasattr(self, "subtitle"):
            self.subtitle.setText(manager.get("app.subtitle"))
        if hasattr(self, "ollama_check_button") and self.ollama_check_button is not None:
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
            # Skip if labels are strings (translation map) instead of QLabel objects
            if isinstance(labels, tuple) and len(labels) == 2 and isinstance(labels[0], str):
                continue
            heading, description = labels
            key = nav_keys.get(page_name)
            if key and hasattr(heading, 'setText'):
                heading.setText(manager.get(key))
            description_key = description_keys.get(page_name)
            if description_key and hasattr(description, 'setText'):
                description.setText(manager.get(description_key))

        for title_label, detail_label, page_name in getattr(self, "module_placeholder_labels", []):
            key = nav_keys.get(page_name)
            if key:
                title_label.setText(manager.get(key))
            detail_label.setText(manager.get("module.placeholder"))

        if show_saved:
            if self.settings_status is not None:
                self.settings_status.setText(manager.get("settings.language_saved"))

        for role, output in getattr(self, "team_outputs", {}).items():
            if not output.toPlainText():
                output.setPlaceholderText(manager.get("team.output_placeholder"))

    def open_page(self, name):
        self.stack.setCurrentWidget(self.pages[name])
        for page_name, button in self.nav_buttons:
            button.setChecked(page_name == name)
        # Update status bar
        if hasattr(self, 'status_page_label'):
            self.status_page_label.setText(name)

    def update_ollama_status(self, status: str, detail: str = ""):
        """Update Ollama status in status bar and sidebar."""
        self.ollama_status = status
        color = {"online": "#4ade80", "offline": "#f87171", "checking": "#fbbf24"}.get(status, "#8190a6")
        text = f"● Ollama: {status.title()}"
        if detail:
            text += f" | {detail}"
        self.ollama_label.setText(text)
        self.ollama_label.setStyleSheet(f"color: {color}; padding: 8px;")
        if hasattr(self, 'status_ollama_label'):
            self.status_ollama_label.setText(text)
            self.status_ollama_label.setStyleSheet(f"color: {color};")

    def send_message(self):
        worker = getattr(self, "chat_worker", None)
        if worker is not None and worker.isRunning():
            return

        message = self.chat_input.text().strip()
        if not message:
            return

        # Check Ollama availability — fallback to cloud if unavailable
        if not hasattr(self, "_ai_fallback_service") or self._ai_fallback_service is None:
            from app.core.ai_fallback import AIFallbackService
            self._ai_fallback_service = AIFallbackService()

        ollama_ok = self._ai_fallback_service.check_ollama_availability()

        if not ollama_ok:
            # Show fallback dialog
            options = self._ai_fallback_service.get_fallback_options()
            available = [o for o in options if o["has_key"]]

            if not available:
                # No cloud providers configured — show helpful message
                self.chat_history.append(
                    "<span style='color:#f87171'>⚠️ Ollama не запущен.</span><br>"
                    "<span style='color:#e8bd63'>BLACK AI:</span> Локальный ИИ недоступен. "
                    "Установите Ollama или настройте облачный API ключ в Settings."
                )
                self.chat_input.clear()
                self.chat_input.setEnabled(True)
                return

            # Build provider list for dialog
            provider_names = [f"{o['name']}" for o in available]
            provider_info = "\n".join(
                f"• {o['name']}: {o['trial_info']}" for o in available
            )

            from PySide6.QtWidgets import QInputDialog
            provider_choice, ok = QInputDialog.getItem(
                self,
                "Локальный ИИ недоступен",
                f"Ollama не запущен. Выберите облачный провайдер:\n\n{provider_info}",
                provider_names,
                0,
                False,
            )

            if not ok or not provider_choice:
                # User cancelled
                self.chat_input.clear()
                self.chat_input.setEnabled(True)
                return

            # Route to cloud provider
            provider_map = {o["name"]: o for o in available}
            provider_data = provider_map[provider_choice]

            self.chat_history.append(f"<b style='color:#65d8ff'>YOU:</b> {html.escape(message)}")
            if hasattr(self, "_chat_page") and self._chat_page:
                self._chat_page.track_message("user", message)
            self.chat_history.append(
                f"<span style='color:#e8bd63'>BLACK AI ({provider_data['name']}):</span> " +
                self.language_manager.get("chat.generating")
            )
            self.chat_input.clear()
            self.chat_input.setEnabled(False)

            # Use OllamaWorker but with cloud routing (it will fail, but we handle it)
            # Instead, directly call cloud provider
            from app.core.provider_chat_service import ProviderChatService
            from app.core.model_manager import ModelManager

            data_dir = Path(__file__).resolve().parents[3] / "data"
            model_manager = ModelManager(data_dir)
            chat_service = ProviderChatService(model_manager=model_manager, language_manager=self.language_manager)

            # Create a simple cloud worker
            class CloudChatWorker(QThread):
                result = Signal(str)
                finished = Signal()
                failed = Signal(str)

                def __init__(self, provider_name, message, chat_service):
                    super().__init__()
                    self.provider_name = provider_name
                    self.message = message
                    self.chat_service = chat_service

                def run(self):
                    import asyncio

                    def _run():
                        provider_map = {
                            "OpenAI": "openai",
                            "Anthropic": "anthropic",
                            "Google Gemini": "gemini",
                        }
                        provider_key = provider_map.get(self.provider_name, "openai")

                        # Get or create a profile for this provider
                        profiles = model_manager.list_profiles(enabled_only=False)
                        profile = None
                        for p in profiles:
                            if p.get("provider", "").lower() == provider_key:
                                profile = p
                                break

                        if not profile:
                            # Create minimal profile
                            profile = {
                                "name": f"cloud_{provider_key}",
                                "provider": provider_key,
                                "model_name": "gpt-4o" if provider_key == "openai" else "claude-3.5-sonnet" if provider_key == "anthropic" else "gemini-2.0-flash",
                                "api_url": None,
                                "temperature": 0.7,
                                "max_tokens": 4096,
                                "num_ctx": 4096,
                            }
                            model_manager.create_profile(profile)

                        messages = [{"role": "user", "content": self.message}]
                        result = asyncio.run(self.chat_service.chat(profile["name"], messages))

                        if result.get("success"):
                            self.result.emit(result["response"], self.provider_name)
                        else:
                            self.failed.emit(result.get("error", "Unknown error"))

                    # Replace asyncio.run() with new_event_loop to avoid conflict with PySide6's event loop
                    loop = asyncio.new_event_loop()
                    try:
                        asyncio.set_event_loop(loop)
                        loop.run_until_complete(_run())
                    finally:
                        loop.close()

            cloud_worker = CloudChatWorker(provider_choice, message, chat_service)
            cloud_worker.result.connect(self.handle_chat_result)
            cloud_worker.finished.connect(self.chat_finished)
            cloud_worker.failed.connect(lambda error: self._handle_chat_error(error))
            cloud_worker.start()
            self.chat_worker = cloud_worker
            return

        # Ollama is available — use normal flow
        self.chat_history.append(f"<b style='color:#65d8ff'>YOU:</b> {html.escape(message)}")
        # Track message for auto-save
        if hasattr(self, "_chat_page") and self._chat_page:
            self._chat_page.track_message("user", message)
        self.chat_history.append(
            "<span style='color:#e8bd63'>BLACK AI:</span> " + self.language_manager.get("chat.generating")
        )
        self.chat_input.clear()
        self.chat_input.setEnabled(False)

        self.chat_worker = OllamaWorker(message)
        self.chat_worker.result.connect(self.handle_chat_result)
        self.chat_worker.finished.connect(self.chat_finished)
        self.chat_worker.start()

    def _handle_chat_error(self, error: str):
        """Handle chat error gracefully."""
        safe_error = html.escape(error).replace("\n", "<br>")
        self.chat_history.append(f"<span style='color:#f87171'>[ERROR] {safe_error}</span>")
        self.chat_input.setEnabled(True)
        self.chat_input.setFocus()

    def handle_chat_result(self, answer, provider_name="QWEN CODER"):
        safe_answer = html.escape(answer).replace("\n", "<br>")
        self.chat_history.append(f"<b style='color:#65df9a'>{html.escape(provider_name)}:</b><br>{safe_answer}")

    def chat_finished(self):
        if self.chat_worker is not None:
            self.chat_worker.quit()
            self.chat_worker.wait(3000)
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
                self.dashboard_card_labels["LOCAL AI"].setText(f"{model_name} ({ol.get('model_count', 0)} models)")
                self.dashboard_card_labels["LOCAL AI"].setStyleSheet("color: #4ade80;")
            else:
                self.dashboard_card_labels["LOCAL AI"].setText(ol.get("message", "Offline"))
                self.dashboard_card_labels["LOCAL AI"].setStyleSheet("color: #f87171;")

            # Update GPU
            gpu = data.get("gpu", {})
            if gpu.get("detected"):
                self.dashboard_card_labels["GPU"].setText(f"{gpu.get('name', 'GPU')} — {gpu.get('vram', '')}")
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
            self.dashboard_card_labels["PYTHON"].setText(f"{py.get('version', '?')} — {py.get('platform', '?')}")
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

        except Exception as e:
            logger.error("Dashboard diagnostics update failed: %s", e, exc_info=True)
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
            self.dashboard_card_labels["LOCAL AI"].setText(f"{detail} (Online)")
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
        text = self.language_manager.get(status_keys.get(self.ollama_status, "ollama.status_error"))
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
            self.language_manager.get(tooltip_keys[self.ollama_status]) if self.ollama_status in tooltip_keys else ""
        )
        if self.ollama_status in {"offline", "error"} and self.ollama_detail:
            tooltip += "\n" + self.ollama_detail
        self.ollama_label.setText("● " + text)
        self.ollama_label.setStyleSheet(f"color: {colors.get(self.ollama_status, '#ff7272')}; padding: 8px;")
        self.ollama_label.setToolTip(tooltip)

    def apply_theme(self, theme: str) -> None:
        """Apply a theme+style to the entire application."""
        from app.core.app_settings import get_style

        style_name = get_style()
        theme_map = THEMES.get(theme, {})
        # If saved style not in current themes, fall back to default
        if style_name not in theme_map:
            style_name = "default"
        style_map = theme_map.get(style_name, theme_map.get("default", STYLE))
        self.setStyleSheet(style_map)
        self._current_theme = theme

    def _toggle_theme(self):
        """Toggle between dark and light theme."""
        from app.core.app_settings import set_theme, get_theme

        current_theme = get_theme()
        new_theme = "light" if current_theme == "dark" else "dark"
        set_theme(new_theme)
        self._current_theme = new_theme
        if new_theme == "dark":
            self.theme_toggle_btn.setText("☀️ Светлая тема")
        else:
            self.theme_toggle_btn.setText("🌙 Тёмная тема")
        self.apply_theme(new_theme)

    def _detect_windows_theme(self):
        """Detect Windows system theme and apply accordingly."""
        try:
            import winreg

            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            )
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            winreg.CloseKey(key)

            # AppsUseLightTheme = 1 means light mode, 0 means dark mode
            if value == 1:
                from app.core.app_settings import set_theme, get_theme

                set_theme("light")
                self.theme_toggle_btn.setText("☀️ Светлая тема")
            else:
                from app.core.app_settings import set_theme, get_theme

                set_theme("dark")
                self.theme_toggle_btn.setText("🌙 Тёмная тема")
        except (OSError, FileNotFoundError):
            # Default to dark theme if detection fails
            from app.core.app_settings import set_theme, get_theme

            set_theme("dark")
            self.theme_toggle_btn.setText("🌙 Тёмная тема")
        self.apply_theme(get_theme())

    def _init_theme_toggle(self):
        """Initialize theme toggle button based on current style."""
        from app.core.app_settings import get_theme

        theme = get_theme()
        if theme == "light":
            self.theme_toggle_btn.setText("☀️ Светлая тема")
        else:
            self.theme_toggle_btn.setText("🌙 Тёмная тема")

    def _check_updates_on_startup(self):
        """Check for updates on startup (if auto-check is enabled)."""
        from app.core.app_settings import get_setting
        from app.core.updater import check_for_updates, set_auto_check

        auto_check = get_setting("app.auto_check_updates", True)
        if not auto_check:
            return

        try:
            update = check_for_updates(timeout=5)
            if update and update.is_available:
                self._show_update_dialog(update)
        except Exception:
            pass  # Silent fail on startup

    def _show_update_dialog(self, update):
        """Show update available dialog."""
        from app.ui.main_window_actions import show_update_dialog
        show_update_dialog(self, update)

    def _start_update_download(self, update, dialog):
        """Start downloading and installing update."""
        from app.ui.main_window_actions import _download_update
        _download_update(self, update, dialog)

    def _init_backup_service(self):
        """Initialize ProjectBackupService if not already done."""
        if self._backup_service is None:
            from app.core.project_backup import ProjectBackupService

            self._backup_service = ProjectBackupService(backups_dir=self.projects_root.parent / "data" / "project_backups")

    def _filter_nav_buttons(self, pattern):
        """Filter navigation buttons by search pattern."""
        pattern = pattern.lower().strip()
        for page_name, btn in self.nav_buttons:
            if not pattern:
                btn.setVisible(True)
            else:
                btn.setVisible(pattern in page_name.lower())

    def _show_shortcuts_dialog(self):
        """Show keyboard shortcuts dialog."""
        dialog = QDialog(self)
        dialog.setWindowTitle("Keyboard Shortcuts")
        dialog.setObjectName("ShortcutsDialog")
        dialog.resize(500, 400)
        layout = QVBoxLayout(dialog)

        title = QLabel("Keyboard Shortcuts")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        shortcuts_text = QTextEdit()
        shortcuts_text.setReadOnly(True)
        shortcuts_text.setHtml("""
        <table style="width:100%; border-collapse: collapse;">
            <tr style="border-bottom: 1px solid #253246;">
                <td style="padding: 8px; font-weight: bold;">Save Session</td>
                <td style="padding: 8px; text-align: right;"><kbd>Ctrl+S</kbd></td>
            </tr>
            <tr style="border-bottom: 1px solid #253246;">
                <td style="padding: 8px; font-weight: bold;">Run Tests</td>
                <td style="padding: 8px; text-align: right;"><kbd>Ctrl+R</kbd></td>
            </tr>
            <tr style="border-bottom: 1px solid #253246;">
                <td style="padding: 8px; font-weight: bold;">Build EXE</td>
                <td style="padding: 8px; text-align: right;"><kbd>Ctrl+B</kbd></td>
            </tr>
            <tr style="border-bottom: 1px solid #253246;">
                <td style="padding: 8px; font-weight: bold;">Show Shortcuts</td>
                <td style="padding: 8px; text-align: right;"><kbd>F1</kbd></td>
            </tr>
            <tr>
                <td style="padding: 8px; font-weight: bold;">Theme Toggle</td>
                <td style="padding: 8px; text-align: right;">Button in sidebar</td>
            </tr>
        </table>
        """)
        shortcuts_text.setMinimumHeight(250)
        layout.addWidget(shortcuts_text)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(dialog.accept)
        layout.addWidget(close_btn)

        dialog.exec()

    def _register_shortcuts(self):
        """Register F1 and Ctrl+Shift+F shortcuts."""
        try:
            from PySide6.QtCore import QKeyCombination

            shortcuts_action = self.addAction("Show Shortcuts")
            shortcuts_action.setShortcut(Qt.Key.Key_F1)
            shortcuts_action.triggered.connect(self._show_shortcuts_dialog)

            # Ctrl+Shift+F for full-text search
            key_comb = QKeyCombination(
                Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier,
                Qt.Key.Key_F
            )
            search_action = self.addAction("Full Text Search")
            search_action.setShortcut(key_comb)
            search_action.triggered.connect(self._show_full_text_search)
        except AttributeError:
            pass

    def _show_full_text_search(self):
        """Show full-text search dialog."""
        from PySide6.QtWidgets import QDialog, QFormLayout, QPlainTextEdit

        dialog = QDialog(self)
        dialog.setWindowTitle("ПОИСК ПО ФАЙЛАМ (Ctrl+Shift+F)")
        dialog.resize(600, 500)
        layout = QVBoxLayout(dialog)

        # Search input
        form = QFormLayout()
        search_input = QLineEdit()
        search_input.setPlaceholderText("Введите текст для поиска...")
        form.addRow("Текст:", search_input)

        case_checkbox = QCheckBox("Учитывать регистр")
        form.addRow("", case_checkbox)

        layout.addLayout(form)

        # Search button
        search_btn = QPushButton("ПОИСК")
        search_btn.setObjectName("Action")
        layout.addWidget(search_btn)

        # Results list
        results_list = QListWidget()
        results_list.setMinimumHeight(300)
        layout.addWidget(results_list)

        # Status
        status_label = QLabel("")
        status_label.setObjectName("Muted")
        layout.addWidget(status_label)

        def do_search():
            query = search_input.text().strip()
            if not query:
                return

            # Get selected project or workspace root
            selected = self._projects_page.projects_list.selectedItems() if hasattr(self, "_projects_page") else []
            if selected:
                search_dir = self.projects_root / selected[0].text()
            else:
                search_dir = APP_ROOT

            if not search_dir.is_dir():
                status_label.setText("Папка не найдена")
                return

            status_label.setText("Поиск...")
            results_list.clear()

            from app.core.full_text_search import FullTextSearchWorker

            worker = FullTextSearchWorker(search_dir, query, case_sensitive=case_checkbox.isChecked())
            worker.result_found.connect(lambda r: results_list.addItem(
                f"{r['file']}:{r['line_number']} | {r['line_text']}"
            ))
            worker.search_complete.connect(lambda total: status_label.setText(
                f"Найдено совпадений: {total}"
            ))
            worker.finished.connect(lambda: status_label.setText(
                f"Поиск завершён. Найдено: {total}"
            ))
            worker.start()

        search_btn.clicked.connect(do_search)
        dialog.exec()

    def _show_notifications(self):
        """Show notifications dialog with real history."""
        from app.ui.main_window_actions import show_notifications_dialog
        show_notifications_dialog(self)

    def add_notification(self, message: str, icon: str = "ℹ️", category: str = "general"):
        """Add a notification message to the real notification system."""
        from app.ui.main_window_actions import add_notification as _add_notif
        _add_notif(self, message, icon, category)

    def _show_breadcrumbs(self, path: list):
        """Show breadcrumbs widget (placeholder for now)."""
        pass

    def git_commit_project(self):
        """Commit changes in the selected project."""
        selected = self._projects_page.projects_list.selectedItems()
        if not selected:
            return

        name = self._get_selected_project_name()

        # Ask for commit message
        message, ok = QInputDialog.getText(
            self,
            self.language_manager.get("git.commit_title", "Git Commit Message"),
            self.language_manager.get("git.commit_prompt", "Enter commit message:"),
        )

        if not ok or not message.strip():
            return

        try:
            git = GitManager(self.projects_root / name)
            result = git.commit(message.strip())
            if result.get("success"):
                self._projects_page.projects_status.setText(f"Committed: {message.strip()}")
                QMessageBox.information(
                    self,
                    self.language_manager.get("git.commit_title", "Git Commit"),
                    f"Changes committed successfully.\nStatus: {result.get('status', 'unknown')}",
                )
            else:
                QMessageBox.warning(
                    self,
                    self.language_manager.get("git.commit_title", "Git Commit"),
                    f"Failed to commit:\n{result.get('error', 'Unknown error')}",
                )
        except Exception as error:
            QMessageBox.critical(self, self.language_manager.get("git.error_title", "Git Error"), str(error))

    def git_status_project(self):
        """Show git status of the selected project."""
        selected = self._projects_page.projects_list.selectedItems()
        if not selected:
            return

        name = self._get_selected_project_name()

        try:
            git = GitManager(self.projects_root / name)
            result = git.get_status()

            if not result.get("is_repo", False):
                QMessageBox.information(
                    self,
                    self.language_manager.get("git.status_title", "Git Status"),
                    self.language_manager.get("git.not_repo", "Project is not a git repository."),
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
                status_text += self.language_manager.get("git.clean", "Working tree is clean.")

            QMessageBox.information(self, self.language_manager.get("git.status_title", "Git Status"), status_text)
        except Exception as error:
            QMessageBox.critical(self, self.language_manager.get("git.error_title", "Git Error"), str(error))

    def git_log_project(self):
        """Show git log of the selected project."""
        selected = self._projects_page.projects_list.selectedItems()
        if not selected:
            return

        name = self._get_selected_project_name()

        try:
            git = GitManager(self.projects_root / name)
            result = git.get_log(max_count=20)

            if not result.get("is_repo", False):
                QMessageBox.information(
                    self,
                    self.language_manager.get("git.log_title", "Git Log"),
                    self.language_manager.get("git.not_repo", "Project is not a git repository."),
                )
                return

            commits = result.get("commits", [])
            if not commits:
                QMessageBox.information(
                    self,
                    self.language_manager.get("git.log_title", "Git Log"),
                    self.language_manager.get("git.no_commits", "No commits found."),
                )
                return

            log_text = f"Last {len(commits)} commits:\n\n"
            for commit in commits:
                log_text += f"Commit: {commit['hash'][:8]}\n"
                log_text += f"Author: {commit['author']}\n"
                log_text += f"Date: {commit['date']}\n"
                log_text += f"Message: {commit['message']}\n\n"

            QMessageBox.information(self, self.language_manager.get("git.log_title", "Git Log"), log_text)
        except Exception as error:
            QMessageBox.critical(self, self.language_manager.get("git.error_title", "Git Error"), str(error))

    def git_diff_project(self):
        """Show git diff of the selected project."""
        selected = self._projects_page.projects_list.selectedItems()
        if not selected:
            return

        name = self._get_selected_project_name()

        try:
            git = GitManager(self.projects_root / name)
            result = git.get_diff("HEAD")

            if not result.get("is_repo", False):
                QMessageBox.information(
                    self,
                    self.language_manager.get("git.diff_title", "Git Diff"),
                    self.language_manager.get("git.not_repo", "Project is not a git repository."),
                )
                return

            if not result.get("has_diff", False):
                QMessageBox.information(
                    self,
                    self.language_manager.get("git.diff_title", "Git Diff"),
                    self.language_manager.get("git.no_diff", "No differences from HEAD."),
                )
                return

            diff_text = result.get("diff", "")
            if len(diff_text) > 30000:
                diff_text = diff_text[:30000] + "\n\n[Diff truncated...]"

            QMessageBox.information(self, self.language_manager.get("git.diff_title", "Git Diff"), diff_text)
        except Exception as error:
            QMessageBox.critical(self, self.language_manager.get("git.error_title", "Git Error"), str(error))

    def git_rollback_project(self):
        """Rollback the selected project to a specific commit."""
        selected = self._projects_page.projects_list.selectedItems()
        if not selected:
            return

        name = self._get_selected_project_name()

        # Get commit history
        try:
            git = GitManager(self.projects_root / name)
            log_result = git.get_log(max_count=10)

            if not log_result.get("is_repo", False):
                QMessageBox.information(
                    self,
                    self.language_manager.get("git.rollback_title", "Git Rollback"),
                    self.language_manager.get("git.not_repo", "Project is not a git repository."),
                )
                return

            commits = log_result.get("commits", [])
            if not commits:
                QMessageBox.information(
                    self,
                    self.language_manager.get("git.rollback_title", "Git Rollback"),
                    self.language_manager.get("git.no_commits", "No commits found to rollback to."),
                )
                return

            # Show commit list for selection
            commit_list = []
            for commit in commits:
                commit_list.append(f"{commit['hash'][:8]} - {commit['message']}")

            item, ok = QInputDialog.getItem(
                self,
                self.language_manager.get("git.rollback_title", "Git Rollback"),
                self.language_manager.get("git.rollback_select", "Select commit to rollback to:"),
                commit_list,
                0,
                False,
            )

            if not ok or not item:
                return

            # Extract commit hash
            commit_hash = item.split(" - ")[0]

            # Confirm rollback
            confirm = QMessageBox.question(
                self,
                self.language_manager.get("git.rollback_confirm", "Confirm Rollback"),
                self.language_manager.get(
                    "git.rollback_confirm_body",
                    "Rollback project '{name}' to commit {hash}?\n\nThis will discard all uncommitted changes!",
                ).format(name=name, hash=commit_hash),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )

            if confirm != QMessageBox.Yes:
                return

            result = git.rollback(commit_hash)

            if result.get("success"):
                QMessageBox.information(
                    self,
                    self.language_manager.get("git.rollback_title", "Git Rollback"),
                    f"Successfully rolled back to {commit_hash}.",
                )
                self._projects_page.projects_status.setText(f"Rolled back to {commit_hash}")
                self.refresh_projects()
            else:
                QMessageBox.critical(
                    self,
                    self.language_manager.get("git.rollback_title", "Git Rollback"),
                    f"Failed to rollback:\n{result.get('error', 'Unknown error')}",
                )

        except Exception as error:
            QMessageBox.critical(self, self.language_manager.get("git.error_title", "Git Error"), str(error))

    def run_coverage_analysis(self):
        """Run coverage analysis on the selected project."""
        selected = self._projects_page.projects_list.selectedItems()
        if not selected:
            return

        name = self._get_selected_project_name()

        self._projects_page.projects_status.setText(f"Running coverage analysis for {name}...")

        try:
            from app.core.coverage_analyzer import CoverageAnalyzer

            analyzer = CoverageAnalyzer(self.projects_root)
            result = analyzer.run_coverage(name)

            if not result.get("success"):
                QMessageBox.warning(
                    self,
                    self.language_manager.get("coverage.error_title", "Coverage Analysis Failed"),
                    f"Failed to run coverage:\n{result.get('error', 'Unknown error')}\n\n"
                    f"Message: {result.get('message', '')}",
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

            QMessageBox.information(self, self.language_manager.get("coverage.title", "Coverage Analysis"), report)

            self._projects_page.projects_status.setText(f"Coverage analysis complete: {overall_pct}%")

        except FileNotFoundError:
            QMessageBox.warning(
                self,
                self.language_manager.get("coverage.not_available", "Coverage Not Available"),
                self.language_manager.get(
                    "coverage.install_hint", "Coverage module not installed.\n\nInstall with: pip install coverage"
                ),
            )
        except Exception as error:
            QMessageBox.critical(self, self.language_manager.get("coverage.error_title", "Coverage Error"), str(error))

    def generate_quality_report(self):
        """Generate comprehensive quality report for the selected project."""
        selected = self._projects_page.projects_list.selectedItems()
        if not selected:
            return

        name = self._get_selected_project_name()

        self._projects_page.projects_status.setText(f"Generating quality report for {name}...")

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

            QMessageBox.information(self, self.language_manager.get("quality.report_title", "Quality Report"), report)

            self._projects_page.projects_status.setText("Quality report generated")

        except FileNotFoundError:
            QMessageBox.warning(
                self,
                self.language_manager.get("quality.tools_not_available", "Quality Tools Not Available"),
                self.language_manager.get(
                    "quality.install_hint",
                    "Required tools not installed.\n\nInstall with:\n  pip install coverage ruff pylint",
                ),
            )
        except Exception as error:
            QMessageBox.critical(
                self, self.language_manager.get("quality.error_title", "Quality Report Error"), str(error)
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
        history_text = self.chat_history.toPlainText()

        result = self.chat_service.save_session(history_text, "default")

        if not result.get("success"):
            QMessageBox.critical(
                self,
                self.language_manager.get("session.save_failed", "Save Failed"),
                result.get("error", "Unknown error"),
            )
            return

        # Ask for session name
        name, ok = QInputDialog.getText(
            self,
            self.language_manager.get("session.save_title", "Save Session"),
            self.language_manager.get("session.save_prompt", "Enter session name:"),
        )

        if not ok or not name.strip():
            return

        result = self.chat_service.save_session(history_text, name.strip())

        if result.get("success"):
            QMessageBox.information(
                self, self.language_manager.get("session.saved", "Session Saved"), result["message"]
            )
            self._refresh_session_list()
        else:
            QMessageBox.critical(
                self,
                self.language_manager.get("session.save_failed", "Save Failed"),
                result.get("error", "Unknown error"),
            )

    def load_selected_session(self):
        """Load the selected session into chat history."""
        selected = self.chat_sessions_list.selectedItems()
        if not selected:
            QMessageBox.information(
                self,
                self.language_manager.get("session.no_selection", "No Session Selected"),
                self.language_manager.get("session.no_selection_body", "Please select a session to load."),
            )
            return

        session_text = selected[0].text()
        sessions = self.chat_service.list_sessions()

        for session in sessions:
            if session.get("name") in session_text:
                result = self.chat_service.load_session(Path(session["path"]))

                if result.get("success"):
                    self.chat_history.setPlainText(result["history"])

                    QMessageBox.information(
                        self,
                        self.language_manager.get("session.loaded", "Session Loaded"),
                        self.language_manager.get("session.loaded_body").format(
                            name=result["session_name"], count=result["message_count"]
                        ),
                    )
                else:
                    QMessageBox.critical(
                        self,
                        self.language_manager.get("session.load_failed", "Load Failed"),
                        result.get("error", "Unknown error"),
                    )
                break

    def delete_selected_session(self):
        """Delete the selected session."""
        selected = self.chat_sessions_list.selectedItems()
        if not selected:
            QMessageBox.information(
                self,
                self.language_manager.get("session.no_selection", "No Session Selected"),
                self.language_manager.get("session.no_selection_body", "Please select a session to delete."),
            )
            return

        session_text = selected[0].text()
        sessions = self.chat_service.list_sessions()

        for session in sessions:
            if session.get("name") in session_text:
                confirm = QMessageBox.question(
                    self,
                    self.language_manager.get("session.delete_confirm", "Confirm Delete"),
                    self.language_manager.get("session.delete_confirm_body").format(name=session.get("name", "")),
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )

                if confirm == QMessageBox.Yes:
                    result = self.chat_service.delete_session(Path(session["path"]))

                    if result.get("success"):
                        self._refresh_session_list()
                        QMessageBox.information(
                            self, self.language_manager.get("session.deleted", "Session Deleted"), result["message"]
                        )
                    else:
                        QMessageBox.critical(
                            self,
                            self.language_manager.get("session.delete_failed", "Delete Failed"),
                            result.get("error", "Unknown error"),
                        )
                break

    def closeEvent(self, event):
        """Handle window close — check for active background tasks."""
        from app.ui.main_window_actions import close_event_handler
        close_event_handler(self, event)

    # ------------------------------------------------------------------
    # Hotkey handlers — extracted to main_window_actions module
    # ------------------------------------------------------------------

    def _on_hotkey_save(self) -> None:
        """Handle Ctrl+S: save current chat session."""
        from app.ui.main_window_actions import on_hotkey_save
        on_hotkey_save(self)

    def _on_hotkey_tests(self) -> None:
        """Handle Ctrl+R: run project tests."""
        from app.ui.main_window_actions import on_hotkey_tests
        on_hotkey_tests(self)

    def _on_hotkey_build(self) -> None:
        """Handle Ctrl+B: open build center."""
        from app.ui.main_window_actions import on_hotkey_build
        on_hotkey_build(self)
