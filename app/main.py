import sys
from pathlib import Path, PurePosixPath
import json
import html
import urllib.request
from PySide6.QtCore import Qt, QThread, Signal, QUrl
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

CORE_DIR = Path(__file__).resolve().parent / "core"
if str(CORE_DIR) not in sys.path:
    sys.path.insert(0, str(CORE_DIR))
from language_manager import LanguageManager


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




class OllamaWorker(QThread):
    result = Signal(str)

    def __init__(self, message):
        super().__init__()
        self.message = message

    def run(self):
        try:
            payload = {
                "model": "qwen2.5-coder:7b",
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Ты — CODER команды BLACK AI DEV TEAM. "
                            "Отвечай на русском, пиши качественный код, "
                            "объясняй решения и проверяй безопасность."
                        )
                    },
                    {"role": "user", "content": self.message}
                ],
                "stream": False
            }

            data = json.dumps(payload).encode("utf-8")
            request = urllib.request.Request(
                "http://localhost:11434/api/chat",
                data=data,
                headers={"Content-Type": "application/json"},
                method="POST"
            )

            with urllib.request.urlopen(request, timeout=240) as response:
                answer = json.loads(response.read().decode("utf-8"))
                if not isinstance(answer, dict):
                    raise ValueError("Ollama returned an invalid JSON object.")
                message = answer.get("message")
                if not isinstance(message, dict):
                    raise ValueError("Ollama response has no valid message object.")
                content = message.get("content")
                if not isinstance(content, str) or not content.strip():
                    raise ValueError("Ollama response contains no usable content.")

                self.result.emit(content)

        except Exception as error:
            self.result.emit("Ошибка подключения к Ollama: " + str(error))


def ollama_model_available(payload, model="qwen2.5-coder:7b"):
    """Return whether the Ollama /api/tags response contains the model."""
    if not isinstance(payload, dict) or not isinstance(model, str):
        return False
    models = payload.get("models")
    if not isinstance(models, list):
        return False
    return any(
        isinstance(item, dict)
        and isinstance(item.get("name"), str)
        and item["name"].casefold() == model.casefold()
        for item in models
    )


class OllamaHealthWorker(QThread):
    result = Signal(str, str)

    API_URL = "http://localhost:11434/api/tags"
    MODEL = "qwen2.5-coder:7b"

    def run(self):
        request = urllib.request.Request(self.API_URL, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=4) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            self.result.emit("offline", str(error))
            return
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            self.result.emit("error", str(error))
            return

        if not isinstance(payload, dict) or not isinstance(
            payload.get("models"), list
        ):
            self.result.emit("error", "Ollama returned an invalid /api/tags response.")
        elif ollama_model_available(payload, self.MODEL):
            self.result.emit("online", self.MODEL)
        else:
            self.result.emit("missing", self.MODEL)




class TeamWorker(QThread):
    step = Signal(str, str)
    team_result = Signal(dict)
    team_error = Signal(str)

    def __init__(self, task):
        super().__init__()
        self.task = task

    def run(self):
        try:
            agents_path = str(Path(__file__).resolve().parent / "agents")
            if agents_path not in sys.path:
                sys.path.insert(0, agents_path)

            from team import AITeamOrchestrator

            team = AITeamOrchestrator()
            results = team.run_task(
                self.task,
                on_step=lambda role, status: self.step.emit(role, status)
            )

            self.team_result.emit(results)

        except Exception as error:
            self.team_error.emit(str(error))


class ProjectExportWorker(QThread):
    package_ready = Signal(dict)
    export_error = Signal(str)

    def __init__(self, task, final_answer):
        super().__init__()
        self.task = task
        self.final_answer = final_answer

    def run(self):
        try:
            agents_path = str(Path(__file__).resolve().parent / "agents")
            if agents_path not in sys.path:
                sys.path.insert(0, agents_path)

            from team import AITeamOrchestrator

            team = AITeamOrchestrator()
            package = team.generate_project_package(
                self.task,
                self.final_answer
            )
            self.package_ready.emit(package)

        except Exception as error:
            self.export_error.emit(str(error))


class TestRunnerWorker(QThread):
    completed = Signal(str, dict, str)
    failed = Signal(str, str)

    def __init__(
        self,
        project_name,
        workspace_root,
        install_dependencies=False,
        approved_requirements_digest=None,
    ):
        super().__init__()
        self.project_name = project_name
        self.workspace_root = workspace_root
        self.install_dependencies = install_dependencies
        self.approved_requirements_digest = approved_requirements_digest

    def run(self):
        try:
            core_path = str(Path(__file__).resolve().parent / "core")
            if core_path not in sys.path:
                sys.path.insert(0, core_path)

            from project_environment import ProjectTestEnvironment
            from test_runner import TestRunner
            from windows_sandbox import WindowsSandboxRunner

            environment = ProjectTestEnvironment(self.workspace_root)
            wheelhouse = environment.prepare(
                self.project_name,
                install_dependencies=self.install_dependencies,
                approved_requirements_digest=(
                    self.approved_requirements_digest
                ),
            )
            runner = WindowsSandboxRunner(
                self.workspace_root,
                environment_root=environment.environment_root,
            )
            result = runner.run_tests(
                self.project_name,
                wheelhouse=wheelhouse,
            )
            result["execution_environment"] = "Windows Sandbox"
            report_path = TestRunner(
                self.workspace_root
            ).save_report(self.project_name, result)

            self.completed.emit(
                self.project_name, result, report_path
            )

        except Exception as error:
            self.failed.emit(self.project_name, str(error))




class EXEBuilderWorker(QThread):
    build_completed = Signal(dict)

    def __init__(self, project_name, entry_file, app_name,
                 onefile, windowed, icon_path):
        super().__init__()
        self.project_name = project_name
        self.entry_file = entry_file
        self.app_name = app_name
        self.onefile = onefile
        self.windowed = windowed
        self.icon_path = icon_path

    def run(self):
        try:
            import sys
            from pathlib import Path

            core_dir = Path(__file__).resolve().parent / "core"
            if str(core_dir) not in sys.path:
                sys.path.insert(0, str(core_dir))

            from exe_builder import EXEBuilder

            builder = EXEBuilder()
            result = builder.build_project(
                project_name=self.project_name,
                entry_file=self.entry_file,
                app_name=self.app_name or None,
                onefile=self.onefile,
                windowed=self.windowed,
                icon_path=self.icon_path or None
            )
            self.build_completed.emit(result)

        except Exception as exc:
            self.build_completed.emit({
                "success": False,
                "error": str(exc),
                "log": str(exc)
            })


class RepairPrepareWorker(QThread):
    completed = Signal(object, dict)
    failed = Signal(object, str)

    def __init__(self, project_name, workspace_root, backup_root):
        super().__init__()
        self.project_name = project_name
        self.workspace_root = workspace_root
        self.backup_root = backup_root

    def run(self):
        manager = None
        try:
            agents_path = str(Path(__file__).resolve().parent / "agents")
            if agents_path not in sys.path:
                sys.path.insert(0, agents_path)

            from team import AITeamOrchestrator
            orchestrator = AITeamOrchestrator()

            core_path = str(Path(__file__).resolve().parent / "core")
            if core_path not in sys.path:
                sys.path.insert(0, core_path)

            from auto_repair import AutoRepairManager

            manager = AutoRepairManager(
                self.workspace_root,
                debugger=orchestrator.ask,
                backup_root=self.backup_root,
            )

            result = manager.prepare(self.project_name, timeout=60)
            self.completed.emit(manager, result)

        except Exception as error:
            self.failed.emit(manager, str(error))


class RepairApplyWorker(QThread):
    completed = Signal(dict)
    failed = Signal(str)

    def __init__(self, manager, project_name):
        super().__init__()
        self.manager = manager
        self.project_name = project_name

    def run(self):
        try:
            result = self.manager.apply_approved(
                self.project_name,
                approved=True,
                timeout=60,
            )
            self.completed.emit(result)
        except Exception as error:
            self.failed.emit(str(error))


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
                self.create_team_page(page_layout)
                continue

            if name == "Build Center":
                self.create_build_center_page(page_layout)
                continue

            if name == "Projects":
                self.create_projects_page(page_layout)
                continue

            if name == "Settings":
                self.create_settings_page(page_layout)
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




    def create_build_center_page(self, layout):
        from pathlib import Path

        self.build_project_combo = QComboBox()
        self.build_project_combo.setMinimumHeight(38)

        self.build_refresh_button = QPushButton(self.language_manager.get("build.refresh"))
        self.build_refresh_button.clicked.connect(self.refresh_build_projects)

        self.build_entry_input = QLineEdit("main.py")
        self.build_entry_input.setMinimumHeight(38)

        self.build_app_name_input = QLineEdit()
        self.build_app_name_input.setPlaceholderText(self.language_manager.get("build.app_name_placeholder"))
        self.build_app_name_input.setMinimumHeight(38)

        self.build_icon_input = QLineEdit()
        self.build_icon_input.setReadOnly(True)
        self.build_icon_input.setPlaceholderText(self.language_manager.get("build.icon_placeholder"))

        self.build_icon_button = QPushButton(self.language_manager.get("build.select_icon"))
        self.build_icon_button.clicked.connect(self.select_build_icon)

        self.build_onefile_checkbox = QCheckBox(self.language_manager.get("build.onefile"))
        self.build_onefile_checkbox.setChecked(True)

        self.build_windowed_checkbox = QCheckBox(self.language_manager.get("build.windowed"))
        self.build_windowed_checkbox.setChecked(True)

        self.exe_build_button = QPushButton(self.language_manager.get("build.button"))
        self.exe_build_button.setMinimumHeight(48)
        self.exe_build_button.clicked.connect(self.start_exe_build)

        self.build_open_folder_button = QPushButton(self.language_manager.get("build.open_folder"))
        self.build_open_folder_button.setEnabled(False)
        self.build_open_folder_button.clicked.connect(self.open_build_output_folder)

        self.build_status_label = QLabel(self.language_manager.get("build.ready"))
        self.build_log = QTextEdit()
        self.build_log.setReadOnly(True)
        self.build_log.setMinimumHeight(220)

        self.build_full_log_button = QPushButton(
            self.language_manager.get("build.full_log")
        )
        self.build_full_log_button.clicked.connect(self.open_build_log_dialog)

        build_center_card = self.card(
            self.language_manager.get("build.center_title"),
            self.language_manager.get("build.center_card")
        )
        build_center_labels = build_center_card.findChildren(QLabel)
        self.build_center_card_labels = build_center_labels
        layout.addWidget(build_center_card)

        layout.addWidget(self.build_project_label)
        layout.addWidget(self.build_project_combo)
        layout.addWidget(self.build_refresh_button)

        layout.addWidget(self.build_entry_label)
        layout.addWidget(self.build_entry_input)

        layout.addWidget(self.build_app_name_label)
        layout.addWidget(self.build_app_name_input)

        layout.addWidget(self.build_icon_label)
        icon_row = QHBoxLayout()
        icon_row.addWidget(self.build_icon_input)
        icon_row.addWidget(self.build_icon_button)
        layout.addLayout(icon_row)

        layout.addWidget(self.build_onefile_checkbox)
        layout.addWidget(self.build_windowed_checkbox)
        layout.addWidget(self.exe_build_button)
        layout.addWidget(self.build_open_folder_button)
        layout.addWidget(self.build_status_label)
        layout.addWidget(self.build_log_label)
        layout.addWidget(self.build_full_log_button)
        layout.addWidget(self.build_log)

        self.build_project_combo.currentTextChanged.connect(
            self.update_build_app_name
        )
        self.refresh_build_projects()

    def refresh_build_projects(self):
        from pathlib import Path

        projects_dir = APP_ROOT / "projects"
        self.build_project_combo.clear()

        if projects_dir.exists():
            names = sorted(
                p.name for p in projects_dir.iterdir()
                if (
                    p.is_dir()
                    and not p.is_symlink()
                    and not p.is_junction()
                )
            )
            self.build_project_combo.addItems(names)

        if self.build_project_combo.count() == 0:
            self.build_status_label.setText(
                self.language_manager.get("build.no_projects")
            )
        else:
            self.build_status_label.setText(
                self.language_manager.get("build.projects_found").format(
                    count=self.build_project_combo.count()
                )
            )

    def update_build_app_name(self, project_name):
        if project_name:
            self.build_app_name_input.setText(project_name)

    def select_build_icon(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            self.language_manager.get("build.select_icon_dialog"),
            "",
            "Icon files (*.ico)"
        )
        if path:
            self.build_icon_input.setText(path)

    def start_exe_build(self):
        project_name = self.build_project_combo.currentText().strip()
        entry_file = self.build_entry_input.text().strip()
        app_name = self.build_app_name_input.text().strip()
        icon_path = self.build_icon_input.text().strip()

        if not project_name:
            QMessageBox.warning(
                self,
                self.language_manager.get("build.title"),
                self.language_manager.get("build.select_project_warning")
            )
            return

        if not entry_file:
            QMessageBox.warning(
                self,
                self.language_manager.get("build.title"),
                self.language_manager.get("build.entry_warning")
            )
            return

        answer = QMessageBox.warning(
            self,
            self.language_manager.get("build.confirm_title"),
            self.language_manager.get("build.confirm_body").format(
                project=project_name,
                entry=entry_file
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if answer != QMessageBox.Yes:
            return

        if self.exe_build_worker is not None and self.exe_build_worker.isRunning():
            QMessageBox.information(
                self,
                self.language_manager.get("build.title"),
                self.language_manager.get("build.already_running")
            )
            return

        self.exe_build_button.setEnabled(False)
        self.build_open_folder_button.setEnabled(False)
        self.build_status_label.setText(
            self.language_manager.get("build.building")
        )
        self.build_log.clear()
        self.build_log.append(
            self.language_manager.get("build.starting")
        )
        self.build_log.append(f"Project: {project_name}")

        self.exe_build_worker = EXEBuilderWorker(
            project_name=project_name,
            entry_file=entry_file,
            app_name=app_name,
            onefile=self.build_onefile_checkbox.isChecked(),
            windowed=self.build_windowed_checkbox.isChecked(),
            icon_path=icon_path
        )
        self.exe_build_worker.build_completed.connect(
            self.on_exe_build_completed
        )
        self.exe_build_worker.finished.connect(
            self.on_exe_build_finished
        )
        self.exe_build_worker.start()

    def on_exe_build_completed(self, result):
        log_text = result.get("log", "")
        if log_text:
            self.build_log.setPlainText(str(log_text))

        if result.get("success"):
            self.build_output_path = result.get("output_dir")
            exe_path = result.get("exe_path", "")
            self.build_status_label.setText(
                self.language_manager.get("build.success_status")
            )
            self.build_log.append(
                "\n" + self.language_manager.get("build.success_status")
            )
            self.build_log.append(f"EXE: {exe_path}")
            self.build_log.append(
                f"OUTPUT: {self.build_output_path}"
            )
            self.build_open_folder_button.setEnabled(
                bool(self.build_output_path)
            )
            QMessageBox.information(
                self,
                self.language_manager.get("build.completed_title"),
                self.language_manager.get("build.completed_body").format(
                    path=exe_path
                )
            )
        else:
            self.build_status_label.setText(
                self.language_manager.get("build.failed_status")
            )
            error = result.get("error") or self.language_manager.get(
                "build.unknown_error"
            )
            self.build_log.append(
                f"\n{self.language_manager.get('build.failed_status')}: {error}"
            )
            QMessageBox.critical(
                self,
                self.language_manager.get("build.failed_title"),
                str(error)
            )

    def on_exe_build_finished(self):
        self.exe_build_button.setEnabled(True)
        self.exe_build_worker = None

    def open_build_log_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(
            self.language_manager.get("build.full_log_title")
        )
        dialog.resize(1100, 750)
        dialog.setMinimumSize(700, 450)

        layout = QVBoxLayout(dialog)
        viewer = QTextEdit(dialog)
        viewer.setReadOnly(True)
        viewer.setPlainText(self.build_log.toPlainText())
        layout.addWidget(viewer, 1)

        buttons = QHBoxLayout()
        copy_button = QPushButton(
            self.language_manager.get("build.log_copy")
        )
        save_button = QPushButton(
            self.language_manager.get("common.save")
        )
        close_button = QPushButton(
            self.language_manager.get("common.close")
        )

        copy_button.clicked.connect(
            lambda: QApplication.clipboard().setText(viewer.toPlainText())
        )

        def save_log():
            path, _ = QFileDialog.getSaveFileName(
                dialog,
                self.language_manager.get("build.log_save"),
                "build_log.txt",
                "Text files (*.txt);;All files (*)"
            )
            if not path:
                return
            try:
                Path(path).write_text(viewer.toPlainText(), encoding="utf-8")
                QMessageBox.information(
                    dialog,
                    self.language_manager.get("build.log_saved_title"),
                    f"{self.language_manager.get('build.log_saved_body')} {path}"
                )
            except Exception as error:
                QMessageBox.critical(
                    dialog,
                    self.language_manager.get("build.log_save_error"),
                    str(error)
                )

        save_button.clicked.connect(save_log)
        close_button.clicked.connect(dialog.accept)
        buttons.addWidget(copy_button)
        buttons.addWidget(save_button)
        buttons.addStretch()
        buttons.addWidget(close_button)
        layout.addLayout(buttons)
        dialog.exec()

    def open_build_output_folder(self):
        from pathlib import Path

        if self.build_output_path:
            path = Path(self.build_output_path)
            if path.exists():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
            else:
                QMessageBox.warning(
                    self,
                    self.language_manager.get("build.title"),
                    self.language_manager.get("build.output_missing")
                )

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


    def create_team_page(self, layout):
        self.team_intro = QLabel(
            "Четыре локальных AI-специалиста работают над одной задачей."
        )
        self.team_intro.setObjectName("Muted")
        layout.addWidget(self.team_intro)

        self.team_task_label = QLabel("AI TEAM TASK")
        layout.addWidget(self.team_task_label)

        self.team_task = QTextEdit()
        self.team_task.setPlaceholderText(
            "Опиши программу или задачу, которую должна выполнить команда..."
        )
        self.team_task.setMaximumHeight(130)
        layout.addWidget(self.team_task)

        controls = QHBoxLayout()

        self.team_start_button = QPushButton("ЗАПУСТИТЬ AI TEAM")
        self.team_start_button.setObjectName("Action")
        self.team_start_button.clicked.connect(self.start_team_task)

        controls.addWidget(self.team_start_button)

        self.team_create_project_button = QPushButton(
            "СОЗДАТЬ ПРОЕКТ ИЗ AI TEAM"
        )
        self.team_create_project_button.setObjectName("Action")
        self.team_create_project_button.setEnabled(False)
        self.team_create_project_button.clicked.connect(
            self.start_team_project_export
        )
        controls.addWidget(self.team_create_project_button)

        self.team_status = QLabel("Ожидание задачи")
        self.team_status.setObjectName("Muted")
        controls.addWidget(self.team_status, 1)

        layout.addLayout(controls)

        self.team_tabs = QTabWidget()
        self.team_outputs = {}
        self.team_role_tabs = {}

        for role in ("ARCHITECT", "CODER", "REVIEWER", "DEBUGGER"):
            output = QTextEdit()
            output.setReadOnly(True)
            output.setPlaceholderText(
                "Результат специалиста появится здесь."
            )
            self.team_outputs[role] = output
            self.team_role_tabs[role] = self.team_tabs.addTab(output, role)

        layout.addWidget(self.team_tabs, 1)
        self.team_worker = None
        self.team_export_worker = None
        self.team_last_results = None
        self.team_test_project = None

    def start_team_task(self):
        task = self.team_task.toPlainText().strip()

        if not task:
            self.team_status.setText(self.language_manager.get("team.enter_task"))
            return

        if self.team_worker is not None and self.team_worker.isRunning():
            return

        self.team_last_results = None
        self.team_create_project_button.setEnabled(False)

        for output in self.team_outputs.values():
            output.clear()

        self.team_start_button.setEnabled(False)
        self.team_status.setText(self.language_manager.get("team.starting"))

        self.team_worker = TeamWorker(task)
        self.team_worker.step.connect(self.team_step_update)
        self.team_worker.team_result.connect(self.team_result_ready)
        self.team_worker.team_error.connect(self.team_error)
        self.team_worker.finished.connect(self.team_worker_finished)

        self.team_worker.start()

    def team_worker_finished(self):
        self.team_worker = None
        self.team_start_button.setEnabled(True)

        results = self.team_last_results
        can_export = (
            isinstance(results, dict)
            and bool(results.get("DEBUGGER") or results.get("CODER"))
        )
        self.team_create_project_button.setEnabled(can_export)

    def team_step_update(self, role, status):
        self.team_status.setText(f"{role}: {status}")

    def team_result_ready(self, results):
        self.team_last_results = results
        for role, answer in results.items():
            if role in self.team_outputs:
                self.team_outputs[role].setPlainText(answer)

        try:
            from datetime import datetime

            folder = APP_ROOT / "data" / "team_runs"
            folder.mkdir(parents=True, exist_ok=True)

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            filename = f"team_{timestamp}.txt"
            report = folder / filename

            with report.open("x", encoding="utf-8") as file:
                for role, answer in results.items():
                    file.write("=" * 60 + "\n")
                    file.write(str(role) + "\n")
                    file.write("=" * 60 + "\n")
                    file.write(str(answer) + "\n\n")

            self.team_status.setText(self.language_manager.get("team.completed").format(name=report.name))

        except Exception as error:
            self.team_status.setText(self.language_manager.get("team.save_error").format(error=str(error)))

        self.team_tabs.setCurrentIndex(3)

    def team_error(self, error):
        self.team_last_results = None
        self.team_create_project_button.setEnabled(False)
        self.team_status.setText(self.language_manager.get("team.error").format(error=error))



    def start_team_project_export(self):
        task = self.team_task.toPlainText().strip()
        results = self.team_last_results or {}

        if not task or not results:
            self.team_status.setText(
                self.language_manager.get("team.export_no_result")
            )
            return

        if self.team_worker is not None and self.team_worker.isRunning():
            return

        if (
            self.team_export_worker is not None
            and self.team_export_worker.isRunning()
        ):
            return

        final_answer = (
            results.get("DEBUGGER")
            or results.get("CODER")
            or ""
        )

        if not final_answer.strip():
            self.team_status.setText(
                self.language_manager.get("team.export_no_result")
            )
            return

        self.team_create_project_button.setEnabled(False)
        self.team_status.setText(
            self.language_manager.get("team.export_starting")
        )

        self.team_export_worker = ProjectExportWorker(
            task, final_answer
        )
        self.team_export_worker.package_ready.connect(
            self.team_project_package_ready
        )
        self.team_export_worker.export_error.connect(
            self.team_project_export_error
        )
        self.team_export_worker.finished.connect(
            self.team_export_worker_finished
        )
        self.team_export_worker.start()

    def team_export_worker_finished(self):
        self.team_export_worker = None
        results = self.team_last_results
        can_export = (
            isinstance(results, dict)
            and bool(results.get("DEBUGGER") or results.get("CODER"))
        )
        self.team_create_project_button.setEnabled(can_export)

    def team_project_package_ready(self, package):
        project_name = package.get("project_name", "")
        files = package.get("files", {})

        if not project_name or not isinstance(files, dict) or not files:
            self.team_project_export_error(
                self.language_manager.get("team.export_invalid_package")
            )
            return

        file_list = "\n".join(
            f"• {name}" for name in files.keys()
        )

        preview = self.language_manager.get(
            "team.preview_body"
        ).format(
            name=project_name,
            count=len(files),
            files=file_list
        )

        answer = QMessageBox.question(
            self,
            self.language_manager.get("team.preview_title"),
            preview,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if answer != QMessageBox.Yes:
            self.team_status.setText(
                self.language_manager.get("team.export_cancelled")
            )
            return

        try:
            # Validate the generated package before creating project files.
            agents_path = str(Path(__file__).resolve().parent / "agents")
            if agents_path not in sys.path:
                sys.path.insert(0, agents_path)

            from architecture_validator import (
                ArchitectureValidator,
                ArchitectureValidationError
            )

            try:
                ArchitectureValidator().validate(files)
            except ArchitectureValidationError as error:
                self.team_project_export_error(
                    "Project package failed architecture validation. "
                    "No project was created.\n\n" + str(error)
                )
                return

            created = self.project_builder.create_project(
                project_name,
                files
            )

            validation = self.project_builder.validate_project(
                project_name
            )

            report_path = self.project_builder.save_report(
                project_name,
                validation
            )

            errors = validation.get("errors", [])
            is_valid = validation.get(
                "success",
                not bool(errors)
            )

            if is_valid:
                self.team_status.setText(
                    self.language_manager.get(
                        "team.create_success"
                    ).format(name=project_name)
                )

                QMessageBox.information(
                    self,
                    self.language_manager.get("team.create_title"),
                    self.language_manager.get(
                        "team.create_success_body"
                    ).format(
                        name=project_name,
                        path=created["path"],
                        report=report_path
                    )
                )
            else:
                error_text = "\n".join(
                    str(item) for item in errors
                )

                QMessageBox.warning(
                    self,
                    self.language_manager.get(
                        "team.create_validation_title"
                    ),
                    self.language_manager.get(
                        "team.create_validation_body"
                    ).format(
                        name=project_name,
                        errors=error_text or "Unknown validation error",
                        report=report_path
                    )
                )

                self.team_status.setText(
                    self.language_manager.get(
                        "team.create_validation_failed"
                    ).format(name=project_name)
                )

            self.refresh_projects()
            if is_valid and self._package_contains_tests(files):
                self._start_project_tests(project_name, generated=True)
            elif is_valid:
                self.team_status.setText(
                    self.language_manager.get(
                        "team.create_success_no_tests"
                    ).format(name=project_name)
                )

        except Exception as error:
            self.team_project_export_error(str(error))

    def team_project_export_error(self, error):
        self.team_status.setText(
            self.language_manager.get(
                "team.export_error"
            ).format(error=str(error))
        )

        QMessageBox.warning(
            self,
            self.language_manager.get("common.error"),
            str(error)
        )

    def create_settings_page(self, layout):
        self.settings_language_label = QLabel()
        self.settings_language_label.setObjectName("PageTitle")
        layout.addWidget(self.settings_language_label)

        self.language_combo = QComboBox()
        self.language_combo.setMinimumWidth(240)
        self.language_combo.addItem("Русский", "ru")
        self.language_combo.addItem("English", "en")
        self.language_combo.currentIndexChanged.connect(
            self.change_language
        )
        layout.addWidget(self.language_combo)

        self.settings_status = QLabel("")
        self.settings_status.setObjectName("Muted")
        layout.addWidget(self.settings_status)
        layout.addStretch()

    def change_language(self, index):
        if not hasattr(self, "language_combo"):
            return

        language = self.language_combo.itemData(index)
        if not language:
            return

        try:
            self.language_manager.set_language(language)
            self.retranslate_ui(show_saved=True)
        except Exception as error:
            QMessageBox.critical(
                self,
                self.language_manager.get("common.error"),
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

def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(STYLE)

    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
