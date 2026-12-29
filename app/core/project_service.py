"""Project service — handles all project-related operations.

This service encapsulates project management logic extracted from MainWindow
to reduce the God Class anti-pattern and improve maintainability.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import QMessageBox

from app.core._path_utils import _is_link
from app.core.project_builder import ProjectBuilder
from app.core.test_runner import TestRunner
from app.core.project_environment import (
    ProjectEnvironmentError,
    ProjectTestEnvironment,
)
from app.worker.test_runner import TestRunnerWorker
from app.worker.repair import RepairPrepareWorker, RepairApplyWorker

logger = logging.getLogger(__name__)


class ProjectService:
    """Service class handling all project-related operations.
    
    Responsibilities:
    - Project creation, listing, and inspection
    - Test execution and management
    - Repair workflow (prepare, apply, cancel)
    - Project validation and quality checks
    """

    def __init__(
        self,
        projects_root: Path,
        backups_dir: Path,
        language_manager=None,
    ) -> None:
        self.projects_root = projects_root
        self.backups_dir = backups_dir
        self.language_manager = language_manager
        self.project_builder = ProjectBuilder(projects_root)
        self.repair_manager = None
        self.repair_project_name: Optional[str] = None
        self.repair_blocked_projects: set[str] = set()
        self._test_worker: Optional[TestRunnerWorker] = None
        self._repair_worker: Optional[RepairPrepareWorker | RepairApplyWorker] = None

    # ------------------------------------------------------------------ #
    # PROJECT CREATION & LISTING
    # ------------------------------------------------------------------ #

    def create_project(self, name: str, files: dict) -> dict:
        """Create a new project from staged files."""
        if not name:
            return {
                "success": False,
                "error": self._t("projects.missing_name_body"),
            }

        if not files:
            return {
                "success": False,
                "error": self._t("projects.no_files_body"),
            }

        try:
            result = self.project_builder.create_project(name, files)

            if not result.get("success"):
                return result

            return {
                "success": True,
                "path": result.get("path"),
                "name": name,
            }

        except Exception as error:
            logger.exception("Failed to create project '%s'", name)
            return {"success": False, "error": str(error)}

    def refresh_projects(self) -> list[str]:
        """List all projects, skipping symlinks/junctions."""
        projects: list[str] = []

        try:
            if _is_link(self.projects_root):
                raise OSError("Application root is a link or junction.")

            root = self.projects_root
            root.mkdir(parents=True, exist_ok=True)

            if _is_link(root):
                raise OSError("Projects root changed into a link or junction.")

            for folder in root.iterdir():
                if _is_link(folder):
                    continue
                if folder.is_dir():
                    projects.append(folder.name)

            projects.sort(key=lambda item: item.casefold())

        except (OSError, RuntimeError, PermissionError) as error:
            logger.error("Failed to list projects: %s", error)
            projects = []

        return projects

    def iter_project_files_safe(self, root: Path):
        """List project files without following symlinks or junctions."""
        pending = [Path(root)]

        while pending:
            directory = pending.pop()

            if _is_link(directory):
                continue

            try:
                entries = list(directory.iterdir())
            except OSError:
                continue

            for entry in entries:
                try:
                    if _is_link(entry):
                        continue

                    if entry.is_dir():
                        pending.append(entry)
                    elif entry.is_file():
                        yield entry
                except OSError:
                    continue

    def show_project_details(self, name: str) -> str:
        """Get detailed file listing for a project."""
        folder = self.projects_root / name
        lines = [f"PROJECT: {name}", "", "FILES:"]

        try:
            if _is_link(folder):
                raise OSError("Project root cannot be a symlink or junction")

            if not folder.is_dir():
                raise OSError("Project directory does not exist")

            for file_path in sorted(self.iter_project_files_safe(folder)):
                relative = file_path.relative_to(folder)
                lines.append(f"  {relative}")

        except OSError as error:
            lines.append(f"Cannot read project: {error}")

        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # TEST EXECUTION
    # ------------------------------------------------------------------ #

    def start_project_tests(
        self,
        name: str,
        install_dependencies: bool = True,
        approved_requirements_digest: Optional[str] = None,
    ) -> dict:
        """Start test execution for a project.
        
        Returns dict with status and worker reference.
        """
        if name in self.repair_blocked_projects:
            return {
                "success": False,
                "error": self._t("repair.blocked_body"),
            }

        if (
            self.repair_manager is not None
            and getattr(self.repair_manager, "pending", None) is not None
        ):
            return {
                "success": False,
                "error": self._t("repair.pending_body"),
            }

        if self._repair_worker is not None and self._repair_worker.isRunning():
            return {"success": False, "error": "Repair worker is running"}

        if self._test_worker is not None and self._test_worker.isRunning():
            return {"success": False, "error": self._t("tests.running_body")}

        try:
            if not TestRunner(self.projects_root).has_test_files(name):
                return {
                    "success": False,
                    "error": self._t("tests.no_tests").format(name=name),
                }

            environment = ProjectTestEnvironment(self.projects_root)
            requirements_digest = environment.requirements_signature(name)
            needs_install = environment.dependencies_need_install(name)

        except (OSError, ValueError, ProjectEnvironmentError) as error:
            logger.exception("Environment setup failed for '%s'", name)
            return {"success": False, "error": str(error)}

        # Start the test worker
        self._test_worker = TestRunnerWorker(
            name,
            self.projects_root,
            install_dependencies=install_dependencies,
            approved_requirements_digest=(
                requirements_digest if install_dependencies else None
            ),
        )

        return {
            "success": True,
            "worker": self._test_worker,
            "needs_install": needs_install,
        }

    def get_test_results(self) -> dict:
        """Get current test results if available."""
        if self._test_worker is None:
            return {"success": False, "error": "No test worker"}
        return {"success": True, "worker": self._test_worker}

    def is_test_running(self) -> bool:
        """Check if tests are currently running."""
        return (
            self._test_worker is not None
            and self._test_worker.isRunning()
        )

    # ------------------------------------------------------------------ #
    # REPAIR WORKFLOW
    # ------------------------------------------------------------------ #

    def prepare_repair(self, name: str) -> dict:
        """Prepare a repair patch for a project."""
        if name in self.repair_blocked_projects:
            return {"success": False, "error": self._t("repair.blocked_body")}

        if self._repair_worker is not None and self._repair_worker.isRunning():
            return {"success": False, "error": "Repair worker is running"}

        if (
            self.repair_manager is not None
            and getattr(self.repair_manager, "pending", None) is not None
        ):
            return {"success": False, "error": self._t("repair.pending_body")}

        if self.is_test_running():
            return {"success": False, "error": self._t("repair.active_test_body")}

        # Start the repair prepare worker
        self._repair_worker = RepairPrepareWorker(
            name,
            self.projects_root,
            self.backups_dir,
        )
        self.repair_project_name = name

        return {
            "success": True,
            "worker": self._repair_worker,
        }

    def apply_repair(self) -> dict:
        """Apply the prepared repair patch."""
        if (
            self.repair_manager is None
            or not self.repair_project_name
            or getattr(self.repair_manager, "pending", None) is None
        ):
            return {
                "success": False,
                "error": self._t("repair.no_pending_body"),
            }

        if self._repair_worker is not None and self._repair_worker.isRunning():
            return {"success": False, "error": "Repair worker is running"}

        name = self.repair_project_name

        # Start the repair apply worker
        self._repair_worker = RepairApplyWorker(
            self.repair_manager,
            name,
        )

        return {"success": True, "worker": self._repair_worker}

    def cancel_repair(self) -> dict:
        """Cancel the pending repair operation."""
        manager = self.repair_manager

        if manager is None or getattr(manager, "pending", None) is None:
            return {"success": False, "error": "No pending repair"}

        try:
            cancelled = manager.cancel_pending()
            if not cancelled:
                return {
                    "success": False,
                    "error": "Операция выполняется. Отмена сейчас недоступна.",
                }
        except Exception as error:
            logger.exception("Failed to cancel repair")
            return {"success": False, "error": str(error)}

        self.repair_manager = None
        self.repair_project_name = None

        return {"success": True}

    def is_repair_pending(self) -> bool:
        """Check if there's a pending repair operation."""
        return (
            self.repair_manager is not None
            and getattr(self.repair_manager, "pending", None) is not None
        )

    def is_repair_running(self) -> bool:
        """Check if repair worker is currently running."""
        return (
            self._repair_worker is not None
            and self._repair_worker.isRunning()
        )

    # ------------------------------------------------------------------ #
    # VALIDATION & QUALITY
    # ------------------------------------------------------------------ #

    def validate_project(self, name: str) -> dict:
        """Validate a project's syntax and structure."""
        try:
            result = self.project_builder.validate_project(name)
            report_path = self.project_builder.save_report(name, result)
            return {
                "success": True,
                "result": result,
                "report_path": report_path,
            }
        except Exception as error:
            logger.exception("Validation failed for '%s'", name)
            return {"success": False, "error": str(error)}

    def run_code_quality_check(self, name: str) -> dict:
        """Run code quality validation on a project."""
        try:
            from app.core.code_validator import CodeValidator

            validator = CodeValidator(self.projects_root)
            result = validator.validate_project(name)
            report_path = validator.save_report(result)

            return {
                "success": True,
                "result": result,
                "report_path": report_path,
            }
        except Exception as error:
            logger.exception("Quality check failed for '%s'", name)
            return {"success": False, "error": str(error)}

    # ------------------------------------------------------------------ #
    # HELPERS
    # ------------------------------------------------------------------ #

    def _t(self, key: str, **kwargs) -> str:
        """Translate a key using language manager, fallback to key."""
        if self.language_manager:
            return self.language_manager.get(key, key).format(**kwargs)
        return key.format(**kwargs) if kwargs else key

    def reset_state(self) -> None:
        """Reset all internal state."""
        self.repair_manager = None
        self.repair_project_name = None
        self._test_worker = None
        self._repair_worker = None
