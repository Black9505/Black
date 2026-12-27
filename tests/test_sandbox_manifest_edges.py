import unittest

from app.core.sandbox_manifest import (
    ManifestError,
    validate_project_package,
)


class TestManifestWindowsEdgeCases(unittest.TestCase):

    def make_package(self, extra_path):
        return {
            "project_name": "ExampleProject",
            "files": {
                "main.py": "pass\n",
                extra_path: "data",
            },
        }

    def test_superscript_windows_device_names_rejected(self):
        reserved_paths = [
            "COM¹.txt",
            "COM².txt",
            "COM³.txt",
            "LPT¹.txt",
            "LPT².txt",
            "LPT³.txt",
            "folder/COM¹.py",
            "folder/LPT³.log",
        ]

        for path in reserved_paths:
            with self.subTest(path=path):
                with self.assertRaises(ManifestError):
                    validate_project_package(self.make_package(path))

    def test_unicode_surrogate_in_path_rejected(self):
        invalid_path = "\ud800.py"

        with self.assertRaises(ManifestError):
            validate_project_package(self.make_package(invalid_path))


if __name__ == "__main__":
    unittest.main(verbosity=2)