import json
import os
import tempfile
import uuid
from pathlib import Path


class TaskStore:
    REQUIRED_FIELDS = {"id", "title", "completed"}

    def __init__(self, path=None):
        if path is None:
            config_root = Path(
                os.environ.get(
                    "APPDATA",
                    os.environ.get(
                        "XDG_CONFIG_HOME",
                        Path.home() / ".config",
                    ),
                )
            )
            path = config_root / "Black9505" / "TaskList" / "tasks.json"

        self.path = Path(path)
        self._tasks = self._load()

    def tasks(self):
        return [dict(task) for task in self._tasks]

    def add(self, title):
        if not isinstance(title, str):
            raise TypeError("Task title must be a string.")

        title = title.strip()
        if not title:
            raise ValueError("Task title cannot be empty.")

        task = {
            "id": str(uuid.uuid4()),
            "title": title,
            "completed": False,
        }
        updated = [*self._tasks, task]
        self._save(updated)
        self._tasks = updated
        return dict(task)

    def set_completed(self, task_id, completed):
        if not isinstance(task_id, str) or type(completed) is not bool:
            raise ValueError("Invalid task update.")

        updated = [dict(task) for task in self._tasks]
        for task in updated:
            if task["id"] == task_id:
                task["completed"] = completed
                self._save(updated)
                self._tasks = updated
                return dict(task)

        raise KeyError(f"Unknown task: {task_id}")

    def remove(self, task_id):
        updated = [
            dict(task) for task in self._tasks
            if task["id"] != task_id
        ]
        if len(updated) == len(self._tasks):
            raise KeyError(f"Unknown task: {task_id}")

        self._save(updated)
        self._tasks = updated

    def _load(self):
        if not self.path.exists():
            return []

        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise ValueError(
                f"Task data is not valid JSON: {self.path}"
            ) from error

        if not isinstance(data, list):
            raise ValueError("Task data must be a JSON list.")

        tasks = []
        seen_ids = set()
        for task in data:
            if (
                not isinstance(task, dict)
                or set(task) != self.REQUIRED_FIELDS
                or not isinstance(task["id"], str)
                or not task["id"]
                or not isinstance(task["title"], str)
                or not task["title"].strip()
                or type(task["completed"]) is not bool
            ):
                raise ValueError("Task data contains an invalid task.")
            if task["id"] in seen_ids:
                raise ValueError("Task data contains duplicate task IDs.")
            seen_ids.add(task["id"])
            tasks.append(dict(task))

        return tasks

    def _save(self, tasks):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="",
                dir=self.path.parent,
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                json.dump(tasks, temporary_file, ensure_ascii=False, indent=2)
                temporary_file.write("\n")
                temporary_file.flush()
                os.fsync(temporary_file.fileno())

            os.replace(temporary_path, self.path)
            temporary_path = None
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
