from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from app.core.project_environment import (
    ProjectEnvironmentError,
    ProjectTestEnvironment,
)


class ProjectTestEnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        root = Path(self.temporary_directory.name)
        self.workspace = root / "projects"
        self.project = self.workspace / "sample"
        self.project.mkdir(parents=True)
        self.environment_root = root / "dependency-wheels"
        self.environment = ProjectTestEnvironment(
            self.workspace,
            environment_root=self.environment_root,
        )

    def _fake_run(self, calls, return_code=0, requirement_snapshots=None):
        def run(command, **_kwargs):
            calls.append(command)
            if requirement_snapshots is not None and "-r" in command:
                requirement_path = Path(command[command.index("-r") + 1])
                requirement_snapshots.append(
                    (requirement_path, requirement_path.read_text(encoding="utf-8"))
                )
            if command[1:3] == ["-m", "pip"]:
                destination = Path(command[command.index("--dest") + 1])
                (destination / "sample-1.0-py3-none-any.whl").write_bytes(
                    b"wheel bytes",
                )
            return subprocess.CompletedProcess(
                command,
                return_code,
                "",
                "simulated pip failure" if return_code else "",
            )

        return run

    def test_no_dependencies_do_not_create_a_wheelhouse(self):
        (self.project / "requirements.txt").write_text(
            "# no dependencies\n",
            encoding="utf-8",
        )

        self.assertFalse(self.environment.dependencies_need_install("sample"))
        self.assertIsNone(self.environment.prepare("sample"))
        self.assertFalse(self.environment_root.exists())

    def test_build_tool_wheels_require_approval_without_project_requirements(self):
        digest = self.environment.requirements_signature(
            "sample",
            include_build_tool=True,
        )
        self.assertIsNotNone(digest)
        self.assertTrue(
            self.environment.dependencies_need_install(
                "sample",
                include_build_tool=True,
            )
        )

        calls = []
        snapshots = []
        with patch(
            "app.core.project_environment.subprocess.run",
            side_effect=self._fake_run(
                calls,
                requirement_snapshots=snapshots,
            ),
        ):
            with self.assertRaises(ProjectEnvironmentError):
                self.environment.prepare(
                    "sample",
                    install_dependencies=True,
                    include_build_tool=True,
                )
            wheelhouse = self.environment.prepare(
                "sample",
                install_dependencies=True,
                approved_requirements_digest=digest,
                include_build_tool=True,
            )

        self.assertTrue(wheelhouse.is_dir())
        self.assertEqual(snapshots[0][1], "pyinstaller>=6,<7\n")
        self.assertFalse(
            self.environment.dependencies_need_install(
                "sample",
                include_build_tool=True,
            )
        )

    def test_downloads_only_wheels_after_explicit_approval(self):
        requirements = self.project / "requirements.txt"
        requirements.write_text("example-package==1.0\n", encoding="utf-8")
        approved_digest = self.environment.requirements_signature("sample")
        calls = []
        snapshots = []

        self.assertTrue(self.environment.dependencies_need_install("sample"))
        with self.assertRaises(ProjectEnvironmentError):
            self.environment.prepare("sample")

        with patch(
            "app.core.project_environment.subprocess.run",
            side_effect=self._fake_run(
                calls,
                requirement_snapshots=snapshots,
            ),
        ):
            wheelhouse = self.environment.prepare(
                "sample",
                install_dependencies=True,
                approved_requirements_digest=approved_digest,
            )

        self.assertTrue(wheelhouse.is_dir())
        self.assertEqual(len(calls), 1)
        self.assertIn("--only-binary=:all:", calls[0])
        self.assertEqual(calls[0][1:3], ["-m", "pip"])
        self.assertNotEqual(snapshots[0][0], requirements)
        self.assertEqual(snapshots[0][1], "example-package==1.0\n")
        self.assertFalse(self.environment.dependencies_need_install("sample"))

    def test_requirements_must_match_the_approved_snapshot(self):
        requirements = self.project / "requirements.txt"
        requirements.write_text("first-package==1.0\n", encoding="utf-8")
        approved_digest = self.environment.requirements_signature("sample")
        requirements.write_text("other-package==2.0\n", encoding="utf-8")

        with patch(
            "app.core.project_environment.subprocess.run",
        ) as run:
            with self.assertRaisesRegex(
                ProjectEnvironmentError,
                "changed after dependency approval",
            ):
                self.environment.prepare(
                    "sample",
                    install_dependencies=True,
                    approved_requirements_digest=approved_digest,
                )

        run.assert_not_called()

    def test_rejects_direct_urls_and_pip_options(self):
        requirements = self.project / "requirements.txt"
        for line in (
            "example-package @ https://example.invalid/package.whl",
            "--index-url https://example.invalid/simple",
            "-e .",
            "../local-package",
        ):
            with self.subTest(line=line):
                requirements.write_text(line + "\n", encoding="utf-8")
                with self.assertRaises(ProjectEnvironmentError):
                    self.environment.dependencies_need_install("sample")

    def test_failed_wheel_download_does_not_publish_a_cache(self):
        (self.project / "requirements.txt").write_text(
            "example-package==1.0\n",
            encoding="utf-8",
        )
        approved_digest = self.environment.requirements_signature("sample")
        calls = []

        with patch(
            "app.core.project_environment.subprocess.run",
            side_effect=self._fake_run(calls, return_code=1),
        ):
            with self.assertRaisesRegex(
                ProjectEnvironmentError,
                "binary wheels",
            ):
                self.environment.prepare(
                    "sample",
                    install_dependencies=True,
                    approved_requirements_digest=approved_digest,
                )

        self.assertTrue(self.environment.dependencies_need_install("sample"))

    def test_rejects_invalid_project_names(self):
        with self.assertRaises(ProjectEnvironmentError):
            self.environment.dependencies_need_install("..")
