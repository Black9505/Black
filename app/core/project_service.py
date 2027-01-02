"""Project service - handles all project-related operations.

This service encapsulates project management logic extracted from MainWindow
to reduce the God Class anti-pattern and improve maintainability.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Iterator, Optional

from app.core._path_utils import _is_link, iter_files_safe
from app.core.project_builder import ProjectBuilder
from app.core.project_environment import ProjectEnvironmentError, ProjectTestEnvironment
from app.core.test_runner import TestRunner
from app.worker.repair import RepairApplyWorker, RepairPrepareWorker
from app.worker.test_runner import TestRunnerWorker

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
        language_manager: Any = None,
    ) -> None:
        """Initialize the ProjectService.

        Parameters
        ----------
        projects_root : Path
            Root directory where projects are stored.
        backups_dir : Path
            Directory for project backups (used during repair workflow).
        language_manager : Any, optional
            An i18n language manager for translation support.
        """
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

    def create_project(self, name: str, files: dict[str, str]) -> dict[str, Any]:
        """Create a new project from staged files.

        Parameters
        ----------
        name : str
            Name of the new project.
        files : dict[str, str]
            Mapping of relative file paths to their contents.

        Returns
        -------
        dict
            Dictionary with keys:
            - ``"success"`` (bool): Whether creation succeeded.
            - ``"path"`` (Path): Project directory path on success.
            - ``"error"`` (str): Error message on failure.
        """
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
                logger.warning("Failed to create project '%s': %s", name, result.get("error"))
                return result

            logger.info("Project created successfully: '%s' at %s", name, result.get("path"))
            return {
                "success": True,
                "path": result.get("path"),
                "name": name,
            }

        except (OSError, RuntimeError, PermissionError) as error:
            logger.exception("Failed to create project '%s'", name)
            return {"success": False, "error": str(error)}

    def refresh_projects(self) -> list[str]:
        """List all project names, skipping symlinks and junctions.

        Returns
        -------
        list[str]
            Sorted list of project directory names.
        """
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

    def iter_project_files_safe(self, root: Path) -> Iterator[Path]:
        """Yield project files without following symlinks or junctions.

        Parameters
        ----------
        root : Path
            Root directory to walk.

        Yields
        ------
        Path
            Absolute paths to regular files, excluding symlinked directories
            and files.
        """
        yield from iter_files_safe(root)

    def show_project_details(self, name: str) -> str:
        """Get a detailed file listing for a project.

        Parameters
        ----------
        name : str
            Name of the project.

        Returns
        -------
        str
            Formatted string containing project name and file listing.
        """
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
    ) -> dict[str, Any]:
        """Start test execution for a project.

        Validates the project environment, checks for test files, and
        launches the test runner worker.

        Parameters
        ----------
        name : str
            Name of the project to test.
        install_dependencies : bool, optional
            Whether to install dependencies before running tests.
            Defaults to ``True``.
        approved_requirements_digest : str, optional
            Digest of approved requirements.txt for verification.

        Returns
        -------
        dict
            Dictionary with keys:
            - ``"success"`` (bool): Whether tests were started.
            - ``"worker"`` (TestRunnerWorker): The test worker instance.
            - ``"needs_install"`` (bool): Whether dependency installation is needed.
            - ``"error"`` (str): Error message on failure.
        """
        if name in self.repair_blocked_projects:
            return {
                "success": False,
                "error": self._t("repair.blocked_body"),
            }

        if self.repair_manager is not None and getattr(self.repair_manager, "pending", None) is not None:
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
            approved_requirements_digest=(requirements_digest if install_dependencies else None),
        )

        logger.info("Test execution started for project: '%s'", name)
        return {
            "success": True,
            "worker": self._test_worker,
            "needs_install": needs_install,
        }

    def get_test_results(self) -> dict[str, Any]:
        """Get current test results if available.

        Returns
        -------
        dict
            Dictionary with keys:
            - ``"success"`` (bool): Whether a test worker is available.
            - ``"worker"`` (TestRunnerWorker): The test worker instance.
            - ``"error"`` (str): Error message if no worker is available.
        """
        if self._test_worker is None:
            return {"success": False, "error": "No test worker"}
        return {"success": True, "worker": self._test_worker}

    def is_test_running(self) -> bool:
        """Check if tests are currently running.

        Returns
        -------
        bool
            ``True`` if a test worker is actively running, ``False`` otherwise.
        """
        return self._test_worker is not None and self._test_worker.isRunning()

    # ------------------------------------------------------------------ #
    # REPAIR WORKFLOW
    # ------------------------------------------------------------------ #

    def prepare_repair(self, name: str) -> dict[str, Any]:
        """Prepare a repair patch for a project.

        Validates prerequisites and launches the repair preparation worker.

        Parameters
        ----------
        name : str
            Name of the project to repair.

        Returns
        -------
        dict
            Dictionary with keys:
            - ``"success"`` (bool): Whether preparation was started.
            - ``"worker"`` (RepairPrepareWorker): The repair prepare worker instance.
            - ``"error"`` (str): Error message on failure.
        """
        if name in self.repair_blocked_projects:
            logger.warning("Repair blocked for project '%s': project is in blocked list", name)
            return {"success": False, "error": self._t("repair.blocked_body")}

        if self._repair_worker is not None and self._repair_worker.isRunning():
            logger.warning("Repair blocked: repair worker is currently running")
            return {"success": False, "error": "Repair worker is running"}

        if self.repair_manager is not None and getattr(self.repair_manager, "pending", None) is not None:
            logger.warning("Repair blocked: a pending repair already exists for project '%s'", self.repair_project_name)
            return {"success": False, "error": self._t("repair.pending_body")}

        if self.is_test_running():
            logger.warning("Repair blocked: tests are currently running")
            return {"success": False, "error": self._t("repair.active_test_body")}

        # Start the repair prepare worker
        try:
            self._repair_worker = RepairPrepareWorker(
                name,
                self.projects_root,
                self.backups_dir,
            )
            self.repair_project_name = name
            logger.info("Repair preparation started for project: '%s'", name)
            return {
                "success": True,
                "worker": self._repair_worker,
            }
        except Exception as error:
            logger.exception("Failed to start repair preparation for project '%s'", name)
            return {"success": False, "error": str(error)}

    def apply_repair(self) -> dict[str, Any]:
        """Apply the prepared repair patch.

        Launches the repair apply worker for the previously prepared project.

        Returns
        -------
        dict
            Dictionary with keys:
            - ``"success"`` (bool): Whether application was started.
            - ``"worker"`` (RepairApplyWorker): The repair apply worker instance.
            - ``"error"`` (str): Error message on failure.
        """
        if (
            self.repair_manager is None
            or not self.repair_project_name
            or getattr(self.repair_manager, "pending", None) is None
        ):
            logger.warning("Repair apply blocked: no pending repair available")
            return {
                "success": False,
                "error": self._t("repair.no_pending_body"),
            }

        if self._repair_worker is not None and self._repair_worker.isRunning():
            logger.warning("Repair blocked: repair worker is currently running")
            return {"success": False, "error": "Repair worker is running"}

        name = self.repair_project_name

        # Start the repair apply worker
        try:
            self._repair_worker = RepairApplyWorker(
                self.repair_manager,
                name,
            )
            logger.info("Repair application started for project: '%s'", name)
            return {"success": True, "worker": self._repair_worker}
        except Exception as error:
            logger.exception("Failed to start repair application for project '%s'", name)
            return {"success": False, "error": str(error)}

    def cancel_repair(self) -> dict[str, Any]:
        """Cancel the pending repair operation.

        Returns
        -------
        dict
            Dictionary with keys:
            - ``"success"`` (bool): Whether cancellation succeeded.
            - ``"error"`` (str): Error message on failure.
        """
        manager = self.repair_manager

        if manager is None or getattr(manager, "pending", None) is None:
            logger.warning("Cancel repair blocked: no pending repair")
            return {"success": False, "error": "No pending repair"}

        try:
            cancelled = manager.cancel_pending()
            if not cancelled:
                logger.warning("Cancel repair failed: operation in progress")
                return {
                    "success": False,
                    "error": "Operation in progress. Cancellation unavailable.",
                }
        except (OSError, RuntimeError) as error:
            logger.exception("Failed to cancel repair")
            return {"success": False, "error": str(error)}

        logger.info("Repair cancelled successfully for project: '%s'", self.repair_project_name)
        self.repair_manager = None
        self.repair_project_name = None

        return {"success": True}

    def is_repair_pending(self) -> bool:
        """Check if there's a pending repair operation.

        Returns
        -------
        bool
            ``True`` if a repair is pending, ``False`` otherwise.
        """
        return self.repair_manager is not None and getattr(self.repair_manager, "pending", None) is not None

    def is_repair_running(self) -> bool:
        """Check if repair worker is currently running.

        Returns
        -------
        bool
            ``True`` if a repair worker is actively running, ``False`` otherwise.
        """
        return self._repair_worker is not None and self._repair_worker.isRunning()

    # ------------------------------------------------------------------ #
    # VALIDATION & QUALITY
    # ------------------------------------------------------------------ #

    def validate_project(self, name: str) -> dict[str, Any]:
        """Validate a project's syntax and structure.

        Parameters
        ----------
        name : str
            Name of the project to validate.

        Returns
        -------
        dict
            Dictionary with keys:
            - ``"success"`` (bool): Whether validation succeeded.
            - ``"result"`` (dict): Validation results.
            - ``"report_path"`` (Path): Path to the generated report.
            - ``"error"`` (str): Error message on failure.
        """
        try:
            result = self.project_builder.validate_project(name)
            report_path = self.project_builder.save_report(name, result)
            logger.info("Validation completed for project: '%s' (success=%s)", name, result.get("success"))
            return {
                "success": True,
                "result": result,
                "report_path": report_path,
            }
        except (OSError, RuntimeError) as error:
            logger.exception("Validation failed for '%s'", name)
            return {"success": False, "error": str(error)}

    def run_code_quality_check(self, name: str) -> dict[str, Any]:
        """Run code quality validation on a project.

        Parameters
        ----------
        name : str
            Name of the project to check.

        Returns
        -------
        dict
            Dictionary with keys:
            - ``"success"`` (bool): Whether the check succeeded.
            - ``"result"`` (dict): Quality check results.
            - ``"report_path"`` (Path): Path to the generated report.
            - ``"error"`` (str): Error message on failure.
        """
        try:
            from app.core.code_validator import CodeValidator

            validator = CodeValidator(self.projects_root)
            result = validator.validate_project(name)
            report_path = validator.save_report(result)
            logger.info("Code quality check completed for project: '%s'", name)
            return {
                "success": True,
                "result": result,
                "report_path": report_path,
            }
        except (OSError, RuntimeError) as error:
            logger.exception("Quality check failed for '%s'", name)
            return {"success": False, "error": str(error)}

    # ------------------------------------------------------------------ #
    # HELPERS
    # ------------------------------------------------------------------ #

    def _t(self, key: str, **kwargs) -> str:
        """Translate a key using the language manager, falling back to the key itself.

        Parameters
        ----------
        key : str
            Translation key.
        **kwargs
            Format arguments for the translated string.

        Returns
        -------
        str
            The translated string, or *key* if no translation is available.
        """
        if self.language_manager:
            return self.language_manager.get(key, key).format(**kwargs)
        return key.format(**kwargs) if kwargs else key

    def reset_state(self) -> None:
        """Reset all internal state to initial values.

        Clears repair manager, test worker, and repair worker references.
        """
        self.repair_manager = None
        self.repair_project_name = None
        self._test_worker = None
        self._repair_worker = None
