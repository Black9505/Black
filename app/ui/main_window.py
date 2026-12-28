import sys
from pathlib import Path, PurePosixPath
import html
import logging
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QFont, QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QStackedWidget, QTextEdit, QLineEdit,
    QFrame, QGridLayout, QTabWidget, QListWidget, QMessageBox
, QComboBox, QCheckBox, QFileDialog, QDialog, QScrollArea)

if getattr(sys, "frozen", False):
    APP_ROOT = Path(sys.executable).resolve().parent
else:
    APP_ROOT = Path(__file__).resolve().parent.parent

from worker.ollama import OllamaWorker, OllamaHealthWorker
from worker.team import TeamWorker
from worker.export import ProjectExportWorker
from worker.test_runner import TestRunnerWorker
from worker.exe_builder import EXEBuilderWorker
from worker.repair import RepairPrepareWorker, RepairApplyWorker

CORE_DIR = Path(__file__).resolve().parent / "core"
if str(CORE_DIR) not in sys.path:
    sys.path.insert(0, str(CORE_DIR))
from language_manager import LanguageManager
from ollama_config import (
    get_api_url,
    get_model,
    get_tags_url,
    load_config,
)

from ..style import STYLE

logger = logging.getLogger(__name__)
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.language_manager = LanguageManager()
        self.setWindowTitle("BLACK AI DEV TEAM")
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

        menu = [
            ("⌂", "Dashboard"),
            ("◈", "AI Chat"),
            ("◎", "AI Team"),
            ("⌘", "Code Studio"),
            ("▣", "Projects"),
            ("✦", "UI Designer"),
            ("▧", "Image Lab"),
            ("◇", "3D Lab"),
            ("⇧", "Build Center"),
            ("▤", "File Manager"),
            ("◉", "Diagnostics"),
            ("⚙", "Settings"),
            ("≡", "Logs"),
        ]

        for symbol, name in menu:
            button = QPushButton(f"{symbol}   {name}")
            button.setObjectName("Nav")
            button.setCheckable(True)
            button.clicked.connect(
                lambda checked=False, n=name: self.open_page(n)
            )
            side.addWidget(button)
            self.nav_buttons.append((name, button))

        side.addStretch()

        self.ollama_label = QLabel("● OLLAMA: CHECKING")
        self.ollama_label.setStyleSheet("color: #e8bd63; padding: 8px;")
        side.addWidget(self.ollama_label)
        self.ollama_check_button = QPushButton(
            self.language_manager.get("ollama.check")
        )
        self.ollama_check_button.clicked.connect(self.check_ollama)
        side.addWidget(self.ollama_check_button)
        self.ollama_worker = None
        self.ollama_status = "checking"
        self.ollama_detail = ""

        self.version_label = QLabel("BLACK AI DEV TEAM  |  STAGE 3.6")
        self.version_label.setObjectName("Muted")
        side.addWidget(self.version_label)

        main.addWidget(self.sidebar)
        main.addWidget(self.stack, 1)

        self.create_pages()
        self.retranslate_ui()
        self.open_page("Dashboard")
        self.check_ollama()

    def make_page(self, title, description):
        page = QWidget()
        outer_layout = QVBoxLayout(page)
        outer_layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea(page)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        content = QWidget()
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

        grid = QGridLayout()
        grid.setSpacing(14)

        items = [
            ("LOCAL AI", "Ollama runtime"),
            ("GPU", "Run diagnostics to detect hardware"),
            ("MEMORY", "Run diagnostics to detect memory"),
            ("PYTHON", f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"),
            ("WORKSPACE", str(APP_ROOT)),
            ("MODE", "LOCAL / OFFLINE READY"),
        ]

        self.dashboard_cards = []

        for i, (title, detail) in enumerate(items):
            card_widget = self.card(title, detail)
            labels = card_widget.findChildren(QLabel)
            self.dashboard_cards.append((labels[0], labels[1], title, detail))
            grid.addWidget(card_widget, i // 3, i % 3)

        layout.addLayout(grid)
        layout.addSpacing(12)
        self.build_project_label = QLabel(self.language_manager.get("build.project"))
        self.build_entry_label = QLabel(self.language_manager.get("build.entry"))
        self.build_app_name_label = QLabel(self.language_manager.get("build.app_name"))
        self.build_icon_label = QLabel(self.language_manager.get("build.icon"))
        self.build_log_label = QLabel(self.language_manager.get("build.log"))

        status_card = self.card(
            "DEVELOPMENT STATUS",
            "Core AI, project, sandbox and build workflows are implemented."
        )
        status_labels = status_card.findChildren(QLabel)
        self.dashboard_cards.append((
            status_labels[0], status_labels[1],
            "DEVELOPMENT STATUS",
            "Core AI, project, sandbox and build workflows are implemented."
        ))
        layout.addWidget(status_card)

        milestone_card = self.card(
            "NEXT MILESTONE",
            "Run diagnostics and validate the complete Windows desktop workflow."
        )
        milestone_labels = milestone_card.findChildren(QLabel)
        self.dashboard_cards.append((
            milestone_labels[0], milestone_labels[1],
            "NEXT MILESTONE",
            "Run diagnostics and validate the complete Windows desktop workflow."
        ))
        layout.addWidget(milestone_card)
        layout.addStretch()

        chat = self.make_page(
            "AI Chat",
            "Рабочее пространство общения с локальными моделями"
        )
        self.chat_history = QTextEdit()
        self.chat_history.setReadOnly(True)
        self.chat_history.setPlaceholderText(
            self.language_manager.get("chat.history_placeholder")
        )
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
            "Logs": "Журнал событий и работы агентов.",
        }

        self.module_placeholder_labels = []

        for name, description in descriptions.items():
            page_layout = self.make_page(name, description)

            if name == "AI Team":
                from .pages.team_page import TeamPage
                team_page = TeamPage(parent=page_layout, language_manager=self.language_manager)
                continue

            if name == "Build Center":
                from .pages.build_page import BuildPage
                build_page = BuildPage(parent=page_layout, language_manager=self.language_manager)
                continue

            if name == "Projects":
                self.create_projects_page(page_layout)
                continue

            if name == "Settings":
                from .pages.settings_page import SettingsPage
                settings_page = SettingsPage(parent=page_layout, language_manager=self.language_manager)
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
        import sys
        core_path = str(Path(__file__).resolve().parent / 'core')
        if core_path not in sys.path:
            sys.path.insert(0, core_path)
        from project_builder import ProjectBuilder

        self.projects_root = APP_ROOT / "projects"
        self.project_builder = ProjectBuilder(
            workspace_root=self.projects_root
        )
        self.staged_project_files = {}

        self.projects_intro = QLabel(
            "Create projects, add source files and validate Python syntax."
        )
        self.projects_intro.setObjectName("Muted")
        layout.addWidget(self.projects_intro)

        self.project_name_label = QLabel("PROJECT NAME")
        layout.addWidget(self.project_name_label)
        self.project_name_input = QLineEdit()
        self.project_name_input.setPlaceholderText("Example: MY_NEW_APP")
        layout.addWidget(self.project_name_input)

        self.project_filename_label = QLabel("FILE NAME")
        layout.addWidget(self.project_filename_label)
        self.project_file_input = QLineEdit("main.py")
        self.project_file_input.setPlaceholderText("main.py")
        layout.addWidget(self.project_file_input)

        self.project_content_label = QLabel("FILE CONTENT")
        layout.addWidget(self.project_content_label)
        self.project_file_content = QTextEdit()
        self.project_file_content.setPlaceholderText(
            "Write or paste the source code for this file..."
        )
        self.project_file_content.setMinimumHeight(150)
        layout.addWidget(self.project_file_content)

        staged_row = QHBoxLayout()
        self.staged_files_label = QLabel("FILES TO CREATE")
        staged_row.addWidget(self.staged_files_label)
        staged_row.addStretch()

        self.add_project_file_button = QPushButton("ADD FILE")
        self.add_project_file_button.setObjectName("Action")
        self.add_project_file_button.clicked.connect(self.add_project_file)
        staged_row.addWidget(self.add_project_file_button)
        layout.addLayout(staged_row)

        self.staged_files_list = QListWidget()
        self.staged_files_list.setMaximumHeight(100)
        layout.addWidget(self.staged_files_list)

        self.create_project_button = QPushButton("CREATE PROJECT")
        self.create_project_button.setObjectName("Action")
        self.create_project_button.clicked.connect(self.create_project_from_ui)
        layout.addWidget(self.create_project_button)

        self.existing_projects_label = QLabel("EXISTING PROJECTS")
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
            "Select a project to inspect its files."
        )
        projects_row.addWidget(self.project_details, 2)

        layout.addLayout(projects_row, 1)

        actions = QHBoxLayout()

        self.projects_refresh_button = QPushButton("REFRESH")
        self.projects_refresh_button.clicked.connect(self.refresh_projects)

        self.projects_validate_button = QPushButton("VALIDATE SELECTED")
        self.projects_validate_button.setObjectName("Action")
        self.projects_validate_button.clicked.connect(self.validate_selected_project)

        self.projects_quality_button = QPushButton("CODE QUALITY CHECK")
        self.projects_quality_button.setObjectName("Action")
        self.projects_quality_button.clicked.connect(self.run_code_quality_check)

        self.run_tests_button = QPushButton("RUN TESTS")
        self.run_tests_button.setObjectName("Action")
        self.run_tests_button.clicked.connect(self.run_project_tests)

        self.prepare_repair_button = QPushButton("PREPARE REPAIR")
        self.prepare_repair_button.setObjectName("Action")
        self.prepare_repair_button.clicked.connect(self.prepare_project_repair)

        self.cancel_repair_button = QPushButton("CANCEL PATCH")
        self.cancel_repair_button.setObjectName("Action")
        self.cancel_repair_button.clicked.connect(self.cancel_project_repair)
        self.cancel_repair_button.setEnabled(False)

        self.apply_repair_button = QPushButton("APPLY PATCH")
        self.apply_repair_button.setObjectName("Action")
        self.apply_repair_button.clicked.connect(self.apply_project_repair)
        self.apply_repair_button.setEnabled(False)

        actions.addWidget(self.projects_refresh_button)
        actions.addWidget(self.projects_validate_button)
        actions.addWidget(self.projects_quality_button)
        actions.addWidget(self.run_tests_button)
        actions.addWidget(self.prepare_repair_button)
        actions.addWidget(self.cancel_repair_button)
        actions.addWidget(self.apply_repair_button)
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

            if directory.is_symlink() or directory.is_junction():
                continue

            try:
                entries = list(directory.iterdir())
            except OSError:
                continue

            for entry in entries:
                try:
                    if entry.is_symlink() or entry.is_junction():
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
            if APP_ROOT.is_symlink() or APP_ROOT.is_junction():
                raise OSError("Application root is a link or junction.")

            root = self.projects_root
            if root.is_symlink() or root.is_junction():
                raise OSError("Projects root is a link or junction.")

            root.mkdir(parents=True, exist_ok=True)

            if root.is_symlink() or root.is_junction():
                raise OSError("Projects root changed into a link or junction.")

            folders = []
            for folder in root.iterdir():
                if folder.is_symlink() or folder.is_junction():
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
            return

        test_worker = getattr(self, 'test_worker', None)
        test_running = test_worker is not None and test_worker.isRunning()
        blocked = selected_name is None or selected_name in self.repair_blocked_projects
        available = not blocked and not test_running

        self.run_tests_button.setEnabled(available)
        self.prepare_repair_button.setEnabled(available)
        self.cancel_repair_button.setEnabled(False)
        self.apply_repair_button.setEnabled(False)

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
            if folder.is_symlink() or folder.is_junction():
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

        from project_environment import (
            ProjectEnvironmentError,
            ProjectTestEnvironment,
        )
        from test_runner import TestRunner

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
            import sys
            core_path = str(Path(__file__).resolve().parent / "core")
            if core_path not in sys.path:
                sys.path.insert(0, core_path)

            from code_validator import CodeValidator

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


    def create_projects_page(self, layout):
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
            "Logs": "nav.logs",
        }

        for page_name, button in self.nav_buttons:
            key = nav_keys.get(page_name)
            if key:
                symbol = button.text().split("   ", 1)[0]
                button.setText(
                    f"{symbol}   {manager.get(key)}"
                )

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

        dashboard_translations = {
            "ru": {
                "LOCAL AI": ("\u041b\u041e\u041a\u0410\u041b\u042c\u041d\u042b\u0419 \u0418\u0418", "\u0421\u0440\u0435\u0434\u0430 Ollama"),
                "GPU": ("\u0412\u0418\u0414\u0415\u041e\u041a\u0410\u0420\u0422\u0410", "\u0417\u0430\u043f\u0443\u0441\u0442\u0438\u0442\u0435 \u0434\u0438\u0430\u0433\u043d\u043e\u0441\u0442\u0438\u043a\u0443"),
                "MEMORY": ("\u041f\u0410\u041c\u042f\u0422\u042c", "\u0417\u0430\u043f\u0443\u0441\u0442\u0438\u0442\u0435 \u0434\u0438\u0430\u0433\u043d\u043e\u0441\u0442\u0438\u043a\u0443"),
                "PYTHON": ("PYTHON", f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"),
                "WORKSPACE": ("\u0420\u0410\u0411\u041e\u0427\u0410\u042f \u041f\u0410\u041f\u041a\u0410", str(APP_ROOT)),
                "MODE": ("\u0420\u0415\u0416\u0418\u041c", "\u041b\u041e\u041a\u0410\u041b\u042c\u041d\u042b\u0419 / \u0420\u0410\u0411\u041e\u0422\u0410 \u0411\u0415\u0417 \u0418\u041d\u0422\u0415\u0420\u041d\u0415\u0422\u0410"),
                "DEVELOPMENT STATUS": (
                    "\u0421\u0422\u0410\u0422\u0423\u0421 \u0420\u0410\u0417\u0420\u0410\u0411\u041e\u0422\u041a\u0418",
                    "\u041a\u043b\u044e\u0447\u0435\u0432\u044b\u0435 AI-, project-, sandbox- \u0438 build-\u0441\u0446\u0435\u043d\u0430\u0440\u0438\u0438 \u0440\u0435\u0430\u043b\u0438\u0437\u043e\u0432\u0430\u043d\u044b."
                ),
                "NEXT MILESTONE": (
                    "\u0421\u041b\u0415\u0414\u0423\u042e\u0429\u0418\u0419 \u042d\u0422\u0410\u041f",
                    "\u0417\u0430\u043f\u0443\u0441\u0442\u0438\u0442\u044c \u0434\u0438\u0430\u0433\u043d\u043e\u0441\u0442\u0438\u043a\u0443 \u0438 \u043f\u0440\u043e\u0432\u0435\u0440\u0438\u0442\u044c \u043f\u043e\u043b\u043d\u044b\u0439 Windows desktop-\u0441\u0446\u0435\u043d\u0430\u0440\u0438\u0439."
                ),
            },
            "en": {
                "LOCAL AI": ("LOCAL AI", "Ollama runtime"),
                "GPU": ("GPU", "Run diagnostics to detect hardware"),
                "MEMORY": ("MEMORY", "Run diagnostics to detect memory"),
                "PYTHON": ("PYTHON", f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"),
                "WORKSPACE": ("WORKSPACE", str(APP_ROOT)),
                "MODE": ("MODE", "LOCAL / OFFLINE READY"),
                "DEVELOPMENT STATUS": (
                    "DEVELOPMENT STATUS",
                    "Core AI, project, sandbox and build workflows are implemented."
                ),
                "NEXT MILESTONE": (
                    "NEXT MILESTONE",
                    "Run diagnostics and validate the complete Windows desktop workflow."
                ),
            },
        }

        language = manager.get_language()
        translations = dashboard_translations.get(language, dashboard_translations["ru"])

        for title_label, detail_label, original_title, original_detail in getattr(self, "dashboard_cards", []):
            translated = translations.get(original_title)
            if translated:
                title_label.setText(translated[0])
                detail_label.setText(translated[1])

        if hasattr(self, "version_label"):
            self.version_label.setText(
                "BLACK AI DEV TEAM  |  STAGE 3.6"
            )

        if hasattr(self, "settings_language_label"):
            self.settings_language_label.setText(
                manager.get("settings.language")
            )

        if hasattr(self, "language_combo"):
            current_language = manager.get_language()
            self.language_combo.blockSignals(True)
            self.language_combo.setItemText(
                0, manager.get("settings.language_ru")
            )
            self.language_combo.setItemText(
                1, manager.get("settings.language_en")
            )
            self.language_combo.setCurrentIndex(
                self.language_combo.findData(current_language)
            )
            self.language_combo.blockSignals(False)

        if hasattr(self, "settings_status"):
            self.settings_status.setText(
                manager.get("settings.language_saved")
                if show_saved else ""
            )

        if hasattr(self, "build_refresh_button"):
            self.build_refresh_button.setText(manager.get("build.refresh"))
            if hasattr(self, "build_center_card_labels"):
                labels = self.build_center_card_labels
                if len(labels) >= 2:
                    labels[0].setText(manager.get("build.center_title"))
                    labels[1].setText(manager.get("build.center_card"))
            self.build_full_log_button.setText(manager.get("build.full_log"))
            self.build_app_name_input.setPlaceholderText(manager.get("build.app_name_placeholder"))
            self.build_icon_input.setPlaceholderText(manager.get("build.icon_placeholder"))
            self.build_icon_button.setText(manager.get("build.select_icon"))
            self.build_onefile_checkbox.setText(manager.get("build.onefile"))
            self.build_windowed_checkbox.setText(manager.get("build.windowed"))
            self.exe_build_button.setText(manager.get("build.button"))
            self.build_open_folder_button.setText(manager.get("build.open_folder"))
            self.build_project_label.setText(manager.get("build.project"))
            self.build_entry_label.setText(manager.get("build.entry"))
            self.build_app_name_label.setText(manager.get("build.app_name"))
            self.build_icon_label.setText(manager.get("build.icon"))
            self.build_log_label.setText(manager.get("build.log"))

        if hasattr(self, "chat_history"):
            self.chat_history.setPlaceholderText(
                manager.get("chat.history_placeholder")
            )
            self.chat_input.setPlaceholderText(
                manager.get("chat.input_placeholder")
            )
            self.chat_send.setText(manager.get("chat.send"))
            self.chat_note.setText(manager.get("chat.note"))


        if hasattr(self, "projects_intro"):
            self.projects_intro.setText(manager.get("projects.intro"))
            self.project_name_label.setText(manager.get("projects.name"))
            self.project_name_input.setPlaceholderText(manager.get("projects.name_placeholder"))
            self.project_filename_label.setText(manager.get("projects.filename"))
            self.project_content_label.setText(manager.get("projects.content"))
            self.project_file_content.setPlaceholderText(manager.get("projects.content_placeholder"))
            self.staged_files_label.setText(manager.get("projects.files_to_create"))
            self.add_project_file_button.setText(manager.get("projects.add_file"))
            self.create_project_button.setText(manager.get("projects.create_button"))
            self.existing_projects_label.setText(manager.get("projects.existing"))
            self.project_details.setPlaceholderText(manager.get("projects.details_placeholder"))
            self.projects_refresh_button.setText(manager.get("projects.refresh"))
            self.projects_validate_button.setText(manager.get("projects.validate_button"))
            self.projects_quality_button.setText(manager.get("projects.quality"))
            self.run_tests_button.setText(manager.get("projects.run_tests"))
            self.prepare_repair_button.setText(manager.get("repair.prepare_button"))
            self.cancel_repair_button.setText(manager.get("repair.cancel_button"))
            self.apply_repair_button.setText(manager.get("repair.apply_button"))
            ready_ru = manager.get_translation_for("ru", "projects.ready")
            ready_en = manager.get_translation_for("en", "projects.ready")

            if self.projects_status.text() in ("Ready.", ready_ru, ready_en):
                self.projects_status.setText(manager.get("projects.ready"))

        if hasattr(self, "team_intro"):
            self.team_intro.setText(manager.get("team.intro"))
            self.team_task_label.setText(manager.get("team.task_label"))
            self.team_task.setPlaceholderText(manager.get("team.task_placeholder"))
            self.team_start_button.setText(manager.get("team.start"))
            self.team_create_project_button.setText(
                manager.get("team.create_project")
            )
            if self.team_status.text() in (
                manager.get_translation_for("ru", "team.waiting"),
                manager.get_translation_for("en", "team.waiting"),
            ):
                self.team_status.setText(manager.get("team.waiting"))
            for role, tab_index in self.team_role_tabs.items():
                self.team_tabs.setTabText(
                    tab_index, manager.get("team.role." + role.lower())
                )
            for output in self.team_outputs.values():
                if not output.toPlainText():
                    output.setPlaceholderText(manager.get("team.output_placeholder"))

    def create_projects_page(self, layout):
        import sys
        core_path = str(Path(__file__).resolve().parent / 'core')
        if core_path not in sys.path:
            sys.path.insert(0, core_path)
        from project_builder import ProjectBuilder

        self.projects_root = APP_ROOT / "projects"
        self.project_builder = ProjectBuilder(
            workspace_root=self.projects_root
        )
        self.staged_project_files = {}

        self.projects_intro = QLabel(
            "Create projects, add source files and validate Python syntax."
        )
        self.projects_intro.setObjectName("Muted")
        layout.addWidget(self.projects_intro)

        self.project_name_label = QLabel("PROJECT NAME")
        layout.addWidget(self.project_name_label)
        self.project_name_input = QLineEdit()
        self.project_name_input.setPlaceholderText("Example: MY_NEW_APP")
        layout.addWidget(self.project_name_input)

        self.project_filename_label = QLabel("FILE NAME")
        layout.addWidget(self.project_filename_label)
        self.project_file_input = QLineEdit("main.py")
        self.project_file_input.setPlaceholderText("main.py")
        layout.addWidget(self.project_file_input)

        self.project_content_label = QLabel("FILE CONTENT")
        layout.addWidget(self.project_content_label)
        self.project_file_content = QTextEdit()
        self.project_file_content.setPlaceholderText(
            "Write or paste the source code for this file..."
        )
        self.project_file_content.setMinimumHeight(150)
        layout.addWidget(self.project_file_content)

        staged_row = QHBoxLayout()
        self.staged_files_label = QLabel("FILES TO CREATE")
        staged_row.addWidget(self.staged_files_label)
        staged_row.addStretch()

        self.add_project_file_button = QPushButton("ADD FILE")
        self.add_project_file_button.setObjectName("Action")
        self.add_project_file_button.clicked.connect(self.add_project_file)
        staged_row.addWidget(self.add_project_file_button)
        layout.addLayout(staged_row)

        self.staged_files_list = QListWidget()
        self.staged_files_list.setMaximumHeight(100)
        layout.addWidget(self.staged_files_list)

        self.create_project_button = QPushButton("CREATE PROJECT")
        self.create_project_button.setObjectName("Action")
        self.create_project_button.clicked.connect(self.create_project_from_ui)
        layout.addWidget(self.create_project_button)

        self.existing_projects_label = QLabel("EXISTING PROJECTS")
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
            "Select a project to inspect its files."
        )
        projects_row.addWidget(self.project_details, 2)

        layout.addLayout(projects_row, 1)

        actions = QHBoxLayout()

        self.projects_refresh_button = QPushButton("REFRESH")
        self.projects_refresh_button.clicked.connect(self.refresh_projects)

        self.projects_validate_button = QPushButton("VALIDATE SELECTED")
        self.projects_validate_button.setObjectName("Action")
        self.projects_validate_button.clicked.connect(self.validate_selected_project)

        self.projects_quality_button = QPushButton("CODE QUALITY CHECK")
        self.projects_quality_button.setObjectName("Action")
        self.projects_quality_button.clicked.connect(self.run_code_quality_check)

        self.run_tests_button = QPushButton("RUN TESTS")
        self.run_tests_button.setObjectName("Action")
        self.run_tests_button.clicked.connect(self.run_project_tests)

        self.prepare_repair_button = QPushButton("PREPARE REPAIR")
        self.prepare_repair_button.setObjectName("Action")
        self.prepare_repair_button.clicked.connect(self.prepare_project_repair)

        self.cancel_repair_button = QPushButton("CANCEL PATCH")
        self.cancel_repair_button.setObjectName("Action")
        self.cancel_repair_button.clicked.connect(self.cancel_project_repair)
        self.cancel_repair_button.setEnabled(False)

        self.apply_repair_button = QPushButton("APPLY PATCH")
        self.apply_repair_button.setObjectName("Action")
        self.apply_repair_button.clicked.connect(self.apply_project_repair)
        self.apply_repair_button.setEnabled(False)

        actions.addWidget(self.projects_refresh_button)
        actions.addWidget(self.projects_validate_button)
        actions.addWidget(self.projects_quality_button)
        actions.addWidget(self.run_tests_button)
        actions.addWidget(self.prepare_repair_button)
        actions.addWidget(self.cancel_repair_button)
        actions.addWidget(self.apply_repair_button)
        layout.addLayout(actions)

        self.projects_status = QLabel("Ready.")
        self.projects_status.setObjectName("Muted")
        layout.addWidget(self.projects_status)

        self.refresh_projects()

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
            "Logs": "nav.logs",
        }

        for page_name, button in self.nav_buttons:
            key = nav_keys.get(page_name)
            if key:
                symbol = button.text().split("   ", 1)[0]
                button.setText(f"{symbol}   {manager.get(key)}")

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

        dashboard_translations = {
            "ru": {
                "LOCAL AI": ("ЛОКАЛЬНЫЙ ИИ", "Среда Ollama"),
                "GPU": ("ВИДЕОКАРТА", "Запустите диагностику"),
                "MEMORY": ("ПАМЯТЬ", "Запустите диагностику"),
                "PYTHON": ("PYTHON", f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"),
                "WORKSPACE": ("РАБОЧАЯ ПАПКА", str(APP_ROOT)),
                "MODE": ("РЕЖИМ", "ЛОКАЛЬНЫЙ / РАБОТА БЕЗ ИНТЕРНЕТА"),
                "DEVELOPMENT STATUS": (
                    "СТАТУС РАЗРАБОТКИ",
                    "Ключевые AI-, project-, sandbox- и build-сценарии реализованы.",
                ),
                "NEXT MILESTONE": (
                    "СЛЕДУЮЩИЙ ЭТАП",
                    "Запустить диагностику и проверить полный Windows desktop-сценарий.",
                ),
            },
            "en": {
                "LOCAL AI": ("LOCAL AI", "Ollama runtime"),
                "GPU": ("GPU", "Run diagnostics to detect hardware"),
                "MEMORY": ("MEMORY", "Run diagnostics to detect memory"),
                "PYTHON": ("PYTHON", f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"),
                "WORKSPACE": ("WORKSPACE", str(APP_ROOT)),
                "MODE": ("MODE", "LOCAL / OFFLINE READY"),
                "DEVELOPMENT STATUS": (
                    "DEVELOPMENT STATUS",
                    "Core AI, project, sandbox and build workflows are implemented.",
                ),
                "NEXT MILESTONE": (
                    "NEXT MILESTONE",
                    "Run diagnostics and validate the complete Windows desktop workflow.",
                ),
            },
        }

        language = manager.get_language()
        translations = dashboard_translations.get(language, dashboard_translations["ru"])

        for title_label, detail_label, original_title, original_detail in getattr(
            self, "dashboard_cards", []
        ):
            translated = translations.get(original_title)
            if translated:
                title_label.setText(translated[0])
                detail_label.setText(translated[1])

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

    def ollama_health_finished(self):
        self.ollama_worker = None

    def render_ollama_status(self):
        status_keys = {
            "checking": "ollama.checking",
            "online": "ollama.online",
            "missing": "ollama.model_missing",
            "offline": "ollama.offline",
            "error": "ollama.error",
        }
        colors = {
            "checking": "#e8bd63",
            "online": "#65df9a",
            "missing": "#e8bd63",
            "offline": "#ff7272",
            "error": "#ff7272",
        }
        text = self.language_manager.get(
            status_keys.get(self.ollama_status, "ollama.error")
        )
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

