import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from app.core.exe_builder import EXEBuilder
from app.core.windows_sandbox import WindowsSandboxError


class EXEBuilderSandboxTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name)
        self.project = self.root / "projects" / "sample"
        self.project.mkdir(parents=True)
        (self.project / "main.py").write_text(
            "print('sandbox build')\n",
            encoding="utf-8",
        )
        self.wheelhouse = self.root / "wheelhouse"
        self.wheelhouse.mkdir()
        self.requirements_payload = b"pyinstaller>=6,<7\n"

    def _mock_build_dependencies(self, environment_class):
        environment = environment_class.return_value
        environment.requirements_signature.return_value = hashlib.sha256(
            self.requirements_payload
        ).hexdigest()
        environment.prepare.return_value = self.wheelhouse
        environment.requirements_payload.return_value = (
            self.requirements_payload
        )
        return environment

    def test_build_delegates_to_sandbox_without_resolving_host_pyinstaller(self):
        sandbox_result = {
            "success": True,
            "status": "BUILD_SUCCEEDED",
            "return_code": 0,
            "output": "built",
            "execution_environment": "Windows Sandbox",
            "app_name": "Sample",
            "output_dir": str(self.root / "dist" / "sample"),
            "exe_path": str(self.root / "dist" / "sample" / "Sample" / "Sample.exe"),
        }
        with (
            patch(
                "app.core.project_environment.ProjectTestEnvironment"
            ) as environment_class,
            patch(
                "app.core.windows_sandbox.WindowsSandboxBuildRunner"
            ) as sandbox_class,
        ):
            environment = self._mock_build_dependencies(environment_class)
            sandbox_class.return_value.build_project.return_value = (
                sandbox_result
            )
            builder = EXEBuilder(self.root)
            builder.resolve_python_runtime = Mock(
                side_effect=AssertionError("Host PyInstaller must not run.")
            )

            result = builder.build_project(
                "sample",
                app_name="Sample",
                onefile=False,
                install_dependencies=True,
                approved_requirements_digest=environment.requirements_signature.return_value,
            )

        self.assertTrue(result["success"])
        self.assertEqual(result["runtime"], "Windows Sandbox")
        environment.prepare.assert_called_once()
        sandbox_class.return_value.build_project.assert_called_once()
        builder.resolve_python_runtime.assert_not_called()

    def test_unavailable_sandbox_does_not_fall_back_to_host_build(self):
        with (
            patch(
                "app.core.project_environment.ProjectTestEnvironment"
            ) as environment_class,
            patch(
                "app.core.windows_sandbox.WindowsSandboxBuildRunner"
            ) as sandbox_class,
        ):
            self._mock_build_dependencies(environment_class)
            sandbox_class.return_value.build_project.side_effect = (
                WindowsSandboxError("Windows Sandbox is not installed.")
            )
            builder = EXEBuilder(self.root)
            builder.resolve_python_runtime = Mock(
                side_effect=AssertionError("Host PyInstaller must not run.")
            )

            result = builder.build_project("sample")

        self.assertFalse(result["success"])
        self.assertIn("Windows Sandbox is not installed", result["error"])
        builder.resolve_python_runtime.assert_not_called()
