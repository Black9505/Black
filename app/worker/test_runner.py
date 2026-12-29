"""Test runner worker — runs tests in Windows Sandbox."""
import logging
import sys
from pathlib import Path
from PySide6.QtCore import QThread, Signal

logger = logging.getLogger(__name__)


class TestRunnerWorker(QThread):
    completed = Signal(str, dict, str)
    failed = Signal(str, str)

    def __init__(
        self,
        project_name: str,
        workspace_root: Path,
        install_dependencies: bool = False,
        approved_requirements_digest: str | None = None,
    ):
        super().__init__()
        self.project_name = project_name
        self.workspace_root = workspace_root
        self.install_dependencies = install_dependencies
        self.approved_requirements_digest = approved_requirements_digest

    def run(self):
        from core.test_runner import TestRunner
        
        try:
            from core.project_environment import ProjectTestEnvironment
            from core.windows_sandbox import WindowsSandboxRunner

            environment = ProjectTestEnvironment(self.workspace_root)
            wheelhouse = environment.prepare(
                self.project_name,
                install_dependencies=self.install_dependencies,
                approved_requirements_digest=(
                    self.approved_requirements_digest
                ),
            )
            runner = WindowsSandboxRunner(
                self.workspace_root,
                environment_root=environment.environment_root,
            )
            result = runner.run_tests(
                self.project_name,
                wheelhouse=wheelhouse,
            )
            result["execution_environment"] = "Windows Sandbox"
            report_path = TestRunner(
                self.workspace_root
            ).save_report(self.project_name, result)

            self.completed.emit(
                self.project_name, result, report_path
            )

        except Exception as error:
            logger.error(
                "TestRunnerWorker failed for %s: %s",
                self.project_name,
                error,
            )
            # Save error report even if tests failed
            try:
                TestRunner(self.workspace_root).save_error_report(
                    self.project_name, str(error)
                )
            except Exception:
                pass
            self.failed.emit(self.project_name, str(error))
