import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

if __package__:
    from .task_store import TaskStore
else:
    from task_store import TaskStore


class TaskWindow(QMainWindow):
    def __init__(self, store=None):
        super().__init__()
        self.store = store or TaskStore()
        self.setWindowTitle("Мои задачи")
        self.resize(520, 600)

        root = QWidget()
        layout = QVBoxLayout(root)

        add_row = QHBoxLayout()
        self.task_input = QLineEdit()
        self.task_input.setPlaceholderText("Напишите новую задачу...")
        self.task_input.returnPressed.connect(self.add_task)
        add_button = QPushButton("Добавить")
        add_button.clicked.connect(self.add_task)
        add_row.addWidget(self.task_input, 1)
        add_row.addWidget(add_button)
        layout.addLayout(add_row)

        self.task_list = QListWidget()
        self.task_list.itemChanged.connect(self.update_task)
        layout.addWidget(self.task_list, 1)

        self.delete_button = QPushButton("Удалить выбранную задачу")
        self.delete_button.clicked.connect(self.delete_task)
        layout.addWidget(self.delete_button)

        self.setCentralWidget(root)
        self.refresh_tasks()

    def refresh_tasks(self):
        self.task_list.blockSignals(True)
        try:
            self.task_list.clear()
            for task in self.store.tasks():
                item = QListWidgetItem(task["title"])
                item.setData(Qt.ItemDataRole.UserRole, task["id"])
                item.setFlags(
                    item.flags()
                    | Qt.ItemFlag.ItemIsUserCheckable
                    | Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                )
                item.setCheckState(
                    Qt.CheckState.Checked
                    if task["completed"]
                    else Qt.CheckState.Unchecked
                )
                self.task_list.addItem(item)
        finally:
            self.task_list.blockSignals(False)

        self.update_status()

    def update_status(self):
        remaining = sum(not task["completed"] for task in self.store.tasks())
        self.statusBar().showMessage(f"Осталось задач: {remaining}")

    def add_task(self):
        title = self.task_input.text()
        if not title.strip():
            self.statusBar().showMessage("Введите текст задачи.")
            return

        try:
            self.store.add(title)
        except OSError as error:
            self.show_storage_error(error)
            return

        self.task_input.clear()
        self.refresh_tasks()

    def update_task(self, item):
        task_id = item.data(Qt.ItemDataRole.UserRole)
        completed = item.checkState() == Qt.CheckState.Checked
        try:
            self.store.set_completed(task_id, completed)
        except OSError as error:
            saved_task = next(
                task for task in self.store.tasks()
                if task["id"] == task_id
            )
            self.task_list.blockSignals(True)
            item.setCheckState(
                Qt.CheckState.Checked
                if saved_task["completed"]
                else Qt.CheckState.Unchecked
            )
            self.task_list.blockSignals(False)
            self.show_storage_error(error)
            return
        self.update_status()

    def delete_task(self):
        item = self.task_list.currentItem()
        if item is None:
            self.statusBar().showMessage("Сначала выберите задачу.")
            return

        try:
            self.store.remove(item.data(Qt.ItemDataRole.UserRole))
        except OSError as error:
            self.show_storage_error(error)
            return
        self.refresh_tasks()

    def show_storage_error(self, error):
        QMessageBox.critical(
            self,
            "Ошибка сохранения",
            f"Не удалось сохранить список задач:\n{error}",
        )


def main():
    app = QApplication(sys.argv)
    try:
        window = TaskWindow()
    except (OSError, ValueError) as error:
        QMessageBox.critical(
            None,
            "Ошибка загрузки задач",
            f"Не удалось открыть список задач:\n{error}",
        )
        return 1
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
