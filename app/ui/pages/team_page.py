"""AI Team page widget."""
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import Qt


class TeamPage(QWidget):
    """AI Team page — task orchestration UI."""

    def __init__(self, parent=None, language_manager=None):
        super().__init__(parent)
        self.language_manager = language_manager
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        self.team_intro = QLabel(
            "Четыре локальных AI-специалиста работают над одной задачей."
        )
        self.team_intro.setObjectName("Muted")
        layout.addWidget(self.team_intro)

        self.team_task_label = QLabel(self.language_manager.get("ai_team.task_label", "AI TEAM TASK"))
        layout.addWidget(self.team_task_label)

        self.team_task = QTextEdit()
        self.team_task.setPlaceholderText(
            self.language_manager.get("ai_team.task_placeholder", "Опиши программу или задачу, которую должна выполнить команда...")
        )
        self.team_task.setMaximumHeight(130)
        layout.addWidget(self.team_task)

        controls = QHBoxLayout()

        self.team_start_button = QPushButton(self.language_manager.get("ai_team.start", "ЗАПУСТИТЬ AI КОМАНДУ"))
        self.team_start_button.setObjectName("Action")
        controls.addWidget(self.team_start_button)

        self.team_create_project_button = QPushButton(
            self.language_manager.get("ai_team.create_project", "СОЗДАТЬ ПРОЕКТ ИЗ AI КОМАНДЫ")
        )
        self.team_create_project_button.setObjectName("Action")
        self.team_create_project_button.setEnabled(False)
        controls.addWidget(self.team_create_project_button)

        self.team_status = QLabel(self.language_manager.get("ai_team.waiting", "Ожидание задачи"))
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
                self.language_manager.get("ai_team.output_placeholder", "Результат специалиста появится здесь.")
            )
            self.team_outputs[role] = output
            self.team_role_tabs[role] = self.team_tabs.addTab(
                output, role
            )

        layout.addWidget(self.team_tabs, 1)

    def get_task(self):
        return self.team_task.toPlainText().strip()
