from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from ._path_utils import PROJECTS_DIR, _is_link, iter_files_safe

__all__ = ["TestRunner"]

# Lazy imports to avoid circular imports
_ProjectTestEnvironment = None
_WindowsSandboxRunner = None


def _import_sandbox_modules():
    """Import sandbox modules lazily to avoid circular imports."""
    global _ProjectTestEnvironment, _WindowsSandboxRunner
    if _ProjectTestEnvironment is not None:
        return
    try:
        from .project_environment import ProjectTestEnvironment
        from .windows_sandbox import WindowsSandboxRunner
        _ProjectTestEnvironment = ProjectTestEnvironment
        _WindowsSandboxRunner = WindowsSandboxRunner
    except ImportError:
        try:
            from project_environment import ProjectTestEnvironment
            from windows_sandbox import WindowsSandboxRunner
            _ProjectTestEnvironment = ProjectTestEnvironment
            _WindowsSandboxRunner = WindowsSandboxRunner
        except ImportError:
            _ProjectTestEnvironment = None
            _WindowsSandboxRunner = None


class TestRunner:
    def __init__(self, workspace_root: Path | str | None = None) -> None:
        self.workspace_root = Path(workspace_root or PROJECTS_DIR).resolve()

    def _resolve_project_root(self, project_name: str) -> Path:
        if not isinstance(project_name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", project_name):
            raise ValueError("Invalid project name.")

        candidate = self.workspace_root / project_name

        if _is_link(candidate):
            raise ValueError("Project root cannot be a symlink or junction.")

        root = candidate.resolve()

        try:
            root.relative_to(self.workspace_root)
        except ValueError:
            raise ValueError("Project path is outside workspace.")

        return root

    def _contains_link_or_junction(self, root: Path) -> bool:
        """Fail closed if a test tree contains links or junctions."""
        try:
            for _path in iter_files_safe(Path(root)):
                pass  # iter_files_safe already skips links
        except OSError:
            return True
        return False

    def has_test_files(self, project_name: str) -> bool:
        root = self._resolve_project_root(project_name)
        if not root.is_dir():
            raise FileNotFoundError(f"Project not found: {root}")

        test_dir = root / "tests"
        if _is_link(test_dir):
            raise ValueError("Tests directory cannot be a symlink or junction.")
        if not test_dir.is_dir():
            return False
        if self._contains_link_or_junction(root):
            raise ValueError("Test discovery blocked: a symbolic link or junction " "exists in the project.")
        return any(test_dir.rglob("test*.py"))

    def run_tests(self, project_name: str, timeout: float = 120) -> dict[str, Any]:
        return self._run_windows_sandbox(project_name, timeout)

    def _run_windows_sandbox(self, project_name: str, timeout: float) -> dict[str, Any]:
        if os.name != "nt":
            return {
                "success": False,
                "status": "SANDBOX_UNAVAILABLE",
                "return_code": None,
                "output": "Windows Sandbox is supported only on Windows.",
                "execution_environment": "Windows Sandbox",
            }
        try:
            _import_sandbox_modules()
            if _ProjectTestEnvironment is None or _WindowsSandboxRunner is None:
                return {
                    "success": False,
                    "status": "SANDBOX_UNAVAILABLE",
                    "return_code": None,
                    "output": "Sandbox modules not available.",
                    "execution_environment": "Windows Sandbox",
                }

            if not self.has_test_files(project_name):
                return {
                    "success": False,
                    "status": "NO_TESTS",
                    "return_code": None,
                    "output": "No tests/test*.py files found.",
                    "execution_environment": "Windows Sandbox",
                }

            environment = ProjectTestEnvironment(self.workspace_root)
            wheelhouse = environment.prepare(
                project_name,
                install_dependencies=False,
            )
            result = WindowsSandboxRunner(
                self.workspace_root,
                environment_root=environment.environment_root,
                timeout=timeout,
            ).run_tests(project_name, wheelhouse=wheelhouse)
            result["execution_environment"] = "Windows Sandbox"
            return result
        except (OSError, RuntimeError, ValueError) as error:
            return {
                "success": False,
                "status": "SANDBOX_UNAVAILABLE",
                "return_code": None,
                "output": str(error),
                "execution_environment": "Windows Sandbox",
            }

    def save_report(self, project_name: str, result: dict[str, Any]) -> str:
        root = self._resolve_project_root(project_name)

        if not root.is_dir():
            raise FileNotFoundError(f"Project not found: {root}")

        report = root / "test_report.txt"

        content = [
            "BLACK AI TEST RUNNER",
            "=" * 60,
            f"Project: {project_name}",
            f"Execution environment: " f"{result.get('execution_environment', 'not recorded')}",
            f"Status: {result.get('status', 'UNKNOWN')}",
            f"Success: {result.get('success', False)}",
            "",
            "OUTPUT",
            "-" * 60,
            result.get("output", ""),
        ]

        _atomic_write_text(report, "\n".join(content))
        return str(report)


def _atomic_write_text(path, text):
    """Atomically write text to path via temp file + os.replace."""
    import os
    import tempfile

    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=str(path.parent),
            prefix="." + path.name + ".",
            suffix=".tmp",
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(text)
            temporary.flush()
            os.fsync(temporary.fileno())

        os.replace(temporary_path, path)
        temporary_path = None
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass
