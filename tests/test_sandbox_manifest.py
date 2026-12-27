import hashlib
import unittest
import uuid

from app.core.sandbox_manifest import (
    ManifestError,
    validate_project_package,
    build_manifest,
)


def valid_package():
    return {
        "project_name": "ExampleProject",
        "files": {
            "main.py": "print('Hello')\n",
            "tests/test_main.py": "def test_example():\n    assert True\n",
            "README.md": "Example project\n",
        },
    }


class TestManifestValidation(unittest.TestCase):

    def assert_invalid(self, package):
        with self.assertRaises(ManifestError):
            validate_project_package(package)

    def test_valid_package(self):
        package = valid_package()
        result = validate_project_package(package)

        self.assertEqual(result["project_name"], "ExampleProject")
        self.assertEqual(result["files"], package["files"])

    def test_package_must_be_dict(self):
        for value in (None, [], "package", 123):
            with self.subTest(value=value):
                self.assert_invalid(value)

    def test_exact_top_level_keys_required(self):
        package = valid_package()
        package["unexpected"] = True
        self.assert_invalid(package)

    def test_project_name_validation(self):
        invalid_names = [
            "",
            "../project",
            ".",
            "..",
            "project.name",
            "project name",
            "CON",
            "NUL",
            "AUX",
            "COM1",
            "LPT9",
            "имя",
        ]

        for name in invalid_names:
            with self.subTest(name=name):
                package = valid_package()
                package["project_name"] = name
                self.assert_invalid(package)

    def test_files_must_be_nonempty_dict(self):
        for files in ({}, [], None, "main.py"):
            with self.subTest(files=files):
                package = valid_package()
                package["files"] = files
                self.assert_invalid(package)

    def test_file_content_must_be_string(self):
        package = valid_package()
        package["files"]["main.py"] = b"print('Hello')"
        self.assert_invalid(package)

    def test_at_least_one_python_file_required(self):
        package = {
            "project_name": "ExampleProject",
            "files": {"README.md": "Documentation"},
        }
        self.assert_invalid(package)

    def test_file_count_limit(self):
        package = {
            "project_name": "ExampleProject",
            "files": {
                f"file_{i}.txt": "x"
                for i in range(41)
            },
        }
        package["files"]["main.py"] = "pass\n"
        self.assert_invalid(package)

    def test_single_file_size_limit(self):
        package = valid_package()
        package["files"]["large.txt"] = "x" * 100_001
        self.assert_invalid(package)

    def test_total_project_size_limit(self):
        package = {
            "project_name": "ExampleProject",
            "files": {
                "main.py": "pass\n",
                "a.txt": "a" * 500_000,
                "b.txt": "b" * 500_000,
                "c.txt": "c",
            },
        }
        self.assert_invalid(package)

    def test_utf8_byte_size_is_used(self):
        package = valid_package()
        package["files"]["unicode.txt"] = "я" * 50_001
        self.assert_invalid(package)

    def test_path_traversal_rejected(self):
        paths = [
            "../outside.py",
            "folder/../../outside.py",
            "./main.py",
            "/absolute.py",
            "folder//main.py",
            "folder/",
        ]

        for path in paths:
            with self.subTest(path=path):
                package = valid_package()
                package["files"] = {path: "pass\n"}
                self.assert_invalid(package)

    def test_windows_path_forms_rejected(self):
        paths = [
            r"C:\temp\main.py",
            r"folder\main.py",
            "folder:stream.py",
            "main.py:stream",
            "folder<bad>/main.py",
            'folder"bad/main.py',
            "folder|bad/main.py",
            "folder?bad/main.py",
            "folder*bad/main.py",
        ]

        for path in paths:
            with self.subTest(path=path):
                package = valid_package()
                package["files"] = {path: "pass\n"}
                self.assert_invalid(package)

    def test_reserved_windows_names_rejected(self):
        paths = [
            "CON.txt",
            "folder/NUL.py",
            "AUX/data.txt",
            "COM1.log",
            "LPT9.py",
        ]

        for path in paths:
            with self.subTest(path=path):
                package = valid_package()
                package["files"] = {path: "pass\n"}
                self.assert_invalid(package)

    def test_trailing_dot_or_space_rejected(self):
        paths = [
            "folder./main.py",
            "folder /main.py",
            "main.py.",
            "main.py ",
        ]

        for path in paths:
            with self.subTest(path=path):
                package = valid_package()
                package["files"] = {path: "pass\n"}
                self.assert_invalid(package)

    def test_case_insensitive_duplicates_rejected(self):
        package = valid_package()
        package["files"]["MAIN.py"] = "print('duplicate')\n"
        self.assert_invalid(package)

    def test_file_directory_collision_rejected(self):
        paths = {
            "module": "not a directory",
            "module/main.py": "pass\n",
        }
        package = {
            "project_name": "ExampleProject",
            "files": paths,
        }
        self.assert_invalid(package)

    def test_python_syntax_errors_rejected(self):
        package = valid_package()
        package["files"]["broken.py"] = "def broken(:\n    pass\n"
        self.assert_invalid(package)

    def test_non_python_files_are_not_ast_parsed(self):
        package = valid_package()
        package["files"]["data.txt"] = "not Python: <xml>"
        result = validate_project_package(package)
        self.assertIn("data.txt", result["files"])


class TestManifestBuild(unittest.TestCase):

    def test_manifest_contains_expected_fields(self):
        package = valid_package()
        run_id = str(uuid.uuid4())

        manifest = build_manifest(package, run_id)

        self.assertEqual(manifest["schema_version"], 1)
        self.assertEqual(manifest["run_id"], run_id)
        self.assertEqual(
            manifest["project_name"],
            package["project_name"],
        )
        self.assertIsInstance(manifest["files"], list)

    def test_manifest_hashes_match_file_contents(self):
        package = valid_package()
        run_id = str(uuid.uuid4())

        manifest = build_manifest(package, run_id)

        entries = {
            item["path"]: item
            for item in manifest["files"]
        }

        for path, content in package["files"].items():
            encoded = content.encode("utf-8")
            expected_hash = hashlib.sha256(encoded).hexdigest()

            self.assertEqual(entries[path]["size"], len(encoded))
            self.assertEqual(entries[path]["sha256"], expected_hash)

    def test_manifest_file_order_is_deterministic(self):
        package = valid_package()
        run_id = str(uuid.uuid4())

        first = build_manifest(package, run_id)

        reversed_package = {
            "project_name": package["project_name"],
            "files": dict(reversed(list(package["files"].items()))),
        }

        second = build_manifest(reversed_package, run_id)

        self.assertEqual(first, second)

    def test_invalid_run_id_rejected(self):
        for run_id in ("", "not-a-uuid", "../invalid", None):
            with self.subTest(run_id=run_id):
                with self.assertRaises(ManifestError):
                    build_manifest(valid_package(), run_id)


if __name__ == "__main__":
    unittest.main(verbosity=2)