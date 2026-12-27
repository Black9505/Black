import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock

from app.core.test_runner import TestRunner


class TestRunnerSandboxTests(unittest.TestCase):
    def test_detects_projects_without_tests_before_environment_setup(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "sample").mkdir()

            runner = TestRunner(root)

            self.assertFalse(runner.has_test_files("sample"))

    def test_routes_test_execution_through_sandbox(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            runner = TestRunner(root)
            expected = {
                "success": False,
                "status": "SANDBOX_UNAVAILABLE",
                "return_code": None,
                "output": "Sandbox unavailable",
            }
            runner._run_windows_sandbox = Mock(return_value=expected)

            result = runner.run_tests("sample", timeout=45)

        self.assertIs(result, expected)
        runner._run_windows_sandbox.assert_called_once_with("sample", 45)

    def test_report_records_isolated_execution_environment(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            workspace = Path(temporary_directory)
            project = workspace / "sample"
            project.mkdir()
            runner = TestRunner(workspace)

            report_path = runner.save_report(
                "sample",
                {
                    "success": True,
                    "status": "PASSED",
                    "execution_environment": "Windows Sandbox",
                    "output": "one test passed",
                },
            )

            report = Path(report_path).read_text(encoding="utf-8")

        self.assertIn("Execution environment: Windows Sandbox", report)
        self.assertIn("Status: PASSED", report)
