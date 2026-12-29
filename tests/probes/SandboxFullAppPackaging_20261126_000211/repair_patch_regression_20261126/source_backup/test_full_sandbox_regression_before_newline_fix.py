import sys
import uuid
import hashlib
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "package_src"
CORE = ROOT / "core"
sys.path.insert(0, str(CORE))

from sandbox_manifest import (
    validate_project_package,
    build_manifest,
    ManifestError,
)
from project_builder import ProjectBuilder
from repair_patch import RepairPatch, PatchApplyError, PatchValidationError


class ManifestRegression(unittest.TestCase):
    def package(self, files=None):
        return {
            "project_name": "RegressionProject",
            "files": files or {"main.py": "print('ok')\n"},
        }

    def test_valid_package(self):
        result = validate_project_package(self.package())
        self.assertIn("main.py", result["files"])

    def test_exact_file_limit(self):
        validate_project_package(
            self.package({"main.py": "x" * 100000})
        )

    def test_file_over_limit(self):
        with self.assertRaises(ManifestError):
            validate_project_package(
                self.package({"main.py": "x" * 100001})
            )

    def test_total_size_over_limit(self):
        files = {
            f"file{i}.py": "x" * 100000
            for i in range(11)
        }
        with self.assertRaises(ManifestError):
            validate_project_package(self.package(files))

    def test_file_count_over_limit(self):
        files = {f"file{i}.py": "x" for i in range(41)}
        with self.assertRaises(ManifestError):
            validate_project_package(self.package(files))

    def test_traversal_rejected(self):
        with self.assertRaises(ManifestError):
            validate_project_package(
                self.package({"../escape.py": "print('bad')"})
            )

    def test_reserved_windows_name_rejected(self):
        with self.assertRaises(ManifestError):
            validate_project_package(
                self.package({"CON.txt": "print('bad')"})
            )

    def test_case_insensitive_duplicate_rejected(self):
        with self.assertRaises(ManifestError):
            validate_project_package(
                self.package({
                    "main.py": "print(1)",
                    "MAIN.PY": "print(2)",
                })
            )

    def test_file_directory_collision_rejected(self):
        with self.assertRaises(ManifestError):
            validate_project_package(
                self.package({
                    "src": "not a directory",
                    "src/main.py": "print('x')",
                })
            )

    def test_invalid_python_rejected(self):
        with self.assertRaises(ManifestError):
            validate_project_package(
                self.package({"main.py": "def broken(:\n"})
            )

    def test_manifest_uuid_and_hashes(self):
        run_id = str(uuid.uuid4())
        manifest = build_manifest(self.package(), run_id)
        self.assertEqual(manifest["run_id"], run_id)
        self.assertEqual(
            manifest["files"][0]["sha256"],
            hashlib.sha256(b"print('ok')\n").hexdigest(),
        )

    def test_noncanonical_uuid_rejected(self):
        with self.assertRaises(ManifestError):
            build_manifest(self.package(), str(uuid.uuid4()).upper())


class ProjectBuilderRegression(unittest.TestCase):
    def test_create_and_validate_project(self):
        with tempfile.TemporaryDirectory() as temp:
            builder = ProjectBuilder(Path(temp) / "projects")
            result = builder.create_project(
                "Alpha",
                {"main.py": "print('hello')\n"},
            )
            self.assertTrue(result["success"])
            validation = builder.validate_project("Alpha")
            self.assertTrue(validation["success"])
            self.assertEqual(validation["checked_files"], 1)

    def test_traversal_rejected_without_escape_file(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp) / "projects"
            builder = ProjectBuilder(workspace)
            with self.assertRaises((ValueError, ManifestError)):
                builder.create_project(
                    "Alpha",
                    {"../escape.py": "print('bad')"},
                )
            self.assertFalse((Path(temp) / "escape.py").exists())
            self.assertFalse((workspace / "Alpha").exists())

    def test_duplicate_project_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            builder = ProjectBuilder(Path(temp) / "projects")
            builder.create_project("Alpha", {"main.py": "print(1)"})
            with self.assertRaises(FileExistsError):
                builder.create_project("Alpha", {"main.py": "print(2)"})


class RepairPatchRegression(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temp.name) / "projects"
        self.workspace.mkdir()
        self.project = self.workspace / "PatchProject"
        self.project.mkdir()
        self.repair = RepairPatch(self.workspace)

    def tearDown(self):
        self.temp.cleanup()

    def patch_data(self, path, action, content, original=None):
        expected = (
            hashlib.sha256(original).hexdigest()
            if action == "replace" else None
        )
        return {
            "version": RepairPatch.VERSION,
            "project": self.project.name,
            "changes": [{
                "path": path,
                "action": action,
                "expected_sha256": expected,
                "content": content,
            }],
        }

    def test_create_file(self):
        result = self.repair.apply(
            self.project,
            self.patch_data("new.py", "create", "print('new')\n"),
            backup_callback=lambda *args: None,
        )
        self.assertTrue(result["success"])
        self.assertEqual(
            (self.project / "new.py").read_text(encoding="utf-8"),
            "print('new')\n",
        )

    def test_replace_file(self):
        target = self.project / "main.py"
        original = b"print('old')\n"
        target.write_bytes(original)

        result = self.repair.apply(
            self.project,
            self.patch_data(
                "main.py", "replace", "print('new')\n", original
            ),
            backup_callback=lambda *args: None,
        )
        self.assertTrue(result["success"])
        self.assertEqual(target.read_text(encoding="utf-8"), "print('new')\n")

    def test_wrong_hash_rejected_without_modification(self):
        target = self.project / "main.py"
        target.write_text("original", encoding="utf-8")
        data = self.patch_data(
            "main.py", "replace", "replacement", b"not the original"
        )
        with self.assertRaises(PatchValidationError):
            self.repair.apply(
                self.project, data, backup_callback=lambda *args: None
            )
        self.assertEqual(target.read_text(encoding="utf-8"), "original")

    def test_traversal_rejected(self):
        data = self.patch_data(
            "../escape.py", "create", "print('bad')"
        )
        with self.assertRaises(PatchValidationError):
            self.repair.apply(
                self.project, data, backup_callback=lambda *args: None
            )
        self.assertFalse((self.workspace / "escape.py").exists())

    def test_backup_failure_prevents_all_writes(self):
        target = self.project / "main.py"
        original = b"original"
        target.write_bytes(original)
        data = self.patch_data(
            "main.py", "replace", "replacement", original
        )

        def fail_backup(*args):
            raise OSError("Injected backup failure")

        with self.assertRaises(OSError):
            self.repair.apply(
                self.project, data, backup_callback=fail_backup
            )
        self.assertEqual(target.read_bytes(), original)

    def test_post_commit_failure_rolls_back(self):
        target = self.project / "main.py"
        original = "ORIGINAL\n"
        replacement = "REPLACEMENT\n"
        target.write_text(original, encoding="utf-8")

        data = self.patch_data(
            "main.py", "replace", replacement, original.encode("utf-8")
        )
        original_atomic = self.repair._atomic_replace
        state = {"raised": False}

        def fail_after_commit(path, content, on_staged=None):
            original_atomic(path, content, on_staged)
            if not state["raised"]:
                state["raised"] = True
                raise OSError("Injected post-commit failure")

        self.repair._atomic_replace = fail_after_commit

        with self.assertRaises(PatchApplyError):
            self.repair.apply(
                self.project, data, backup_callback=lambda *args: None
            )

        self.assertEqual(target.read_text(encoding="utf-8"), original)


if __name__ == "__main__":
    unittest.main(verbosity=2)