import json
import tempfile
import unittest
from pathlib import Path

from examples.task_list.task_store import TaskStore


class TaskStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.path = Path(self.temporary_directory.name) / "data" / "tasks.json"
        self.store = TaskStore(self.path)

    def test_add_and_reload_persisted_task(self):
        task = self.store.add("  Купить хлеб  ")

        self.assertEqual(task["title"], "Купить хлеб")
        self.assertFalse(task["completed"])
        self.assertEqual(TaskStore(self.path).tasks(), [task])

    def test_completion_and_removal_are_persisted(self):
        task = self.store.add("Проверить сборку")
        self.store.set_completed(task["id"], True)

        self.assertTrue(TaskStore(self.path).tasks()[0]["completed"])

        self.store.remove(task["id"])
        self.assertEqual(TaskStore(self.path).tasks(), [])

    def test_rejects_empty_titles_without_changing_tasks(self):
        for title in ("", "  ", None):
            with self.subTest(title=title):
                with self.assertRaises((TypeError, ValueError)):
                    self.store.add(title)

        self.assertEqual(self.store.tasks(), [])
        self.assertFalse(self.path.exists())

    def test_rejects_invalid_or_duplicate_persisted_tasks(self):
        invalid_data = [
            [{"id": "x", "title": "Task", "completed": "false"}],
            [
                {"id": "x", "title": "One", "completed": False},
                {"id": "x", "title": "Two", "completed": True},
            ],
        ]

        for data in invalid_data:
            with self.subTest(data=data):
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_text(
                    json.dumps(data),
                    encoding="utf-8",
                )
                with self.assertRaises(ValueError):
                    TaskStore(self.path)
