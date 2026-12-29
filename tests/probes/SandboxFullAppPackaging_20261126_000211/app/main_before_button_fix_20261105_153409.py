import sys
from pathlib import Path
import json
import html
import urllib.request
from PySide6.QtCore import Qt, QProcess, QThread, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QStackedWidget, QTextEdit, QLineEdit,
    QFrame, QGridLayout, QTabWidget, QListWidget, QMessageBox
)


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

            self.result.emit(answer["message"]["content"])

        except Exception as error:
            self.result.emit("Ошибка подключения к Ollama: " + str(error))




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


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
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

        subtitle = QLabel("DEVELOPMENT TEAM")
        subtitle.setObjectName("Subtitle")
        side.addWidget(subtitle)
        side.addSpacing(28)

        self.stack = QStackedWidget()
        self.pages = {}
        self.nav_buttons = []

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

        version = QLabel("BLACK AI DEV TEAM  |  STAGE 2")
        version.setObjectName("Muted")
        side.addWidget(version)

        main.addWidget(self.sidebar)
        main.addWidget(self.stack, 1)

        self.create_pages()
        self.open_page("Dashboard")
        self.check_ollama()

    def make_page(self, title, description):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 26, 30, 25)
        layout.setSpacing(18)

        heading = QLabel(title)
        heading.setObjectName("PageTitle")
        layout.addWidget(heading)

        info = QLabel(description)
        info.setObjectName("Muted")
        layout.addWidget(info)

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
            ("GPU", "NVIDIA RTX 3060 · 12 GB"),
            ("MEMORY", "32 GB RAM"),
            ("PYTHON", "Python 3.12"),
            ("WORKSPACE", "D:/BLACK_AI_DEV_TEAM"),
            ("MODE", "LOCAL / OFFLINE READY"),
        ]

        for i, (title, detail) in enumerate(items):
            grid.addWidget(self.card(title, detail), i // 3, i % 3)

        layout.addLayout(grid)
        layout.addSpacing(12)
        layout.addWidget(self.card(
            "DEVELOPMENT STATUS",
            "Stage 1 completed: Python, virtual environment and PySide6 installed."
        ))
        layout.addWidget(self.card(
            "NEXT MILESTONE",
            "Connect a local coding model, then implement the AI agent orchestrator."
        ))
        layout.addStretch()

        chat = self.make_page(
            "AI Chat",
            "Рабочее пространство общения с локальными моделями"
        )
        self.chat_history = QTextEdit()
        self.chat_history.setReadOnly(True)
        self.chat_history.setPlaceholderText("История диалога появится здесь...")
        chat.addWidget(self.chat_history, 1)

        row = QHBoxLayout()
        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText("Напиши сообщение...")
        self.chat_input.returnPressed.connect(self.send_message)
        send = QPushButton("SEND")
        send.setObjectName("Action")
        send.clicked.connect(self.send_message)
        row.addWidget(self.chat_input, 1)
        row.addWidget(send)
        chat.addLayout(row)

        note = QLabel(
            "Интерфейс чата создан. Подключение генерации ответов будет "
            "реализовано после установки модели."
        )
        note.setObjectName("Muted")
        chat.addWidget(note)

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

        for name, description in descriptions.items():
            page_layout = self.make_page(name, description)

            if name == "AI Team":
                self.create_team_page(page_layout)
                continue

            if name == "Projects":
                self.create_projects_page(page_layout)
                continue

            page_layout.addWidget(self.card(
                name.upper(),
                "Модуль создан в интерфейсе. Функциональность будет "
                "подключаться поэтапно."
            ))
            page_layout.addStretch()



    def create_projects_page(self, layout):
        import sys
        core_path = str(Path(__file__).resolve().parent / 'core')
        if core_path not in sys.path:
            sys.path.insert(0, core_path)
        from project_builder import ProjectBuilder

        self.projects_root = Path(__file__).resolve().parent.parent / "projects"
        self.project_builder = ProjectBuilder(
            workspace_root=self.projects_root
        )
        self.staged_project_files = {}

        intro = QLabel(
            "Create projects, add source files and validate Python syntax."
        )
        intro.setObjectName("Muted")
        layout.addWidget(intro)

        layout.addWidget(QLabel("PROJECT NAME"))
        self.project_name_input = QLineEdit()
        self.project_name_input.setPlaceholderText("Example: MY_NEW_APP")
        layout.addWidget(self.project_name_input)

        layout.addWidget(QLabel("FILE NAME"))
        self.project_file_input = QLineEdit("main.py")
        self.project_file_input.setPlaceholderText("main.py")
        layout.addWidget(self.project_file_input)

        layout.addWidget(QLabel("FILE CONTENT"))
        self.project_file_content = QTextEdit()
        self.project_file_content.setPlaceholderText(
            "Write or paste the source code for this file..."
        )
        self.project_file_content.setMinimumHeight(150)
        layout.addWidget(self.project_file_content)

        staged_row = QHBoxLayout()
        staged_row.addWidget(QLabel("FILES TO CREATE"))
        staged_row.addStretch()

        add_file_button = QPushButton("ADD FILE")
        add_file_button.setObjectName("Action")
        add_file_button.clicked.connect(self.add_project_file)
        staged_row.addWidget(add_file_button)
        layout.addLayout(staged_row)

        self.staged_files_list = QListWidget()
        self.staged_files_list.setMaximumHeight(100)
        layout.addWidget(self.staged_files_list)

        create_button = QPushButton("CREATE PROJECT")
        create_button.setObjectName("Action")
        create_button.clicked.connect(self.create_project_from_ui)
        layout.addWidget(create_button)

        layout.addWidget(QLabel("EXISTING PROJECTS"))

        projects_row = QHBoxLayout()

        self.projects_list = QListWidget()
        self.projects_list.setMinimumWidth(250)
        self.projects_list.itemSelectionChanged.connect(
            self.show_selected_project
        )
        projects_row.addWidget(self.projects_list, 1)

        self.project_details = QTextEdit()
        self.project_details.setReadOnly(True)
        self.project_details.setPlaceholderText(
            "Select a project to inspect its files."
        )
        projects_row.addWidget(self.project_details, 2)

        layout.addLayout(projects_row, 1)

        actions = QHBoxLayout()

        refresh_button = QPushButton("REFRESH")
        refresh_button.clicked.connect(self.refresh_projects)

        validate_button = QPushButton("VALIDATE SELECTED")
        validate_button.setObjectName("Action")
        validate_button.clicked.connect(self.validate_selected_project)

        quality_button = QPushButton("CODE QUALITY CHECK")
        quality_button.setObjectName("Action")
        quality_button.clicked.connect(self.run_code_quality_check)

        run_tests_button = QPushButton("RUN TESTS")
        run_tests_button.setObjectName("Action")
        run_tests_button.clicked.connect(self.run_project_tests)

        actions.addWidget(refresh_button)
        actions.addWidget(validate_button)
        actions.addWidget(quality_button)
        layout.addLayout(actions)

        self.projects_status = QLabel("Ready.")
        self.projects_status.setObjectName("Muted")
        layout.addWidget(self.projects_status)

        self.refresh_projects()

    def add_project_file(self):
        filename = self.project_file_input.text().strip()
        content = self.project_file_content.toPlainText()

        if not filename:
            QMessageBox.warning(self, "Missing filename", "Enter a file name.")
            return

        if not content.strip():
            QMessageBox.warning(self, "Empty file", "Enter file content first.")
            return

        if filename in self.staged_project_files:
            QMessageBox.warning(
                self, "Duplicate file", "This file is already in the list."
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
            QMessageBox.warning(self, "Missing name", "Enter a project name.")
            return

        if not self.staged_project_files:
            QMessageBox.warning(
                self, "No files", "Add at least one file before creating."
            )
            return

        try:
            result = self.project_builder.create_project(
                name, dict(self.staged_project_files)
            )

            if not result.get("success"):
                QMessageBox.warning(
                    self, "Project creation failed", str(result)
                )
                return

            QMessageBox.information(
                self,
                "Project created",
                f"Project: {name}\nPath: {result.get('path')}"
            )

            self.staged_project_files.clear()
            self.staged_files_list.clear()
            self.project_name_input.clear()
            self.refresh_projects()
            self.projects_status.setText(f"Created: {name}")

        except Exception as error:
            QMessageBox.critical(self, "Creation error", str(error))

    def refresh_projects(self):
        self.projects_list.clear()
        self.projects_root.mkdir(parents=True, exist_ok=True)

        for folder in sorted(self.projects_root.iterdir()):
            if folder.is_dir():
                self.projects_list.addItem(folder.name)

        self.projects_status.setText(
            f"Projects found: {self.projects_list.count()}"
        )

    def show_selected_project(self):
        selected = self.projects_list.selectedItems()

        if not selected:
            self.project_details.clear()
            return

        name = selected[0].text()
        folder = self.projects_root / name

        lines = [f"PROJECT: {name}", "", "FILES:"]

        try:
            for file_path in sorted(folder.rglob("*")):
                if file_path.is_file():
                    relative = file_path.relative_to(folder)
                    lines.append(f"  {relative}")
        except OSError as error:
            lines.append(f"Cannot read project: {error}")

        self.project_details.setPlainText("\n".join(lines))



    def run_project_tests(self):
        selected = self.projects_list.selectedItems()

        if not selected:
            QMessageBox.warning(
                self, "No project selected", "Select a project first."
            )
            return

        name = selected[0].text()

        answer = QMessageBox.question(
            self,
            "Confirm test execution",
            f"Run Python tests for project '{name}'?\n\n"
            "This executes project code. Continue only if you trust "
            "the project and its tests.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if answer != QMessageBox.Yes:
            return

        try:
            import sys

            core_path = str(Path(__file__).resolve().parent / "core")
            if core_path not in sys.path:
                sys.path.insert(0, core_path)

            from test_runner import TestRunner

            self.projects_status.setText(
                f"Running tests: {name} ..."
            )

            runner = TestRunner(self.projects_root)
            result = runner.run_tests(name, timeout=60)
            report_path = runner.save_report(name, result)

            message = (
                f"Project: {name}\n"
                f"Status: {result['status']}\n"
                f"Success: {result['success']}\n"
                f"Report: {report_path}\n\n"
                f"OUTPUT:\n{result.get('output', '')}"
            )

            if len(message) > 10000:
                message = message[:10000] + "\n\n[Output truncated]"

            if result["success"]:
                QMessageBox.information(
                    self, "Tests passed", message
                )
            else:
                QMessageBox.warning(
                    self, "Tests not passed", message
                )

            self.projects_status.setText(
                f"Tests finished: {name} — {result['status']}"
            )

        except Exception as error:
            self.projects_status.setText("Test execution failed.")
            QMessageBox.critical(
                self, "Test Runner error", str(error)
            )

    def run_code_quality_check(self):
        selected = self.projects_list.selectedItems()

        if not selected:
            QMessageBox.warning(
                self, "No project selected", "Select a project first."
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
                f"Project: {name}",
                f"Files checked: {result['checked_files']}",
                f"Errors: {result['errors']}",
                f"Warnings: {result['warnings']}",
                f"Info: {result['info']}",
                "",
                "REPORT:",
                report_path,
                "",
                "FINDINGS:"
            ]

            for item in issues[:12]:
                lines.append(
                    f"[{item['severity'].upper()}] "
                    f"{item['file']}:{item['line']} "
                    f"{item['code']}"
                )
                lines.append(f"  {item['message']}")
                lines.append(f"  Fix: {item['recommendation']}")

            if len(issues) > 12:
                lines.append(f"... and {len(issues) - 12} more findings.")

            if not issues:
                lines.append("No issues found.")

            message = "\n".join(lines)

            if result["errors"] or result["warnings"]:
                QMessageBox.warning(
                    self, "Code quality analysis", message
                )
            else:
                QMessageBox.information(
                    self, "Code quality analysis", message
                )

            self.projects_status.setText(
                f"Code analysis finished: {name}"
            )

        except Exception as error:
            QMessageBox.critical(
                self, "Code analysis error", str(error)
            )

    def validate_selected_project(self):
        selected = self.projects_list.selectedItems()

        if not selected:
            QMessageBox.warning(
                self, "No project selected", "Select a project first."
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
                    "Validation completed with errors",
                    f"Checked files: {result.get('checked_files', 0)}\n\n"
                    f"{message}\n\nReport: {report_path}"
                )
            else:
                QMessageBox.information(
                    self,
                    "Validation successful",
                    f"Project: {name}\n"
                    f"Checked files: {result.get('checked_files', 0)}\n"
                    f"No Python syntax errors.\n\nReport: {report_path}"
                )

            self.projects_status.setText(
                f"Validation finished: {name}"
            )

        except Exception as error:
            QMessageBox.critical(self, "Validation error", str(error))


    def create_team_page(self, layout):
        intro = QLabel(
            "Четыре локальных AI-специалиста работают над одной задачей."
        )
        intro.setObjectName("Muted")
        layout.addWidget(intro)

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

        self.team_status = QLabel("Ожидание задачи")
        self.team_status.setObjectName("Muted")
        controls.addWidget(self.team_status, 1)

        layout.addLayout(controls)

        self.team_tabs = QTabWidget()
        self.team_outputs = {}

        for role in ("ARCHITECT", "CODER", "REVIEWER", "DEBUGGER"):
            output = QTextEdit()
            output.setReadOnly(True)
            output.setPlaceholderText(
                "Результат специалиста появится здесь."
            )
            self.team_outputs[role] = output
            self.team_tabs.addTab(output, role)

        layout.addWidget(self.team_tabs, 1)
        self.team_worker = None

    def start_team_task(self):
        task = self.team_task.toPlainText().strip()

        if not task:
            self.team_status.setText("Сначала введи задачу.")
            return

        if self.team_worker is not None and self.team_worker.isRunning():
            return

        for output in self.team_outputs.values():
            output.clear()

        self.team_start_button.setEnabled(False)
        self.team_status.setText("Запускаем команду...")

        self.team_worker = TeamWorker(task)
        self.team_worker.step.connect(self.team_step_update)
        self.team_worker.team_result.connect(self.team_result_ready)
        self.team_worker.team_error.connect(self.team_error)

        self.team_worker.start()

    def team_step_update(self, role, status):
        self.team_status.setText(f"{role}: {status}")

    def team_result_ready(self, results):
        for role, answer in results.items():
            if role in self.team_outputs:
                self.team_outputs[role].setPlainText(answer)

        try:
            from datetime import datetime

            folder = Path(__file__).resolve().parent.parent / "data" / "team_runs"
            folder.mkdir(parents=True, exist_ok=True)

            filename = datetime.now().strftime("team_%Y%m%d_%H%M%S.txt")
            report = folder / filename

            with report.open("w", encoding="utf-8") as file:
                for role, answer in results.items():
                    file.write("=" * 60 + "\\n")
                    file.write(role + "\\n")
                    file.write("=" * 60 + "\\n")
                    file.write(answer + "\\n\\n")

            self.team_status.setText(f"Команда завершила работу. Отчёт: {report.name}")

        except Exception as error:
            self.team_status.setText("Работа завершена, ошибка сохранения: " + str(error))

        self.team_start_button.setEnabled(True)
        self.team_tabs.setCurrentIndex(3)

    def team_error(self, error):
        self.team_status.setText("Ошибка команды: " + error)
        self.team_start_button.setEnabled(True)


    def open_page(self, name):
        self.stack.setCurrentWidget(self.pages[name])
        for page_name, button in self.nav_buttons:
            button.setChecked(page_name == name)

    def send_message(self):
        message = self.chat_input.text().strip()
        if not message:
            return

        self.chat_history.append(
            f"<b style='color:#65d8ff'>YOU:</b> {html.escape(message)}"
        )
        self.chat_history.append(
            "<span style='color:#e8bd63'>BLACK AI:</span> Генерирую ответ..."
        )
        self.chat_input.clear()
        self.chat_input.setEnabled(False)

        self.chat_worker = OllamaWorker(message)
        self.chat_worker.result.connect(self.handle_chat_result)
        self.chat_worker.finished.connect(self.chat_finished)
        self.chat_worker.start()

    def handle_chat_result(self, answer):
        safe_answer = html.escape(answer).replace("\\n", "<br>")
        self.chat_history.append(
            f"<b style='color:#65df9a'>QWEN CODER:</b><br>{safe_answer}"
        )

    def chat_finished(self):
        self.chat_input.setEnabled(True)
        self.chat_input.setFocus()

    def check_ollama(self):
        self.process = QProcess(self)
        self.process.finished.connect(self.ollama_checked)
        self.process.start("ollama", ["list"])

    def ollama_checked(self, exit_code, exit_status):
        if exit_code == 0:
            self.ollama_label.setText("● OLLAMA: ONLINE")
            self.ollama_label.setStyleSheet("color: #65df9a; padding: 8px;")
        else:
            self.ollama_label.setText("● OLLAMA: ERROR")
            self.ollama_label.setStyleSheet("color: #ff7272; padding: 8px;")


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
