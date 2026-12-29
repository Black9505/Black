"""Tasks page widget — manage AI development tasks."""
import json
import logging
import threading
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QFrame,
    QListWidget,
    QListWidgetItem,
    QLineEdit,
    QMessageBox,
    QSizePolicy,
)
from PySide6.QtGui import QFont


class TasksPage(QWidget):
    """Tasks page — manage AI development tasks."""

    def __init__(self, parent=None, language_manager=None, app_root=None):
        super().__init__(parent)
        self.language_manager = language_manager
        self.app_root = app_root
        self.tasks_file = self._get_tasks_file()
        self._tasks_lock = threading.Lock()
        self.tasks = self._load_tasks()
        self._build_ui()
        self._refresh_task_list()

    def _get_tasks_file(self):
        """Get path to tasks.json file."""
        if self.app_root:
            data_dir = Path(self.app_root).parent / "data" / "tasks"
        else:
            data_dir = Path(__file__).resolve().parents[3] / "data" / "tasks"
        data_dir.mkdir(parents=True, exist_ok=True)
        return data_dir / "tasks.json"

    def _load_tasks(self):
        """Load tasks from JSON file."""
        if self.tasks_file.exists():
            try:
                with self._tasks_lock:
                    with open(self.tasks_file, 'r', encoding='utf-8') as f:
                        return json.load(f)
            except Exception as e:
                logger.error("Failed to load tasks from %s: %s", self.tasks_file, e)
                QTimer.singleShot(0, lambda: QMessageBox.warning(
                    self,
                    self.language_manager.get("common.error", "Ошибка"),
                    self.language_manager.get(
                        "tasks.load_error",
                        f"Не удалось загрузить задачи: {e}\nБудет создан новый список задач.",
                    ),
                ))
                return []
        return []

    def _save_tasks(self):
        """Save tasks to JSON file."""
        try:
            self.tasks_file.parent.mkdir(parents=True, exist_ok=True)
            with self._tasks_lock:
                with open(self.tasks_file, 'w', encoding='utf-8') as f:
                    json.dump(self.tasks, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error("Failed to save tasks to %s: %s", self.tasks_file, e)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # Header
        header = QHBoxLayout()
        title = QLabel(self.language_manager.get("tasks.title", "ЗАДАЧИ"))
        title.setObjectName("PageTitle")
        header.addWidget(title)
        header.addStretch()

        # Add task button
        self.add_task_button = QPushButton(
            self.language_manager.get("tasks.add", "ДОБАВИТЬ ЗАДАЧУ")
        )
        self.add_task_button.setObjectName("Action")
        self.add_task_button.clicked.connect(self._add_task_dialog)
        header.addWidget(self.add_task_button)
        layout.addLayout(header)

        # Description
        subtitle = QLabel(self.language_manager.get("tasks.subtitle", "Управление задачами AI-команды"))
        subtitle.setObjectName("Muted")
        layout.addWidget(subtitle)

        # Stats row
        stats_layout = QHBoxLayout()
        self.total_label = QLabel("")
        self.total_label.setObjectName("Muted")
        self.done_label = QLabel("")
        self.done_label.setObjectName("Muted")
        stats_layout.addWidget(self.total_label)
        stats_layout.addStretch()
        stats_layout.addWidget(self.done_label)
        layout.addLayout(stats_layout)

        # Task list
        self.task_list = QListWidget()
        self.task_list.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.task_list.itemClicked.connect(self._on_task_clicked)
        layout.addWidget(self.task_list)

        # Task details
        details_title = QLabel(self.language_manager.get("tasks.details", "ДЕТАЛИ ЗАДАЧИ"))
        details_title.setStyleSheet("font-size: 11pt; font-weight: 600;")
        layout.addWidget(details_title)

        self.task_details = QTextEdit()
        self.task_details.setReadOnly(True)
        self.task_details.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout.addWidget(self.task_details)

        # Action buttons
        actions_layout = QHBoxLayout()
        self.execute_button = QPushButton(
            self.language_manager.get("tasks.execute", "НАЧАТЬ ВЫПОЛНЕНИЕ")
        )
        self.execute_button.setObjectName("Action")
        self.execute_button.clicked.connect(self._execute_task)
        actions_layout.addWidget(self.execute_button)

        self.complete_button = QPushButton(
            self.language_manager.get("tasks.complete", "ЗАВЕРШИТЬ")
        )
        self.complete_button.setObjectName("Success")
        self.complete_button.clicked.connect(self._complete_task)
        self.complete_button.setEnabled(False)
        actions_layout.addWidget(self.complete_button)

        self.delete_button = QPushButton(
            self.language_manager.get("tasks.delete", "УДАЛИТЬ ЗАДАЧУ")
        )
        self.delete_button.setObjectName("Danger")
        self.delete_button.clicked.connect(self._delete_task)
        actions_layout.addWidget(self.delete_button)

        layout.addLayout(actions_layout)

        # Auto-refresh timer
        self.refresh_timer = QTimer()
        self.refresh_timer.timeout.connect(self._refresh_task_list)
        self.refresh_timer.start(5000)  # Refresh every 5 seconds

    def _refresh_task_list(self):
        """Refresh task list display."""
        self.task_list.clear()
        
        for i, task in enumerate(self.tasks):
            status = task.get("status", "pending")
            title = task.get("title", "Без названия")
            
            # Status icon
            if status == "done":
                icon = "✅ "
            elif status == "in_progress":
                icon = "🔄 "
            else:
                icon = "⏳ "
            
            item = QListWidgetItem(f"{icon}{title}")
            item.setData(Qt.UserRole, i)
            
            # Set font and color based on status
            font = QFont()
            font.setBold(status != "done")
            item.setFont(font)
            
            if status == "done":
                item.setForeground(Qt.darkGray)
            elif status == "in_progress":
                item.setForeground(Qt.blue)
            
            self.task_list.addItem(item)
        
        # Update stats
        total = len(self.tasks)
        done = sum(1 for t in self.tasks if t.get("status") == "done")
        lang = "ru" if "tasks.title" in self.language_manager._translations else "en"
        
        if lang == "ru":
            self.total_label.setText(f"Всего: {total}")
            self.done_label.setText(f"Выполнено: {done}")
        else:
            self.total_label.setText(f"Total: {total}")
            self.done_label.setText(f"Done: {done}")

    def _add_task_dialog(self):
        """Show dialog to add a new task."""
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QLineEdit, QTextEdit, QDialogButtonBox
        
        dialog = QDialog(self)
        dialog.setWindowTitle(
            self.language_manager.get("tasks.add_title", "Добавить задачу")
            if "ru" in self.language_manager._translations.get("nav", {})
            else "Add Task"
        )
        dialog.resize(500, 400)
        
        layout = QVBoxLayout(dialog)
        
        title_label = QLabel(self.language_manager.get("tasks.title_label", "Название:"))
        layout.addWidget(title_label)
        
        title_input = QLineEdit()
        title_input.setPlaceholderText(
            self.language_manager.get("tasks.title_placeholder", "Введите название задачи")
        )
        layout.addWidget(title_input)
        
        desc_label = QLabel(self.language_manager.get("tasks.desc_label", "Описание:"))
        layout.addWidget(desc_label)
        
        desc_input = QTextEdit()
        desc_input.setPlaceholderText(
            self.language_manager.get("tasks.desc_placeholder", "Опишите задачу подробно")
        )
        layout.addWidget(desc_input)
        
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        
        if dialog.exec() == QDialog.Accepted:
            title = title_input.text().strip()
            description = desc_input.toPlainText().strip()
            
            if title:
                task = {
                    "id": len(self.tasks) + 1,
                    "title": title,
                    "description": description,
                    "status": "pending",
                    "created": datetime.now().isoformat(),
                    "completed": None,
                }
                self.tasks.append(task)
                self._save_tasks()
                self._refresh_task_list()

    def _on_task_clicked(self, item):
        """Show task details when clicked."""
        index = item.data(Qt.UserRole)
        if 0 <= index < len(self.tasks):
            task = self.tasks[index]
            status = task.get("status", "pending").upper()
            lang = "ru" if "tasks.title" in self.language_manager._translations else "en"
            
            if lang == "ru":
                status_text = {"pending": "ОЖИДАНИЕ", "in_progress": "В ПРОЦЕССЕ", "done": "ВЫПОЛНЕНО"}.get(
                    task.get("status"), task.get("status", "UNKNOWN")
                )
                details = (
                    f"{'='*60}\n"
                    f"ЗАДАЧА #{task.get('id')}\n"
                    f"{'='*60}\n"
                    f"Название: {task.get('title')}\n"
                    f"Статус: {status_text}\n"
                    f"Создана: {task.get('created', 'N/A')}\n"
                    f"Завершена: {task.get('completed', 'N/A')}\n"
                    f"\n{'='*60}\n"
                    f"ОПИСАНИЕ\n"
                    f"{'='*60}\n"
                    f"{task.get('description', 'Нет описания')}"
                )
            else:
                status_text = {"pending": "PENDING", "in_progress": "IN PROGRESS", "done": "DONE"}.get(
                    task.get("status"), task.get("status", "UNKNOWN")
                )
                details = (
                    f"{'='*60}\n"
                    f"TASK #{task.get('id')}\n"
                    f"{'='*60}\n"
                    f"Title: {task.get('title')}\n"
                    f"Status: {status_text}\n"
                    f"Created: {task.get('created', 'N/A')}\n"
                    f"Completed: {task.get('completed', 'N/A')}\n"
                    f"\n{'='*60}\n"
                    f"DESCRIPTION\n"
                    f"{'='*60}\n"
                    f"{task.get('description', 'No description')}"
                )
            
            self.task_details.setText(details)

    def _execute_task(self):
        """Mark current task as in progress and simulate execution."""
        current_item = self.task_list.currentItem()
        if not current_item:
            QMessageBox.warning(
                self,
                self.language_manager.get("tasks.warning", "Предупреждение"),
                self.language_manager.get("tasks.select_task", "Выберите задачу")
            )
            return
        
        index = current_item.data(Qt.UserRole)
        if 0 <= index < len(self.tasks):
            task = self.tasks[index]
            
            if task.get("status") == "done":
                QMessageBox.information(
                    self,
                    self.language_manager.get("tasks.info", "Информация"),
                    self.language_manager.get("tasks.already_done", "Задача уже выполнена")
                )
                return
            
            # Mark as in progress
            task["status"] = "in_progress"
            self._save_tasks()
            self._refresh_task_list()
            self._on_task_clicked(current_item)

            # Disable execute, enable complete button
            self.execute_button.setEnabled(False)
            executing_text = self.language_manager.get("tasks.executing", "ВЫПОЛНЕНИЕ...")
            self.execute_button.setText(executing_text)
            self.complete_button.setEnabled(True)

    def _complete_task(self, _index=None):
        """Mark the currently selected task as done."""
        current_item = self.task_list.currentItem()
        if not current_item:
            return

        index = current_item.data(Qt.UserRole)
        if 0 <= index < len(self.tasks):
            task = self.tasks[index]
            task["status"] = "done"
            task["completed"] = datetime.now().isoformat()
            self._save_tasks()
            self._refresh_task_list()
            self._on_task_clicked(self.task_list.item(index))

            # Reset buttons for next task
            self.execute_button.setEnabled(True)
            self.execute_button.setText(
                self.language_manager.get("tasks.execute", "НАЧАТЬ ВЫПОЛНЕНИЕ")
            )
            self.complete_button.setEnabled(False)

    def _delete_task(self):
        """Delete selected task."""
        current_item = self.task_list.currentItem()
        if not current_item:
            QMessageBox.warning(
                self,
                self.language_manager.get("tasks.warning", "Предупреждение"),
                self.language_manager.get("tasks.select_task", "Выберите задачу")
            )
            return
        
        index = current_item.data(Qt.UserRole)
        if 0 <= index < len(self.tasks):
            task = self.tasks[index]
            lang = "ru" if "tasks.title" in self.language_manager._translations else "en"
            
            if lang == "ru":
                confirm = QMessageBox.question(
                    self,
                    "Удаление задачи",
                    f"Удалить задачу '{task.get('title')}'?",
                    QMessageBox.Yes | QMessageBox.No
                )
            else:
                confirm = QMessageBox.question(
                    self,
                    "Delete Task",
                    f"Delete task '{task.get('title')}'?",
                    QMessageBox.Yes | QMessageBox.No
                )
            
            if confirm == QMessageBox.Yes:
                self.tasks.pop(index)
                self._save_tasks()
                self._refresh_task_list()
                self.task_details.clear()
