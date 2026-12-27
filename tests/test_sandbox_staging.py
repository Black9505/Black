import json
import tempfile
import unittest
import uuid
from pathlib import Path

from app.core.sandbox_staging import (
    StagingError,
    stage_project_package,
)


class SandboxStagingTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

        self.package = {
            "project_name": "SafeProject",
            "files": {
                "main.py": "print('safe')\n",
                "src/helper.py": "VALUE = 42\n",
            },
        }
        self.run_id = str(uuid.uuid4())

    def test_creates_expected_structure(self):
        result = stage_project_package(
            self.package, self.run_id, self.root
        )

        self.assertEqual(result, self.root / "runs" / self.run_id)
        self.assertTrue((result / "manifest.json").is_file())
        self.assertTrue((result / "project" / "main.py").is_file())
        self.assertTrue((result / "project" / "src" / "helper.py").is_file())

    def test_manifest_matches_project_files(self):
        result = stage_project_package(
            self.package, self.run_id, self.root
        )

        manifest = json.loads(
            (result / "manifest.json").read_text(encoding="utf-8")
        )

        self.assertEqual(manifest["run_id"], self.run_id)
        self.assertEqual(manifest["project_name"], "SafeProject")
        self.assertEqual(manifest["schema_version"], 1)

        entries = {item["path"]: item for item in manifest["files"]}
        self.assertEqual(set(entries), set(self.package["files"]))

        for relative_path, content in self.package["files"].items():
            staged = (result / "project" / relative_path).read_bytes()
            expected = content.encode("utf-8")
            self.assertEqual(staged, expected)
            self.assertEqual(entries[relative_path]["size"], len(expected))

    def test_existing_run_id_is_never_overwritten(self):
        first = stage_project_package(
            self.package, self.run_id, self.root
        )
        original = (first / "project" / "main.py").read_bytes()

        changed = {
            "project_name": "SafeProject",
            "files": {"main.py": "print('changed')\n"},
        }

        with self.assertRaises(StagingError):
            stage_project_package(changed, self.run_id, self.root)

        self.assertEqual(
            (first / "project" / "main.py").read_bytes(), original
        )

    def test_invalid_package_creates_no_run(self):
        invalid = {
            "project_name": "SafeProject",
            "files": {"../escape.py": "print('bad')"},
        }

        with self.assertRaises(Exception):
            stage_project_package(invalid, self.run_id, self.root)

        runs = self.root / "runs"
        self.assertFalse(runs.exists() and any(runs.iterdir()))

    def test_invalid_run_id_is_rejected(self):
        with self.assertRaises(Exception):
            stage_project_package(
                self.package, "../escape", self.root
            )

        self.assertFalse((self.root / "runs").exists())

    def test_existing_unrelated_files_are_preserved(self):
        sentinel = self.root / "SANDBOX_TRANSFER_TEST.txt"
        sentinel.write_bytes(b"do not modify")

        stage_project_package(
            self.package, self.run_id, self.root
        )

        self.assertEqual(sentinel.read_bytes(), b"do not modify")

    def test_second_run_does_not_modify_first_run(self):
        first_id = self.run_id
        second_id = str(uuid.uuid4())

        first = stage_project_package(
            self.package, first_id, self.root
        )
        original = (first / "project" / "main.py").read_bytes()

        stage_project_package(
            self.package, second_id, self.root
        )

        self.assertEqual(
            (first / "project" / "main.py").read_bytes(), original
        )
        self.assertTrue(
            (self.root / "runs" / second_id / "manifest.json").is_file()
        )

    def test_final_windows_path_over_240_characters_is_rejected(self):
        final_directory = self.root / "runs" / self.run_id
        project_directory = final_directory / "project"

        base_length = len(
            str(project_directory).encode("utf-16-le")
        ) // 2

        filename_length = 240 - base_length

        self.assertGreaterEqual(filename_length, 8)
        self.assertLessEqual(filename_length, 255)

        filename = "x" * (filename_length - 4) + ".txt"

        package = {
            "project_name": "SafeProject",
            "files": {
                "main.py": "print('safe')\n",
                filename: "probe\n",
            },
        }

        expected_path = project_directory / filename
        expected_length = len(
            str(expected_path).encode("utf-16-le")
        ) // 2

        self.assertEqual(expected_length, 241)

        with self.assertRaises(StagingError):
            stage_project_package(
                package, self.run_id, self.root
            )

        self.assertFalse(final_directory.exists())

        runs = self.root / "runs"
        self.assertFalse(any(runs.iterdir()) if runs.exists() else False)

if __name__ == "__main__":
    unittest.main()