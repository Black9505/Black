from pathlib import Path
import sys
import re
import os


class TestRunner:
    def __init__(self, workspace_root=None):
        self.workspace_root = Path(
            workspace_root or (
                Path(sys.executable).resolve().parent / "projects"
                if getattr(sys, "frozen", False)
                else Path(__file__).resolve().parents[2] / "projects"
            )
        ).resolve()

    def _resolve_project_root(self, project_name):
        if (
            not isinstance(project_name, str)
            or not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}",
                project_name
            )
        ):
            raise ValueError("Invalid project name.")

        candidate = self.workspace_root / project_name

        if candidate.is_symlink() or candidate.is_junction():
            raise ValueError("Project root cannot be a symlink or junction.")

        root = candidate.resolve()

        try:
            root.relative_to(self.workspace_root)
        except ValueError:
            raise ValueError("Project path is outside workspace.")

        return root

    def _contains_link_or_junction(self, root):
        """Fail closed if a test tree contains links or junctions."""
        pending = [Path(root)]

        while pending:
            directory = pending.pop()

            try:
                if directory.is_symlink() or directory.is_junction():
                    return True

                entries = list(directory.iterdir())
            except OSError:
                return True

            for entry in entries:
                try:
                    if entry.is_symlink() or entry.is_junction():
                        return True

                    if entry.is_dir():
                        pending.append(entry)
                except OSError:
                    return True

        return False

    def has_test_files(self, project_name):
        root = self._resolve_project_root(project_name)
        if not root.is_dir():
            raise FileNotFoundError(f"Project not found: {root}")

        test_dir = root / "tests"
        if test_dir.is_symlink() or test_dir.is_junction():
            raise ValueError(
                "Tests directory cannot be a symlink or junction."
            )
        if not test_dir.is_dir():
            return False
        if self._contains_link_or_junction(root):
            raise ValueError(
                "Test discovery blocked: a symbolic link or junction "
                "exists in the project."
            )
        return any(test_dir.rglob("test*.py"))

    def run_tests(self, project_name, timeout=120):
        return self._run_windows_sandbox(project_name, timeout)

    def _run_windows_sandbox(self, project_name, timeout):
        if os.name != "nt":
            return {
                "success": False,
                "status": "SANDBOX_UNAVAILABLE",
                "return_code": None,
                "output": "Windows Sandbox is supported only on Windows.",
                "execution_environment": "Windows Sandbox",
            }
        try:
            try:
                from .project_environment import ProjectTestEnvironment
                from .windows_sandbox import WindowsSandboxRunner
            except ImportError:
                from project_environment import ProjectTestEnvironment
                from windows_sandbox import WindowsSandboxRunner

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

    def save_report(self, project_name, result):
        root = self._resolve_project_root(project_name)

        if not root.is_dir():
            raise FileNotFoundError(f"Project not found: {root}")

        report = root / "test_report.txt"

        content = [
            "BLACK AI TEST RUNNER",
            "=" * 60,
            f"Project: {project_name}",
            f"Execution environment: "
            f"{result.get('execution_environment', 'not recorded')}",
            f"Status: {result['status']}",
            f"Success: {result['success']}",
            "",
            "OUTPUT",
            "-" * 60,
            result.get("output", "")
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